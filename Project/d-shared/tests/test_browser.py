import socket
import threading
import time
from datetime import timedelta

import pytest
import uvicorn
from playwright.sync_api import expect, sync_playwright
from sqlalchemy import text

from app.main import create_app
from app.settings import Settings


@pytest.fixture
def running_service(owner, database_urls, clock):
    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    origin = f"http://127.0.0.1:{sock.getsockname()[1]}"
    app = create_app(
        Settings(database_url=database_urls[1], csrf_secret="test-key-" * 8, origin=origin),
        clock=clock,
    )
    server = uvicorn.Server(uvicorn.Config(app, log_level="warning", proxy_headers=False))
    thread = threading.Thread(target=lambda: server.run(sockets=[sock]), daemon=True)
    thread.start()
    deadline = time.monotonic() + 10
    while not server.started and time.monotonic() < deadline:
        if not thread.is_alive():
            raise RuntimeError("Test server failed to start")
        time.sleep(0.01)
    assert server.started
    try:
        yield origin
    finally:
        server.should_exit = True
        thread.join(timeout=10)
        sock.close()


def test_html_login_rooms_logout_and_xss_safety(running_service, owner):
    malicious_name = '<img src=x onerror="window.injected=true">'
    with owner.begin() as connection:
        connection.execute(
            text("UPDATE d.rooms SET name=:name WHERE id='room-demo-101'"), {"name": malicious_name}
        )
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        page = browser.new_page()
        page.goto(running_service)
        page.get_by_label("Login number").fill("DEMO-STUDENT-001")
        page.get_by_label("Password", exact=True).fill("wrong")
        page.get_by_role("button", name="Log in", exact=True).click()
        expect(page.get_by_role("alert")).to_contain_text("Invalid identifier or password")
        page.get_by_label("Password", exact=True).fill("Synthetic-test-password-123!")
        page.get_by_role("button", name="Log in", exact=True).click()
        expect(page.get_by_role("heading", name="Room catalogue")).to_be_visible()
        expect(page.get_by_role("link", name="Administration")).not_to_be_visible()
        expect(page.get_by_role("table")).to_contain_text(malicious_name)
        assert page.locator("tbody img").count() == 0
        assert page.evaluate("window.injected") is None
        page.reload()
        expect(page.get_by_role("table")).to_contain_text("Study Room 201")
        session_cookie = next(c for c in page.context.cookies() if c["name"] == "campus_session")
        assert session_cookie["httpOnly"]
        assert page.evaluate("localStorage.length") == 0
        page.get_by_role("button", name="Log out").click()
        expect(page.get_by_label("Login number")).to_be_visible()
        page.reload()
        expect(page.get_by_role("table")).not_to_be_visible()
        browser.close()


def test_system_admin_manages_draft_room_seat_and_custom_role(running_service):
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        page = browser.new_page(viewport={"width": 500, "height": 950})
        page.goto(running_service + "/admin")
        expect(page.get_by_role("heading", name="Log in to continue")).to_be_visible()
        page.get_by_label("Login number").fill("DEMO-SYSTEM-ADMIN-001")
        page.get_by_label("Password", exact=True).fill("Synthetic-test-password-123!")
        page.get_by_role("button", name="Log in", exact=True).click()
        page.get_by_role("link", name="Administration").click()
        expect(page.get_by_role("heading", name="Administration")).to_be_visible()
        page.get_by_text("Register a room", exact=True).click()
        page.get_by_label("Building", exact=True).fill("Old library")
        page.get_by_label("Room number", exact=True).fill("208B")
        page.get_by_label("Room name", exact=True).fill("Archive study room")
        page.get_by_role("button", name="Register room").click()
        expect(page.get_by_role("status")).to_contain_text("Room registered")
        page.get_by_label("Seat number").fill("A-01")
        page.get_by_label("Power outlet").select_option("fixed")
        page.get_by_role("button", name="Register seat").click()
        expect(page.get_by_role("status")).to_contain_text("Seat registered")
        page.get_by_role("button", name="Activate seat", exact=True).click()
        expect(page.get_by_role("status")).to_contain_text("Seat activated.")
        page.get_by_role("button", name="Activate room", exact=True).click()
        expect(page.get_by_role("status")).to_contain_text("Room activated.")
        page.get_by_role("button", name="Deactivate room", exact=True).click()
        expect(page.get_by_role("status")).to_contain_text("Room deactivated.")
        page.get_by_label("New role ID").fill("catalogue-helper")
        page.get_by_label("View the room catalogue").check()
        page.get_by_role("button", name="Create role").click()
        expect(page.get_by_role("status")).to_contain_text("Role created")
        expect(page.get_by_role("combobox", name="Custom role", exact=True)).to_have_value(
            "catalogue-helper"
        )
        browser.close()


def test_html_expiry_removes_room_data_and_requests_login(running_service, clock):
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        page = browser.new_page()
        page.goto(running_service)
        page.get_by_label("Login number").fill("DEMO-STUDENT-001")
        page.get_by_label("Password", exact=True).fill("Synthetic-test-password-123!")
        page.get_by_role("button", name="Log in", exact=True).click()
        expect(page.get_by_role("table")).to_contain_text("Study Room 101")
        clock.now += timedelta(days=7)
        page.get_by_role("button", name="Refresh rooms").click()
        expect(page.get_by_label("Login number")).to_be_visible()
        expect(page.get_by_role("alert")).to_contain_text("Your session ended")
        assert page.locator("tbody tr").count() == 0
        browser.close()


def test_html_temporary_password_change_requires_fresh_login(running_service, owner):
    with owner.begin() as connection:
        connection.execute(
            text("UPDATE d.users SET password_change_required=true WHERE id='user-student'")
        )
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        page = browser.new_page()
        page.goto(running_service)
        page.get_by_label("Login number").fill("DEMO-STUDENT-001")
        page.get_by_label("Password", exact=True).fill("Synthetic-test-password-123!")
        page.get_by_role("button", name="Log in", exact=True).click()
        expect(page.get_by_role("heading", name="Change your temporary password")).to_be_visible()
        expect(page.get_by_role("table")).not_to_be_visible()
        page.reload()
        page.get_by_label("Current password").fill("Synthetic-test-password-123!")
        page.get_by_label("New password").fill("Synthetic-replacement-456!")
        csrf_requests = []
        page.route("**/api/v1/auth/csrf", lambda route: csrf_requests.append(route))
        with page.expect_request("**/api/v1/auth/csrf"):
            page.get_by_role("button", name="Change password").click()
        try:
            expect(page.get_by_label("Login number")).not_to_be_visible()
        finally:
            csrf_requests[0].continue_()
        expect(page.locator("#notice")).to_contain_text("Password changed")
        expect(page.get_by_label("Login number")).to_be_editable()
        page.get_by_label("Password", exact=True).fill("Synthetic-replacement-456!")
        page.get_by_role("button", name="Log in", exact=True).click()
        expect(page.get_by_role("table")).to_contain_text("Study Room 101")
        browser.close()
