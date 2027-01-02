from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from threading import Event

from conftest import M1_SERVICE_TOKEN
from sqlalchemy import create_engine, text

from app.notification_delivery import NotificationDispatcher, SmtpConfiguration

EVENT = {
    "event_id": "smtp-outbox-test",
    "recipient_id": "user-student",
    "template": "booking_start_reminder",
    "subject_id": "booking-17",
    "valid_until": "2026-12-16T01:00:00+00:00",
}


def queue(client):
    response = client.post(
        "/api/v1/internal/notifications", json=EVENT, headers={"X-Service-Token": M1_SERVICE_TOKEN}
    )
    assert response.status_code == 201


def smtp(**overrides):
    return SmtpConfiguration(
        host="smtp.synthetic.invalid",
        sender="campus@example.invalid",
        recipients={"user-student": "student@example.invalid"},
        **overrides,
    )


def test_workers_send_only_once_under_a_concurrent_claim(client, database_urls):
    queue(client)
    entered = Event()
    release = Event()
    sent = []
    now = datetime(2026, 12, 16, tzinfo=UTC)
    engine = create_engine(database_urls[1])

    def send(message):
        sent.append(message)
        entered.set()
        assert release.wait(5)

    worker = NotificationDispatcher(engine, smtp(), lambda: now, send)
    try:
        with ThreadPoolExecutor(max_workers=2) as pool:
            first = pool.submit(worker.deliver_one)
            try:
                assert entered.wait(5)
                assert not pool.submit(worker.deliver_one).result(timeout=5)
            finally:
                release.set()
            assert first.result(timeout=5)
        assert not worker.deliver_one()
        [message] = sent
        assert str(message["To"]) == "student@example.invalid"
        assert "booking-17" in message.get_content()
        with engine.connect() as connection:
            accepted = connection.execute(
                text("SELECT delivered_at FROM d.notification_events WHERE event_id=:id"),
                {"id": EVENT["event_id"]},
            ).scalar_one()
        assert accepted == now
    finally:
        engine.dispose()


def test_retries_smtp_failure_with_same_message_id(client, database_urls):
    queue(client)
    sent = []
    clock = [datetime(2026, 12, 16, tzinfo=UTC)]
    engine = create_engine(database_urls[1])

    def send(message):
        sent.append(str(message["Message-ID"]))
        if len(sent) == 1:
            raise OSError("synthetic socket failure")

    worker = NotificationDispatcher(engine, smtp(), lambda: clock[0], send)
    try:
        assert worker.deliver_one()
        assert not worker.deliver_one()
        clock[0] += timedelta(minutes=5)
        assert worker.deliver_one()
        assert sent[0] == sent[1]
        assert not worker.deliver_one()
    finally:
        engine.dispose()


def test_unmapped_recipient_is_retained_without_an_email(client, database_urls):
    queue(client)
    engine = create_engine(database_urls[1])
    sent = []
    config = smtp().model_copy(update={"recipients": {}})
    try:
        worker = NotificationDispatcher(
            engine, config, lambda: datetime(2026, 12, 16, tzinfo=UTC), sent.append
        )
        assert worker.deliver_one()
        assert sent == []
        with engine.connect() as connection:
            row = connection.execute(
                text("SELECT state, delivered_at, last_delivery_error FROM d.notification_events")
            ).one()
        assert tuple(row) == ("queued", None, "RECIPIENT_UNMAPPED")
    finally:
        engine.dispose()


def test_expired_reminder_is_suppressed(client, database_urls):
    queue(client)
    engine = create_engine(database_urls[1])
    sent = []
    now = datetime(2026, 12, 16, 1, tzinfo=UTC)
    try:
        worker = NotificationDispatcher(engine, smtp(), lambda: now, sent.append)
        assert worker.deliver_one()
        assert not worker.deliver_one()
        assert sent == []
        with engine.connect() as connection:
            row = connection.execute(
                text(
                    "SELECT delivery_suppressed_at, last_delivery_error FROM d.notification_events"
                )
            ).one()
        assert tuple(row) == (now, "EVENT_EXPIRED")
    finally:
        engine.dispose()


def test_smtp_upgrade_precedes_authentication_and_message(monkeypatch):
    from email.message import EmailMessage

    from app.notification_delivery import send_via_smtp

    calls = []
    config = smtp(username="relay-user", password="synthetic-only")

    class SyntheticRelay:
        def __init__(self, host, port, *, timeout):
            calls.append(("connect", host, port, timeout))

        def starttls(self, *, context):
            assert context.check_hostname
            calls.append("tls")

        def login(self, username, password):
            assert password == "synthetic-only"
            calls.append(("login", username))

        def send_message(self, message):
            assert message["To"] == "study@example.invalid"
            calls.append("send")
            return {}

        def close(self):
            calls.append("close")

    messenger = EmailMessage()
    messenger["To"] = "study@example.invalid"
    monkeypatch.setattr("app.notification_delivery.smtplib.SMTP", SyntheticRelay)
    send_via_smtp(config, messenger)
    assert calls == [
        ("connect", "smtp.synthetic.invalid", 587, 10),
        "tls",
        ("login", "relay-user"),
        "send",
        "close",
    ]
