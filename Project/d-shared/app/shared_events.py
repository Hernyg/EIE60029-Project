from datetime import datetime
from typing import Annotated, Literal

from fastapi import Depends, Query, Request, Response
from pydantic import AwareDatetime, BaseModel, ConfigDict, Field
from sqlalchemy import text

from app.errors import Error
from app.schemas import ERROR_RESPONSES, ErrorResult

Identifier = Annotated[str, Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9_.:-]{0,127}$")]
Source = Literal["d", "m1", "m2", "m3"]
EVENT_ERRORS = {**ERROR_RESPONSES, 409: {"model": ErrorResult}}


class AuditSubmission(BaseModel):
    model_config = ConfigDict(extra="forbid")

    event_id: Identifier
    action: Identifier
    outcome: Literal["success", "denied", "failed"]


class AuditEvent(BaseModel):
    id: int
    source: Source
    event_id: str | None
    occurred_at: datetime
    user_id: str | None
    action: str
    outcome: str


class AuditPage(BaseModel):
    items: list[AuditEvent]
    total: int
    limit: int
    offset: int


class NotificationSubmission(BaseModel):
    model_config = ConfigDict(extra="forbid")

    event_id: Identifier
    recipient_id: Identifier
    template: Identifier
    subject_id: Identifier
    valid_until: AwareDatetime | None = None


class NotificationReceipt(BaseModel):
    source: Source
    event_id: str
    state: Literal["queued", "captured"]


def replay_response(response, record, expected):
    if record is None or any(record[key] != value for key, value in expected.items()):
        raise Error(409, "EVENT_ID_CONFLICT", "This service already used the event ID.")
    response.status_code = 200
    return dict(record)


def register_shared_event_routes(app, database, authenticate, service_scope, clock, capture):
    @app.post(
        "/api/v1/internal/audit-events",
        status_code=201,
        response_model=AuditEvent,
        responses={**EVENT_ERRORS, 200: {"model": AuditEvent}},
    )
    def ingest_audit(
        event: AuditSubmission,
        request: Request,
        response: Response,
        source=service_scope("audit.events.write"),
        connection=Depends(database),
    ):
        user_id = None
        if "authorization" in request.headers:
            user = authenticate(request, connection)
            if user["password_change_required"]:
                raise Error(
                    403, "PASSWORD_CHANGE_REQUIRED", "Change your password before continuing."
                )
            user_id = user["id"]
        expected = {"action": event.action, "outcome": event.outcome, "user_id": user_id}
        values = {**expected, "now": clock(), "source": source, "event_id": event.event_id}
        row = (
            connection.execute(
                text("""INSERT INTO d.audit_events (source, event_id, occurred_at, user_id,
                                                 action, outcome)
                    VALUES (:source, :event_id, :now, :user_id, :action, :outcome)
                    ON CONFLICT (source, event_id) DO NOTHING
                    RETURNING id, source, event_id, occurred_at, user_id, action, outcome"""),
                values,
            )
            .mappings()
            .one_or_none()
        )
        if row is not None:
            connection.commit()
            return dict(row)
        existing = (
            connection.execute(
                text("""SELECT id, source, event_id, occurred_at, user_id, action, outcome
                    FROM d.audit_events WHERE source=:source AND event_id=:event_id"""),
                values,
            )
            .mappings()
            .one()
        )
        return replay_response(response, existing, expected)

    @app.get("/api/v1/audit-events", response_model=AuditPage, responses=ERROR_RESPONSES)
    def audit_events(
        source: Source | None = None,
        limit: Annotated[int, Query(ge=1, le=100)] = 20,
        offset: Annotated[int, Query(ge=0, le=100000)] = 0,
        user=Depends(authenticate),
        connection=Depends(database),
    ):
        if user["password_change_required"]:
            raise Error(403, "PASSWORD_CHANGE_REQUIRED", "Change your password before continuing.")
        if "audit.events.read" not in user["permissions"]:
            raise Error(403, "PERMISSION_DENIED", "You cannot view the audit log.")
        params = {"source": source, "limit": limit, "offset": offset}
        # Stable order even if the same clock value is used for multiple events.
        rows = (
            connection.execute(
                text("""SELECT id, source, event_id, occurred_at, user_id, action, outcome
                    FROM d.audit_events WHERE (CAST(:source AS text) IS NULL OR source=:source)
                    ORDER BY id DESC LIMIT :limit OFFSET :offset"""),
                params,
            )
            .mappings()
            .all()
        )
        total = connection.execute(
            text("""SELECT count(*) FROM d.audit_events
                    WHERE (CAST(:source AS text) IS NULL OR source=:source)"""),
            params,
        ).scalar_one()
        return {
            "items": [dict(row) for row in rows],
            "total": total,
            "limit": limit,
            "offset": offset,
        }

    @app.post(
        "/api/v1/internal/notifications",
        status_code=201,
        response_model=NotificationReceipt,
        responses={
            **EVENT_ERRORS,
            200: {"model": NotificationReceipt},
            404: {"model": ErrorResult},
        },
    )
    def enqueue_notification(
        event: NotificationSubmission,
        response: Response,
        source=service_scope("notifications.write"),
        connection=Depends(database),
    ):
        values = {
            **event.model_dump(),
            "source": source,
            "state": "captured" if capture else "queued",
            "now": clock(),
        }
        row = (
            connection.execute(
                text("""INSERT INTO d.notification_events
                        (source, event_id, recipient_id, template, subject_id, state,
                         accepted_at, valid_until)
                    SELECT :source, :event_id, id, :template, :subject_id, :state, :now,
                           :valid_until
                    FROM d.users WHERE id=:recipient_id AND active
                    ON CONFLICT (source, event_id) DO NOTHING
                    RETURNING source, event_id, state"""),
                values,
            )
            .mappings()
            .one_or_none()
        )
        if row is not None:
            connection.commit()
            return dict(row)
        existing = (
            connection.execute(
                text("""SELECT source, event_id, recipient_id, template, subject_id,
                           state, valid_until
                    FROM d.notification_events WHERE source=:source AND event_id=:event_id"""),
                values,
            )
            .mappings()
            .one_or_none()
        )
        if existing is None:
            raise Error(404, "RECIPIENT_NOT_FOUND", "Notification recipient unavailable.")
        expected = event.model_dump(exclude={"event_id"})
        return replay_response(response, existing, expected)
