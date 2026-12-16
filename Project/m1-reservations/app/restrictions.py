"""Room restrictions for M2 approvals and M3 repairs (M1-R10).

Implements Notes/decisions/m1-availability-contract-proposal.md sections 2.1-2.4 and 3.
That contract is a proposal pending Natalia/Ayman/Herman review; behaviour follows it exactly so
that review comments map onto code.
"""

import hmac
import json
from datetime import UTC, timedelta

from sqlalchemy import text

from app.errors import Error
from app.store import (
    LOCK_KEY,
    LOCK_ROOM,
    conflict_token,
    conflict_view,
    conflicting_bookings,
    lock,
    overlapping_restrictions,
    restriction_view,
    room_has_seats,
    settle_no_shows,
)

SOURCES = ("M2_APPROVAL", "M3_REPAIR")
RELEASE_REASONS = {
    # M2_REPAIR_CANCELLED: M2 cancelled an approved classroom booking for a repair (EIE-48).
    "M2_APPROVAL": {"M2_REJECTED", "M2_TIMEOUT", "M2_WITHDRAWN", "M2_REPAIR_CANCELLED"},
    "M3_REPAIR": {"M3_ACCEPTED", "M3_AUTO_ACCEPTED", "M3_CANCELLED"},
}


class Restrictions:
    def __init__(self, engine, settings, clock):
        self.engine, self.settings, self.clock = engine, settings, clock
        self.tokens = {
            "M2_APPROVAL": settings.m2_service_token,
            "M3_REPAIR": settings.m3_service_token,
        }

    def grace(self):
        return timedelta(minutes=self.settings.no_show_after_minutes)

    # ---- service authentication ----------------------------------------------------------
    def caller(self, authorization):
        """Return the source module whose service credential was presented."""
        scheme, _, token = (authorization or "").partition(" ")
        if scheme.lower() == "bearer" and token:
            for source, expected in self.tokens.items():
                if expected and hmac.compare_digest(token, expected):
                    return source
        raise Error(401, "UNAUTHENTICATED", "A valid service credential is required.")

    def authorize(self, authorization, source):
        if source not in SOURCES:
            raise Error(404, "SOURCE_UNKNOWN", "Unknown restriction source.")
        if self.caller(authorization) != source:
            raise Error(403, "SOURCE_NOT_PERMITTED", "This service may not write that source.")

    # ---- 2.1 preview ---------------------------------------------------------------------
    def preview(self, room_id, starts_at, ends_at):
        if ends_at is not None and ends_at <= starts_at:
            raise Error(400, "VALIDATION_ERROR", "ends_at must be after starts_at.")
        with self.engine.connect() as conn:
            if not room_has_seats(conn, room_id):
                raise Error(404, "ROOM_NOT_FOUND", "Room not found.")
            bookings = conflicting_bookings(
                conn, room_id, starts_at, ends_at, self.clock(), self.grace()
            )
            restrictions = overlapping_restrictions(conn, room_id, starts_at, ends_at)
        return {
            "room_id": room_id,
            "bookings": [conflict_view(b) for b in bookings],
            "restrictions": [restriction_view(r) for r in restrictions],
            "conflict_token": conflict_token(bookings),
        }

    # ---- 2.2 create ----------------------------------------------------------------------
    @staticmethod
    def comparable(payload):
        """The request as stored for idempotency: everything except the conflict token.
        Times are normalised to UTC so the same instant written with another offset matches."""
        return {
            "room_id": payload.room_id,
            "starts_at": payload.starts_at.astimezone(UTC).isoformat(),
            "ends_at": payload.ends_at.astimezone(UTC).isoformat() if payload.ends_at else None,
            "on_booking_conflict": payload.on_booking_conflict,
            "checked_in_occupants": payload.checked_in_occupants,
            "reason": payload.reason,
        }

    def create(self, source, record_id, payload, acting_user):
        """Returns (status_code, body). 201 for a new restriction, 200 for a safe retry."""
        if payload.ends_at is not None and payload.ends_at <= payload.starts_at:
            raise Error(400, "VALIDATION_ERROR", "ends_at must be after starts_at.")
        if source == "M2_APPROVAL" and payload.ends_at is None:
            raise Error(400, "VALIDATION_ERROR", "Classroom approvals need an end time.")
        if payload.on_booking_conflict == "cancel" and not payload.conflict_token:
            raise Error(400, "VALIDATION_ERROR", "cancel requires the latest conflict_token.")
        request = self.comparable(payload)
        now = self.clock()
        with self.engine.begin() as conn:
            lock(conn, LOCK_KEY, f"{source}/{record_id}")
            existing = self.load(conn, source, record_id)
            if existing is not None:
                if existing["status"] == "released":
                    raise Error(409, "ALREADY_RELEASED", "This restriction was already released.")
                if existing["request"] != request:
                    raise Error(
                        409,
                        "IDEMPOTENCY_MISMATCH",
                        "A different restriction already exists for this source record.",
                    )
                return 200, self.view(existing)
            if not room_has_seats(conn, payload.room_id):
                raise Error(404, "ROOM_NOT_FOUND", "Room not found.")
            lock(conn, LOCK_ROOM, payload.room_id)
            self.check_restriction_rules(conn, source, payload)
            # Overdue bookings become no-shows first, so a restriction never erases one.
            settle_no_shows(conn, payload.room_id, now, self.grace())
            bookings = conflicting_bookings(
                conn,
                payload.room_id,
                payload.starts_at,
                payload.ends_at,
                now,
                self.grace(),
                for_update=True,
            )
            affected = self.resolve_conflicts(conn, source, record_id, payload, bookings, now)
            conn.execute(
                text("""INSERT INTO m1.restrictions
                  (source_module, source_record_id, room_id, starts_at, ends_at,
                   on_booking_conflict, checked_in_occupants, reason, request,
                   cancelled_bookings, status, created_at, created_by)
                  VALUES (:source, :record, :room, :starts, :ends, :mode, :occupants, :reason,
                          CAST(:request AS jsonb), CAST(:affected AS jsonb), 'active', :now,
                          :actor)"""),
                {
                    "source": source,
                    "record": record_id,
                    "room": payload.room_id,
                    "starts": payload.starts_at,
                    "ends": payload.ends_at,
                    "mode": payload.on_booking_conflict,
                    "occupants": payload.checked_in_occupants,
                    "reason": payload.reason,
                    "request": json.dumps(request),
                    "affected": json.dumps(affected),
                    "now": now,
                    "actor": acting_user,
                },
            )
            created = self.load(conn, source, record_id)
        body = self.view(created)
        body["notifications"] = "queued" if affected else "none"
        return 201, body

    def check_restriction_rules(self, conn, source, payload):
        """Restriction-on-restriction table in contract section 2.2."""
        if source != "M2_APPROVAL":
            return  # M3 repairs may overlap anything; the room reopens when all are released.
        for other in overlapping_restrictions(
            conn, payload.room_id, payload.starts_at, payload.ends_at
        ):
            if other["source_module"] == "M3_REPAIR":
                raise Error(
                    409,
                    "ROOM_UNDER_REPAIR",
                    "The room is under repair for that period.",
                    {"restriction": restriction_view(other)},
                )
            if other["source_module"] == "M2_APPROVAL":
                raise Error(
                    409,
                    "ROOM_ALREADY_RESERVED",
                    "Another classroom booking holds the room for that period.",
                    {"restriction": restriction_view(other)},
                )

    def resolve_conflicts(self, conn, source, record_id, payload, bookings, now):
        mode = payload.on_booking_conflict
        if mode == "keep" or not bookings:
            if mode == "cancel" and payload.conflict_token != conflict_token(bookings):
                raise self.changed(bookings)
            return []
        if mode == "reject":
            raise Error(
                409,
                "BOOKING_CONFLICT",
                "Bookings overlap this period; nothing was changed.",
                {
                    "bookings": [conflict_view(b) for b in bookings],
                    "conflict_token": conflict_token(bookings),
                },
            )
        # cancel: the caller must have seen exactly this conflict set (M3-R06 warning).
        if payload.conflict_token != conflict_token(bookings):
            raise self.changed(bookings)
        affected = []
        for booking in bookings:
            if booking["status"] == "checked_in" and payload.checked_in_occupants == "remain":
                continue
            if booking["status"] == "checked_in":
                # Ended at the restriction time, charged as an early checkout (M1-R12).
                ended = max(payload.starts_at, booking["starts_at"], now)
                result = conn.execute(
                    text("""UPDATE m1.bookings SET status = 'completed', ended_at = :ended
                      WHERE id = :id AND status = 'checked_in'"""),
                    {"ended": ended, "id": booking["id"]},
                )
                action, kind = "ended", "booking_ended_by_restriction"
            else:
                result = conn.execute(
                    text("""UPDATE m1.bookings SET status = 'cancelled', cancelled_at = :now,
                        cancel_reason = 'restriction', cancelled_by_source_module = :source,
                        cancelled_by_source_record_id = :record
                      WHERE id = :id AND status = 'upcoming'"""),
                    {"now": now, "source": source, "record": record_id, "id": booking["id"]},
                )
                action, kind = "cancelled", "booking_cancelled_by_restriction"
            if result.rowcount != 1:
                # Defence in depth: the rows are locked, so their status cannot have moved on.
                raise self.changed(bookings)
            # Outbox in the same transaction; delivery to D is later work (contract section 3).
            conn.execute(
                text("""INSERT INTO m1.notification_outbox
                  (created_at, booking_id, recipient_user_id, kind, payload)
                  VALUES (:now, :booking, :user, :kind, CAST(:payload AS jsonb))
                  ON CONFLICT (booking_id, kind) DO NOTHING"""),
                {
                    "now": now,
                    "booking": booking["id"],
                    "user": booking["user_id"],
                    "kind": kind,
                    "payload": json.dumps({"source_module": source, "source_record_id": record_id}),
                },
            )
            affected.append({**conflict_view(booking), "action": action})
        return affected

    @staticmethod
    def changed(bookings):
        return Error(
            409,
            "CONFLICTS_CHANGED",
            "Bookings changed since the preview; nothing was changed.",
            {
                "bookings": [conflict_view(b) for b in bookings],
                "conflict_token": conflict_token(bookings),
            },
        )

    # ---- 2.3 release ---------------------------------------------------------------------
    def release(self, source, record_id, reason, acting_user):
        if reason is not None and reason not in RELEASE_REASONS[source]:
            raise Error(400, "VALIDATION_ERROR", "Unknown release reason for this source.")
        now = self.clock()
        with self.engine.begin() as conn:
            lock(conn, LOCK_KEY, f"{source}/{record_id}")
            existing = self.load(conn, source, record_id)
            if existing is None:
                # Tombstone: a delayed create for this key must not resurrect it (C5).
                conn.execute(
                    text("""INSERT INTO m1.restrictions
                      (source_module, source_record_id, status, released_at, released_by,
                       release_reason)
                      VALUES (:source, :record, 'released', :now, :actor, :reason)"""),
                    {
                        "source": source,
                        "record": record_id,
                        "now": now,
                        "actor": acting_user,
                        "reason": reason,
                    },
                )
            elif existing["status"] == "active":
                # Only this record changes; other restrictions on the room stay effective.
                conn.execute(
                    text("""UPDATE m1.restrictions
                      SET status = 'released', released_at = :now, released_by = :actor,
                          release_reason = :reason
                      WHERE source_module = :source AND source_record_id = :record"""),
                    {
                        "now": now,
                        "actor": acting_user,
                        "reason": reason,
                        "source": source,
                        "record": record_id,
                    },
                )

    # ---- 2.4 status ----------------------------------------------------------------------
    def status(self, source, record_id):
        with self.engine.connect() as conn:
            row = self.load(conn, source, record_id)
        if row is None:
            raise Error(404, "RESTRICTION_NOT_FOUND", "Restriction not found.")
        return self.view(row)

    # ---- helpers -------------------------------------------------------------------------
    @staticmethod
    def load(conn, source, record_id):
        row = (
            conn.execute(
                text("""SELECT * FROM m1.restrictions
                  WHERE source_module = :source AND source_record_id = :record"""),
                {"source": source, "record": record_id},
            )
            .mappings()
            .one_or_none()
        )
        return dict(row) if row is not None else None

    @staticmethod
    def view(row):
        def stamp(value):
            return value.isoformat() if value else None

        return {
            "source_module": row["source_module"],
            "source_record_id": row["source_record_id"],
            "room_id": row["room_id"],
            "starts_at": stamp(row["starts_at"]),
            "ends_at": stamp(row["ends_at"]),
            "on_booking_conflict": row["on_booking_conflict"],
            "checked_in_occupants": row["checked_in_occupants"],
            "reason": row["reason"],
            "status": row["status"],
            "created_at": stamp(row["created_at"]),
            "created_by": row["created_by"],
            "released_at": stamp(row["released_at"]),
            "release_reason": row["release_reason"],
            "cancelled_bookings": row["cancelled_bookings"],
        }
