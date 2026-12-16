"""Read-only reservation operations for D-authorized staff (M1-R09)."""

from datetime import timedelta

from sqlalchemy import text

from app.errors import Error

OPERATIONS_READ = "reservations.operations.read"


def list_room_reservations(bookings, user, room_id, starts_at, ends_at, limit, offset):
    if OPERATIONS_READ not in user["permissions"]:
        raise Error(403, "PERMISSION_DENIED", "You cannot view reservation operations.")
    if ends_at <= starts_at or ends_at - starts_at > timedelta(hours=24):
        raise Error(422, "VALIDATION_ERROR", "Select a period of up to 24 hours.")
    if room_id not in bookings.rooms(user):
        raise Error(404, "ROOM_NOT_FOUND", "Room not found.")

    params = {
        "room": room_id,
        "starts": starts_at,
        "ends": ends_at,
        "limit": limit,
        "offset": offset,
    }
    where = "room_id = :room AND starts_at < :ends AND ends_at > :starts"
    with bookings.engine.connect().execution_options(isolation_level="REPEATABLE READ") as conn:
        total = conn.execute(
            text(f"SELECT count(*) FROM m1.bookings WHERE {where}"), params
        ).scalar_one()
        items = (
            conn.execute(
                text(f"""SELECT seat_id, starts_at, ends_at, status FROM m1.bookings
                     WHERE {where}
                     ORDER BY starts_at, seat_id, id LIMIT :limit OFFSET :offset"""),
                params,
            )
            .mappings()
            .all()
        )
    return {"items": items, "total": total, "limit": limit, "offset": offset}
