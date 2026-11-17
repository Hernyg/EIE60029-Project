"""Live M3 -> M1 write-back over the real network (assignment section 2, EIE-66).

A student books a seat in M1; a technician starting a repair in M3 makes M3 call M1, which
cancels the booking and blocks the room; requester acceptance releases it. Run against the local
Compose stack with synthetic data only.
"""

from datetime import UTC, datetime, timedelta
from uuid import uuid4
from zoneinfo import ZoneInfo

import httpx2 as httpx
import psycopg
import pytest
from test_d_m3 import load_config

ROOM = "room-demo-201"  # department-a room; DEMO-STUDENT-001 belongs to department-a
SEAT = "seat-demo-201-02"
SHANGHAI = ZoneInfo("Asia/Shanghai")


def next_slot(now):
    """Next whole hour at least one hour ahead that is inside D's seeded weekday 08:00-22:00."""
    local = (now.astimezone(SHANGHAI) + timedelta(hours=1)).replace(
        minute=0, second=0, microsecond=0
    )
    while local.weekday() >= 5 or not 8 <= local.hour <= 20:
        local += timedelta(hours=1)
    return local


def ports(config, key, default):
    return config.get(key) or default


def test_repair_cancels_booking_blocks_room_and_acceptance_reopens():
    config = load_config()
    base = "http://127.0.0.1:{}/api/v1"
    with (
        httpx.Client(base_url=base.format(ports(config, "D_PORT", 8000))) as d,
        httpx.Client(base_url=base.format(ports(config, "M1_PORT", 8001))) as m1,
        httpx.Client(base_url=base.format(ports(config, "M3_PORT", 8002))) as m3,
    ):

        def login(identifier):
            response = d.post(
                "auth/login",
                json={
                    "identifier": identifier,
                    "password": config["D_SEED_PASSWORD"],
                    "transport": "bearer",
                },
            )
            assert response.status_code == 200, (identifier, response.status_code)
            return {"Authorization": f"Bearer {response.json()['access_token']}"}

        student = login("DEMO-STUDENT-001")
        dispatcher = login("DEMO-DISPATCHER-001")
        technician = login("DEMO-TECHNICIAN-001")

        starts = next_slot(datetime.now(UTC))
        booked = m1.post(
            "bookings",
            headers=student,
            json={
                "seat_id": SEAT,
                "starts_at": starts.isoformat(),
                "ends_at": (starts + timedelta(hours=1)).isoformat(),
            },
        )
        assert booked.status_code == 201, booked.text
        booking = booked.json()["id"]

        reported = m3.post(
            "tickets",
            headers=dispatcher,
            json={
                "requester_id": "user-student",
                "room_id": ROOM,
                "description": f"Synthetic M1 write-back check {uuid4()}",
            },
        )
        assert reported.status_code == 201, reported.text
        ticket = reported.json()["id"]
        dispatched = m3.post(
            f"tickets/{ticket}/dispatch",
            headers=dispatcher,
            json={"technician_id": "user-technician"},
        )
        assert dispatched.status_code == 200, dispatched.text

        start = {"expected_completion": (datetime.now(UTC) + timedelta(hours=3)).isoformat()}
        warning = m3.post(f"tickets/{ticket}/start", headers=technician, json=start)
        assert warning.status_code == 409, warning.text
        details = warning.json()["error"]["details"]
        assert booking in {b["booking_id"] for b in details["bookings"]}
        assert m1.get(f"bookings/{booking}", headers=student).json()["status"] == "upcoming"

        confirmed = m3.post(
            f"tickets/{ticket}/start",
            headers=technician,
            json={
                **start,
                "confirm_cancellations": True,
                "conflict_token": details["conflict_token"],
            },
        )
        assert confirmed.status_code == 200, confirmed.text
        assert confirmed.json()["status"] == "in_repair"

        overlapping = m3.post(
            "tickets",
            headers=dispatcher,
            json={
                "requester_id": "user-student",
                "room_id": ROOM,
                "description": f"Synthetic overlapping repair check {uuid4()}",
            },
        )
        assert overlapping.status_code == 201, overlapping.text
        second_ticket = overlapping.json()["id"]
        assert (
            m3.post(
                f"tickets/{second_ticket}/dispatch",
                headers=dispatcher,
                json={"technician_id": "user-technician"},
            ).status_code
            == 200
        )
        second_start = m3.post(f"tickets/{second_ticket}/start", headers=technician, json=start)
        assert second_start.status_code == 200, second_start.text

        cancelled = m1.get(f"bookings/{booking}", headers=student).json()
        assert cancelled["status"] == "cancelled"
        assert cancelled["cancelled_by_source_module"] == "M3_REPAIR"
        assert cancelled["cancelled_by_source_record_id"] == ticket
        window = {
            "room_id": ROOM,
            "starts_at": starts.isoformat(),
            "ends_at": (starts + timedelta(hours=1)).isoformat(),
        }
        seats = m1.get("availability", headers=student, params=window).json()["seats"]
        assert all({"source": "M3_REPAIR", "record_id": ticket} in s["reasons"] for s in seats)
        retry = m1.post(
            "bookings",
            headers=student,
            json={"seat_id": SEAT, "starts_at": window["starts_at"], "ends_at": window["ends_at"]},
        )
        assert retry.status_code == 409 and retry.json()["error"]["code"] == "SEAT_RESTRICTED"

        done = m3.post(f"tickets/{ticket}/complete", headers=technician, json={"note": "Fixed"})
        assert done.status_code == 200, done.text
        still_blocked = m1.get("availability", headers=student, params=window).json()["seats"]
        assert all(not s["reservable"] for s in still_blocked)  # completion alone does not reopen

        accepted = m3.post(f"tickets/{ticket}/accept", headers=student)
        assert accepted.status_code == 200, accepted.text
        reopened = m1.get("availability", headers=student, params=window).json()["seats"]
        assert all(
            {"source": "M3_REPAIR", "record_id": ticket} not in s["reasons"] for s in reopened
        )
        assert all(
            not s["reservable"]
            and {"source": "M3_REPAIR", "record_id": second_ticket} in s["reasons"]
            for s in reopened
        )
        assert (
            m3.post(
                f"tickets/{second_ticket}/complete",
                headers=technician,
                json={"note": "Second repair verified"},
            ).status_code
            == 200
        )
        assert m3.post(f"tickets/{second_ticket}/accept", headers=student).status_code == 200
        final = m1.get("availability", headers=student, params=window).json()["seats"]
        assert all(s["reservable"] for s in final)


def test_m1_runtime_role_is_isolated():
    config = load_config()
    connection = {
        "host": "127.0.0.1",
        "port": config.get("POSTGRES_PORT") or 55432,
        "user": "m1_app",
        "password": config["M1_APP_PASSWORD"],
        "connect_timeout": 5,
    }
    with psycopg.connect(dbname="campus_m1", **connection) as database:
        database.execute("SELECT 1 FROM m1.bookings LIMIT 1")
    for other in ("campus", "campus_m3"):
        with pytest.raises(psycopg.OperationalError, match="permission denied for database"):
            with psycopg.connect(dbname=other, **connection):
                pytest.fail(f"m1_app connected to {other}")
