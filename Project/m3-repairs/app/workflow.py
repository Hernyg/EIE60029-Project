"""M3 repair ticket workflow: transitions M3-W-T01..T11.

Source: Notes/meetings/m3-repair-workflow-draft.md.

Deadline/escalation/rating defaults were selected by Ayman on 17 November 2026 and remain
configurable, pending affected-owner review. M1-dependent transitions await M1 confirmation.
"""

import json
from datetime import datetime, timedelta
from uuid import uuid4

from sqlalchemy import text

from app.classroom_client import ClassroomRejected
from app.clients import (
    AvailabilityRejected,
    ConflictsChanged,
    Forbidden,
    Unauthenticated,
    Unavailable,
)

# Capabilities derived from D roles, including the seeded dispatcher and technician roles.
# A permission-level contract and technician lookup still require D owner review.
ROLE_CAPABILITIES = {
    "student": {"report"},
    "teacher": {"report"},
    "dispatcher": {"report", "view_all", "dispatch"},
    "technician": {"work"},
    "administrator": {"report", "view_all", "dispatch", "admin"},
}
OCCUPANTS = {"leave": "end", "remain": "remain"}


class Error(Exception):
    def __init__(self, status, code, message, details=None):
        super().__init__(message)
        self.status, self.code, self.message, self.details = status, code, message, details


def capabilities(user):
    caps = set()
    for role in user["roles"]:
        caps |= ROLE_CAPABILITIES.get(role, set())
    return caps


