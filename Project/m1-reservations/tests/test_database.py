"""Schema, migration, seed and privilege checks on real PostgreSQL."""

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, text
from sqlalchemy.exc import IntegrityError, ProgrammingError

from seeds.demo import seats, seed


def test_migrations_downgrade_and_replay(database_urls, owner):
    config = Config("alembic.ini")
    config.attributes["database_url"] = database_urls[0]
    command.downgrade(config, "base")
    command.upgrade(config, "head")
    seed(owner)
    with owner.connect() as conn:
        assert conn.execute(text("SELECT count(*) FROM m1.seats")).scalar_one() == len(seats())


def test_seed_is_idempotent_and_preserves_changes(owner):
    with owner.begin() as conn:
        conn.execute(text("UPDATE m1.seats SET active = false WHERE id = 'seat-demo-201-01'"))
    seed(owner)
    seed(owner)
    with owner.begin() as conn:
        assert conn.execute(text("SELECT count(*) FROM m1.seats")).scalar_one() == len(seats())
        changed = conn.execute(
            text("SELECT active FROM m1.seats WHERE id = 'seat-demo-201-01'")
        ).scalar_one()
        conn.execute(text("UPDATE m1.seats SET active = true WHERE id = 'seat-demo-201-01'"))
    assert changed is False


def insert_booking(conn, booking_id, starts, ends, status="upcoming"):
    conn.execute(
        text("""INSERT INTO m1.bookings
          (id, user_id, holder_role, seat_id, room_id, starts_at, ends_at, status, created_at,
           cancelled_at, cancel_reason)
          VALUES (:id, 'user-x', 'student', 'seat-demo-101-01', 'room-demo-101', :starts, :ends,
                  :status, now(), CASE WHEN :status = 'cancelled' THEN now() END,
                  CASE WHEN :status = 'cancelled' THEN 'user' END)"""),
        {"id": booking_id, "starts": starts, "ends": ends, "status": status},
    )


def test_exclusion_constraint_blocks_double_booking(owner):
    with owner.begin() as conn:
        insert_booking(conn, "bk-a", "2026-11-03T02:00Z", "2026-11-03T04:00Z")
        insert_booking(conn, "bk-b", "2026-11-03T04:00Z", "2026-11-03T05:00Z")  # back-to-back
        insert_booking(conn, "bk-c", "2026-11-03T03:00Z", "2026-11-03T04:00Z", "cancelled")
    with pytest.raises(IntegrityError, match="bookings_no_seat_overlap"):
        with owner.begin() as conn:
            insert_booking(conn, "bk-d", "2026-11-03T03:00Z", "2026-11-03T03:30Z")


def test_app_role_cannot_change_seats_or_drop_history(database_urls):
    engine = create_engine(database_urls[1])
    try:
        for statement in [
            "UPDATE m1.seats SET active = false",
            "DELETE FROM m1.bookings",
            "DELETE FROM m1.restrictions",
        ]:
            with pytest.raises(ProgrammingError, match="permission denied"):
                with engine.begin() as conn:
                    conn.execute(text(statement))
    finally:
        engine.dispose()


def test_active_restriction_needs_room_and_start(owner):
    with pytest.raises(IntegrityError):
        with owner.begin() as conn:
            conn.execute(
                text("""INSERT INTO m1.restrictions (source_module, source_record_id, status)
                  VALUES ('M3_REPAIR', 'rp-x', 'active')""")
            )
