"""M2-owned repair cancellation operations. Caller authentication is supplied by D."""

import hashlib
import hmac
import json
from datetime import UTC
from typing import Protocol

from fastapi import Request
from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, model_validator
from sqlalchemy import and_, func, insert, or_, select, text, update

from app.errors import Problem
from app.store import (
    Repository,
    applications,
    repair_cancellation_items,
    repair_cancellations,
)
from app.workflow import Workflow


class RepairAuthorizer(Protocol):
    def authorize(self, request: Request, *, ticket_id: str, room_id: str) -> str:
        """Verify M3 service, repair ticket, acting user and scope; return canonical actor ID."""

    def authorize_service(self, request: Request) -> str:
        """Verify the M3 service for recovery reads without a user session."""


class UnavailableRepairAuthorizer:
    def authorize(self, request, *, ticket_id, room_id):
        self.authorize_service(request)

    def authorize_service(self, request):
        raise Problem(
            503,
            "REPAIR_AUTHORIZATION_UNAVAILABLE",
            "Repair coordination authorization could not be verified.",
        )


class ExpectedApplication(BaseModel):
    model_config = ConfigDict(extra="forbid")
    application_id: str = Field(min_length=1, max_length=32)
    version: int = Field(ge=1)
    approval_attempt_id: str = Field(min_length=1, max_length=32)


class CancellationRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    ticket_id: str = Field(min_length=1, max_length=64)
    room_id: str = Field(min_length=1, max_length=64)
    starts_at: AwareDatetime
    ends_at: AwareDatetime | None = None
    m3_restriction_id: str = Field(min_length=1, max_length=64)
    applications: list[ExpectedApplication]
    conflict_token: str = Field(min_length=1)
    reason: str = Field(min_length=1)

    @model_validator(mode="after")
    def validate_scope(self):
        if self.ends_at is not None and self.ends_at <= self.starts_at:
            raise ValueError("The protected interval must end after it starts.")
        if not self.reason.strip():
            raise ValueError("A cancellation reason is required.")
        if self.m3_restriction_id != self.ticket_id:
            raise ValueError("The repair protection must belong to this ticket.")
        if len({item.application_id for item in self.applications}) != len(self.applications):
            raise ValueError("Each application may appear only once.")
        return self


def coordination_error(code, message, status=409):
    return Problem(status, code, message)


