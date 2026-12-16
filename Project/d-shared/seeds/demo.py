"""Idempotent synthetic catalogue; only new records get initial values."""

import json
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
        for role, permissions in {
            "student": ["catalogue.room.read"],
            "teacher": ["catalogue.room.read", "classroom.application.submit"],
            "administrator": ["catalogue.room.read"],
            "system-administrator": [
                "catalogue.room.read",
                "catalogue.manage",
                "rbac.roles.manage",
                "audit.events.read",
            ],
            "operations": ["catalogue.room.read", "reservations.operations.read"],
            "dispatcher": ["catalogue.room.read"],
            "technician": [],
            "no-catalogue": [],
            "classroom-approver": ["catalogue.room.read", "classroom.approval.decide"],
        }.items():
            created = connection.execute(
                text("""INSERT INTO d.roles VALUES (:role)
                ON CONFLICT DO NOTHING RETURNING id"""),
                {"role": role},
            ).scalar_one_or_none()
            if created:
                for permission in permissions:
                    connection.execute(
                        text("INSERT INTO d.role_permissions VALUES (:role, :permission)"),
                        {"role": role, "permission": permission},
                    )
        created_users = set()
        for key, roles in [
            ("student", ["student"]),
            ("teacher", ["teacher"]),
            ("admin", ["administrator"]),
            ("system-admin", ["system-administrator"]),
            ("operations", ["operations"]),
            ("dispatcher", ["dispatcher"]),
            ("technician", ["technician"]),
            ("denied", ["no-catalogue"]),
            ("disabled", ["student"]),
            ("ta", ["student", "teacher"]),
            ("room-approver", ["classroom-approver"]),
            ("campus-approver", ["classroom-approver"]),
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
                created_users.add(created)
                for role in roles:
                    connection.execute(
                        text("INSERT INTO d.user_roles VALUES (:id, :role)"),
                        {"id": created, "role": role},
                    )
        connection.execute(
            text("""INSERT INTO d.campuses VALUES
                ('campus-demo-west', 'Demo Campus West'), ('campus-demo-east', 'Demo Campus East')
                ON CONFLICT DO NOTHING""")
        )

        hours = {
            day: [{"opens": "08:00", "closes": "22:00"}]
            for day in ["monday", "tuesday", "wednesday", "thursday", "friday"]
        }
        hours.update({"saturday": [], "sunday": []})
        # One approval stage by default; room 201 is the explicitly two-stage fixture.
        for number, department, active, campus, stage_count in [
            ("101", None, True, "campus-demo-west", 1),
            ("201", "department-a", True, "campus-demo-west", 2),
            ("301", "department-b", True, "campus-demo-east", 1),
            ("401", None, False, "campus-demo-east", 1),
        ]:
            connection.execute(
                text("""INSERT INTO d.rooms
              (id, building, number, name, ownership, department_id,
               opening_hours, booking_modes, active, campus_id, approval_stage_count)
              VALUES (:id, 'Demo Building A', :number, :name, :ownership, :department,
                      CAST(:hours AS jsonb), '["seat", "whole_room"]', :active, :campus, :stages)
              ON CONFLICT DO NOTHING"""),
                {
                    "id": "room-demo-" + number,
                    "number": number,
                    "name": "Study Room " + number,
                    "ownership": "department" if department else "university",
                    "department": department,
                    "hours": json.dumps(hours),
                    "active": active,
                    "campus": campus,
                    "stages": stage_count,
                },
            )
            # Stable IDs match the synthetic seats in M1's transition fixture (EIE-66).
            connection.execute(
                text("""INSERT INTO d.seats (id, room_id, number, outlet_type, active)
                    VALUES (:id, :room_id, :number, :outlet_type, :active)
                    ON CONFLICT DO NOTHING"""),
                [
                    {
                        "id": f"seat-demo-{number}-{index:02d}",
                        "room_id": f"room-demo-{number}",
                        "number": f"{index:02d}",
                        "outlet_type": outlet,
                        "active": not (number == "101" and index == 4),
                    }
                    for index, outlet in enumerate(
                        ("fixed", "none", "power_track", "none"), start=1
                    )
                ],
            )
        if "user-room-approver" in created_users:
            connection.execute(
                text("""INSERT INTO d.room_approvers VALUES
                    ('room-demo-101', 'user-room-approver'),
                    ('room-demo-201', 'user-room-approver')""")
            )
        if "user-campus-approver" in created_users:
            connection.execute(
                text("""INSERT INTO d.campus_approvers
                    VALUES ('campus-demo-west', 'user-campus-approver')""")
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
