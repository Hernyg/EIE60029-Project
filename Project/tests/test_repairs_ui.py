"""Live browser check of the repair screens against the local Compose stack (synthetic data).

Run from Project/d-shared/ after `docker compose up --build -d --wait`:
    uv run --locked pytest -q ../tests/test_repairs_ui.py
"""

import os
from contextlib import ExitStack
from datetime import UTC, datetime, timedelta
from pathlib import Path
from uuid import uuid4

import httpx2 as httpx
from playwright.sync_api import expect, sync_playwright
from test_d_m3 import load_config
from test_m3_m1 import ROOM, next_slot

CONFIG_PATH = Path(__file__).resolve().parents[1] / ".env"


def log_in(page, origin, identifier, password):
    page.goto(origin)
    page.get_by_label("Login number").fill(identifier)
    page.get_by_label("Password", exact=True).fill(password)
    page.get_by_role("button", name="Log in", exact=True).click()
    if identifier == "DEMO-TECHNICIAN-001":
        expect(page).to_have_url(f"{origin}/repairs")
        expect(page.get_by_role("heading", name="Repair tickets")).to_be_visible()
        for label in ("Rooms", "Seat bookings"):
            expect(page.get_by_role("link", name=label, exact=True)).to_be_hidden()
        assert page.request.get(f"{origin}/api/v1/rooms").status == 403
        return
    expect(page.get_by_role("heading", name="Room catalogue")).to_be_visible()
    page.goto(f"{origin}/repairs")


def test_ticket_details_close_manually_and_when_status_filter_excludes_ticket():
    config = load_config()
    origin = f"http://127.0.0.1:{config.get('D_PORT') or 8000}"
    problem = f"Synthetic detail dismissal check {uuid4()}"
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        page = browser.new_page()
        log_in(page, origin, "DEMO-DISPATCHER-001", config["D_SEED_PASSWORD"])
        page.locator("#report-room").select_option("room-demo-101")
        page.locator("#report-description").fill(problem)
        page.get_by_role("button", name="Submit report").click()

        panel = page.locator("#detail-panel")
        view = page.get_by_role("row", name=problem).get_by_role("button", name="View")
        status = page.get_by_label("Filter by status")
        expect(panel).to_contain_text(problem)
        panel.get_by_role("button", name="Close ticket details").click()
        expect(panel).to_be_hidden()
        expect(view).to_be_focused()

        status.select_option("submitted")
        view.click()
        expect(panel).to_contain_text(problem)
        status.select_option("assigned")
        expect(view).to_have_count(0)
        expect(panel).to_be_hidden()

        status.select_option("submitted")
        view.click()
        page.get_by_label("Technician", exact=True).select_option(label="DEMO-TECHNICIAN-001")
        page.get_by_role("button", name="Assign technician").click()
        expect(page.locator("#notice")).to_contain_text("assigned to user-technician")
        expect(panel).to_be_hidden()
        status.select_option("assigned")
        view.click()
        expect(panel).to_contain_text("Assigned")
        browser.close()


