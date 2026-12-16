"""Browser seat-booking page and its same-origin relay to M1 (EIE-66).

A small stand-in M1 runs on a real socket so the relay's HTTP call is exercised; the real
M1 is covered by the live test in Project/tests/test_d_m1.py.
"""

import socket
import threading
import time

import pytest
import uvicorn
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from fastapi.testclient import TestClient

from app.main import create_app
from app.settings import Settings

PASSWORD = "Synthetic-test-password-123!"
ORIGIN = "http://testserver"


@pytest.fixture(scope="module")
def fake_m1():
    """Echo what D forwarded so the test can check path, credential and headers."""
    seen = []
    app = FastAPI()

    @app.api_route("/api/v1/{path:path}", methods=["GET", "POST"])
    async def echo(path: str, request: Request):
        body = await request.body()
        seen.append(
            {
                "method": request.method,
                "path": "/" + path,
                "query": dict(request.query_params),
                "authorization": request.headers.get("authorization"),
                "idempotency_key": request.headers.get("idempotency-key"),
                "cookie": request.headers.get("cookie"),
                "body": body.decode(),
            }
        )
        if path == "rooms/room-unconfigured/check-in-code":
            error = {"code": "CHECK_IN_UNAVAILABLE", "message": "Check-in is not configured."}
            return JSONResponse({"error": error}, status_code=503)
        if path == "bookings/bk-taken/cancel":
            error = {"code": "INVALID_STATE", "message": "A cancelled booking cannot be cancelled."}
            return JSONResponse({"error": error}, status_code=409)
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
    yield f"http://127.0.0.1:{sock.getsockname()[1]}", seen
    server.should_exit = True
    thread.join(timeout=10)
    sock.close()


def browser(owner, database_urls, clock, m1_base_url):
    settings = Settings(
        database_url=database_urls[1],
        csrf_secret="test-key-" * 8,
        origin=ORIGIN,
        m1_base_url=m1_base_url,
    )
    return TestClient(create_app(settings=settings, clock=clock))


def login(client, identifier="DEMO-STUDENT-001"):
    csrf = client.get("/api/v1/auth/csrf").json()["csrf_token"]
    headers = {"Origin": ORIGIN, "X-CSRF-Token": csrf}
    response = client.post(
        "/api/v1/auth/login", headers=headers, json={"identifier": identifier, "password": PASSWORD}
    )
    assert response.status_code == 200, response.text
    return headers


def test_page_needs_a_browser_session(owner, database_urls, clock, fake_m1):
    with browser(owner, database_urls, clock, fake_m1[0]) as client:
        page = client.get("/bookings", follow_redirects=False)
        assert page.status_code == 303
        assert page.headers["location"] == "/"
        login(client)
        page = client.get("/bookings")
        assert page.status_code == 200
        assert "Book a study seat" in page.text
        assert "script-src 'self'" in page.headers["content-security-policy"]


def test_relay_converts_the_cookie_to_a_bearer_credential(owner, database_urls, clock, fake_m1):
    base_url, seen = fake_m1
    with browser(owner, database_urls, clock, base_url) as client:
        headers = login(client)
        seen.clear()
        params = {"room_id": "room-demo-101", "starts_at": "2026-11-04T09:00:00+08:00"}
        assert client.get("/api/v1/reservations/availability", params=params).json() == {"ok": True}
        booking = client.post(
            "/api/v1/reservations/bookings",
            headers={**headers, "Idempotency-Key": "key-123"},
            json={"seat_id": "seat-demo-101-01"},
        )
        assert booking.status_code == 200
        cancel = client.post(
            "/api/v1/reservations/bookings/bk-0001/cancel", headers=headers, json={}
        )
        assert cancel.status_code == 200

    session = client.cookies.get("campus_session")
    assert [(c["method"], c["path"]) for c in seen] == [
        ("GET", "/availability"),
        ("POST", "/bookings"),
        ("POST", "/bookings/bk-0001/cancel"),
    ]
    assert seen[0]["query"] == params
    assert all(c["authorization"] == f"Bearer {session}" for c in seen)
    assert all(c["cookie"] is None for c in seen)  # browser cookies never reach M1
    assert seen[1]["idempotency_key"] == "key-123"
    assert seen[1]["body"] == '{"seat_id":"seat-demo-101-01"}'


def test_relay_passes_m1_client_errors_through(owner, database_urls, clock, fake_m1):
    with browser(owner, database_urls, clock, fake_m1[0]) as client:
        headers = login(client)
        response = client.post(
            "/api/v1/reservations/bookings/bk-taken/cancel", headers=headers, json={}
        )
        assert response.status_code == 409
        assert response.json()["error"]["code"] == "INVALID_STATE"