class Repairs:
    def __init__(self, engine, settings, clock, directory, availability, classroom=None):
        self.engine, self.settings, self.clock = engine, settings, clock
        self.directory, self.availability = directory, availability
        self.classroom = classroom

    # ---- identity -------------------------------------------------------------------------
    def authenticate(self, authorization):
        if not authorization:
            raise Error(401, "UNAUTHENTICATED", "A valid session is required.")
        try:
            user = self.directory.whoami(authorization)
        except Unauthenticated:
            raise Error(401, "UNAUTHENTICATED", "A valid session is required.") from None
        except (Unavailable, Forbidden):
            raise Error(503, "IDENTITY_UNAVAILABLE", "Identity service unavailable.") from None
        if user.get("password_change_required"):
            raise Error(
                403,
                "PASSWORD_CHANGE_REQUIRED",
                "Change your temporary password before using repairs.",
            )
        user["authorization"] = authorization
        return user, capabilities(user)

    # ---- helpers --------------------------------------------------------------------------
    def event(
        self, conn, ticket_id, actor, transition, from_status, to_status, outcome, detail=None
    ):
        conn.execute(
            text("""INSERT INTO m3.ticket_events
              (ticket_id, occurred_at, actor_id, transition, from_status, to_status,
               outcome, detail)
              VALUES (:ticket, :now, :actor, :transition, :from_status, :to_status, :outcome,
                      CAST(:detail AS jsonb))"""),
            {
                "ticket": ticket_id,
                "now": self.clock(),
                "actor": actor,
                "transition": transition,
                "from_status": from_status,
                "to_status": to_status,
                "outcome": outcome,
                "detail": json.dumps(detail or {}),
            },
        )

    def notify(self, conn, ticket_id, kind, user=None, role=None, payload=None):
        if user is None and role is None:
            return
        conn.execute(
            text("""INSERT INTO m3.notification_outbox
              (created_at, ticket_id, kind, recipient_user_id, recipient_role, payload)
              VALUES (:now, :ticket, :kind, :user, :role, CAST(:payload AS jsonb))"""),
            {
                "now": self.clock(),
                "ticket": ticket_id,
                "kind": kind,
                "user": user,
                "role": role,
                "payload": json.dumps(payload or {}),
            },
        )

    def deny(self, conn, ticket, user, transition, code, message, status=403):
        self.event(
            conn,
            ticket["id"],
            user["id"],
            transition,
            ticket["status"],
            ticket["status"],
            "denied",
            {"code": code},
        )
        conn.commit()
        raise Error(status, code, message)

    def invalid(self, conn, ticket, user, transition):
        self.deny(
            conn,
            ticket,
            user,
            transition,
            "INVALID_TRANSITION",
            f"Ticket is {ticket['status']}; this action is not available.",
            409,
        )

    @staticmethod
    def can_view(ticket, user, caps):
        return (
            "view_all" in caps
            or ticket["requester_id"] == user["id"]
            or ticket["technician_id"] == user["id"]
        )

    def load(self, conn, ticket_id, user, caps, lock=False):
        row = (
            conn.execute(
                text("SELECT * FROM m3.tickets WHERE id=:id" + (" FOR UPDATE" if lock else "")),
                {"id": ticket_id},
            )
            .mappings()
            .one_or_none()
        )
        if row is None:
            raise Error(404, "TICKET_NOT_FOUND", "Ticket not found.")
        if not self.can_view(row, user, caps):
            if lock:  # an action attempt by an unrelated user is refused and audited
                self.deny(
                    conn,
                    dict(row),
                    user,
                    "M3-ACTION",
                    "PERMISSION_DENIED",
                    "You cannot act on this ticket.",
                )
            raise Error(404, "TICKET_NOT_FOUND", "Ticket not found.")
        return dict(row)

    def fetch(self, conn, ticket_id):
        return dict(
            conn.execute(text("SELECT * FROM m3.tickets WHERE id=:id"), {"id": ticket_id})
            .mappings()
            .one()
        )

    def update(self, conn, ticket_id, **fields):
        json_columns = {"cancelled_bookings", "classroom_cancellation"}
        assignments = ", ".join(
            f"{name}=CAST(:{name} AS jsonb)" if name in json_columns else f"{name}=:{name}"
            for name in fields
        )
        values = {
            name: json.dumps(value) if name in json_columns and value is not None else value
            for name, value in fields.items()
        }
        conn.execute(
            text(f"UPDATE m3.tickets SET {assignments} WHERE id=:id"),
            {**values, "id": ticket_id},
        )

    def insert_ticket(self, conn, requester_id, payload, linked=None, description=None):
        number = conn.execute(text("SELECT nextval('m3.ticket_seq')")).scalar_one()
        ticket_id = f"rp-{number:04d}"
        conn.execute(
            text("""INSERT INTO m3.tickets
              (id, requester_id, room_id, seat_id, description, category, severity, status,
               created_at, linked_ticket_id)
              VALUES (:id, :requester, :room, :seat, :description, :category, :severity,
                      'submitted', :now, :linked)"""),
            {
                "id": ticket_id,
                "requester": requester_id,
                "room": payload["room_id"],
                "seat": payload.get("seat_id"),
                "description": description or payload["description"],
                "category": payload.get("category"),
                "severity": payload.get("severity", "normal"),
                "now": self.clock(),
                "linked": linked,
            },
        )
        return ticket_id

    # ---- T01 report -----------------------------------------------------------------------
    def report(self, user, caps, payload):
        with self.engine.connect() as conn:
            if "report" not in caps:
                self.event(
                    conn,
                    None,
                    user["id"],
                    "M3-W-T01",
                    None,
                    None,
                    "denied",
                    {"code": "PERMISSION_DENIED"},
                )
                conn.commit()
                raise Error(403, "PERMISSION_DENIED", "You cannot report faults.")
            requester = payload.requester_id or user["id"]
            if requester != user["id"] and "dispatch" not in caps:
                self.event(
                    conn,
                    None,
                    user["id"],
                    "M3-W-T01",
                    None,
                    None,
                    "denied",
                    {"code": "PERMISSION_DENIED", "on_behalf_of": requester},
                )
                conn.commit()
                raise Error(
                    403, "PERMISSION_DENIED", "Only dispatchers report on behalf of others."
                )
            try:
                known = self.directory.room_exists(user["authorization"], payload.room_id)
            except Unauthenticated:
                raise Error(401, "UNAUTHENTICATED", "A valid session is required.") from None
            except Forbidden:
                raise Error(403, "ROOM_NOT_VISIBLE", "You cannot see this room.") from None
            except Unavailable:
                raise Error(
                    503, "ROOM_CATALOGUE_UNAVAILABLE", "Room catalogue unavailable."
                ) from None
            if not known:
                raise Error(404, "ROOM_NOT_FOUND", "Room not found.")
            ticket_id = self.insert_ticket(conn, requester, payload.model_dump())
            self.event(
                conn,
                ticket_id,
                user["id"],
                "M3-W-T01",
                None,
                "submitted",
                "allowed",
                {"on_behalf_of": requester if requester != user["id"] else None},
            )
            self.notify(
                conn,
                ticket_id,
                "ticket_reported",
                role="dispatcher",
                payload={"room_id": payload.room_id, "severity": payload.severity},
            )
            conn.commit()
            return self.fetch(conn, ticket_id)

    # ---- reads ----------------------------------------------------------------------------
    def get(self, user, caps, ticket_id):
        with self.engine.connect() as conn:
            return self.load(conn, ticket_id, user, caps)

    def events(self, user, caps, ticket_id):
        with self.engine.connect() as conn:
            self.load(conn, ticket_id, user, caps)
            rows = conn.execute(
                text("SELECT * FROM m3.ticket_events WHERE ticket_id=:id ORDER BY id"),
                {"id": ticket_id},
            ).mappings()
            return [dict(row) for row in rows]

    def list(self, user, caps, status, limit, offset):
        where, params = [], {"limit": limit, "offset": offset, "me": user["id"]}
        if "view_all" not in caps:
            where.append("(requester_id = :me OR technician_id = :me)")
        if status:
            where.append("status = :status")
            params["status"] = status
        clause = ("WHERE " + " AND ".join(where)) if where else ""
        with self.engine.connect() as conn:
            total = conn.execute(
                text(f"SELECT count(*) FROM m3.tickets {clause}"), params
            ).scalar_one()
            rows = conn.execute(
                text(f"""SELECT * FROM m3.tickets {clause}
                  ORDER BY created_at DESC, id DESC LIMIT :limit OFFSET :offset"""),
                params,
            ).mappings()
            return [dict(row) for row in rows], total

    # ---- T02 / T03 dispatch ---------------------------------------------------------------
    def dispatch(self, user, caps, ticket_id, technician_id):
        with self.engine.connect() as conn:
            ticket = self.load(conn, ticket_id, user, caps, lock=True)
            if "dispatch" not in caps:
                self.deny(
                    conn,
                    ticket,
                    user,
                    "M3-W-T02",
                    "PERMISSION_DENIED",
                    "Only dispatchers may assign technicians.",
                )
            if ticket["status"] not in ("submitted", "assigned"):
                self.invalid(conn, ticket, user, "M3-W-T02")
            try:
                resolved = self.directory.resolve_technician(user["authorization"], technician_id)
            except Unauthenticated:
                raise Error(
                    401, "UNAUTHENTICATED", "Sign in again before assigning repairs."
                ) from None
            except (Forbidden, Unavailable):
                raise Error(
                    503,
                    "TECHNICIAN_DIRECTORY_UNAVAILABLE",
                    "Technicians cannot be verified right now. Try again.",
                ) from None
            if resolved is None:
                raise Error(422, "TECHNICIAN_NOT_FOUND", "Choose an active repair technician.")
            technician_id = resolved
            transition = "M3-W-T02" if ticket["status"] == "submitted" else "M3-W-T03"
            previous = ticket["technician_id"]
            self.update(
                conn,
                ticket_id,
                status="assigned",
                technician_id=technician_id,
                assigned_at=self.clock(),
                # Dispatch and start have separate overdue stages. Preserve reassignment state.
                escalation_level=0
                if ticket["status"] == "submitted"
                else ticket["escalation_level"],
            )
            self.event(
                conn,
                ticket_id,
                user["id"],
                transition,
                ticket["status"],
                "assigned",
                "allowed",
                {"technician_id": technician_id, "previous": previous},
            )
            self.notify(conn, ticket_id, "ticket_assigned", user=technician_id)
            if previous and previous != technician_id:
                self.notify(conn, ticket_id, "ticket_reassigned_away", user=previous)
            if transition == "M3-W-T02":
                self.notify(conn, ticket_id, "ticket_assigned", user=ticket["requester_id"])
            conn.commit()
            return self.fetch(conn, ticket_id)

    # ---- T04 start repair -----------------------------------------------------------------
    def start(self, user, caps, ticket_id, payload):
        now = self.clock()
        with self.engine.connect() as conn:
            ticket = self.load(conn, ticket_id, user, caps, lock=True)
            self.require_assigned_technician(conn, ticket, user, caps)
            if payload.expected_completion <= now:
                raise Error(422, "VALIDATION_ERROR", "Expected completion must be in the future.")
            if ticket["severity"] == "safety_hazard" and payload.occupant_decision == "remain":
                raise Error(
                    422,
                    "REMAIN_NOT_ALLOWED",
                    "Occupants may not remain in a room flagged as a safety hazard.",
                )
            # A lost response may mean M1 already holds this ticket's restriction (idempotent key).
            # Adopt it instead of repeating the request (M1 proposal sections 2.4 and 3).
            try:
                existing = self.availability.status(ticket_id, user["id"])
            except (Unavailable, AvailabilityRejected) as exc:
                self.start_failed(conn, ticket, user, exc)
            adopted = bool(existing) and existing.get("status") == "active"
            if ticket["classroom_cancellation"] and not adopted:
                self.start_failed(conn, ticket, user, Unavailable("Repair protection is missing"))
            if adopted:
                if (
                    existing.get("room_id") != ticket["room_id"]
                    or existing.get("ends_at") is not None
                ):
                    self.start_failed(
                        conn, ticket, user, Unavailable("Unexpected repair restriction")
                    )
                try:
                    now = datetime.fromisoformat(existing["starts_at"])
                    occupants = {"end": "leave", "remain": "remain"}[
                        existing["checked_in_occupants"]
                    ]
                    if now.tzinfo is None:
                        raise ValueError("Missing restriction timezone")
                except (KeyError, ValueError, TypeError):
                    self.start_failed(
                        conn, ticket, user, Unavailable("Invalid repair recovery data")
                    )
                cancelled = list(existing.get("cancelled_bookings", []))
            else:
                occupants = payload.occupant_decision
                cancelled = self.restrict_room(conn, ticket, user, payload, now)
            # A classroom approval can race the first preview. M1's room lock means that,
            # once our protection exists, new overlapping M2 approvals are refused by M1.
            try:
                current = self.availability.preview(ticket["room_id"], now, user["id"])
            except (Unavailable, AvailabilityRejected) as exc:
                self.start_failed(conn, ticket, user, exc)
            if (
                ticket["classroom_cancellation"]
                or self.classroom is not None
                and any(r.get("source_module") == "M2_APPROVAL" for r in current.restrictions)
            ):
                self.coordinate_classrooms(conn, ticket, user, caps, payload, now)
                try:
                    current = self.availability.preview(ticket["room_id"], now, user["id"])
                except (Unavailable, AvailabilityRejected) as exc:
                    self.start_failed(conn, ticket, user, exc)
            self.require_classroom_coordination(conn, ticket, user, current, protected=True)
            confirmed_by = user["id"] if cancelled else None
            self.update(
                conn,
                ticket_id,
                status="in_repair",
                started_at=now,
                expected_completion=payload.expected_completion,
                occupant_decision=occupants,
                cancelled_bookings=cancelled,
                cancellations_confirmed_by=confirmed_by,
            )
            self.event(
                conn,
                ticket_id,
                user["id"],
                "M3-W-T04",
                "assigned",
                "in_repair",
                "allowed",
                {
                    "cancelled_booking_ids": [b.get("booking_id") for b in cancelled],
                    "confirmed_by": confirmed_by,
                    "occupant_decision": occupants,
                    "adopted_existing_restriction": adopted,
                },
            )
            self.notify(conn, ticket_id, "repair_started", user=ticket["requester_id"])
            conn.commit()
            return self.fetch(conn, ticket_id)

    def require_assigned_technician(self, conn, ticket, user, caps):
        if "work" not in caps or ticket["technician_id"] != user["id"]:
            self.deny(
                conn,
                ticket,
                user,
                "M3-W-T04",
                "NOT_ASSIGNED_TECHNICIAN",
                "Only the assigned technician may start this repair.",
            )
        if ticket["status"] != "assigned":
            self.invalid(conn, ticket, user, "M3-W-T04")

    def restrict_room(self, conn, ticket, user, payload, now):
        """Warn about conflicts, require explicit confirmation, then ask M1 to restrict the room."""
        try:
            conflicts = self.availability.preview(ticket["room_id"], now, user["id"])
        except (Unavailable, AvailabilityRejected) as exc:
            self.start_failed(conn, ticket, user, exc)
        if self.classroom is None:
            self.require_classroom_coordination(conn, ticket, user, conflicts, protected=False)
        if conflicts.bookings and not (
            payload.confirm_cancellations and payload.conflict_token == conflicts.token
        ):
            raise Error(
                409,
                "CONFLICTS_REQUIRE_CONFIRMATION",
                "Starting this repair will cancel the listed bookings. Confirm to proceed.",
                {"bookings": conflicts.bookings, "conflict_token": conflicts.token},
            )
        try:
            return self.availability.restrict(
                ticket["id"],
                ticket["room_id"],
                now,
                occupants=OCCUPANTS[payload.occupant_decision],
                token=conflicts.token,
                reason=f"Ticket {ticket['id']}: {ticket['description'][:200]}",
                acting_user=user["id"],
            )
        except ConflictsChanged as changed:
            raise Error(
                409,
                "CONFLICTS_REQUIRE_CONFIRMATION",
                "Bookings changed since the warning. Review the new list and confirm again.",
                {"bookings": changed.conflicts.bookings, "conflict_token": changed.conflicts.token},
            ) from None
        except (Unavailable, AvailabilityRejected) as exc:
            self.start_failed(conn, ticket, user, exc)

    def require_classroom_coordination(self, conn, ticket, user, conflicts, *, protected):
        classrooms = [r for r in conflicts.restrictions if r.get("source_module") == "M2_APPROVAL"]
        if not classrooms:
            return
        details = {"classroom_reservations": classrooms, "room_protected": protected}
        self.event(
            conn,
            ticket["id"],
            user["id"],
            "M3-M2-COORDINATION",
            ticket["status"],
            ticket["status"],
            "failed",
            details,
        )
        conn.commit()
        message = (
            "Approved classroom bookings need confirmed cancellation by the classroom service "
            "before repair can start."
        )
        if protected:
            message += (
                " Repair protection remains active; retry after coordination "
                "or cancel the repair ticket."
            )
        raise Error(409, "CLASSROOM_COORDINATION_REQUIRED", message, details)

    @staticmethod
    def classroom_pending(operation):
        return Error(
            409,
            "CLASSROOM_CANCELLATION_PENDING",
            "M2 has not confirmed the cancellation. Repair protection remains active. "
            "Retry repair start to check the same operation. Contact the classroom service owner "
            "with the operation ID if it remains unresolved.",
            {"operation_id": operation["id"], "room_protected": True},
        )

    def recover_classroom_result(self, conn, ticket, operation, *, user=None):
        if operation["confirmed"]:
            return
        if self.classroom is None:
            raise self.classroom_pending(operation)
        try:
            result = self.classroom.status(operation["id"], operation["command"])
        except ClassroomRejected as exc:
            if (
                exc.code != "OPERATION_NOT_FOUND"
                or exc.status != 404
                or user is None
                or user["id"] != operation["technician_id"]
            ):
                raise self.classroom_pending(operation) from None
            # Replaying the same confirmed payload uses the same durable key. M2 serializes
            # it with any late first POST. Never replay with a different technician's session.
            return self.send_classroom_cancellation(conn, ticket, operation, user)
        except Unavailable:
            raise self.classroom_pending(operation) from None
        self.record_classroom_result(conn, ticket, operation, result)

    def send_classroom_cancellation(self, conn, ticket, operation, user, *, first_attempt=False):
        try:
            result = self.classroom.cancel(
                operation["id"], operation["command"], user["authorization"]
            )
        except ClassroomRejected as exc:
            if first_attempt and exc.status == 409 and exc.code == "CONFLICTS_CHANGED":
                # M2 explicitly rejected the first command before recording its intent.
                # After an ambiguous response, only a matching durable result can settle it.
                self.update(conn, ticket["id"], classroom_cancellation=None)
                conn.commit()
                raise Error(
                    409,
                    "CLASSROOM_CONFLICTS_CHANGED",
                    "The classroom applications changed. Retry to review and confirm the new list.",
                ) from None
            raise self.classroom_pending(operation) from None
        except Unavailable:
            raise self.classroom_pending(operation) from None
        self.record_classroom_result(conn, ticket, operation, result)

    def record_classroom_result(self, conn, ticket, operation, result):
        if result.status != "confirmed":
            raise self.classroom_pending(operation)
        self.update(conn, ticket["id"], classroom_cancellation={**operation, "confirmed": True})

    def coordinate_classrooms(self, conn, ticket, user, caps, payload, starts_at):
        operation = ticket["classroom_cancellation"]
        if operation:
            return self.recover_classroom_result(conn, ticket, operation, user=user)
        try:
            snapshot = self.classroom.preview(
                ticket["id"], ticket["room_id"], starts_at, user["authorization"]
            )
        except (ClassroomRejected, Unavailable):
            raise Error(
                503,
                "CLASSROOM_COORDINATION_UNAVAILABLE",
                "The classroom conflicts could not be verified. Repair protection remains active.",
            ) from None
        if not snapshot.items:
            raise Error(
                503,
                "CLASSROOM_COORDINATION_UNAVAILABLE",
                "M2 could not reconcile the classroom conflicts. Repair protection remains active.",
            )
        if not (
            payload.confirm_classroom_cancellations
            and payload.classroom_conflict_token == snapshot.conflict_token
        ):
            raise Error(
                409,
                "CLASSROOM_CONFIRMATION_REQUIRED",
                "Review and confirm these classroom cancellations. The room is protected "
                "and the repair has not started.",
                {
                    "classroom_applications": [
                        item.model_dump(mode="json") for item in snapshot.items
                    ],
                    "classroom_conflict_token": snapshot.conflict_token,
                    "room_protected": True,
                },
            )
        operation = {
            "id": uuid4().hex,
            "technician_id": user["id"],
            "confirmed": False,
            "command": {
                "ticket_id": ticket["id"],
                "room_id": ticket["room_id"],
                "starts_at": starts_at.isoformat(),
                "ends_at": None,
                "m3_restriction_id": ticket["id"],
                "applications": [
                    item.model_dump(include={"application_id", "approval_attempt_id", "version"})
                    for item in snapshot.items
                ],
                "conflict_token": snapshot.conflict_token,
                "reason": f"Confirmed repair {ticket['id']}",
            },
        }
        self.update(conn, ticket["id"], classroom_cancellation=operation)
        conn.commit()
        # Commit the confirmed scope before the remote call. An intervening abort observes
        # the durable operation and holds protection until M2 confirms its outcome.
        ticket = self.load(conn, ticket["id"], user, caps, lock=True)
        self.require_assigned_technician(conn, ticket, user, caps)
        self.send_classroom_cancellation(conn, ticket, operation, user, first_attempt=True)

    def start_failed(self, conn, ticket, user, exc):
        self.event(
            conn,
            ticket["id"],
            user["id"],
            "M3-W-T04",
            ticket["status"],
            ticket["status"],
            "failed",
            {"error": str(exc)},
        )
        conn.commit()
        if isinstance(exc, AvailabilityRejected):
            raise Error(
                502,
                "AVAILABILITY_REJECTED",
                "M1 refused the room restriction; the ticket was not started.",
                {"upstream_code": exc.code},
            ) from None
        raise Error(
            503,
            "AVAILABILITY_UNAVAILABLE",
            "M1 could not confirm the result. Repair is not marked started; "
            "retry to reconcile its room protection.",
        ) from None

    # ---- T05 complete ---------------------------------------------------------------------
    def complete(self, user, caps, ticket_id, note):
        now = self.clock()
        with self.engine.connect() as conn:
            ticket = self.load(conn, ticket_id, user, caps, lock=True)
            if "work" not in caps or ticket["technician_id"] != user["id"]:
                self.deny(
                    conn,
                    ticket,
                    user,
                    "M3-W-T05",
                    "NOT_ASSIGNED_TECHNICIAN",
                    "Only the assigned technician may complete this repair.",
                )
            if ticket["status"] != "in_repair":
                self.invalid(conn, ticket, user, "M3-W-T05")
            deadline = now + timedelta(hours=self.settings.acceptance_hours)
            self.update(
                conn,
                ticket_id,
                status="pending_acceptance",
                completed_at=now,
                completion_note=note,
                acceptance_deadline=deadline,
            )
            self.event(
                conn,
                ticket_id,
                user["id"],
                "M3-W-T05",
                "in_repair",
                "pending_acceptance",
                "allowed",
                {"acceptance_deadline": deadline.isoformat()},
            )
            self.notify(
                conn,
                ticket_id,
                "acceptance_requested",
                user=ticket["requester_id"],
                payload={"acceptance_deadline": deadline.isoformat()},
            )
            conn.commit()
            return self.fetch(conn, ticket_id)

    # ---- T06 / T07 close ------------------------------------------------------------------
    def close(self, conn, ticket, *, closure_reason, release_reason, actor_id, transition):
        """Release this ticket's M1 restriction, then close. Fails closed: if M1 does not
        confirm, the ticket stays pending and the room stays blocked."""
        try:
            self.availability.release(ticket["id"], release_reason, actor_id or "system")
        except (Unavailable, AvailabilityRejected) as exc:
            self.event(
                conn,
                ticket["id"],
                actor_id,
                transition,
                ticket["status"],
                ticket["status"],
                "failed",
                {"error": str(exc)},
            )
            conn.commit()
            raise Error(
                503,
                "AVAILABILITY_UNAVAILABLE",
                "M1 did not confirm the release; the room stays blocked. Retry.",
            ) from None
        self.update(
            conn,
            ticket["id"],
            status="closed",
            closed_at=self.clock(),
            closure_reason=closure_reason,
        )
        self.event(
            conn,
            ticket["id"],
            actor_id,
            transition,
            ticket["status"],
            "closed",
            "allowed",
            {"closure_reason": closure_reason},
        )
        self.notify(
            conn,
            ticket["id"],
            "ticket_closed",
            user=ticket["technician_id"],
            payload={"closure_reason": closure_reason},
        )
        if closure_reason == "auto_accepted":
            self.notify(conn, ticket["id"], "auto_accepted", user=ticket["requester_id"])
        conn.commit()

    def decide_guard(self, conn, ticket, user, transition):
        if ticket["requester_id"] != user["id"]:
            self.deny(
                conn,
                ticket,
                user,
                transition,
                "NOT_ORIGINAL_REQUESTER",
                "Only the original requester may decide on this repair.",
            )
        if ticket["status"] == "closed":
            self.deny(
                conn,
                ticket,
                user,
                transition,
                "ALREADY_CLOSED",
                "This ticket is already closed.",
                409,
            )
        if ticket["status"] != "pending_acceptance":
            self.invalid(conn, ticket, user, transition)
        if self.clock() >= ticket["acceptance_deadline"]:
            self.deny(
                conn,
                ticket,
                user,
                transition,
                "DEADLINE_PASSED",
                "The acceptance deadline has passed; the ticket will be auto-accepted.",
                409,
            )

    def accept(self, user, caps, ticket_id):
        with self.engine.connect() as conn:
            ticket = self.load(conn, ticket_id, user, caps, lock=True)
            self.decide_guard(conn, ticket, user, "M3-W-T06")
            self.close(
                conn,
                ticket,
                closure_reason="accepted",
                release_reason="M3_ACCEPTED",
                actor_id=user["id"],
                transition="M3-W-T06",
            )
            return self.fetch(conn, ticket_id)

    # ---- T08 reject -----------------------------------------------------------------------
    def reject(self, user, caps, ticket_id, reason):
        with self.engine.connect() as conn:
            ticket = self.load(conn, ticket_id, user, caps, lock=True)
            self.decide_guard(conn, ticket, user, "M3-W-T08")
            reopened = ticket["reopen_count"] + 1
            level = 2 if reopened >= 2 else ticket["escalation_level"]
            self.update(
                conn, ticket_id, status="in_repair", reopen_count=reopened, escalation_level=level
            )
            self.event(
                conn,
                ticket_id,
                user["id"],
                "M3-W-T08",
                "pending_acceptance",
                "in_repair",
                "allowed",
                {"reason": reason, "reopen_count": reopened},
            )
            self.notify(
                conn,
                ticket_id,
                "repair_rejected",
                user=ticket["technician_id"],
                payload={"reason": reason},
            )
            self.notify(
                conn, ticket_id, "repair_rejected", role="dispatcher", payload={"reason": reason}
            )
            if reopened >= 2:
                self.notify(
                    conn,
                    ticket_id,
                    "escalation_level_2",
                    role="administrator",
                    payload={"reopen_count": reopened},
                )
            conn.commit()
            return self.fetch(conn, ticket_id)

    # ---- T09 / T10 cancel -----------------------------------------------------------------
    def cancel(self, user, caps, ticket_id, reason):
        with self.engine.connect() as conn:
            ticket = self.load(conn, ticket_id, user, caps, lock=True)
            is_admin = "admin" in caps
            is_requester = ticket["requester_id"] == user["id"]
            status = ticket["status"]
            if status in ("pending_acceptance", "closed", "cancelled"):
                self.invalid(conn, ticket, user, "M3-W-T10")
            if status in ("submitted", "assigned") and is_requester:
                transition = "M3-W-T09"
                reason = reason or "Withdrawn by requester"
            elif is_admin:
                transition = "M3-W-T10"
                if not reason:
                    raise Error(422, "REASON_REQUIRED", "An admin cancellation needs a reason.")
            elif status == "in_repair" and is_requester:
                self.deny(
                    conn,
                    ticket,
                    user,
                    "M3-W-T09",
                    "ADMIN_ONLY_AFTER_REPAIR_START",
                    "Repair has started; only an administrator can cancel it.",
                )
            else:
                self.deny(
                    conn,
                    ticket,
                    user,
                    "M3-W-T10",
                    "PERMISSION_DENIED",
                    "You cannot cancel this ticket.",
                )
            if status in ("assigned", "in_repair"):
                operation = ticket["classroom_cancellation"]
                if operation:
                    self.recover_classroom_result(conn, ticket, operation)
                try:
                    self.availability.release(ticket_id, "M3_CANCELLED", user["id"])
                except (Unavailable, AvailabilityRejected) as exc:
                    self.event(
                        conn,
                        ticket_id,
                        user["id"],
                        transition,
                        status,
                        status,
                        "failed",
                        {"error": str(exc)},
                    )
                    conn.commit()
                    raise Error(
                        503,
                        "AVAILABILITY_UNAVAILABLE",
                        "M1 did not confirm the release; the room stays blocked.",
                    ) from None
            self.update(
                conn, ticket_id, status="cancelled", cancel_reason=reason, cancelled_by=user["id"]
            )
            self.event(
                conn,
                ticket_id,
                user["id"],
                transition,
                status,
                "cancelled",
                "allowed",
                {"reason": reason},
            )
            self.notify(conn, ticket_id, "ticket_cancelled", user=ticket["technician_id"])
            if not is_requester:
                self.notify(conn, ticket_id, "ticket_cancelled", user=ticket["requester_id"])
            conn.commit()
            return self.fetch(conn, ticket_id)

    # ---- rating and follow-up -------------------------------------------------------------
    def rate(self, user, caps, ticket_id, rating, comment):
        now = self.clock()
        with self.engine.connect() as conn:
            ticket = self.load(conn, ticket_id, user, caps, lock=True)
            if ticket["requester_id"] != user["id"]:
                self.deny(
                    conn,
                    ticket,
                    user,
                    "M3-RATE",
                    "NOT_ORIGINAL_REQUESTER",
                    "Only the original requester may rate this repair.",
                )
            if ticket["status"] != "closed":
                self.invalid(conn, ticket, user, "M3-RATE")
            if ticket["rating"] is not None:
                self.deny(
                    conn,
                    ticket,
                    user,
                    "M3-RATE",
                    "ALREADY_RATED",
                    "This repair is already rated.",
                    409,
                )
            if now > ticket["closed_at"] + timedelta(days=self.settings.rating_days):
                self.deny(
                    conn,
                    ticket,
                    user,
                    "M3-RATE",
                    "RATING_WINDOW_CLOSED",
                    "The rating window has closed.",
                    409,
                )
            self.update(conn, ticket_id, rating=rating, rating_comment=comment, rated_at=now)
            self.event(
                conn,
                ticket_id,
                user["id"],
                "M3-RATE",
                "closed",
                "closed",
                "allowed",
                {"rating": rating},
            )
            conn.commit()
            return self.fetch(conn, ticket_id)

    def followup(self, user, caps, ticket_id, description):
        now = self.clock()
        with self.engine.connect() as conn:
            ticket = self.load(conn, ticket_id, user, caps, lock=True)
            if ticket["requester_id"] != user["id"]:
                self.deny(
                    conn,
                    ticket,
                    user,
                    "M3-W-T11",
                    "NOT_ORIGINAL_REQUESTER",
                    "Only the original requester may report a follow-up.",
                )
            if ticket["status"] != "closed":
                self.invalid(conn, ticket, user, "M3-W-T11")
            if now > ticket["closed_at"] + timedelta(days=self.settings.followup_days):
                self.deny(
                    conn,
                    ticket,
                    user,
                    "M3-W-T11",
                    "FOLLOWUP_WINDOW_CLOSED",
                    "The follow-up window has closed; report a new fault instead.",
                    409,
                )
            new_id = self.insert_ticket(
                conn, user["id"], ticket, linked=ticket_id, description=description
            )
            self.event(
                conn,
                new_id,
                user["id"],
                "M3-W-T11",
                None,
                "submitted",
                "allowed",
                {"linked_ticket_id": ticket_id},
            )
            self.notify(
                conn,
                new_id,
                "ticket_reported",
                role="dispatcher",
                payload={"linked_ticket_id": ticket_id},
            )
            conn.commit()
            return self.fetch(conn, new_id)

    # ---- sweep: M3-W-T07 auto-accept, escalation, overrun ---------------------------------
    def sweep(self):
        now = self.clock()
        result = {"auto_accepted": 0, "auto_accept_failed": 0, "escalated": 0, "overruns": 0}
        with self.engine.connect() as conn:
            due = list(
                conn.execute(
                    text("""SELECT id FROM m3.tickets
                  WHERE status='pending_acceptance' AND acceptance_deadline <= :now ORDER BY id"""),
                    {"now": now},
                ).scalars()
            )
        for ticket_id in due:
            with self.engine.connect() as conn:
                ticket = dict(
                    conn.execute(
                        text("SELECT * FROM m3.tickets WHERE id=:id FOR UPDATE"), {"id": ticket_id}
                    )
                    .mappings()
                    .one()
                )
                if ticket["status"] != "pending_acceptance" or ticket["acceptance_deadline"] > now:
                    continue  # a requester decision won the race
                try:
                    self.close(
                        conn,
                        ticket,
                        closure_reason="auto_accepted",
                        release_reason="M3_AUTO_ACCEPTED",
                        actor_id=None,
                        transition="M3-W-T07",
                    )
                    result["auto_accepted"] += 1
                except Error:
                    result["auto_accept_failed"] += 1
        with self.engine.connect() as conn:
            for status, column, hours in [
                ("submitted", "created_at", self.settings.dispatch_sla_hours),
                ("assigned", "assigned_at", self.settings.start_sla_hours),
            ]:
                rows = (
                    conn.execute(
                        text(f"""UPDATE m3.tickets SET escalation_level=1
                      WHERE status=:status AND escalation_level < 1 AND {column} <= :cutoff
                      RETURNING id"""),
                        {"status": status, "cutoff": now - timedelta(hours=hours)},
                    )
                    .scalars()
                    .all()
                )
                for ticket_id in rows:
                    self.event(
                        conn,
                        ticket_id,
                        None,
                        "M3-ESC-1",
                        status,
                        status,
                        "allowed",
                        {"after_hours": hours},
                    )
                    self.notify(conn, ticket_id, "escalation_level_1", role="administrator")
                    result["escalated"] += 1
            rows = conn.execute(
                text("""UPDATE m3.tickets SET overrun_notified_at=:now
                  WHERE status='in_repair' AND expected_completion < :now
                    AND overrun_notified_at IS NULL RETURNING id, technician_id"""),
                {"now": now},
            ).all()
            for ticket_id, technician in rows:
                self.event(conn, ticket_id, None, "M3-OVERRUN", "in_repair", "in_repair", "allowed")
                self.notify(conn, ticket_id, "repair_overrun", user=technician)
                self.notify(conn, ticket_id, "repair_overrun", role="administrator")
                result["overruns"] += 1
            conn.commit()
        return result
