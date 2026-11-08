from concurrent.futures import ThreadPoolExecutor

from conftest import api_login, bearer
from fastapi.testclient import TestClient
from sqlalchemy import text

from app.main import create_app
from app.settings import Settings


def test_concurrent_login_attempts_cannot_bypass_throttle(client):
    with ThreadPoolExecutor(max_workers=8) as pool:
        statuses = list(
            pool.map(lambda _: api_login(client, password="wrong").status_code, range(8))
        )
    assert statuses.count(401) == 5
    assert statuses.count(429) == 3


def test_empty_catalogue_and_denial_audit(client, owner):
    headers = bearer(client)
    with owner.begin() as connection:
        connection.execute(text("UPDATE d.rooms SET active=false"))
    assert client.get("/api/v1/rooms", headers=headers).json()["items"] == []
    denied = bearer(client, "DEMO-DENIED-001")
    assert client.get("/api/v1/rooms", headers=denied).status_code == 403
    with owner.connect() as connection:
        event = connection.execute(
            text("""SELECT action,outcome FROM d.audit_events
          WHERE user_id='user-denied' ORDER BY id DESC LIMIT 1""")
        ).one()
    assert tuple(event) == ("catalogue.room.read", "denied")


def test_invalid_payload_does_not_echo_password(client):
    supplied = "a-private-password" * 10
    response = api_login(client, password=supplied)
    assert response.status_code == 422
    assert supplied not in response.text


def test_database_outage_fails_closed_without_connection_details():
    app = create_app(
        Settings(
            database_url="postgresql+psycopg://nobody@127.0.0.1:1/missing",
            csrf_secret="test-key-" * 8,
        )
    )
    with TestClient(app) as client:
        response = client.get("/api/v1/rooms", headers={"Authorization": "Bearer synthetictoken"})
    assert response.status_code == 503
    assert "postgresql" not in response.text
    assert "nobody" not in response.text
