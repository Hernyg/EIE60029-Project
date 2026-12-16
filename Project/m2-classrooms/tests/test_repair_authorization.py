"""EIE-48 repair coordination authentication (Herman's 9 December decisions Q1-Q5).

M3 presents `X-Service-Token` and forwards the technician's D session. D and M1 are HTTP
test doubles; persistence uses real PostgreSQL (M2_TEST_DATABASE_URL).
"""

import os
from datetime import UTC, datetime
from uuid import uuid4

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from app.main import create_app
from app.settings import Settings

SERVICE = "synthetic-m3-m2-service-token-" + "x" * 16
STARTS_AT = "2027-02-03T09:00:00+08:00"
ENDS_AT = "2027-02-03T10:00:00+08:00"
COORDINATION = "/api/v1/repair-coordination"


class Producers:
    """D `/auth/me` and M1 conflict preview doubles."""

    def __init__(self):
        self.d_available = True
        self.sessions = {
            "tech-session": {"id": "technician-1", "roles": ["technician"]},
            "other-tech-session": {"id": "technician-2", "roles": ["technician"]},
            "teacher-session": {"id": "teacher-1", "roles": ["teacher"]},
            "stale-tech-session": {
                "id": "technician-3",
                "roles": ["technician"],
                "password_change_required": True,
            },
        }
        self.d_tokens = []
        self.protected_tickets = set()

    def __call__(self, request):
        token = request.headers.get("Authorization", "").removeprefix("Bearer ")
        if request.url.host == "d.test":
            self.d_tokens.append(token)
            if not self.d_available:
                return httpx.Response(503)
            session = self.sessions.get(token)
            if session is None:
                return httpx.Response(401)
            return httpx.Response(
                200, json={"password_change_required": False, **session, "permissions": []}
            )
        assert token == "m1-secret"
        room = request.url.path.split("/")[-2]
        return httpx.Response(
            200,
            json={
                "room_id": room,
                "bookings": [],
                "restrictions": [
                    {
                        "source_module": "M3_REPAIR",
                        "source_record_id": ticket,
                        "starts_at": STARTS_AT,
                        "ends_at": None,
                    }
                    for ticket in sorted(self.protected_tickets)
                ],
                "conflict_token": "m1",
            },
        )


@pytest.fixture
def m2():
    url = os.getenv("M2_TEST_DATABASE_URL")
    if not url:
        pytest.skip("Set M2_TEST_DATABASE_URL to run the PostgreSQL integration tests")
    producers = Producers()
    app = create_app(
        Settings(
            database_url=url,
            d_base_url="http://d.test",
            m1_base_url="http://m1.test",
            m1_service_token="m1-secret",
            m3_service_token=SERVICE,
            coordination_secret="test-only-coordination-secret",
            m1_repair_cancel_supported=True,
            sweep_seconds=0,
        ),
        transport=httpx.MockTransport(producers),
        clock=lambda: datetime(2027, 2, 3, tzinfo=UTC),
    )
    with TestClient(app) as client:
        yield app, client, producers


def headers(session="tech-session", service=SERVICE):
    result = {}
    if service is not None:
        result["X-Service-Token"] = service
    if session is not None:
        result["Authorization"] = f"Bearer {session}"
    return result


def scope(ticket=None):
    # A unique room keeps the authoritative conflict set empty without truncating M2 tables.
    ticket = ticket or "ticket-" + uuid4().hex[:12]
    return {"ticket_id": ticket, "room_id": "room-" + uuid4().hex[:12], "starts_at": STARTS_AT}


def preview(client, params, **kwargs):
    return client.get(COORDINATION + "/conflicts", params=params, headers=headers(**kwargs))


def cancellation_body(params, token):
    return {
        **params,
        "ends_at": ENDS_AT,
        "m3_restriction_id": params["ticket_id"],
        "applications": [],
        "conflict_token": token,
        "reason": "Confirmed classroom repair",
    }


@pytest.mark.parametrize(
    ("session", "service", "status", "code"),
    [
        ("tech-session", None, 401, "UNAUTHENTICATED"),
        ("tech-session", "wrong-" + SERVICE, 401, "UNAUTHENTICATED"),
        (None, SERVICE, 401, "UNAUTHENTICATED"),
        ("unknown-session", SERVICE, 401, "UNAUTHENTICATED"),
        ("teacher-session", SERVICE, 403, "FORBIDDEN"),
        ("stale-tech-session", SERVICE, 403, "PASSWORD_CHANGE_REQUIRED"),
    ],
)
def test_conflict_query_requires_m3_service_and_technician_session(
    m2, session, service, status, code
):
    _app, client, _producers = m2
    response = preview(client, scope(), session=session, service=service)
    assert response.status_code == status, response.text
    assert response.json()["error"]["code"] == code
    if status == 401:
        assert response.headers["WWW-Authenticate"] == "Bearer"


def test_service_token_is_checked_before_the_session_reaches_d(m2):
    _app, client, producers = m2
    assert preview(client, scope(), service="wrong").status_code == 401
    assert producers.d_tokens == []


