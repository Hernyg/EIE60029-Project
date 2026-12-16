"""Same-origin relay from the D browser session to M2 classroom applications (EIE-69).

A stand-in M2 runs on a real socket so the relay's HTTP call is exercised. The live D-M2 path
is recorded in Notes/evidence/eie-69-approval-api.md.
"""

import logging
import socket
import threading
import time

import pytest
import uvicorn
from conftest import M2_SERVICE_TOKEN
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from fastapi.testclient import TestClient

from app.main import create_app
from app.settings import Settings

PASSWORD = "Synthetic-test-password-123!"
ORIGIN = "http://testserver"
APPLICATIONS = "/api/v1/classrooms/applications"


@pytest.fixture(scope="module")
def fake_m2():
    """Echo what D forwarded; a few IDs simulate M2 errors."""
    seen = []
    app = FastAPI()

    @app.api_route("/api/v1/{path:path}", methods=["GET", "POST", "PUT", "DELETE"])
    async def echo(path: str, request: Request):
        seen.append(
            {
                "method": request.method,
                "path": "/" + path,
                "query": list(request.query_params.multi_items()),
                "headers": dict(request.headers),
                "body": (await request.body()).decode(),
            }
        )
        if path == "applications/app-stale/approve":
            error = {"code": "STALE_APPLICATION", "message": "The application changed."}
            return JSONResponse({"error": error}, status_code=409)
        if path == "applications/app-m1-down/approve":
            error = {"code": "M1_UNAVAILABLE", "message": "M1 could not confirm."}
            return JSONResponse({"error": error}, status_code=503)
        if path == "applications/app-crash":
            return JSONResponse({"detail": "Internal Server Error"}, status_code=500)
        if path == "applications/app-odd-503":
            return JSONResponse({"error": {"code": "X", "trace": "secret"}}, status_code=503)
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


def browser(database_urls, clock, m2_base_url):
    settings = Settings(
        database_url=database_urls[1],
        csrf_secret="test-key-" * 8,
        origin=ORIGIN,
        m2_base_url=m2_base_url,
        m2_service_token=M2_SERVICE_TOKEN,
    )
    return TestClient(create_app(settings=settings, clock=clock))


def login(client, identifier="DEMO-TEACHER-001"):
    csrf = client.get("/api/v1/auth/csrf").json()["csrf_token"]
    headers = {"Origin": ORIGIN, "X-CSRF-Token": csrf}
    response = client.post(
        "/api/v1/auth/login", headers=headers, json={"identifier": identifier, "password": PASSWORD}
    )
    assert response.status_code == 200, response.text
    return headers


def test_teacher_page_uses_the_shared_session_and_same_origin_assets(
    owner, database_urls, clock, fake_m2
):
    base_url, _ = fake_m2
    with browser(database_urls, clock, base_url) as client:
        denied = client.get("/classrooms", follow_redirects=False)
        assert denied.status_code == 303 and denied.headers["location"] == "/"
        login(client)
        page = client.get("/classrooms")
        assert page.status_code == 200
        assert 'id="application-form"' in page.text
        assert 'src="/static/classrooms.js"' in page.text
        script = client.get("/classrooms/assets/classroom-applications.js")
        assert script.status_code == 200
        assert "mountClassroomApplications" in script.text
        assert client.get("/classrooms/assets/README.md").status_code == 404


def test_approver_page_uses_the_shared_session_and_same_origin_assets(
    owner, database_urls, clock, fake_m2
):
    base_url, _ = fake_m2
    with browser(database_urls, clock, base_url) as client:
        denied = client.get("/classrooms/approvals", follow_redirects=False)
        assert denied.status_code == 303 and denied.headers["location"] == "/"
        login(client, "DEMO-ROOM-APPROVER-001")
        page = client.get("/classrooms/approvals")
        assert page.status_code == 200
        assert 'id="approval-queue-form"' in page.text
        script = client.get("/classrooms/assets/approver-dashboard.js")
        assert script.status_code == 200
        assert "mountApproverDashboard" in script.text


