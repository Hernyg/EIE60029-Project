"""Live D/M1 browser-path check: the seat-booking page talks to M1 only through D."""

import os
from datetime import UTC, datetime, timedelta
from pathlib import Path
from uuid import uuid4
from zoneinfo import ZoneInfo

import httpx2 as httpx
from dotenv import dotenv_values

CONFIG_PATH = Path(__file__).resolve().parents[1] / ".env"
SHANGHAI = ZoneInfo("Asia/Shanghai")


def next_open_hour():
    """A whole-hour weekday slot that room-demo-101 is open for and is inside 72 hours."""
    slot = (datetime.now(UTC).astimezone(SHANGHAI) + timedelta(hours=2)).replace(
        minute=0, second=0, microsecond=0
    )
    while slot.weekday() >= 5 or not 9 <= slot.hour <= 18:
        slot += timedelta(hours=1)
    return slot


def test_html_session_books_and_cancels_a_seat_through_d():
    config = dotenv_values(CONFIG_PATH)
    origin = os.getenv("TEST_D_ORIGIN") or f"http://127.0.0.1:{config.get('D_PORT') or 8000}"
    with httpx.Client(base_url=origin) as browser:
        api = "/api/v1/reservations"
        assert browser.get(f"{api}/bookings").status_code == 401
        assert browser.get("/bookings").status_code == 303
        csrf = browser.get("/api/v1/auth/csrf").json()["csrf_token"]
        headers = {"Origin": origin, "X-CSRF-Token": csrf}
        login = browser.post(
            "/api/v1/auth/login",
            headers=headers,
            json={"identifier": "DEMO-TA-001", "password": config["D_SEED_PASSWORD"]},
        )
        assert login.status_code == 200
        page = browser.get("/bookings")
        assert page.status_code == 200
        assert "Book a study seat" in page.text

        starts = next_open_hour()
        window = {
            "room_id": "room-demo-101",
            "starts_at": starts.isoformat(),
            "ends_at": (starts + timedelta(hours=1)).isoformat(),
        }
        seats = browser.get(f"{api}/availability", params=window)
        assert seats.status_code == 200, seats.text
        free = [s["id"] for s in seats.json()["seats"] if s["reservable"]]
        assert free, "no free seat in room-demo-101 for the test slot"

        body = {"seat_id": free[0], "starts_at": window["starts_at"], "ends_at": window["ends_at"]}
        assert browser.post(f"{api}/bookings", json=body).status_code == 403  # no CSRF
        key = {**headers, "Idempotency-Key": str(uuid4())}
        created = browser.post(f"{api}/bookings", headers=key, json=body)
        assert created.status_code == 201, created.text
        booking = created.json()
        retry = browser.post(f"{api}/bookings", headers=key, json=body)
        assert (retry.status_code, retry.json()["id"]) == (200, booking["id"])

        after = browser.get(f"{api}/availability", params=window).json()["seats"]
        assert next(s for s in after if s["id"] == free[0])["reasons"] == [{"source": "M1_BOOKING"}]
        mine = browser.get(f"{api}/bookings", params={"status": "upcoming"}).json()["items"]
        assert booking["id"] in [b["id"] for b in mine]

        cancelled = browser.post(f"{api}/bookings/{booking['id']}/cancel", headers=headers, json={})
        assert cancelled.status_code == 200, cancelled.text
        assert cancelled.json()["status"] == "cancelled"
        assert browser.post("/api/v1/auth/logout", headers=headers).status_code == 204
        assert browser.get(f"{api}/bookings/{booking['id']}").status_code == 401


def browser_login(browser, origin, identifier, password):
    csrf = browser.get("/api/v1/auth/csrf").json()["csrf_token"]
    headers = {"Origin": origin, "X-CSRF-Token": csrf}
    response = browser.post(
        "/api/v1/auth/login",
        headers=headers,
        json={"identifier": identifier, "password": password},
    )
    assert response.status_code == 200, response.text
    return headers


def test_attendance_calls_reach_m1_through_d():
    """EIE-72 routing: room codes for administrators, check-in and checkout via D's relay.

    Check-in timing depends on the clock and opening hours, so its rules are covered by M1's
    tests with a controllable clock; this live check proves the network path and permissions.
    """
    config = dotenv_values(CONFIG_PATH)
    origin = os.getenv("TEST_D_ORIGIN") or f"http://127.0.0.1:{config.get('D_PORT') or 8000}"
    api = "/api/v1/reservations"
    with httpx.Client(base_url=origin) as admin:
        browser_login(admin, origin, "DEMO-ADMIN-001", config["D_SEED_PASSWORD"])
        code = admin.get(f"{api}/rooms/room-demo-101/check-in-code")
        assert code.status_code == 200, code.text
        assert len(code.json()["code"]) == 6 and code.json()["code"].isdigit()
        other = admin.get(f"{api}/rooms/room-demo-201/check-in-code").json()["code"]
        assert other != code.json()["code"]
    with httpx.Client(base_url=origin) as student:
        headers = browser_login(student, origin, "DEMO-STUDENT-001", config["D_SEED_PASSWORD"])
        denied = student.get(f"{api}/rooms/room-demo-101/check-in-code")
        assert (denied.status_code, denied.json()["error"]["code"]) == (403, "PERMISSION_DENIED")
        missing = student.post(
            f"{api}/bookings/bk-missing/check-in", headers=headers, json={"code": "123456"}
        )
        assert (missing.status_code, missing.json()["error"]["code"]) == (404, "BOOKING_NOT_FOUND")
        missing = student.post(f"{api}/bookings/bk-missing/checkout", headers=headers, json={})
        assert (missing.status_code, missing.json()["error"]["code"]) == (404, "BOOKING_NOT_FOUND")
