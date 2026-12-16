import os
import uuid
from datetime import UTC, datetime
from pathlib import Path

import psycopg
import pytest
from alembic import command
from alembic.config import Config
from dotenv import dotenv_values
from fastapi.testclient import TestClient
from psycopg import sql
from sqlalchemy import create_engine, text

from app.main import create_app
from app.settings import Settings
from seeds.demo import seed

LOCAL = dotenv_values(Path(__file__).resolve().parents[2] / ".env")
# Synthetic test-only M2 -> D service credential (EIE-69); never a deployed secret.
M2_SERVICE_TOKEN = "synthetic-m2-service-token-" + "x" * 16
M1_SERVICE_TOKEN = "synthetic-m1-to-d-" + "x" * 26
M3_SERVICE_TOKEN = "synthetic-m3-to-d-" + "x" * 26


class Clock:
    now = datetime(2026, 11, 3, 12, tzinfo=UTC)

    def __call__(self):
        return self.now


@pytest.fixture(scope="session")
def database_urls():
    """Create a disposable database, never truncate the developer's campus database."""
    host = os.getenv("TEST_DB_HOST", "127.0.0.1")
    port = int(os.getenv("TEST_DB_PORT", "55432"))
    password = os.getenv("POSTGRES_PASSWORD") or LOCAL["POSTGRES_PASSWORD"]
    name = "eie65_test_" + uuid.uuid4().hex
    admin = psycopg.connect(
        host=host, port=port, user="postgres", password=password, dbname="postgres", autocommit=True
    )
    admin.execute(sql.SQL("CREATE DATABASE {} OWNER d_owner").format(sql.Identifier(name)))
    from sqlalchemy import URL

    def url(user, key):
        return URL.create(
            "postgresql+psycopg",
            username=user,
            password=os.getenv(key) or LOCAL[key],
            host=host,
            port=port,
            database=name,
        ).render_as_string(hide_password=False)

    urls = (url("d_owner", "D_OWNER_PASSWORD"), url("d_app", "D_APP_PASSWORD"))
    try:
        config = Config("alembic.ini")
        config.attributes["database_url"] = urls[0]
        command.upgrade(config, "head")
        yield urls
    finally:
        admin.execute(sql.SQL("DROP DATABASE {} WITH (FORCE)").format(sql.Identifier(name)))
        admin.close()


@pytest.fixture
def owner(database_urls):
    engine = create_engine(database_urls[0])
    with engine.begin() as connection:
        connection.execute(
            text("""TRUNCATE d.campuses, d.rooms, d.audit_events, d.sessions,
          d.login_buckets, d.user_roles, d.role_permissions, d.users,
          d.roles, d.departments RESTART IDENTITY CASCADE""")
        )
    seed(engine, "Synthetic-test-password-123!")
    yield engine
    engine.dispose()


@pytest.fixture
def clock():
    return Clock()


@pytest.fixture
def application(owner, database_urls, clock):
    settings = Settings(
        database_url=database_urls[1],
        csrf_secret="test-key-" * 8,
        origin="http://testserver",
        m2_service_token=M2_SERVICE_TOKEN,
        m1_service_token=M1_SERVICE_TOKEN,
        m3_service_token=M3_SERVICE_TOKEN,
    )
    app = create_app(settings=settings, clock=clock)
    yield app


@pytest.fixture
def client(application):
    with TestClient(application) as client:
        yield client


def api_login(client, identifier="DEMO-STUDENT-001", password="Synthetic-test-password-123!"):
    return client.post(
        "/api/v1/auth/login",
        json={"identifier": identifier, "password": password, "transport": "bearer"},
    )


def bearer(client, identifier="DEMO-STUDENT-001"):
    response = api_login(client, identifier)
    assert response.status_code == 200, response.text
    return {"Authorization": "Bearer " + response.json()["access_token"]}