def test_allowlisted_routes_reach_m2_with_a_server_side_bearer(
    owner, database_urls, clock, fake_m2
):
    base_url, seen = fake_m2
    with browser(database_urls, clock, base_url) as client:
        headers = login(client)
        session = client.cookies.get("campus_session")
        seen.clear()
        spoofed = {
            **headers,
            "X-Service-Token": "browser-supplied",
            "X-Acting-User": "user-admin",
        }
        calls = [
            ("GET", APPLICATIONS + "?limit=20&offset=0", None),
            ("GET", APPLICATIONS + "?room_id=room-demo-201&stage=2&include_completed=true", None),
            ("POST", APPLICATIONS, {"room_id": "room-demo-101", "purpose": "Lecture"}),
            ("GET", APPLICATIONS + "/app-1", None),
            ("PUT", APPLICATIONS + "/app-1", {"purpose": "Seminar", "expected_version": 1}),
            ("GET", APPLICATIONS + "/app-1/events?limit=20&offset=0", None),
            ("POST", APPLICATIONS + "/app-1/approve", {"stage": 1, "expected_version": 2}),
            ("POST", APPLICATIONS + "/app-1/reject", {"stage": 2, "reason": "Exam week"}),
            ("POST", APPLICATIONS + "/app-1/withdraw", {"expected_version": 3}),
        ]
        for method, path, body in calls:
            response = client.request(method, path, headers=spoofed, json=body)
            assert response.status_code == 200, (method, path, response.text)
            assert response.json() == {"ok": True}
            assert session not in response.text

    assert [(c["method"], c["path"]) for c in seen] == [
        ("GET", "/applications"),
        ("GET", "/applications"),
        ("POST", "/applications"),
        ("GET", "/applications/app-1"),
        ("PUT", "/applications/app-1"),
        ("GET", "/applications/app-1/events"),
        ("POST", "/applications/app-1/approve"),
        ("POST", "/applications/app-1/reject"),
        ("POST", "/applications/app-1/withdraw"),
    ]
    assert seen[1]["query"] == [
        ("room_id", "room-demo-201"),
        ("stage", "2"),
        ("include_completed", "true"),
    ]
    assert seen[4]["body"] == '{"purpose":"Seminar","expected_version":1}'
    for call in seen:
        forwarded = call["headers"]
        assert forwarded["authorization"] == f"Bearer {session}"
        # Cookies, CSRF material and browser-supplied identity/service headers stay in D.
        for header in ["cookie", "x-csrf-token", "x-service-token", "x-acting-user", "origin"]:
            assert header not in forwarded
        assert M2_SERVICE_TOKEN not in str(forwarded)


@pytest.mark.parametrize(
    "method,path",
    [
        ("GET", "/api/v1/classrooms/repair-coordination/conflicts"),
        ("POST", "/api/v1/classrooms/repair-coordination/cancellations/op-1"),
        ("DELETE", APPLICATIONS + "/app-1"),
        ("PATCH", APPLICATIONS + "/app-1"),
        ("POST", APPLICATIONS + "/app-1/expire"),
        ("GET", "/api/v1/classrooms/health/ready"),
    ],
)
def test_routes_outside_the_allowlist_never_reach_m2(
    owner, database_urls, clock, fake_m2, method, path
):
    base_url, seen = fake_m2
    with browser(database_urls, clock, base_url) as client:
        headers = login(client)
        seen.clear()
        response = client.request(method, path, headers=headers, json={})
        assert response.status_code in (404, 405)
        assert seen == []


def test_relay_requires_a_browser_session_cookie(owner, database_urls, clock, fake_m2):
    base_url, seen = fake_m2
    with browser(database_urls, clock, base_url) as client:
        seen.clear()
        response = client.get(APPLICATIONS)
        assert response.status_code == 401
        assert response.json()["error"]["code"] == "UNAUTHENTICATED"
        bearer = client.post(
            "/api/v1/auth/login",
            json={"identifier": "DEMO-TEACHER-001", "password": PASSWORD, "transport": "bearer"},
        ).json()["access_token"]
        response = client.get(APPLICATIONS, headers={"Authorization": f"Bearer {bearer}"})
        assert response.status_code == 401
        service_only = client.get(APPLICATIONS, headers={"X-Service-Token": M2_SERVICE_TOKEN})
        assert service_only.status_code == 401
        assert seen == []


