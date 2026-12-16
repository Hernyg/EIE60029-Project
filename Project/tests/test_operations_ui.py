"""Live browser check for the D-granted M1 reservation operations view."""

import os
from datetime import timedelta

from dotenv import dotenv_values
from playwright.sync_api import expect, sync_playwright
from test_d_m1 import CONFIG_PATH, next_open_hour


def log_in(page, origin, identifier, password):
    page.goto(origin)
    page.get_by_label("Login number").fill(identifier)
    page.get_by_label("Password", exact=True).fill(password)
    page.get_by_role("button", name="Log in", exact=True).click()
    expect(page.get_by_role("heading", name="Room catalogue")).to_be_visible()


def test_operations_uses_an_explicit_d_permission_and_shows_room_reservations():
    config = dotenv_values(CONFIG_PATH)
    origin = os.getenv("TEST_D_ORIGIN") or f"http://127.0.0.1:{config.get('D_PORT') or 8000}"
    reservations = f"{origin}/api/v1/reservations"
    room = "room-demo-101"
    starts = next_open_hour()
    period = {
        "starts_at": starts.isoformat(),
        "ends_at": (starts + timedelta(hours=1)).isoformat(),
    }

    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        student = browser.new_context().new_page()
        log_in(student, origin, "DEMO-STUDENT-001", config["D_SEED_PASSWORD"])
        student.goto(f"{origin}/bookings")
        expect(student.get_by_role("heading", name="Reservation operations")).to_be_hidden()
        path = f"{reservations}/operations/rooms/{room}/reservations"
        assert student.request.get(path, params=period).status == 403

        available = student.request.get(
            f"{reservations}/availability", params={"room_id": room, **period}
        )
        assert available.ok, available.text()
        seat = next(item["id"] for item in available.json()["seats"] if item["reservable"])
        csrf = student.request.get(f"{origin}/api/v1/auth/csrf").json()["csrf_token"]
        headers = {"Origin": origin, "X-CSRF-Token": csrf}
        booking = student.request.post(
            f"{reservations}/bookings",
            headers=headers,
            data={**period, "seat_id": seat},
        )
        assert booking.status == 201, booking.text()
        booking_id = booking.json()["id"]
        try:
            operator = browser.new_context().new_page()
            log_in(operator, origin, "DEMO-OPERATIONS-001", config["D_SEED_PASSWORD"])
            operator.goto(f"{origin}/bookings")
            expect(operator.get_by_role("heading", name="Reservation operations")).to_be_visible()
            operator.get_by_label("Operations room").select_option(room)
            operator.get_by_label("Date (Shanghai time)").fill(starts.date().isoformat())
            operator.get_by_role("button", name="View reservations").click()
            expect(
                operator.get_by_role("table", name="Reservations in the selected room")
            ).to_contain_text(seat)
            response = operator.request.get(path, params=period)
            assert response.ok, response.text()
            item = next(item for item in response.json()["items"] if item["seat_id"] == seat)
            assert set(item) == {"seat_id", "starts_at", "ends_at", "status"}
        finally:
            cancelled = student.request.post(
                f"{reservations}/bookings/{booking_id}/cancel",
                headers={**headers, "Content-Type": "application/json"},
                data="{}",
            )
            assert cancelled.status == 200, cancelled.text()
            browser.close()
