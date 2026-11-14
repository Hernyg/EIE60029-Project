"""Live browser check of the repair screens against the local Compose stack (synthetic data).

Run from Project/d-shared/ after `docker compose up --build -d --wait`:
    uv run --locked pytest -q ../tests/test_repairs_ui.py
"""

import os
from pathlib import Path
from uuid import uuid4

from dotenv import dotenv_values
from playwright.sync_api import expect, sync_playwright

CONFIG_PATH = Path(__file__).resolve().parents[1] / ".env"


def log_in(page, origin, identifier, password):
    page.goto(origin)
    page.get_by_label("Login number").fill(identifier)
    page.get_by_label("Password", exact=True).fill(password)
    page.get_by_role("button", name="Log in", exact=True).click()
    expect(page.get_by_role("heading", name="Room catalogue")).to_be_visible()
    page.goto(f"{origin}/repairs")


def test_dispatcher_reports_and_assigns_then_technician_sees_ticket():
    config = dotenv_values(CONFIG_PATH)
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
        dispatcher.locator("#dispatch-technician").fill("user-technician")
        dispatcher.get_by_role("button", name="Assign technician").click()
        expect(dispatcher.locator("#notice")).to_contain_text("assigned to user-technician")
        expect(dispatcher.locator("#detail")).to_contain_text("Assigned")
        assert dispatcher.evaluate("localStorage.length") == 0
        dispatcher.get_by_role("button", name="Log out").click()
        expect(dispatcher.get_by_label("Login number")).to_be_visible()

        technician = browser.new_context().new_page()
        log_in(technician, origin, "DEMO-TECHNICIAN-001", password)
        expect(technician.locator("#list-title")).to_have_text("Assigned to me")
        expect(technician.locator("#report-panel")).to_be_hidden()
        expect(technician.locator("#tickets")).to_contain_text(problem)
        technician.get_by_role("row", name=problem).get_by_role("button", name="View").click()
        expect(technician.locator("#detail")).to_contain_text("Assigned")
        expect(technician.locator("#dispatch-form")).to_be_hidden()
        browser.close()
