import hashlib
import os
import uuid
from datetime import UTC, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import httpx
import psycopg
import pytest
from alembic import command
from alembic.config import Config
from dotenv import dotenv_values
from fakes import FakeD
from fastapi.testclient import TestClient
from psycopg import sql
from sqlalchemy import URL, create_engine, text

from app.main import create_app
from app.settings import Settings
from seeds.demo import seed

LOCAL = dotenv_values(Path(__file__).resolve().parents[2] / ".env")
SHANGHAI = ZoneInfo("Asia/Shanghai")
M2_TOKEN, M3_TOKEN = "test-m2-service-token", "test-m3-service-token"


def at(day, hour, minute=0):
    """Local Asia/Shanghai time on 2026-11-<day> (3 November 2026 is a Tuesday, as in A1-A6)."""
    return datetime(2026, 11, day, hour, minute, tzinfo=SHANGHAI)


class Clock:
    def __init__(self):
        self.now = at(3, 7).astimezone(UTC)

    def __call__(self):
        return self.now

    def set(self, value):
        self.now = value.astimezone(UTC)

    def advance(self, **kwargs):
        self.now = self.now + timedelta(**kwargs)


def setting(key):
    return os.getenv(key) or LOCAL.get(key)


@pytest.fixture(scope="session")
def database_urls():
    """Create a disposable database; the developer's campus databases are never touched."""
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
    for role, key in [("m1_owner", "M1_OWNER_PASSWORD"), ("m1_app", "M1_APP_PASSWORD")]:
        # Roles from the shared provisioning use their configured password; roles this suite
        # creates get one derived from the admin password, so repeated runs agree.
        derived = hashlib.sha256(f"{setting('POSTGRES_PASSWORD')}:{role}".encode()).hexdigest()
        passwords[role] = setting(key) or derived
        if not admin.execute("SELECT 1 FROM pg_roles WHERE rolname=%s", (role,)).fetchone():
            admin.execute(
                sql.SQL("CREATE ROLE {} LOGIN PASSWORD {}").format(
                    sql.Identifier(role), sql.Literal(passwords[role])
                )
            )
    name = "m1_test_" + uuid.uuid4().hex
    admin.execute(sql.SQL("CREATE DATABASE {} OWNER m1_owner").format(sql.Identifier(name)))

    def url(role):
        return URL.create(
            "postgresql+psycopg",
            username=role,
            password=passwords[role],
            host=host,
            port=port,
            database=name,
        ).render_as_string(hide_password=False)

    urls = (url("m1_owner"), url("m1_app"))
    try:
        config = Config("alembic.ini")
        config.attributes["database_url"] = urls[0]
        command.upgrade(config, "head")  # replay from an empty database
        engine = create_engine(urls[0])
        seed(engine)
        engine.dispose()
        yield urls
    finally:
        admin.execute(sql.SQL("DROP DATABASE {} WITH (FORCE)").format(sql.Identifier(name)))
        admin.close()


@pytest.fixture
def owner(database_urls):
    engine = create_engine(database_urls[0])
    with engine.begin() as connection:
        connection.execute(
            text("TRUNCATE m1.notification_outbox, m1.restrictions, m1.bookings CASCADE")
        )
        connection.execute(text("ALTER SEQUENCE m1.booking_seq RESTART"))
    yield engine
    engine.dispose()


@pytest.fixture
def clock():
    return Clock()


@pytest.fixture
def d():
    return FakeD()


@pytest.fixture
def settings(database_urls):
    return Settings(
        database_url=database_urls[1],
        d_base_url="http://d.test",
        m2_service_token=M2_TOKEN,
        m3_service_token=M3_TOKEN,
        check_in_secret="test-check-in-secret-" * 2,
        d_service_token="test-m1-d-token",
        notification_poll_seconds=0,
    )


@pytest.fixture
def app(owner, settings, clock, d):
    http = httpx.Client(transport=httpx.MockTransport(d.handle))
    return create_app(settings=settings, clock=clock, http=http)


@pytest.fixture
def client(app):
    with TestClient(app) as client:
        yield client


def user(key):
    return {"Authorization": "Bearer tok-" + key}


def service(source="M3_REPAIR", acting="user-technician"):
    token = {"M2_APPROVAL": M2_TOKEN, "M3_REPAIR": M3_TOKEN}[source]
    return {"Authorization": "Bearer " + token, "X-Acting-User": acting}


class Api:
    """Drives M1 through its public HTTP API only."""

    def __init__(self, client):
        self.client = client

    def book(self, who, seat, starts, ends, expect=None, key=None):
        headers = user(who) | ({"Idempotency-Key": key} if key else {})
        response = self.client.post(
            "/api/v1/bookings",
            headers=headers,
            json={"seat_id": seat, "starts_at": starts.isoformat(), "ends_at": ends.isoformat()},
        )
        if expect is not None:
            assert response.status_code == expect, response.text
        return response

    def restrict(self, source, record, body, expect=None, acting="user-technician"):
        response = self.client.put(
            f"/api/v1/restrictions/{source}/{record}", headers=service(source, acting), json=body
        )
        if expect is not None:
            assert response.status_code == expect, response.text
        return response

    def release(self, source, record, reason=None, expect=204):
        params = {"reason": reason} if reason else {}
        response = self.client.delete(
            f"/api/v1/restrictions/{source}/{record}", headers=service(source), params=params
        )
        assert response.status_code == expect, response.text
        return response

    def preview(self, room, starts, ends=None, source="M3_REPAIR"):
        params = {"starts_at": starts.isoformat()}
        if ends is not None:
            params["ends_at"] = ends.isoformat()
        response = self.client.get(
            f"/api/v1/rooms/{room}/conflicts", headers=service(source), params=params
        )
        assert response.status_code == 200, response.text
        return response.json()

    def availability(self, who, room, starts, ends, **extra):
        params = {"room_id": room, "starts_at": starts.isoformat(), "ends_at": ends.isoformat()}
        response = self.client.get("/api/v1/availability", headers=user(who), params=params | extra)
        assert response.status_code == 200, response.text
        return {seat["id"]: seat for seat in response.json()["seats"]}


@pytest.fixture
def api(client):
    return Api(client)


def error_code(response):
    return response.json()["error"]["code"]
