"""Database helpers shared by bookings and restrictions.

Lock order is always: (restriction key | user) -> room. Nothing takes a room lock and then
another lock, so the two services cannot deadlock each other.
"""

import hashlib

from sqlalchemy import text

ACTIVE = "('upcoming', 'checked_in')"
LOCK_ROOM, LOCK_USER, LOCK_KEY = 1, 2, 3


def lock(conn, namespace, key):
    """Transaction-scoped PostgreSQL advisory lock, released at commit/rollback."""
    conn.execute(
        text("SELECT pg_advisory_xact_lock(:ns, hashtext(:key))"), {"ns": namespace, "key": key}
    )


def conflicting_bookings(conn, room_id, starts_at, ends_at, now):
    """Live bookings in the room that overlap [starts_at, ends_at); ends_at None = open-ended."""
    rows = conn.execute(
        text(f"""SELECT * FROM m1.bookings
          WHERE room_id = :room AND status IN {ACTIVE}
            AND ends_at > :now AND ends_at > :starts
            AND (CAST(:ends AS timestamptz) IS NULL OR starts_at < :ends)
          ORDER BY starts_at, id"""),
        {"room": room_id, "now": now, "starts": starts_at, "ends": ends_at},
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
