"""Database helpers shared by bookings and restrictions.

Lock order is always: (restriction key | user) -> room. Nothing takes a room lock and then
another lock, so the two services cannot deadlock each other.
"""

import hashlib
import json

from sqlalchemy import text

ACTIVE = "('upcoming', 'checked_in')"
# A booking still holds its seat unless it is past T+15 without a check-in (M1-R07). Overdue
# bookings stop counting at T+15 itself, not when the sweep next runs. Needs :grace and :now.
LIVE = "(status = 'checked_in' OR (status = 'upcoming' AND starts_at + :grace > :now))"
LOCK_ROOM, LOCK_USER, LOCK_KEY = 1, 2, 3


def lock(conn, namespace, key):
    """Transaction-scoped PostgreSQL advisory lock, released at commit/rollback."""
    conn.execute(
        text("SELECT pg_advisory_xact_lock(:ns, hashtext(:key))"), {"ns": namespace, "key": key}
    )


def settle_no_shows(conn, room_id, now, grace):
    """Record the room's overdue no-shows (M1-R07). Call with the room lock held.

    Every change to an overdue booking happens under its room lock: the sweep, a new booking
    and a new restriction all settle the room first. A restriction therefore never cancels a
    booking that is already a no-show, and a freed seat can be booked without breaking the
    seat-overlap constraint. Idempotent: a settled booking is no longer `upcoming`.
    """
    settled = (
        conn.execute(
            text("""UPDATE m1.bookings
              SET status = 'no_show', ended_at = starts_at + :grace
              WHERE room_id = :room AND status = 'upcoming' AND starts_at + :grace <= :now
              RETURNING id, user_id, starts_at"""),
            {"room": room_id, "grace": grace, "now": now},
        )
        .mappings()
        .all()
    )
    for booking in settled:
        at = booking["starts_at"] + grace
        conn.execute(
            text("""INSERT INTO m1.violations (user_id, booking_id, kind, recorded_at)
              VALUES (:user, :booking, 'no_show', :at)
              ON CONFLICT (booking_id) DO NOTHING"""),
            {"user": booking["user_id"], "booking": booking["id"], "at": at},
        )
        conn.execute(
            text("""INSERT INTO m1.notification_outbox
              (created_at, booking_id, recipient_user_id, kind, payload)
              VALUES (:now, :booking, :user, 'booking_no_show', CAST(:payload AS jsonb))
              ON CONFLICT (booking_id, kind) DO NOTHING"""),
            {
                "now": now,
                "booking": booking["id"],
                "user": booking["user_id"],
                "payload": json.dumps({"no_show_at": at.isoformat()}),
            },
        )
    return len(settled)


def conflicting_bookings(conn, room_id, starts_at, ends_at, now, grace, for_update=False):
    """Live bookings in the room that overlap [starts_at, ends_at); ends_at None = open-ended.

    for_update locks the rows, so a check-in, checkout or sweep running at the same moment
    either finishes first (and its result is seen) or waits until the caller commits.
    """
    rows = conn.execute(
        text(
            f"""SELECT * FROM m1.bookings
          WHERE room_id = :room AND {LIVE}
            AND ends_at > :now AND ends_at > :starts
            AND (CAST(:ends AS timestamptz) IS NULL OR starts_at < :ends)
          ORDER BY starts_at, id"""
            + (" FOR UPDATE" if for_update else "")
        ),
        {"room": room_id, "now": now, "grace": grace, "starts": starts_at, "ends": ends_at},
    ).mappings()
    return [dict(row) for row in rows]


def overlapping_restrictions(conn, room_id, starts_at, ends_at):
    rows = conn.execute(
        text("""SELECT * FROM m1.restrictions
          WHERE room_id = :room AND status = 'active'
            AND (ends_at IS NULL OR ends_at > :starts)
            AND (CAST(:ends AS timestamptz) IS NULL OR starts_at < :ends)
          ORDER BY starts_at, source_module, source_record_id"""),
        {"room": room_id, "starts": starts_at, "ends": ends_at},
    ).mappings()
    return [dict(row) for row in rows]


def conflict_view(booking):
    """What M2/M3 may see about another user's booking: no user ID (contract section 2.1)."""
    return {
        "booking_id": booking["id"],
        "seat_id": booking["seat_id"],
        "starts_at": booking["starts_at"].isoformat(),
        "ends_at": booking["ends_at"].isoformat(),
        "status": booking["status"],
        "holder_role": booking["holder_role"],
    }


def conflict_token(bookings):
    """Changes whenever the set of conflicting bookings (or their status) changes."""
    material = "|".join(sorted(f"{b['id']}:{b['status']}" for b in bookings))
    return hashlib.sha256(material.encode()).hexdigest()[:16]


def restriction_view(row):
    return {
        "source_module": row["source_module"],
        "source_record_id": row["source_record_id"],
        "starts_at": row["starts_at"].isoformat() if row["starts_at"] else None,
        "ends_at": row["ends_at"].isoformat() if row["ends_at"] else None,
    }


def room_has_seats(conn, room_id):
    found = conn.execute(
        text("SELECT 1 FROM m1.seats WHERE room_id = :room LIMIT 1"), {"room": room_id}
    ).first()
    return found is not None