def test_d_outage_is_unavailable_not_denied(m2):
    _app, client, producers = m2
    producers.d_available = False
    response = preview(client, scope())
    assert response.status_code == 503
    assert response.json()["error"]["code"] == "D_UNAVAILABLE"


def test_conflict_query_requires_ticket_id(m2):
    _app, client, _producers = m2
    params = scope()
    del params["ticket_id"]
    assert preview(client, params).status_code == 422


def test_unconfigured_service_token_keeps_coordination_gated():
    url = os.getenv("M2_TEST_DATABASE_URL")
    if not url:
        pytest.skip("Set M2_TEST_DATABASE_URL to run the PostgreSQL integration tests")
    app = create_app(
        Settings(
            database_url=url,
            d_base_url="http://d.test",
            m1_base_url="http://m1.test",
            m1_service_token="m1-secret",
            coordination_secret="test-only-coordination-secret",
            m1_repair_cancel_supported=True,
            sweep_seconds=0,
        ),
        transport=httpx.MockTransport(Producers()),
    )
    with TestClient(app) as client:
        response = preview(client, scope(), service="")
        assert response.status_code == 503
        assert response.json()["error"]["code"] == "REPAIR_AUTHORIZATION_UNAVAILABLE"
        status = client.get(COORDINATION + "/cancellations/any", headers=headers())
        assert status.status_code == 503


def test_default_configuration_fails_closed_before_coordination_lookup():
    url = os.getenv("M2_TEST_DATABASE_URL")
    if not url:
        pytest.skip("Set M2_TEST_DATABASE_URL to run the PostgreSQL integration tests")
    settings = Settings(database_url=url, sweep_seconds=0)
    assert settings.m1_repair_cancel_supported is False
    app = create_app(settings)
    with TestClient(app) as client:
        query = client.get(COORDINATION + "/conflicts", params=scope())
        status = client.get(COORDINATION + "/cancellations/any")
    for response in (query, status):
        assert response.status_code == 503
        assert response.json()["error"]["code"] == "REPAIR_AUTHORIZATION_UNAVAILABLE"


def test_m3_service_token_is_refused_outside_repair_coordination(m2):
    _app, client, _producers = m2
    response = client.get("/api/v1/applications", headers=headers(session="teacher-session"))
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "FORBIDDEN"


def test_token_binds_the_ticket_and_status_reads_need_only_the_service(m2):
    app, client, producers = m2
    params = scope()
    listed = preview(client, {**params, "ends_at": ENDS_AT})
    assert listed.status_code == 200, listed.text
    assert listed.json()["total"] == 0
    producers.protected_tickets.add(params["ticket_id"])
    operation = f"{COORDINATION}/cancellations/op-{uuid4().hex}"

    other_ticket = {**params, "ticket_id": "ticket-" + uuid4().hex[:12]}
    producers.protected_tickets.add(other_ticket["ticket_id"])
    reused = client.post(
        operation,
        json=cancellation_body(other_ticket, listed.json()["conflict_token"]),
        headers=headers(),
    )
    assert reused.status_code == 409
    assert reused.json()["error"]["code"] == "CONFLICTS_CHANGED"

    created = client.post(
        operation,
        json=cancellation_body(params, listed.json()["conflict_token"]),
        headers=headers(),
    )
    assert created.status_code == 200, created.text
    result = created.json()
    assert result["status"] == "confirmed"
    assert result["ticket_id"] == params["ticket_id"]
    assert result["m3_restriction_id"] == params["ticket_id"]
    instants = {
        key: datetime.fromisoformat(result[key])
        for key in ("starts_at", "ends_at", "created_at", "confirmed_at")
    }
    assert instants == {
        "starts_at": datetime.fromisoformat(STARTS_AT),
        "ends_at": datetime.fromisoformat(ENDS_AT),
        "created_at": datetime(2027, 2, 3, tzinfo=UTC),
        "confirmed_at": datetime(2027, 2, 3, tzinfo=UTC),
    }
    assert all(value.utcoffset().total_seconds() == 0 for value in instants.values())

    d_calls = len(producers.d_tokens)
    service_only = client.get(operation, headers=headers(session=None))
    assert service_only.status_code == 200, service_only.text
    assert service_only.json() == result
    assert len(producers.d_tokens) == d_calls
    assert client.get(operation, headers=headers(service=None)).status_code == 401
    assert client.get(operation, headers=headers(service="wrong")).status_code == 401

    # A new or resent command always needs a live technician session.
    resend = client.post(
        operation,
        json=cancellation_body(params, listed.json()["conflict_token"]),
        headers=headers(session=None),
    )
    assert resend.status_code == 401

    with app.state.engine.connect() as connection:
        stored = (
            connection.execute(
                text("SELECT * FROM m2.repair_cancellations WHERE ticket_id = :ticket"),
                {"ticket": params["ticket_id"]},
            )
            .mappings()
            .one()
        )
    assert stored["actor_id"] == "technician-1"
    assert not any("session" in str(value) or SERVICE in str(value) for value in stored.values())
