"""Seat booking page confirmation dialogs (EIE-76 review).

Booking, cancelling and checking out each ask first. Going back (button or Escape) must send
nothing to M1, and confirming must send exactly the intended request. The page is served by a
real D; Playwright stands in for M1's answers so the checked-in booking does not depend on the
time of day. The real M1 is covered by the live tests in Project/tests/.
"""

import json
from urllib.parse import parse_qs, urlparse

from playwright.sync_api import expect, sync_playwright
from test_browser import running_service  # noqa: F401  (fixture)

NOW = "2026-11-03T07:00:00+08:00"  # Tuesday; the demo rooms open 08:00-22:00 on weekdays
SEAT = "seat-demo-101-01"


def booking(id, status, starts, ends, checked_in_at=None):
    return {
        "id": id,
        "seat_id": SEAT,
        "room_id": "room-demo-101",
        "starts_at": starts,
        "ends_at": ends,
        "status": status,
        "created_at": "2026-11-02T20:00:00+08:00",
        "checked_in_at": checked_in_at,
        "ended_at": None,
        "cancelled_at": None,
        "cancel_reason": None,
        "cancelled_by_source_module": None,
        "cancelled_by_source_record_id": None,
    }


UPCOMING = booking("bk-up", "upcoming", "2026-11-03T10:00:00+08:00", "2026-11-03T12:00:00+08:00")
CHECKED_IN = booking(
    "bk-in",
    "checked_in",
    "2026-11-03T06:00:00+08:00",
    "2026-11-03T08:00:00+08:00",
    "2026-11-03T06:02:00+08:00",
)
STANDING = {
    "violations_in_window": 0,
    "ban": None,
    "allowance": {
        "used_minutes": 60,
        "upcoming_minutes": 180,
        "busiest_minutes": 240,
        "limit_minutes": 480,
        "window_hours": 24,
    },
}


def stand_in_m1(page):
    """Answer the page's M1 calls; return the list of POSTs it sends."""
    posts = []

    def answer(route):
        request = route.request
        url = urlparse(request.url)
        path = url.path.removeprefix("/api/v1/reservations")
        if request.method == "POST":
            posts.append((path, json.loads(request.post_data or "{}")))
            if path == "/bookings":
                sent = json.loads(request.post_data)
                body = booking("bk-new", "upcoming", sent["starts_at"], sent["ends_at"])
                return route.fulfill(status=201, json=body)
            return route.fulfill(json={**UPCOMING, "status": "cancelled"})
        if path == "/bookings":
            status = parse_qs(url.query).get("status", [""])[0]
            items = {"upcoming": [UPCOMING], "checked_in": [CHECKED_IN]}.get(
                status, [CHECKED_IN, UPCOMING]
            )
            listing = {"items": items, "total": len(items), "limit": 10, "offset": 0}
            return route.fulfill(json=listing)
        if path == "/me/standing":
            return route.fulfill(json=STANDING)
        if path == "/availability":
            query = parse_qs(url.query)
            seat = {
                "id": SEAT,
                "number": "01",
                "outlet_type": "none",
                "reservable": True,
                "reasons": [],
            }
            return route.fulfill(
                json={
                    "room_id": query["room_id"][0],
                    "starts_at": query["starts_at"][0],
                    "ends_at": query["ends_at"][0],
                    "seats": [seat],
                }
            )
        return route.fulfill(status=404, json={"error": {"code": "NOT_FOUND", "message": "-"}})

    page.route("**/api/v1/reservations/**", answer)
    return posts


def test_going_back_sends_nothing_and_confirming_sends_the_action(running_service):  # noqa: F811
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        page = browser.new_page()
        page.clock.set_fixed_time(NOW)
        posts = stand_in_m1(page)
        page.goto(running_service)
        page.get_by_label("Login number").fill("DEMO-STUDENT-001")
        page.get_by_label("Password", exact=True).fill("Synthetic-test-password-123!")
        page.get_by_role("button", name="Log in", exact=True).click()
        expect(page.get_by_role("heading", name="Room catalogue")).to_be_visible()
        page.goto(f"{running_service}/bookings")
        expect(page.locator("#allowance-text")).to_contain_text("Busiest 24 hours: 4 h of 8 h")
        dialog = page.locator("#confirm-dialog")

        # Booking: Back, then Escape, send nothing; confirming books.
        page.locator("#room").select_option("room-demo-101")
        page.get_by_role("button", name="Find seats").click()
        book = page.get_by_role("button", name="Book Seat 01")
        book.click()
        expect(dialog).to_be_visible()
        expect(dialog).to_contain_text("your busiest 24 hours hold 4 h")
        dialog.get_by_role("button", name="Back", exact=True).click()
        expect(dialog).to_be_hidden()
        book.click()
        page.keyboard.press("Escape")
        expect(dialog).to_be_hidden()
        assert posts == []
        book.click()
        dialog.get_by_role("button", name="Confirm booking", exact=True).click()
        expect(page.locator("#notice")).to_contain_text("bk-new")
        assert [path for path, _ in posts] == ["/bookings"]
        assert posts[0][1]["seat_id"] == SEAT

        # Cancelling: "Keep booking" and Escape send nothing; confirming cancels.
        posts.clear()
        cancel = page.get_by_role("button", name="Cancel booking bk-up")
        cancel.click()
        dialog.get_by_role("button", name="Keep booking", exact=True).click()
        expect(dialog).to_be_hidden()
        cancel.click()
        page.keyboard.press("Escape")
        expect(dialog).to_be_hidden()
        assert posts == []
        cancel.click()
        with page.expect_request("**/bookings/bk-up/cancel"):
            dialog.get_by_role("button", name="Cancel booking", exact=True).click()
        expect(dialog).to_be_hidden()
        assert posts == [("/bookings/bk-up/cancel", {})]

        # Checking out: "Stay checked in" and Escape send nothing; confirming checks out.
        posts.clear()
        checkout = page.get_by_role("button", name="Check out of booking bk-in")
        checkout.click()
        dialog.get_by_role("button", name="Stay checked in", exact=True).click()
        expect(dialog).to_be_hidden()
        checkout.click()
        page.keyboard.press("Escape")
        expect(dialog).to_be_hidden()
        assert posts == []
        checkout.click()
        with page.expect_request("**/bookings/bk-in/checkout"):
            dialog.get_by_role("button", name="Check out", exact=True).click()
        expect(dialog).to_be_hidden()
        assert posts == [("/bookings/bk-in/checkout", {})]
        browser.close()
