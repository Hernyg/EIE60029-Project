"""Live check that the seat booking page and search keep to the 72-hour window (EIE-85)."""

import os
from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

import pytest
from dotenv import dotenv_values
from playwright.sync_api import expect, sync_playwright
from test_d_m1 import CONFIG_PATH

SHANGHAI = ZoneInfo("Asia/Shanghai")
WINDOW = timedelta(hours=72)


@pytest.mark.parametrize("login", ["DEMO-STUDENT-001", "DEMO-TA-001", "DEMO-TEACHER-001"])
def test_start_times_beyond_72_hours_are_not_offered_or_reservable(login):
    config = dotenv_values(CONFIG_PATH)
    origin = os.getenv("TEST_D_ORIGIN") or f"http://127.0.0.1:{config.get('D_PORT') or 8000}"

    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        page = browser.new_page()
        page.goto(origin)
        page.get_by_label("Login number").fill(login)
        page.get_by_label("Password", exact=True).fill(config["D_SEED_PASSWORD"])
        page.get_by_role("button", name="Log in", exact=True).click()
        expect(page.get_by_role("heading", name="Room catalogue")).to_be_visible()

        page.goto(f"{origin}/bookings")
        page.locator("#room").select_option("room-demo-101")
        offered = []
        for day in page.locator("#day option").evaluate_all("(os) => os.map((o) => o.value)"):
            page.locator("#day").select_option(day)
            for value in page.locator("#start option:not([disabled])").evaluate_all(
                "(os) => os.map((o) => o.value)"
            ):
                local = datetime.fromisoformat(day).replace(tzinfo=SHANGHAI)
                offered.append(local + timedelta(minutes=int(value)))
        latest = datetime.now(UTC) + WINDOW + timedelta(minutes=1)  # slack for page load
        assert offered, "no start times offered at all"
        assert max(offered) <= latest, f"offered {max(offered)} past the window"

        beyond = datetime.now(UTC) + WINDOW + timedelta(minutes=15)
        beyond = beyond.replace(minute=beyond.minute - beyond.minute % 15, second=0, microsecond=0)
        beyond += timedelta(minutes=15)
        seats = page.request.get(
            f"{origin}/api/v1/reservations/availability",
            params={
                "room_id": "room-demo-101",
                "starts_at": beyond.isoformat(),
                "ends_at": (beyond + timedelta(hours=1)).isoformat(),
            },
        )
        assert seats.ok, seats.text()
        listed = seats.json()["seats"]
        for seat in listed:
            assert not seat["reservable"]
            assert {"source": "OUTSIDE_BOOKING_WINDOW"} in seat["reasons"]

        # Backend enforcement: a direct booking request past the window is refused too.
        csrf = page.request.get(f"{origin}/api/v1/auth/csrf").json()["csrf_token"]
        refused = page.request.post(
            f"{origin}/api/v1/reservations/bookings",
            headers={"Origin": origin, "X-CSRF-Token": csrf},
            data={
                "seat_id": listed[0]["id"],
                "starts_at": beyond.isoformat(),
                "ends_at": (beyond + timedelta(hours=1)).isoformat(),
            },
        )
        assert refused.status == 422, refused.text()
        assert refused.json()["error"]["code"] == "OUTSIDE_BOOKING_WINDOW"
        browser.close()
