"""Idempotent synthetic catalogue; only new records get initial values."""

import os

from argon2 import PasswordHasher
from sqlalchemy import create_engine, text

from app.settings import Settings

HASHER = PasswordHasher(time_cost=2, memory_cost=19456, parallelism=1)


def seed(engine, password):
    if len(password) < 16:
        raise ValueError("Use a generated synthetic password of at least 16 characters")
    password_hash = HASHER.hash(password)
    with engine.begin() as connection:
        for identifier, name in [
            ("department-a", "Demo Department A"),
            ("department-b", "Demo Department B"),
        ]:
            connection.execute(
                text("""INSERT INTO d.departments VALUES (:id, :name)
              ON CONFLICT DO NOTHING"""),
                {"id": identifier, "name": name},
            )
        connection.execute(
            text("""INSERT INTO d.permissions VALUES ('catalogue.room.read')
                                   ON CONFLICT DO NOTHING""")
        )
        for role, can_read_rooms in [
            ("student", True),
            ("teacher", True),
            ("administrator", True),
            ("dispatcher", True),
            ("technician", False),
            ("no-catalogue", False),
        ]:
            created = connection.execute(
                text("""INSERT INTO d.roles VALUES (:role)
                ON CONFLICT DO NOTHING RETURNING id"""),
                {"role": role},
            ).scalar_one_or_none()
            if created and can_read_rooms:
                connection.execute(
                    text("""INSERT INTO d.role_permissions
                    VALUES (:role, 'catalogue.room.read')"""),
                    {"role": role},
                )
        for key, roles in [
            ("student", ["student"]),
            ("teacher", ["teacher"]),
            ("admin", ["administrator"]),
            ("dispatcher", ["dispatcher"]),
            ("technician", ["technician"]),
            ("denied", ["no-catalogue"]),
            ("disabled", ["student"]),
            ("ta", ["student", "teacher"]),
        ]:
            created = connection.execute(
                text("""INSERT INTO d.users
              (id, identifier, password_hash, department_id, active)
              VALUES (:id, :identifier, :hash, 'department-a', :active)
              ON CONFLICT DO NOTHING RETURNING id"""),
                {
                    "id": "user-" + key,
                    "identifier": f"DEMO-{key.upper()}-001",
                    "hash": password_hash,
                    "active": key != "disabled",
                },
            ).scalar_one_or_none()
            if created:
                for role in roles:
                    connection.execute(
                        text("INSERT INTO d.user_roles VALUES (:id, :role)"),
                        {"id": created, "role": role},
                    )
        import json

        hours = {
            day: [{"opens": "08:00", "closes": "22:00"}]
            for day in ["monday", "tuesday", "wednesday", "thursday", "friday"]
        }
        hours.update({"saturday": [], "sunday": []})
        for number, department, active in [
            ("101", None, True),
            ("201", "department-a", True),
            ("301", "department-b", True),
            ("401", None, False),
        ]:
            connection.execute(
                text("""INSERT INTO d.rooms
              (id, building, number, name, ownership, department_id,
               opening_hours, booking_modes, active)
              VALUES (:id, 'Demo Building A', :number, :name, :ownership, :department,
                      CAST(:hours AS jsonb), '["seat", "whole_room"]', :active)
              ON CONFLICT DO NOTHING"""),
                {
                    "id": "room-demo-" + number,
                    "number": number,
                    "name": "Study Room " + number,
                    "ownership": "department" if department else "university",
                    "department": department,
                    "hours": json.dumps(hours),
                    "active": active,
                },
            )


if __name__ == "__main__":
    settings = Settings()
    password = os.environ.get("D_SEED_PASSWORD")
    if not password:
        from dotenv import dotenv_values

        password = dotenv_values("../.env").get("D_SEED_PASSWORD")
    if not password:
        raise SystemExit("D_SEED_PASSWORD is required; generate Project/.env first")
    engine = create_engine(settings.migration_url)
    try:
        seed(engine, password)
        print("Synthetic users and rooms ready. Existing records left unchanged.")
    finally:
        engine.dispose()
