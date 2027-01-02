"""D's browser bridge reveals room labels only after M3 authorizes tickets."""

import socket
import threading
import time

import pytest
import uvicorn
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from fastapi.testclient import TestClient
from playwright.sync_api import expect, sync_playwright
from sqlalchemy import text
from sqlalchemy.engine import Connection
from sqlalchemy.exc import OperationalError

from app.main import create_app
from app.settings import Settings

ORIGIN = "http://testserver"
PASSWORD = "Synthetic-test-password-123!"
TICKET = {
    "id": "ticket-201",
    "room_id": "room-demo-201",
    "status": "assigned",
    "description": "Synthetic light repair",
    "requester_id": "user-student",
    "technician_id": "user-technician",
    "created_at": "2026-12-27T09:00:00+08:00",
    "rating": None,
}


@pytest.fixture
def fake_m3():
    calls = []
    app = FastAPI()

    @app.api_route("/api/v1/{path:path}", methods=["GET", "POST"])
    async def route(path: str, request: Request):
        calls.append((request.method, path))
        if path == "tickets":
            return {"items": [TICKET], "total": 1, "limit": 20, "offset": 0}
        if path == "tickets/ticket-201":
            return TICKET
        if path == "tickets/missing-room":
            return {**TICKET, "id": "missing-room", "room_id": "room-deleted"}
        if path == "tickets/unrelated":
            return JSONResponse(
                {"error": {"code": "TICKET_NOT_FOUND", "message": "Ticket not found."}},
                status_code=404,
            )
        if path == "tickets/failure":
            return JSONResponse(
                {"error": {"code": "PERMISSION_DENIED", "message": "Denied."}},
                status_code=403,
            )
        return {"ok": True}

    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    server = uvicorn.Server(uvicorn.Config(app, log_level="warning"))
    thread = threading.Thread(target=lambda: server.run(sockets=[sock]), daemon=True)
    thread.start()
    deadline = time.monotonic() + 10
    while not server.started and time.monotonic() < deadline:
        time.sleep(0.01)
    assert server.started
    try:
        yield f"http://127.0.0.1:{sock.getsockname()[1]}", calls
    finally:
        server.should_exit = True
        thread.join(timeout=10)
        sock.close()


def browser(database_urls, clock, base_url):
    return TestClient(
        create_app(
            Settings(
                database_url=database_urls[1],
                csrf_secret="test-key-" * 8,
                origin=ORIGIN,
                m3_base_url=base_url,
            ),
            clock=clock,
        )
    )


def login(client, identifier):
    csrf = client.get("/api/v1/auth/csrf").json()["csrf_token"]
    response = client.post(
        "/api/v1/auth/login",
        headers={"Origin": ORIGIN, "X-CSRF-Token": csrf},
        json={"identifier": identifier, "password": PASSWORD},
    )
    assert response.status_code == 200, response.text
    return {"Origin": ORIGIN, "X-CSRF-Token": csrf}


@pytest.mark.parametrize(
    "identifier",
    ["DEMO-TECHNICIAN-001", "DEMO-ADMIN-001", "DEMO-DISPATCHER-001"],
)
def test_authorized_list_and_detail_have_minimal_room_labels(
    owner, database_urls, clock, fake_m3, identifier
):
    with browser(database_urls, clock, fake_m3[0]) as client:
        login(client, identifier)
        listing = client.get("/api/v1/repairs/tickets")
        assert listing.status_code == 200, listing.text
        assert (listing.json()["total"], listing.json()["limit"], listing.json()["offset"]) == (
            1,
            20,
            0,
        )
        detail = client.get("/api/v1/repairs/tickets/ticket-201")
        assert detail.status_code == 200, detail.text
        for ticket in (listing.json()["items"][0], detail.json()):
            assert ticket["room"] == {"name": "Study Room 201", "building": "Demo Building A"}
            assert ticket["room_id"] == "room-demo-201"


def test_technician_cannot_browse_catalogue_or_unrelated_ticket(
    owner, database_urls, clock, fake_m3, monkeypatch
):
    with browser(database_urls, clock, fake_m3[0]) as client:
        login(client, "DEMO-TECHNICIAN-001")
        original = Connection.execute
        room_reads = []

        def watch_room_lookup(self, statement, *args, **kwargs):
            if "SELECT id, name, building FROM d.rooms" in str(statement):
                room_reads.append(str(statement))
            return original(self, statement, *args, **kwargs)

        monkeypatch.setattr(Connection, "execute", watch_room_lookup)
        assert client.get("/api/v1/rooms").status_code == 403
        denied = client.get("/api/v1/repairs/tickets/unrelated")
        assert denied.status_code == 404
        assert "room" not in denied.json()
        forbidden = client.get("/api/v1/repairs/tickets/failure")
        assert forbidden.status_code == 403
        assert "room" not in forbidden.json()
        assert room_reads == []


