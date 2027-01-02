"""Exercise the real booking form with a synthetic banned student (EIE-73)."""

from pathlib import Path
from urllib.parse import urlsplit

from playwright.sync_api import expect, sync_playwright

APP = Path(__file__).resolve().parents[1] / "d-shared" / "app"


def test_ban_survives_room_and_day_changes():
    hours = {
        day: [{"opens": "08:00", "closes": "22:00"}]
        for day in "monday tuesday wednesday thursday friday saturday sunday".split()
    }
    rooms = [
        {"id": room, "name": room, "booking_modes": ["seat"], "opening_hours": hours}
        for room in ("A", "B")
    ]
    responses = {
        "/api/v1/auth/csrf": {"csrf_token": "synthetic"},
        "/api/v1/auth/me": {"identifier": "student", "roles": ["student"], "permissions": []},
        "/api/v1/rooms": {"items": rooms},
        "/api/v1/reservations/bookings": {"items": [], "total": 0},
        "/api/v1/reservations/me/standing": {
            "ban": {"ends_at": "2035-01-01T12:00:00Z", "marks_in_window": 3}
        },
    }

    def respond(route):
        path = urlsplit(route.request.url).path
        if path in responses:
            route.fulfill(json=responses[path])
        elif path in ("/bookings.html", "/static/bookings.js", "/static/style.css"):
            route.fulfill(path=APP / path.lstrip("/"))
        else:
            route.abort()

    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        page = browser.new_page()
        page.route("**/*", respond)
        page.goto("https://campus.test/bookings.html")
        expect(page.locator("#standing")).to_contain_text("no-shows")
        for selector in ("#day", "#room"):
            page.locator(selector).select_option(index=1)
            expect(page.locator("#start")).to_be_enabled()
            expect(page.locator("#search")).to_be_disabled(timeout=1000)
        browser.close()