def test_relay_refuses_requests_without_a_browser_session(owner, database_urls, clock, fake_m1):
    base_url, seen = fake_m1
    with browser(owner, database_urls, clock, base_url) as client:
        seen.clear()
        assert client.get("/api/v1/reservations/bookings").status_code == 401
        bearer = client.post(
            "/api/v1/auth/login",
            json={"identifier": "DEMO-STUDENT-001", "password": PASSWORD, "transport": "bearer"},
        ).json()["access_token"]
        response = client.get(
            "/api/v1/reservations/bookings", headers={"Authorization": f"Bearer {bearer}"}
        )
        assert response.status_code == 401
        assert seen == []


def test_relay_posts_need_csrf_and_same_origin(owner, database_urls, clock, fake_m1):
    base_url, seen = fake_m1
    with browser(owner, database_urls, clock, base_url) as client:
        headers = login(client)
        seen.clear()
        path = "/api/v1/reservations/bookings"
        assert client.post(path, json={}).status_code == 403
        hostile = {**headers, "Origin": "http://untrusted.example"}
        assert client.post(path, headers=hostile, json={}).status_code == 403
        assert seen == []


def test_relay_forwards_attendance_calls(owner, database_urls, clock, fake_m1):
    """EIE-72: check-in, checkout and the administrators' room-code view go through D too."""
    base_url, seen = fake_m1
    with browser(owner, database_urls, clock, base_url) as client:
        headers = login(client)
        seen.clear()
        base = "/api/v1/reservations"
        assert (
            client.post(f"{base}/bookings/bk-7/check-in", json={"code": "123456"}).status_code
            == 403
        )
        check_in = client.post(
            f"{base}/bookings/bk-7/check-in", headers=headers, json={"code": "123456"}
        )
        assert check_in.status_code == 200
        assert (
            client.post(f"{base}/bookings/bk-7/checkout", headers=headers, json={}).status_code
            == 200
        )
        assert client.get(f"{base}/rooms/room-demo-101/check-in-code").status_code == 200
        assert client.get(f"{base}/me/standing").status_code == 200  # EIE-73
    assert [(c["method"], c["path"]) for c in seen] == [
        ("POST", "/bookings/bk-7/check-in"),
        ("POST", "/bookings/bk-7/checkout"),
        ("GET", "/rooms/room-demo-101/check-in-code"),
        ("GET", "/me/standing"),
    ]
    assert seen[0]["body"] == '{"code":"123456"}'


@pytest.mark.parametrize(
    "path,headers,status",
    [
        ("/api/v1/reservations/bookings/bad%20id", {}, 404),
        ("/api/v1/reservations/bookings", {"Idempotency-Key": "bad key!"}, 422),
        ("/api/v1/reservations/rooms/bad%20room/check-in-code", {}, 404),
    ],
)
def test_relay_rejects_malformed_identifiers(
    owner, database_urls, clock, fake_m1, path, headers, status
):
    base_url, seen = fake_m1
    with browser(owner, database_urls, clock, base_url) as client:
        login(client)
        seen.clear()
        assert client.get(path, headers=headers).status_code == status
        assert seen == []


def test_unreachable_m1_reports_unavailable(owner, database_urls, clock):
    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    closed = f"http://127.0.0.1:{sock.getsockname()[1]}"
    sock.close()
    with browser(owner, database_urls, clock, closed) as client:
        login(client)
        response = client.get("/api/v1/reservations/bookings")
        assert response.status_code == 503
        assert response.json()["error"]["code"] == "RESERVATIONS_UNAVAILABLE"


def test_relay_passes_m1_check_in_unavailable_through(owner, database_urls, clock, fake_m1):
    """PR 19 review, item 4: M1's own 503 reaches the page instead of the generic outage."""
    with browser(owner, database_urls, clock, fake_m1[0]) as client:
        login(client)
        response = client.get("/api/v1/reservations/rooms/room-unconfigured/check-in-code")
        assert response.status_code == 503
        assert response.json()["error"]["code"] == "CHECK_IN_UNAVAILABLE"


def test_attendance_posts_are_refused_without_csrf_session_or_with_a_bearer(
    owner, database_urls, clock, fake_m1
):
    """PR 19 review nit: checkout (and check-in) keep D's protections in every case."""
    base_url, seen = fake_m1
    paths = [
        "/api/v1/reservations/bookings/bk-7/checkout",
        "/api/v1/reservations/bookings/bk-7/check-in",
    ]
    with browser(owner, database_urls, clock, base_url) as client:
        seen.clear()
        for path in paths:
            assert client.post(path, json={}).status_code == 401  # no session
        bearer = client.post(
            "/api/v1/auth/login",
            json={"identifier": "DEMO-STUDENT-001", "password": PASSWORD, "transport": "bearer"},
        ).json()["access_token"]
        for path in paths:
            response = client.post(path, headers={"Authorization": f"Bearer {bearer}"}, json={})
            assert response.status_code == 401
        assert seen == []
        headers = login(client)
        seen.clear()  # the page's own calls after signing in
        for path in paths:
            assert client.post(path, json={}).status_code == 403  # no CSRF token
            hostile = {**headers, "Origin": "http://untrusted.example"}
            assert client.post(path, headers=hostile, json={}).status_code == 403
    assert seen == []