def test_inactive_room_is_identifiable_and_missing_room_fails_closed(
    owner, database_urls, clock, fake_m3
):
    with owner.begin() as conn:
        conn.execute(text("UPDATE d.rooms SET active=false WHERE id='room-demo-201'"))
    with browser(database_urls, clock, fake_m3[0]) as client:
        login(client, "DEMO-TECHNICIAN-001")
        detail = client.get("/api/v1/repairs/tickets/ticket-201")
        assert detail.status_code == 200, detail.text
        assert detail.json()["room"]["name"] == ("Study Room 201")
        response = client.get("/api/v1/repairs/tickets/missing-room")
        assert response.status_code == 503
        assert response.json()["error"]["code"] == "ROOM_METADATA_UNAVAILABLE"


def test_repair_post_keeps_its_response_and_does_not_lookup_room(
    owner, database_urls, clock, fake_m3, monkeypatch
):
    with browser(database_urls, clock, fake_m3[0]) as client:
        headers = login(client, "DEMO-TECHNICIAN-001")
        original = Connection.execute
        room_reads = []

        def watch_room_lookup(self, statement, *args, **kwargs):
            if "SELECT id, name, building FROM d.rooms" in str(statement):
                room_reads.append(str(statement))
            return original(self, statement, *args, **kwargs)

        monkeypatch.setattr(Connection, "execute", watch_room_lookup)
        fake_m3[1].clear()
        response = client.post(
            "/api/v1/repairs/tickets/ticket-201/complete", headers=headers, json={"note": "done"}
        )
        assert response.status_code == 200
        assert response.json() == {"ok": True}
        assert fake_m3[1] == [("POST", "tickets/ticket-201/complete")]
        assert room_reads == []


def test_room_metadata_database_failure_returns_503(
    owner, database_urls, clock, fake_m3, monkeypatch
):
    original = Connection.execute

    def fail_room_lookup(self, statement, *args, **kwargs):
        if "SELECT id, name, building FROM d.rooms" in str(statement):
            raise OperationalError("room lookup", {}, Exception("synthetic database outage"))
        return original(self, statement, *args, **kwargs)

    with browser(database_urls, clock, fake_m3[0]) as client:
        login(client, "DEMO-TECHNICIAN-001")
        monkeypatch.setattr(Connection, "execute", fail_room_lookup)
        response = client.get("/api/v1/repairs/tickets/ticket-201")
        assert response.status_code == 503
        assert response.json()["error"]["code"] == "SERVICE_UNAVAILABLE"


def test_technician_browser_shows_room_in_list_and_detail(owner, database_urls, clock, fake_m3):
    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    origin = f"http://127.0.0.1:{sock.getsockname()[1]}"
    app = create_app(
        Settings(
            database_url=database_urls[1],
            csrf_secret="test-key-" * 8,
            origin=origin,
            m3_base_url=fake_m3[0],
        ),
        clock=clock,
    )
    server = uvicorn.Server(uvicorn.Config(app, log_level="warning"))
    thread = threading.Thread(target=lambda: server.run(sockets=[sock]), daemon=True)
    thread.start()
    deadline = time.monotonic() + 10
    while not server.started and time.monotonic() < deadline:
        time.sleep(0.01)
    assert server.started
    try:
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch()
            page = browser.new_page()
            page.goto(origin)
            page.get_by_label("Login number").fill("DEMO-TECHNICIAN-001")
            page.get_by_label("Password", exact=True).fill(PASSWORD)
            page.get_by_role("button", name="Log in", exact=True).click()
            expect(page.get_by_role("heading", name="Room catalogue")).to_be_visible()
            room_requests = []

            def record_room_request(request):
                if request.method == "GET" and request.url.split("?", 1)[0] == (
                    origin + "/api/v1/rooms"
                ):
                    room_requests.append(request.url)

            page.on("request", record_room_request)
            page.goto(origin + "/repairs")
            expect(page.locator("#list-title")).to_have_text("Assigned to me")
            expect(page.locator("#tickets")).to_contain_text("Study Room 201 (Demo Building A)")
            page.get_by_role("button", name="View ticket ticket-201").click()
            expect(page.locator("#detail")).to_contain_text("Study Room 201 (Demo Building A)")
            assert room_requests == []
            browser.close()
    finally:
        server.should_exit = True
        thread.join(timeout=10)
        sock.close()
