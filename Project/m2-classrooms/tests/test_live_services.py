"""Opt-in HTTP acceptance check against isolated instances with synthetic D/M1 seed data."""

import os
from datetime import datetime, time, timedelta
from uuid import uuid4
from zoneinfo import ZoneInfo

import httpx
import pytest
from fastapi.testclient import TestClient

from app.clients import ApprovalSnapshot
from app.main import create_app
from app.settings import Settings

ROOM = "room-demo-101"


class SyntheticRoomPolicy:
    """Grant the fixture users one room for this acceptance check."""

    def can_submit(self, actor, request):
        return actor.id == "user-teacher" and request.room_id == ROOM

    def can_decide(self, actor, token, room_id, stage):
        return actor.id == "user-admin" and room_id == ROOM and stage == 1

    def approval_snapshot(self, room_id):
        return ApprovalSnapshot(room_id=room_id, policy_revision=1, required_stages=[1])

    def can_withdraw(self, actor, application):
        return actor.id == "user-teacher" and application.room_id == ROOM


def first_bookable_slot():
    now = datetime.now(ZoneInfo("Asia/Shanghai"))
    while True:
        for hour in (9, 14, 19):
            slot = datetime.combine(now.date(), time(hour), now.tzinfo)
            if now.weekday() < 5 and slot > now + timedelta(minutes=5):
                return slot
        now = datetime.combine(now.date() + timedelta(days=1), time(0), now.tzinfo)


def test_live_d_sessions_and_m1_booking_and_repair_guards():
    required = (
        "M2_TEST_DATABASE_URL",
        "M2_TEST_D_URL",
        "M2_TEST_M1_URL",
        "M2_TEST_D_SEED_PASSWORD",
        "M2_TEST_M1_TOKEN",
        "M2_TEST_M3_TOKEN",
    )
    if not all(os.getenv(key) for key in required):
        pytest.skip("Set the M2_TEST variables for isolated D/M1 acceptance")
    database, d, m1, password, m2_token, m3_token = (os.environ[key] for key in required)
    app = create_app(
        Settings(
            database_url=database,
            d_base_url=d,
            m1_base_url=m1,
            m1_service_token=m2_token,
            sweep_seconds=0,
        ),
        policy=SyntheticRoomPolicy(),
    )
    start = first_bookable_slot()
    period = {"starts_at": start.isoformat(), "ends_at": (start + timedelta(hours=1)).isoformat()}
    payload = {"room_id": ROOM, **period, "purpose": "Synthetic M2 contract check"}
    repair = f"{m1}/api/v1/restrictions/M3_REPAIR/{uuid4().hex}"

    def bearer(token):
        return {"Authorization": f"Bearer {token}"}

    with httpx.Client() as network, TestClient(app) as client:

        def login(role):
            response = network.post(
                f"{d}/api/v1/auth/login",
                json={
                    "identifier": f"DEMO-{role}-001",
                    "password": password,
                    "transport": "bearer",
                },
            )
            assert response.status_code == 200, response.text
            return bearer(response.json()["access_token"])

        teacher, admin, student = login("TEACHER"), login("ADMIN"), login("STUDENT")
        repair_headers = {**bearer(m3_token), "X-Acting-User": "user-technician"}
        bookings = f"{m1}/api/v1/bookings"
        booked = network.post(
            bookings, headers=student, json={"seat_id": "seat-demo-101-01", **period}
        )
        assert booked.status_code == 201, booked.text
        booking_id = booked.json()["id"]
        applications = "/api/v1/applications"
        created = client.post(applications, headers=teacher, json=payload)
        assert created.status_code == 201, created.text
        path = applications + "/" + created.json()["application_id"]
        refusal = client.post(path + "/approve", headers=admin, json={"stage": 1})
        assert refusal.status_code == 409 and refusal.json()["error"]["code"] == "BOOKING_CONFLICT"
        booking = network.get(f"{bookings}/{booking_id}", headers=student)
        assert booking.status_code == 200 and booking.json()["status"] == "upcoming"
        cancelled = network.post(f"{bookings}/{booking_id}/cancel", headers=student)
        assert cancelled.status_code == 200, cancelled.text

        approved = client.post(path + "/approve", headers=admin, json={"stage": 1})
        assert approved.status_code == 200 and approved.json()["status"] == "approved", (
            approved.text
        )
        restriction = (
            f"{m1}/api/v1/restrictions/M2_APPROVAL/{approved.json()['approval_attempt_id']}"
        )
        state = network.get(restriction, headers=bearer(m2_token))
        assert state.status_code == 200 and state.json()["status"] == "active"

        protection = network.put(
            repair,
            headers=repair_headers,
            json={"room_id": ROOM, "starts_at": period["starts_at"], "on_booking_conflict": "keep"},
        )
        assert protection.status_code == 201, protection.text
        try:
            withdrawn = client.post(path + "/withdraw", headers=teacher)
            assert withdrawn.status_code == 200, withdrawn.text
            assert withdrawn.json()["status"] == "withdrawn"
            state = network.get(restriction, headers=bearer(m2_token))
            assert state.status_code == 200 and state.json()["status"] == "released"
            blocked = client.post(applications, headers=teacher, json=payload)
            assert (
                blocked.status_code == 409
                and blocked.json()["error"]["code"] == "ROOM_UNDER_REPAIR"
            )
        finally:
            released = network.delete(
                repair, headers=repair_headers, params={"reason": "M3_CANCELLED"}
            )
            assert released.status_code == 204, released.text
