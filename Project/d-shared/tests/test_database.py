import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, text
from sqlalchemy.exc import IntegrityError, ProgrammingError

from seeds.demo import seed


def test_seed_rerun_preserves_records_passwords_and_permission_changes(owner):
    with owner.begin() as connection:
        original_user_ids = set(connection.execute(text("SELECT id FROM d.users")).scalars())
        original_hash = connection.execute(
            text("""SELECT password_hash FROM d.users
            WHERE id='user-student'""")
        ).scalar_one()
        connection.execute(text("UPDATE d.users SET active=false WHERE id='user-student'"))
        connection.execute(text("UPDATE d.rooms SET name='Edited room' WHERE id='room-demo-101'"))
        connection.execute(
            text("UPDATE d.seats SET outlet_type='power_track' WHERE id='seat-demo-101-01'")
        )
        connection.execute(text("DELETE FROM d.role_permissions WHERE role_id='student'"))
        connection.execute(text("DELETE FROM d.room_approvers WHERE room_id='room-demo-101'"))
        connection.execute(
            text("UPDATE d.rooms SET approval_stage_count=1 WHERE id='room-demo-201'")
        )
    seed(owner, "A-different-synthetic-password!")
    with owner.connect() as connection:
        student = connection.execute(text("SELECT * FROM d.users WHERE id='user-student'"))
        row = student.mappings().one()
        assert row["password_hash"] == original_hash
        assert not row["active"]
        assert (
            set(connection.execute(text("SELECT id FROM d.users")).scalars()) == original_user_ids
        )
        assert (
            connection.execute(
                text("SELECT count(*) FROM d.room_approvers WHERE room_id='room-demo-101'")
            ).scalar_one()
            == 0
        )
        assert connection.execute(text("SELECT count(*) FROM d.rooms")).scalar_one() == 4
        assert connection.execute(text("SELECT count(*) FROM d.seats")).scalar_one() == 16
        assert (
            connection.execute(
                text("SELECT outlet_type FROM d.seats WHERE id='seat-demo-101-01'")
            ).scalar_one()
            == "power_track"
        )
        assert connection.execute(
            text("""SELECT approval_stage_count, approval_policy_revision
                FROM d.rooms WHERE id='room-demo-201'""")
        ).one() == (1, 2)
        assert (
            connection.execute(
                text("SELECT name FROM d.rooms WHERE id='room-demo-101'")
            ).scalar_one()
            == "Edited room"
        )
        assert (
            connection.execute(
                text("""SELECT count(*) FROM d.role_permissions
            WHERE role_id='student'""")
            ).scalar_one()
            == 0
        )


@pytest.mark.parametrize(
    "statement",
    [
        (
            "INSERT INTO d.users (id,identifier,password_hash) "
            "VALUES ('duplicate','DEMO-STUDENT-001','x')"
        ),
        "UPDATE d.rooms SET ownership='department', department_id=NULL WHERE id='room-demo-101'",
        "UPDATE d.rooms SET department_id='nonexistent' WHERE id='room-demo-201'",
        "UPDATE d.rooms SET opening_hours='[]' WHERE id='room-demo-101'",
        "UPDATE d.rooms SET approval_stage_count=3 WHERE id='room-demo-101'",
        "UPDATE d.rooms SET approval_stage_count=NULL WHERE id='room-demo-101'",
        "UPDATE d.rooms SET campus_id=NULL WHERE id='room-demo-201'",
        "INSERT INTO d.room_approvers VALUES ('unknown-room','user-room-approver')",
        "INSERT INTO d.campus_approvers VALUES ('unknown-campus','user-campus-approver')",
        "INSERT INTO d.sessions VALUES ('x','missing-user',now(),now()+interval '1 day',NULL)",
    ],
)
def test_database_rejects_invalid_identity_and_catalogue_data(owner, statement):
    with pytest.raises(IntegrityError):
        with owner.begin() as connection:
            connection.execute(text(statement))


def test_runtime_role_cannot_change_catalogue_or_create_schema(owner, database_urls):
    runtime = create_engine(database_urls[1])
    try:
        for statement in [
            "UPDATE d.users SET active=false",
            "DELETE FROM d.rooms",
            "DELETE FROM d.room_approvers",
            "UPDATE d.campus_approvers SET user_id='user-admin'",
            "CREATE SCHEMA forbidden",
        ]:
            with pytest.raises(ProgrammingError):
                with runtime.begin() as connection:
                    connection.execute(text(statement))
    finally:
        runtime.dispose()


def test_versioned_migrations_can_replay_from_empty_schema(database_urls):
    config = Config("alembic.ini")
    config.attributes["database_url"] = database_urls[0]
    command.downgrade(config, "base")
    command.upgrade(config, "head")
    owner = create_engine(database_urls[0])
    try:
        seed(owner, "A-synthetic-migration-password!")
        with owner.connect() as connection:
            assert connection.execute(text("SELECT count(*) FROM d.rooms")).scalar_one() == 4
        command.downgrade(config, "0002")
        command.upgrade(config, "head")
        with owner.connect() as connection:
            # Existing rooms default to one approval stage until explicitly configured.
            assert connection.execute(
                text("""SELECT approval_stage_count, approval_policy_revision, campus_id
                    FROM d.rooms WHERE id='room-demo-201'""")
            ).one() == (1, 1, None)
            assert connection.execute(
                text("""SELECT permission_id FROM d.role_permissions
                    WHERE role_id='teacher' ORDER BY permission_id""")
            ).scalars().all() == ["catalogue.room.read", "classroom.application.submit"]
    finally:
        owner.dispose()
