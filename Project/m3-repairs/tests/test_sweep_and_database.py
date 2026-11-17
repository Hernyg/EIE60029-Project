import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, text
from sqlalchemy.exc import IntegrityError


def test_escalation_levels_and_overrun_notified_once(flow, repairs, clock, owner):
    unassigned = flow.report()
    clock.advance(hours=4)
    assigned = flow.assigned()  # created at +4h; the first ticket is now 4h old
    assert repairs.sweep()["escalated"] == 1
    assert flow.get(unassigned)["escalation_level"] == 1
    assert repairs.sweep()["escalated"] == 0  # not repeated

    clock.advance(hours=24)
    assert repairs.sweep()["escalated"] == 1  # assigned ticket not started within 24h
    assert flow.get(assigned)["escalation_level"] == 1

    started = flow.started()
    clock.advance(hours=3, minutes=1)
    assert repairs.sweep()["overruns"] == 1
    assert repairs.sweep()["overruns"] == 0
    with owner.connect() as conn:
        count = conn.execute(
            text(
                "SELECT count(*) FROM m3.notification_outbox "
                "WHERE kind='repair_overrun' AND ticket_id=:id"
            ),
            {"id": started},
        ).scalar_one()
    assert count == 2  # technician and administrator


def test_database_rejects_inconsistent_rows(owner):
    base = (
        "INSERT INTO m3.tickets (id, requester_id, room_id, description, status, created_at"
        "{extra}) VALUES ('rp-x', 'u', 'r', 'd', '{status}', now(){values})"
    )
    with owner.connect() as conn:
        for status, extra, values in [
            ("assigned", "", ""),  # assigned without technician
            ("closed", "", ""),  # closed without closure reason
            ("pending_acceptance", "", ""),  # pending without deadline
            ("cancelled", "", ""),  # cancelled without reason
            ("bogus", "", ""),
            ("submitted", ", severity", ", 'urgent'"),
            ("submitted", ", rating", ", 9"),
            ("submitted", ", escalation_level", ", 3"),
        ]:
            with pytest.raises(IntegrityError):
                conn.execute(text(base.format(status=status, extra=extra, values=values)))
            conn.rollback()


def test_application_role_cannot_change_schema_or_delete(app, database_urls):
    engine = create_engine(database_urls[1])
    with engine.connect() as conn:
        for statement in [
            "DROP TABLE m3.tickets",
            "DELETE FROM m3.tickets",
            "UPDATE m3.ticket_events SET outcome='allowed'",
            "CREATE TABLE m3.extra (id int)",
        ]:
            with pytest.raises(Exception, match="permission denied|must be owner"):
                conn.execute(text(statement))
            conn.rollback()
    engine.dispose()


def test_migration_downgrade_and_replay(database_urls, owner):
    config = Config("alembic.ini")
    config.attributes["database_url"] = database_urls[0]
    command.downgrade(config, "base")
    with create_engine(database_urls[0]).connect() as conn:
        assert conn.execute(text("SELECT to_regclass('m3.tickets')")).scalar_one() is None
    command.upgrade(config, "head")
    with create_engine(database_urls[0]).connect() as conn:
        assert conn.execute(text("SELECT to_regclass('m3.tickets')")).scalar_one() is not None


def test_health_endpoints(client):
    assert client.get("/health/live").json() == {"status": "ok"}
    assert client.get("/health/ready").json() == {"status": "ok"}


def test_demo_seed_is_idempotent_and_valid(owner):
    from seeds.demo import seed

    seed(owner)
    seed(owner)
    with owner.connect() as conn:
        rows = conn.execute(text("SELECT id, status FROM m3.tickets ORDER BY id")).all()
    assert rows == [
        ("rp-demo-1", "submitted"),
        ("rp-demo-2", "assigned"),
        ("rp-demo-3", "closed"),
    ]


def test_dispatch_escalation_does_not_suppress_later_start_escalation(flow, clock, repairs):
    ticket = flow.report()
    clock.advance(hours=4)
    assert repairs.sweep()["escalated"] == 1
    flow.call(
        "dispatcher",
        "POST",
        f"/tickets/{ticket}/dispatch",
        200,
        json={"technician_id": "user-technician"},
    )
    clock.advance(hours=24)
    assert repairs.sweep()["escalated"] == 1
    assert repairs.sweep()["escalated"] == 0