class RepairCoordination:
    def __init__(self, workflow: Workflow, authorizer, secret: str, release_supported: bool):
        self.workflow = workflow
        self.authorizer = authorizer
        self.secret = secret.encode()
        self.release_supported = release_supported

    def require_configured(self):
        if not self.secret:
            raise coordination_error(
                "REPAIR_COORDINATION_UNAVAILABLE", "Repair coordination is not configured.", 503
            )

    def authorize(self, request, *, ticket_id, room_id):
        self.authorizer.authorize_service(request)
        self.require_configured()
        actor_id = self.authorizer.authorize(request, ticket_id=ticket_id, room_id=room_id)
        if not isinstance(actor_id, str) or not actor_id.strip() or len(actor_id) > 64:
            raise coordination_error(
                "REPAIR_AUTHORIZATION_UNAVAILABLE", "Repair actor could not be verified.", 503
            )
        return actor_id

    @staticmethod
    def protection_covers(preview, restriction_id, starts_at, ends_at):
        return any(
            restriction.source_module == "M3_REPAIR"
            and restriction.source_record_id == restriction_id
            and restriction.starts_at <= starts_at
            and (
                restriction.ends_at is None
                or (ends_at is not None and restriction.ends_at >= ends_at)
            )
            for restriction in preview.restrictions
        )

    @staticmethod
    def overlaps(room_id, starts_at, ends_at):
        return and_(
            applications.c.room_id == room_id,
            applications.c.starts_at < ends_at if ends_at else True,
            applications.c.ends_at > starts_at,
            applications.c.approval_attempt_id.is_not(None),
            or_(
                applications.c.status == "approved",
                applications.c.status.in_(("pending_level_1", "pending_level_2")),
                applications.c.pending_action.is_not(None),
            ),
        )

    def snapshot(self, connection, ticket_id, room_id, starts_at, ends_at, *, lock=False):
        query = select(applications).where(self.overlaps(room_id, starts_at, ends_at))
        query = query.order_by(applications.c.application_id)
        if lock:
            query = query.with_for_update()
        rows = connection.execute(query).mappings().all()
        preview = self.workflow.gateway().preview(room_id, starts_at, ends_at)
        local_ids = {row["approval_attempt_id"] for row in rows}
        active_m2 = {
            restriction.source_record_id
            for restriction in preview.restrictions
            if restriction.source_module == "M2_APPROVAL"
        }
        if not active_m2.issubset(local_ids):
            raise coordination_error(
                "CLASSROOM_RECONCILIATION_REQUIRED",
                "An M1 classroom restriction is not reconciled with M2.",
                503,
            )
        entries = [
            {
                "application_id": row["application_id"],
                "version": row["version"],
                "status": row["status"],
                "approval_attempt_id": row["approval_attempt_id"],
                "starts_at": row["starts_at"].astimezone(UTC).isoformat(),
                "ends_at": row["ends_at"].astimezone(UTC).isoformat(),
            }
            for row in rows
        ]
        snapshot = {
            "ticket_id": ticket_id,
            "room_id": room_id,
            "starts_at": starts_at.astimezone(UTC).isoformat(),
            "ends_at": ends_at.astimezone(UTC).isoformat() if ends_at else None,
            "applications": entries,
            "active_restrictions": sorted(active_m2),
        }
        token = hmac.new(
            self.secret, json.dumps(snapshot, sort_keys=True).encode(), hashlib.sha256
        ).hexdigest()
        return rows, preview, token

    def conflicts(
        self,
        request,
        ticket_id,
        room_id,
        starts_at,
        ends_at,
        limit,
        offset,
        expected_conflict_token=None,
    ):
        self.authorize(request, ticket_id=ticket_id, room_id=room_id)
        with self.workflow.engine.connect() as connection:
            rows, _preview, token = self.snapshot(
                connection, ticket_id, room_id, starts_at, ends_at
            )
        if expected_conflict_token is not None and not hmac.compare_digest(
            expected_conflict_token.encode("utf-8"), token.encode("ascii")
        ):
            raise coordination_error(
                "CONFLICTS_CHANGED", "Refresh the classroom conflicts before continuing."
            )
        items = [
            {
                "application_id": row["application_id"],
                "version": row["version"],
                "status": row["status"],
                "approval_attempt_id": row["approval_attempt_id"],
                "starts_at": row["starts_at"],
                "ends_at": row["ends_at"],
            }
            for row in rows[offset : offset + limit]
        ]
        return {
            "room_id": room_id,
            "starts_at": starts_at,
            "ends_at": ends_at,
            "items": items,
            "total": len(rows),
            "limit": limit,
            "offset": offset,
            "conflict_token": token,
        }

    def create(self, request, operation_id, payload):
        actor_id = self.authorize(request, ticket_id=payload.ticket_id, room_id=payload.room_id)
        if not self.release_supported:
            raise coordination_error(
                "M1_REPAIR_RELEASE_UNAVAILABLE",
                "M1 has not confirmed support for M2_REPAIR_CANCELLED.",
                503,
            )
        canonical = payload.model_dump(mode="json")
        canonical["applications"].sort(key=lambda item: item["application_id"])
        payload_hash = hashlib.sha256(json.dumps(canonical, sort_keys=True).encode()).hexdigest()
        with self.workflow.engine.begin() as connection:
            connection.execute(
                text("SELECT pg_advisory_xact_lock(hashtext(:operation_id))"),
                {"operation_id": operation_id},
            )
            existing = (
                connection.execute(
                    select(repair_cancellations)
                    .where(repair_cancellations.c.operation_id == operation_id)
                    .with_for_update()
                )
                .mappings()
                .one_or_none()
            )
            if existing is not None:
                if existing["actor_id"] != actor_id:
                    raise coordination_error("OPERATION_NOT_FOUND", "Operation not found.", 404)
                if existing["payload_hash"] != payload_hash:
                    raise coordination_error(
                        "OPERATION_MISMATCH", "This operation ID has another request."
                    )
            else:
                rows, preview, token = self.snapshot(
                    connection,
                    payload.ticket_id,
                    payload.room_id,
                    payload.starts_at,
                    payload.ends_at,
                    lock=True,
                )
                if not self.protection_covers(
                    preview, payload.m3_restriction_id, payload.starts_at, payload.ends_at
                ):
                    raise coordination_error(
                        "REPAIR_PROTECTION_REQUIRED",
                        "The repair restriction is not active for this room and interval.",
                    )
                if payload.conflict_token != token:
                    raise coordination_error(
                        "CONFLICTS_CHANGED", "Refresh the classroom conflicts before confirming."
                    )
                expected = {
                    (item.application_id, item.version, item.approval_attempt_id)
                    for item in payload.applications
                }
                current = {
                    (row["application_id"], row["version"], row["approval_attempt_id"])
                    for row in rows
                }
                if expected != current:
                    raise coordination_error(
                        "CONFLICTS_CHANGED", "The classroom applications changed."
                    )
                if any(row["pending_action"] is not None for row in rows):
                    raise coordination_error(
                        "TERMINAL_ACTION_PENDING",
                        "An application already has a terminal operation in progress.",
                    )
                now = self.workflow.clock()
                connection.execute(
                    insert(repair_cancellations).values(
                        operation_id=operation_id,
                        payload_hash=payload_hash,
                        ticket_id=payload.ticket_id,
                        room_id=payload.room_id,
                        starts_at=payload.starts_at,
                        ends_at=payload.ends_at,
                        m3_restriction_id=payload.m3_restriction_id,
                        reason=payload.reason,
                        actor_id=actor_id,
                        status="pending",
                        created_at=now,
                    )
                )
                for row in rows:
                    repository = Repository(connection, now, actor_id, row)
                    repository.change(
                        pending_action="repair_cancelled",
                        action_actor_id=actor_id,
                        action_reason=payload.reason,
                    )
                    repository.audit("repair_cancellation_requested", row["status"], payload.reason)
                    connection.execute(
                        insert(repair_cancellation_items).values(
                            operation_id=operation_id,
                            application_id=row["application_id"],
                            expected_version=row["version"],
                            approval_attempt_id=row["approval_attempt_id"],
                            status="pending",
                        )
                    )
        return self.resume(operation_id)

    def resume(self, operation_id):
        if not self.release_supported:
            raise coordination_error(
                "M1_REPAIR_RELEASE_UNAVAILABLE",
                "M1 has not confirmed support for M2_REPAIR_CANCELLED.",
                503,
            )
        with self.workflow.engine.connect() as connection:
            items = (
                connection.execute(
                    select(repair_cancellation_items).where(
                        repair_cancellation_items.c.operation_id == operation_id,
                        repair_cancellation_items.c.status == "pending",
                    )
                )
                .mappings()
                .all()
            )
        for item in items:
            try:
                with self.workflow.engine.connect() as connection:
                    operation = (
                        connection.execute(
                            select(repair_cancellations).where(
                                repair_cancellations.c.operation_id == operation_id
                            )
                        )
                        .mappings()
                        .one()
                    )
                preview = self.workflow.gateway().preview(
                    operation["room_id"], operation["starts_at"], operation["ends_at"]
                )
                if not self.protection_covers(
                    preview,
                    operation["m3_restriction_id"],
                    operation["starts_at"],
                    operation["ends_at"],
                ):
                    break
                self.workflow.finish_terminal(item["application_id"], "repair_cancelled")
            except Problem:
                continue
            with self.workflow.engine.begin() as connection:
                connection.execute(
                    update(repair_cancellation_items)
                    .where(
                        repair_cancellation_items.c.operation_id == operation_id,
                        repair_cancellation_items.c.application_id == item["application_id"],
                    )
                    .values(status="confirmed")
                )
        with self.workflow.engine.begin() as connection:
            remaining = connection.scalar(
                select(func.count())
                .select_from(repair_cancellation_items)
                .where(
                    repair_cancellation_items.c.operation_id == operation_id,
                    repair_cancellation_items.c.status == "pending",
                )
            )
            if remaining == 0:
                connection.execute(
                    update(repair_cancellations)
                    .where(
                        repair_cancellations.c.operation_id == operation_id,
                        repair_cancellations.c.status == "pending",
                    )
                    .values(status="confirmed", confirmed_at=self.workflow.clock())
                )
        return self.result(operation_id)

    def sweep(self):
        if not self.release_supported:
            return
        after = None
        while True:
            query = select(
                repair_cancellations.c.operation_id, repair_cancellations.c.created_at
            ).where(repair_cancellations.c.status == "pending")
            if after is not None:
                query = query.where(
                    or_(
                        repair_cancellations.c.created_at > after[1],
                        and_(
                            repair_cancellations.c.created_at == after[1],
                            repair_cancellations.c.operation_id > after[0],
                        ),
                    )
                )
            query = query.order_by(
                repair_cancellations.c.created_at, repair_cancellations.c.operation_id
            ).limit(100)
            with self.workflow.engine.connect() as connection:
                pending = connection.execute(query).all()
            if not pending:
                return
            for operation_id, _created_at in pending:
                try:
                    self.resume(operation_id)
                except Problem:
                    # A durable intent remains available for the next retry.
                    pass
            after = pending[-1]

    def result(self, operation_id):
        with self.workflow.engine.connect() as connection:
            operation = (
                connection.execute(
                    select(repair_cancellations).where(
                        repair_cancellations.c.operation_id == operation_id
                    )
                )
                .mappings()
                .one_or_none()
            )
            if operation is None:
                raise coordination_error("OPERATION_NOT_FOUND", "Operation not found.", 404)
            items = (
                connection.execute(
                    select(repair_cancellation_items)
                    .where(repair_cancellation_items.c.operation_id == operation_id)
                    .order_by(repair_cancellation_items.c.application_id)
                )
                .mappings()
                .all()
            )

        def utc(value):
            return value.astimezone(UTC) if value is not None else None

        return {
            "operation_id": operation_id,
            "status": operation["status"],
            "room_id": operation["room_id"],
            "ticket_id": operation["ticket_id"],
            "m3_restriction_id": operation["m3_restriction_id"],
            "starts_at": utc(operation["starts_at"]),
            "ends_at": utc(operation["ends_at"]),
            "created_at": utc(operation["created_at"]),
            "confirmed_at": utc(operation["confirmed_at"]),
            "items": [
                {
                    "application_id": item["application_id"],
                    "approval_attempt_id": item["approval_attempt_id"],
                    "status": item["status"],
                }
                for item in items
            ],
        }

    def get(self, request, operation_id):
        self.authorizer.authorize_service(request)
        self.require_configured()
        return self.result(operation_id)
