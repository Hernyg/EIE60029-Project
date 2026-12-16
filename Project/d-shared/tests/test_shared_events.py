from concurrent.futures import ThreadPoolExecutor

import pytest
from conftest import M1_SERVICE_TOKEN, M3_SERVICE_TOKEN, bearer
from fastapi.testclient import TestClient
from sqlalchemy import text

from app.main import create_app
from app.settings import Settings

AUDIT = "/api/v1/internal/audit-events"
NOTIFY = "/api/v1/internal/notifications"
AUDIT_LOG = "/api/v1/audit-events"


def _credential(token=M1_SERVICE_TOKEN):
    return {"X-Service-Token": token}


def _permit(owner, permission):
    with owner.begin() as connection:
        connection.execute(
            text("INSERT INTO d.role_permissions VALUES ('administrator', :permission)"),
            {"permission": permission},
        )


def test_ingestion_authenticates_source_and_live_actor(client, owner):
    event = {"event_id": "evt-01", "action": "reservation.created", "outcome": "success"}

    assert client.post(AUDIT, json=event).status_code == 401
    assert client.post(AUDIT, json=event, headers=_credential("untrusted")).status_code == 401
    assert (
        client.post(AUDIT, json={**event, "source": "m3"}, headers=_credential()).status_code == 422
    )
    invalid_actor = {**_credential(), "Authorization": "Bearer unknown"}
    assert client.post(AUDIT, json=event, headers=invalid_actor).status_code == 401

    headers = {**_credential(), **bearer(client)}
    accepted = client.post(AUDIT, json=event, headers=headers)
    assert accepted.status_code == 201
    assert accepted.json()["source"] == "m1"
    assert accepted.json()["user_id"] == "user-student"
    assert client.post(AUDIT, json=event, headers=headers).json() == accepted.json()
    assert client.post(AUDIT, json=event, headers=_credential()).status_code == 409
    changed = {**event, "outcome": "denied"}
    assert client.post(AUDIT, json=changed, headers=headers).status_code == 409
    independent = client.post(AUDIT, json=changed, headers=_credential(M3_SERVICE_TOKEN))
    assert independent.status_code == 201 and independent.json()["source"] == "m3"
    with owner.connect() as connection:
        assert (
            connection.execute(
                text("SELECT count(*) FROM d.audit_events WHERE event_id='evt-01'")
            ).scalar_one()
            == 2
        )


def test_concurrent_audit_retry_writes_once(client):
    event = {"event_id": "evt-retry", "action": "reservation.cancelled", "outcome": "success"}
    with ThreadPoolExecutor(max_workers=5) as workers:
        responses = list(
            workers.map(lambda _: client.post(AUDIT, json=event, headers=_credential()), range(5))
        )
    assert sorted(response.status_code for response in responses) == [200, 200, 200, 200, 201]
    assert len({response.json()["id"] for response in responses}) == 1


def test_audit_read_honors_live_permission_and_password_gate(client, owner):
    event = {"event_id": "evt-02", "action": "reservation.created", "outcome": "success"}
    assert client.post(AUDIT, json=event, headers=_credential()).status_code == 201

    assert client.get(AUDIT_LOG).status_code == 401
    assert client.get(AUDIT_LOG, headers=bearer(client)).status_code == 403
    admin = bearer(client, "DEMO-ADMIN-001")
    assert client.get(AUDIT_LOG, headers=admin).status_code == 403
    _permit(owner, "audit.events.read")
    data = client.get(AUDIT_LOG, params={"source": "m1", "limit": 1}, headers=admin).json()
    assert data["items"][0]["event_id"] == "evt-02" and data["total"] == 1
    assert any(row["source"] == "d" for row in client.get(AUDIT_LOG, headers=admin).json()["items"])
    with owner.begin() as connection:
        connection.execute(
            text("UPDATE d.users SET password_change_required=true WHERE id='user-admin'")
        )
    assert (
        client.get(AUDIT_LOG, headers=admin).json()["error"]["code"] == "PASSWORD_CHANGE_REQUIRED"
    )


def test_notification_queue_is_structured_durable_and_idempotent(client, owner):
    event = {
        "event_id": "notify-01",
        "recipient_id": "user-student",
        "template": "reservation.reminder_before_start",
        "subject_id": "booking-01",
    }
    assert client.post(NOTIFY, json=event).status_code == 401
    bad = {**event, "email": "private@example.invalid"}
    assert client.post(NOTIFY, json=bad, headers=_credential()).status_code == 422
    unknown = {**event, "recipient_id": "unknown-user"}
    assert client.post(NOTIFY, json=unknown, headers=_credential()).status_code == 404
    accepted = client.post(NOTIFY, json=event, headers=_credential())
    assert accepted.status_code == 201
    assert accepted.json() == {"source": "m1", "event_id": "notify-01", "state": "queued"}
    assert client.post(NOTIFY, json=event, headers=_credential()).status_code == 200
    changed = {**event, "recipient_id": "user-teacher"}
    assert client.post(NOTIFY, json=changed, headers=_credential()).status_code == 409
    with owner.connect() as connection:
        row = connection.execute(
            text(
                """SELECT recipient_id, subject_id FROM d.notification_events
                   WHERE event_id='notify-01'"""
            )
        ).one()
    assert tuple(row) == ("user-student", "booking-01")


def test_local_notification_capture_replays_original_receipt(owner, database_urls, clock):
    event = {
        "event_id": "local-demo",
        "recipient_id": "user-student",
        "template": "reservation.reminder_before_start",
        "subject_id": "booking-01",
    }
    common = {
        "database_url": database_urls[1],
        "csrf_secret": "test-key-" * 8,
        "m1_service_token": M1_SERVICE_TOKEN,
    }
    with TestClient(create_app(Settings(**common, notification_capture=True), clock)) as local:
        created = local.post(NOTIFY, json=event, headers=_credential())
    assert created.status_code == 201
    assert created.json()["state"] == "captured"

    with TestClient(create_app(Settings(**common), clock)) as queue:
        replay = queue.post(NOTIFY, json=event, headers=_credential())
    assert replay.status_code == 200 and replay.json() == created.json()

    with pytest.raises(ValueError, match="requires local development"):
        Settings(**common, environment="production", secure_cookies=True, notification_capture=True)
