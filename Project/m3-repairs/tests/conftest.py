import hashlib
import os
import uuid
from datetime import UTC, datetime, timedelta
from pathlib import Path

import httpx
import psycopg
import pytest
from alembic import command
from alembic.config import Config
from dotenv import dotenv_values
from fakes import FakeD, FakeM1, router
from fastapi.testclient import TestClient
from psycopg import sql
from sqlalchemy import URL, create_engine, text

from app.main import create_app
from app.settings import Settings

LOCAL = dotenv_values(Path(__file__).resolve().parents[2] / ".env")


class Clock:
    now = datetime(2026, 11, 9, 9, 0, tzinfo=UTC)

    def __call__(self):
        return self.now

    def advance(self, **kwargs):
        self.now = self.now + timedelta(**kwargs)


def setting(key):
    return os.getenv(key) or LOCAL.get(key)


@pytest.fixture(scope="session")
def database_urls():
    """Create a disposable database; the developer's campus database is never touched."""
    host = os.getenv("TEST_DB_HOST", "127.0.0.1")
    port = int(os.getenv("TEST_DB_PORT", "55432"))
    admin = psycopg.connect(
        host=host,
        port=port,
        user="postgres",
        password=setting("POSTGRES_PASSWORD"),
        dbname="postgres",
        autocommit=True,
    )
    passwords = {}
    for role, key in [("m3_owner", "M3_OWNER_PASSWORD"), ("m3_app", "M3_APP_PASSWORD")]:
        # Real roles (created by the shared bootstrap) use the password configured for them.
        # Roles this suite creates itself get a password derived from the admin password, so
        # repeated runs agree without storing a secret.
        derived = hashlib.sha256(f"{setting('POSTGRES_PASSWORD')}:{role}".encode()).hexdigest()
        passwords[role] = setting(key) or derived
        if not admin.execute("SELECT 1 FROM pg_roles WHERE rolname=%s", (role,)).fetchone():
            admin.execute(
                sql.SQL("CREATE ROLE {} LOGIN PASSWORD {}").format(
                    sql.Identifier(role), sql.Literal(passwords[role])
                )
            )
    name = "m3_test_" + uuid.uuid4().hex
    admin.execute(sql.SQL("CREATE DATABASE {} OWNER m3_owner").format(sql.Identifier(name)))

    def url(role):
        return URL.create(
            "postgresql+psycopg",
            username=role,
            password=passwords[role],
            host=host,
            port=port,
            database=name,
        ).render_as_string(hide_password=False)

    urls = (url("m3_owner"), url("m3_app"))
    try:
        config = Config("alembic.ini")
        config.attributes["database_url"] = urls[0]
        command.upgrade(config, "head")  # replay from an empty database
        yield urls
    finally:
        admin.execute(sql.SQL("DROP DATABASE {} WITH (FORCE)").format(sql.Identifier(name)))
        admin.close()


@pytest.fixture
def owner(database_urls):
    engine = create_engine(database_urls[0])
    with engine.begin() as connection:
        connection.execute(
            text("TRUNCATE m3.notification_outbox, m3.ticket_events, m3.tickets CASCADE")
        )
        connection.execute(text("ALTER SEQUENCE m3.ticket_seq RESTART"))
    yield engine
    engine.dispose()


@pytest.fixture
def clock():
    return Clock()


@pytest.fixture
def d():
    return FakeD()


@pytest.fixture
def m1():
    return FakeM1()


@pytest.fixture
def settings(database_urls):
    return Settings(
        database_url=database_urls[1],
        d_base_url="http://d.test",
        m1_base_url="http://m1.test",
        m1_service_token="synthetic-test-service-token",
    )


@pytest.fixture
def app(owner, settings, clock, d, m1):
    http = httpx.Client(transport=router(d, m1))
    return create_app(settings=settings, clock=clock, http=http)


@pytest.fixture
def client(app):
    with TestClient(app) as client:
        yield client


@pytest.fixture
def repairs(app):
    return app.state.repairs


def auth(key):
    return {"Authorization": "Bearer tok-" + key}


class Flow:
    """Small helper that drives tickets through the public API."""

    def __init__(self, client, clock):
        self.client, self.clock = client, clock

    def call(self, who, method, path, expect=None, **kwargs):
        response = self.client.request(method, "/api/v1" + path, headers=auth(who), **kwargs)
        if expect is not None:
            assert response.status_code == expect, response.text
        return response

    def report(self, who="student", room="room-demo-101", **extra):
        body = {"room_id": room, "description": "Broken ceiling light", **extra}
        return self.call(who, "POST", "/tickets", 201, json=body).json()["id"]

    def assigned(self, **extra):
        ticket_id = self.report(**extra)
        self.call(
            "dispatcher",
            "POST",
            f"/tickets/{ticket_id}/dispatch",
            200,
            json={"technician_id": "user-technician"},
        )
        return ticket_id

    def started(self, **extra):
        ticket_id = self.assigned(**extra)
        self.start(ticket_id, 200)
        return ticket_id

    def start(self, ticket_id, expect=None, who="tech", hours=3, **extra):
        body = {
            "expected_completion": (self.clock.now + timedelta(hours=hours)).isoformat(),
            **extra,
        }
        return self.call(who, "POST", f"/tickets/{ticket_id}/start", expect, json=body)

    def pending(self, **extra):
        ticket_id = self.started(**extra)
        self.call("tech", "POST", f"/tickets/{ticket_id}/complete", 200, json={"note": "Replaced"})
        return ticket_id

    def get(self, ticket_id, who="admin"):
        return self.call(who, "GET", f"/tickets/{ticket_id}", 200).json()


@pytest.fixture
def flow(client, clock):
    return Flow(client, clock)


def booking(booking_id, room="room-demo-101"):
    return {
        "booking_id": booking_id,
        "room_id": room,
        "seat_id": "seat-" + booking_id,
        "status": "upcoming",
        "holder_role": "student",
    }