def test_temporary_password_blocks_the_relay(owner, database_urls, clock, fake_m2):
    from sqlalchemy import text

    base_url, seen = fake_m2
    with browser(database_urls, clock, base_url) as client:
        login(client)
        with owner.begin() as connection:
            connection.execute(
                text("UPDATE d.users SET password_change_required=true WHERE id='user-teacher'")
            )
        seen.clear()
        response = client.get(APPLICATIONS)
        assert response.status_code == 403
        assert response.json()["error"]["code"] == "PASSWORD_CHANGE_REQUIRED"
        assert seen == []


@pytest.mark.parametrize("method,path", [("POST", APPLICATIONS), ("PUT", APPLICATIONS + "/app-1")])
def test_unsafe_methods_need_csrf_and_same_origin(
    owner, database_urls, clock, fake_m2, method, path
):
    base_url, seen = fake_m2
    with browser(database_urls, clock, base_url) as client:
        headers = login(client)
        seen.clear()
        missing = client.request(method, path, headers={"Origin": ORIGIN}, json={})
        assert missing.status_code == 403
        assert missing.json()["error"]["code"] == "CSRF_REJECTED"
        hostile = {**headers, "Origin": "http://untrusted.example"}
        foreign = client.request(method, path, headers=hostile, json={})
        assert foreign.status_code == 403
        assert foreign.json()["error"]["code"] == "CSRF_REJECTED"
        not_object = client.request(method, path, headers=headers, json=["x"])
        assert not_object.status_code == 422
        assert seen == []


@pytest.mark.parametrize(
    "path", [APPLICATIONS + "/bad%20id", APPLICATIONS + "/" + "a" * 81 + "/events"]
)
def test_malformed_application_ids_never_reach_m2(owner, database_urls, clock, fake_m2, path):
    base_url, seen = fake_m2
    with browser(database_urls, clock, base_url) as client:
        login(client)
        seen.clear()
        response = client.get(path)
        assert response.status_code == 404
        assert response.json()["error"]["code"] == "APPLICATION_NOT_FOUND"
        assert seen == []


def test_m2_errors_are_mapped(owner, database_urls, clock, fake_m2):
    base_url, _ = fake_m2
    with browser(database_urls, clock, base_url) as client:
        headers = login(client)
        stale = client.post(APPLICATIONS + "/app-stale/approve", headers=headers, json={})
        assert stale.status_code == 409
        assert stale.json()["error"]["code"] == "STALE_APPLICATION"
        # M2's own 503 codes carry retry guidance the page shows, so they pass through.
        m1_down = client.post(APPLICATIONS + "/app-m1-down/approve", headers=headers, json={})
        assert m1_down.status_code == 503
        assert m1_down.json()["error"]["code"] == "M1_UNAVAILABLE"
        for path in [APPLICATIONS + "/app-crash", APPLICATIONS + "/app-odd-503"]:
            response = client.get(path)
            assert response.status_code == 503
            assert response.json() == {
                "error": {
                    "code": "APPLICATIONS_UNAVAILABLE",
                    "message": "Classroom application service temporarily unavailable.",
                }
            }


def test_unreachable_m2_reports_unavailable_without_leaking_secrets(
    owner, database_urls, clock, caplog
):
    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    closed = f"http://127.0.0.1:{sock.getsockname()[1]}"
    sock.close()
    caplog.set_level(logging.DEBUG)
    with browser(database_urls, clock, closed) as client:
        headers = login(client)
        session = client.cookies.get("campus_session")
        for method, body in [("GET", None), ("POST", {"room_id": "room-demo-101"})]:
            response = client.request(method, APPLICATIONS, headers=headers, json=body)
            assert response.status_code == 503
            assert response.json()["error"]["code"] == "APPLICATIONS_UNAVAILABLE"
            assert session not in response.text
            assert closed not in response.text
    assert session not in caplog.text
    assert M2_SERVICE_TOKEN not in caplog.text
