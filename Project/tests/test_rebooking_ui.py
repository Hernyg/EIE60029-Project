"""Live browser and D-to-M1 checks for rebooking from private history (M1-R08)."""

import os
from datetime import timedelta

from dotenv import dotenv_values
from playwright.sync_api import expect, sync_playwright
from test_d_m1 import CONFIG_PATH, next_open_hour


def test_rebook_from_history_uses_the_same_seat_and_current_booking_rules():
    config = dotenv_values(CONFIG_PATH)
    origin = os.getenv("TEST_D_ORIGIN") or f"http://127.0.0.1:{config.get('D_PORT') or 8000}"
    reservations = f"{origin}/api/v1/reservations"
    original_start = next_open_hour()
    new_start = original_start + timedelta(hours=1)
    slot = {
        "starts_at": original_start.isoformat(),
        "ends_at": new_start.isoformat(),
    }

    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        page = browser.new_page()
        page.goto(origin)
        page.get_by_label("Login number").fill("DEMO-TEACHER-001")
        page.get_by_label("Password", exact=True).fill(config["D_SEED_PASSWORD"])
        page.get_by_role("button", name="Log in", exact=True).click()
        expect(page.get_by_role("heading", name="Room catalogue")).to_be_visible()

        csrf = page.request.get(f"{origin}/api/v1/auth/csrf").json()["csrf_token"]
        headers = {"Origin": origin, "X-CSRF-Token": csrf}
        seats = page.request.get(
            f"{reservations}/availability", params={**slot, "room_id": "room-demo-101"}
        )
        assert seats.ok, seats.text()
        seat = next(item["id"] for item in seats.json()["seats"] if item["reservable"])
        initial = page.request.post(
            f"{reservations}/bookings", headers=headers, data={**slot, "seat_id": seat}
        )
        assert initial.status == 201, initial.text()
        original_id = initial.json()["id"]
        new_id = None
        try:
            page.goto(f"{origin}/bookings")
            page.get_by_role("button", name=f"Rebook {original_id}").click()
            dialog = page.get_by_role("dialog", name="Rebook seat")
            expect(dialog).to_contain_text(seat)
            starts = dialog.get_by_label("New start (Shanghai time)")
            starts.fill(original_start.strftime("%Y-%m-%dT%H:%M"))
            submit = dialog.get_by_role("button", name="Rebook seat", exact=True)
            submit.click()
            expect(dialog.get_by_role("alert")).to_have_text(
                "You already have a booking during that time."
            )

            starts.fill(new_start.strftime("%Y-%m-%dT%H:%M"))
            with page.expect_response(
                f"{reservations}/bookings/{original_id}/rebook"
            ) as confirmation:
                submit.click()
            response = confirmation.value
            assert response.status == 201, response.text()
            booked = response.json()
            new_id = booked["id"]
            assert booked["seat_id"] == seat
            assert new_id != original_id
            expect(dialog).to_be_hidden()
            expect(page.locator("#notice")).to_contain_text(new_id)
            expect(page.locator("#bookings")).to_contain_text(new_id)
        finally:
            headers["X-CSRF-Token"] = page.request.get(f"{origin}/api/v1/auth/csrf").json()[
                "csrf_token"
            ]
            for booking_id in (new_id, original_id):
                if booking_id is not None:
                    cancelled = page.request.post(
                        f"{reservations}/bookings/{booking_id}/cancel",
                        headers={**headers, "Content-Type": "application/json"},
                        data="{}",
                    )
                    assert cancelled.status == 200, cancelled.text()
            browser.close()