def test_dispatcher_reports_and_assigns_then_technician_sees_ticket():
    config = load_config()
    origin = os.getenv("TEST_D_ORIGIN") or f"http://127.0.0.1:{config.get('D_PORT') or 8000}"
    password = config["D_SEED_PASSWORD"]
    problem = f"Synthetic UI check {uuid4()}"
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()

        dispatcher = browser.new_context().new_page()
        log_in(dispatcher, origin, "DEMO-DISPATCHER-001", password)
        expect(dispatcher.get_by_role("heading", name="Repair tickets")).to_be_visible()
        expect(dispatcher.locator("#list-title")).to_have_text("All tickets")
        dispatcher.locator("#report-room").select_option("room-demo-101")
        dispatcher.locator("#report-description").fill(problem)
        dispatcher.get_by_role("button", name="Submit report").click()
        expect(dispatcher.locator("#notice")).to_contain_text("Fault reported as ticket")
        expect(dispatcher.locator("#detail")).to_contain_text(problem)
        expect(dispatcher.locator("#detail")).to_contain_text("Submitted")
        dispatcher.get_by_label("Technician", exact=True).select_option(label="DEMO-TECHNICIAN-001")
        dispatcher.get_by_role("button", name="Assign technician").click()
        expect(dispatcher.locator("#notice")).to_contain_text("assigned to user-technician")
        expect(dispatcher.locator("#detail")).to_contain_text("Assigned")
        assert dispatcher.evaluate("localStorage.length") == 0

        technician = browser.new_context().new_page()
        log_in(technician, origin, "DEMO-TECHNICIAN-001", password)
        expect(technician.locator("#list-title")).to_have_text("Assigned to me")
        expect(technician.locator("#report-panel")).to_be_hidden()
        expect(technician.locator("#tickets")).to_contain_text(problem)
        technician.get_by_role("row", name=problem).get_by_role("button", name="View").click()
        expect(technician.locator("#detail")).to_contain_text("Assigned")
        expect(technician.locator("#dispatch-form")).to_be_hidden()
        expected = (datetime.now(UTC) + timedelta(hours=3, minutes=480)).strftime("%Y-%m-%dT%H:%M")
        technician.get_by_label("Expected completion (Shanghai time)").fill(expected)
        technician.get_by_role("button", name="Start repair", exact=True).click()
        expect(technician.locator("#detail")).to_contain_text("In repair")
        technician.get_by_label("Completion note").fill("Synthetic repair complete")
        technician.get_by_role("button", name="Mark repair complete").click()
        expect(technician.locator("#detail")).to_contain_text("Awaiting acceptance")

        dispatcher.goto(f"{origin}/repairs")
        dispatcher.get_by_role("row", name=problem).get_by_role("button", name="View").click()
        dispatcher.get_by_label("Reason for rejection").fill("Synthetic fault persists")
        dispatcher.get_by_role("button", name="Reject completion").click()
        expect(dispatcher.locator("#detail")).to_contain_text("In repair")
        technician.get_by_role("row", name=problem).get_by_role("button", name="View").click()
        technician.get_by_label("Completion note").fill("Synthetic repair verified")
        technician.get_by_role("button", name="Mark repair complete").click()
        expect(technician.locator("#detail")).to_contain_text("Awaiting acceptance")
        dispatcher.get_by_role("row", name=problem).get_by_role("button", name="View").click()
        dispatcher.get_by_role("button", name="Accept repair").click()
        expect(dispatcher.locator("#detail")).to_contain_text("Closed")
        dispatcher.get_by_label("Rating (1–5)").select_option("5")
        dispatcher.get_by_label("Rating comment").fill("Synthetic evaluation")
        dispatcher.get_by_role("button", name="Submit rating").click()
        expect(dispatcher.locator("#detail")).to_contain_text("Synthetic evaluation")
        expect(dispatcher.locator("#rating-form")).to_be_hidden()
        dispatcher.get_by_label("Follow-up problem").fill("Synthetic follow-up issue")
        dispatcher.get_by_role("button", name="Report follow-up").click()
        expect(dispatcher.locator("#detail")).to_contain_text("Synthetic follow-up issue")
        dispatcher.get_by_label("Cancellation reason").fill("Synthetic cleanup")
        dispatcher.get_by_role("button", name="Cancel ticket").click()
        expect(dispatcher.locator("#detail")).to_contain_text("Cancelled")
        dispatcher.get_by_role("button", name="Log out").click()
        expect(dispatcher.get_by_label("Login number")).to_be_visible()
        browser.close()


