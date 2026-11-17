"""Live D/M3 acceptance checks for a local stack with synthetic data."""

import os
from pathlib import Path
from uuid import uuid4

import httpx2 as httpx
import psycopg
import pytest
from dotenv import dotenv_values

CONFIG_PATH = Path(__file__).resolve().parents[1] / ".env"


def load_config():
    config = dotenv_values(CONFIG_PATH)
    for key in ("D_PORT", "M1_PORT", "M3_PORT", "POSTGRES_PORT"):
        if os.getenv(key):
            config[key] = os.environ[key]
    return config


def test_html_login_reaches_m3_without_a_browser_bearer_token():
    config = load_config()
    origin = os.getenv("TEST_D_ORIGIN") or f"http://127.0.0.1:{config.get('D_PORT') or 8000}"
    with httpx.Client(base_url=origin) as browser:
        tickets = "/api/v1/repairs/tickets"
        assert browser.get(tickets).status_code == 401
        assert browser.get("/repairs").status_code == 303
        csrf = browser.get("/api/v1/auth/csrf").json()["csrf_token"]
        headers = {"Origin": origin, "X-CSRF-Token": csrf}
        login = browser.post(
            "/api/v1/auth/login",
            headers=headers,
            json={"identifier": "DEMO-DISPATCHER-001", "password": config["D_SEED_PASSWORD"]},
        )
        assert login.status_code == 200
        assert "access_token" not in login.json()
        page = browser.get("/repairs")
        assert page.status_code == 200
        assert "Repair tickets" in page.text
        assert browser.get(tickets, params={"limit": 1}).json()["limit"] == 1

        payload = {"room_id": "room-demo-101", "description": "Synthetic shared-login check"}
        assert browser.post(tickets, json=payload).status_code == 403
        hostile = {**headers, "Origin": "http://untrusted.example"}
        assert browser.post(tickets, headers=hostile, json=payload).status_code == 403
        report = browser.post(tickets, headers=headers, json=payload)
        assert report.status_code == 201, report.text
        assert report.json()["requester_id"] == "user-dispatcher"
        ticket = f"{tickets}/{report.json()['id']}"
        assert browser.get(ticket).status_code == 200
        assert browser.post(f"{ticket}/start", json={}).status_code == 403
        assert browser.post(f"{ticket}/start", headers=headers, json={}).status_code == 422
        assigned = browser.post(
            f"{ticket}/dispatch", headers=headers, json={"technician_id": "user-technician"}
        )
        assert assigned.status_code == 200, assigned.text
        assert browser.post("/api/v1/auth/logout", headers=headers).status_code == 204
        assert browser.get(ticket).status_code == 401


def test_dispatcher_assigns_ticket_visible_to_technician():
    config = load_config()
    with (
        httpx.Client(base_url=f"http://127.0.0.1:{config.get('D_PORT') or 8000}/api/v1") as d,
        httpx.Client(base_url=f"http://127.0.0.1:{config.get('M3_PORT') or 8002}/api/v1") as m3,
    ):

        def login(identifier):
            response = d.post(
                "auth/login",
                json={
                    "identifier": identifier,
                    "password": config["D_SEED_PASSWORD"],
                    "transport": "bearer",
                },
            )
            assert response.status_code == 200, (identifier, response.status_code)
            return {"Authorization": f"Bearer {response.json()['access_token']}"}

        dispatcher = login("DEMO-DISPATCHER-001")
        technician = login("DEMO-TECHNICIAN-001")
        student = login("DEMO-STUDENT-001")
        response = m3.post(
            "tickets",
            headers=dispatcher,
            json={
                "requester_id": "user-student",
                "room_id": "room-demo-101",
                "description": f"Synthetic dispatch check {uuid4()}",
            },
        )
        assert response.status_code == 201, response.text
        ticket = f"tickets/{response.json()['id']}"
        assignment = {"technician_id": "DEMO-TECHNICIAN-001"}
        assert m3.get(ticket, headers=technician).status_code == 404
        denied = m3.post(f"{ticket}/dispatch", headers=student, json=assignment)
        assert denied.status_code == 403, denied.text
        assert denied.json()["error"]["code"] == "PERMISSION_DENIED"
        dispatched = m3.post(f"{ticket}/dispatch", headers=dispatcher, json=assignment)
        assert dispatched.status_code == 200, dispatched.text
        assert dispatched.json()["technician_id"] == "user-technician"
        visible = m3.get(ticket, headers=technician)
        assert visible.status_code == 200, visible.text
        assert visible.json()["status"] == "assigned"
        assert visible.json()["technician_id"] == "user-technician"


@pytest.mark.parametrize(
    "user,password_key,own_db,other_db,query",
    [
        ("d_app", "D_APP_PASSWORD", "campus", "campus_m3", "SELECT 1 FROM d.rooms LIMIT 1"),
        ("m3_app", "M3_APP_PASSWORD", "campus_m3", "campus", "SELECT 1 FROM m3.tickets LIMIT 1"),
    ],
)
def test_runtime_database_roles_are_isolated(user, password_key, own_db, other_db, query):
    config = load_config()
    connection = {
        "host": "127.0.0.1",
        "port": config.get("POSTGRES_PORT") or 55432,
        "user": user,
        "password": config[password_key],
        "connect_timeout": 5,
    }
    with psycopg.connect(dbname=own_db, **connection) as database:
        database.execute(query)
    with pytest.raises(psycopg.OperationalError, match="permission denied for database"):
        with psycopg.connect(dbname=other_db, **connection):
            pytest.fail(f"{user} connected to {other_db}")