def test_changed_booking_conflicts_require_a_fresh_browser_confirmation():
    config = load_config()
    origin = f"http://127.0.0.1:{config.get('D_PORT') or 8000}"
    password = config["D_SEED_PASSWORD"]
    problem = f"Synthetic conflict UI check {uuid4()}"
    with httpx.Client() as http, ExitStack() as cleanup:
        login = http.post(
            f"{origin}/api/v1/auth/login",
            json={
                "identifier": "DEMO-STUDENT-001",
                "password": password,
                "transport": "bearer",
            },
        )
        assert login.status_code == 200
        student = {"Authorization": f"Bearer {login.json()['access_token']}"}
        m1 = f"http://127.0.0.1:{config.get('M1_PORT') or 8001}/api/v1"
        starts = next_slot(datetime.now(UTC))

        def book(seat, hours=0):
            response = http.post(
                f"{m1}/bookings",
                headers=student,
                json={
                    "seat_id": seat,
                    "starts_at": (starts + timedelta(hours=hours)).isoformat(),
                    "ends_at": (starts + timedelta(hours=hours + 1)).isoformat(),
                },
            )
            assert response.status_code == 201, response.text
            booking = response.json()["id"]
            cleanup.callback(http.post, f"{m1}/bookings/{booking}/cancel", headers=student)
            return booking

        first = book("seat-demo-201-01")
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch()
            dispatcher = browser.new_context().new_page()
            log_in(dispatcher, origin, "DEMO-DISPATCHER-001", password)
            dispatcher.locator("#report-room").select_option(ROOM)
            dispatcher.locator("#report-description").fill(problem)
            dispatcher.locator("#report-requester").fill("user-student")
            dispatcher.get_by_role("button", name="Submit report").click()
            expect(dispatcher.locator("#detail")).to_contain_text(problem)
            dispatcher.get_by_label("Technician", exact=True).select_option(
                label="DEMO-TECHNICIAN-001"
            )
            dispatcher.get_by_role("button", name="Assign technician").click()
            expect(dispatcher.locator("#detail")).to_contain_text("Assigned")
            technician = browser.new_context().new_page()
            log_in(technician, origin, "DEMO-TECHNICIAN-001", password)
            technician.get_by_role("row", name=problem).get_by_role("button", name="View").click()
            expected = (datetime.now(UTC) + timedelta(hours=11)).strftime("%Y-%m-%dT%H:%M")
            technician.get_by_label("Expected completion (Shanghai time)").fill(expected)
            technician.get_by_role("button", name="Start repair", exact=True).click()
            expect(technician.locator("#conflict-bookings")).to_contain_text(first)
            expect(technician.locator("#detail")).to_contain_text("Assigned")
            technician.get_by_role("button", name="Start repair", exact=True).click()
            expect(technician.locator("#error")).to_contain_text("Confirm cancellation")
            assert (
                http.get(f"{m1}/bookings/{first}", headers=student).json()["status"] == "upcoming"
            )
            second = book("seat-demo-201-02", hours=1)
            technician.locator("#confirm-cancellations").check()
            technician.get_by_role("button", name="Start repair", exact=True).click()
            expect(technician.locator("#conflict-bookings")).to_contain_text(second)
            expect(technician.locator("#confirm-cancellations")).not_to_be_checked()
            expect(technician.locator("#detail")).to_contain_text("Assigned")
            technician.locator("#confirm-cancellations").check()
            technician.get_by_role("button", name="Start repair", exact=True).click()
            expect(technician.locator("#detail")).to_contain_text("In repair")
            expect(technician.locator("#acceptance-actions")).to_be_hidden()
            for booking in [first, second]:
                assert (
                    http.get(f"{m1}/bookings/{booking}", headers=student).json()["status"]
                    == "cancelled"
                )
            technician.get_by_label("Completion note").fill("Synthetic conflict repair complete")
            technician.get_by_role("button", name="Mark repair complete").click()
            expect(technician.locator("#detail")).to_contain_text("Awaiting acceptance")
            requester = browser.new_context().new_page()
            log_in(requester, origin, "DEMO-STUDENT-001", password)
            requester.get_by_role("row", name=problem).get_by_role("button", name="View").click()
            requester.get_by_role("button", name="Accept repair").click()
            expect(requester.locator("#detail")).to_contain_text("Closed")
            browser.close()


def test_technician_lands_on_assigned_repairs():
    config = load_config()
    origin = f"http://127.0.0.1:{config.get('D_PORT') or 8000}"
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        page = browser.new_page(viewport={"width": 1920, "height": 1080})
        log_in(page, origin, "DEMO-TECHNICIAN-001", config["D_SEED_PASSWORD"])
        expect(page.locator("#list-title")).to_have_text("Assigned to me")
        browser.close()
