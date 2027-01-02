"""Deliver durable D notification events through a configured SMTP relay."""

import asyncio
import hashlib
import logging
import smtplib
import ssl
from datetime import timedelta
from email.errors import HeaderParseError
from email.headerregistry import Address
from email.message import EmailMessage
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, SecretStr, ValidationError, model_validator
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

LOGGER = logging.getLogger(__name__)
REMINDERS = {
    "booking_start_reminder": "Your study-seat booking starts soon.",
    "booking_check_in_reminder": "Please check in for your study-seat booking.",
}
MESSAGE_TEXT = REMINDERS | {
    "classroom_approved": "Your classroom application was approved.",
    "classroom_expired": "Your classroom application expired before approval.",
    "classroom_repair_cancelled": "Your classroom booking was cancelled because of a repair.",
}


class SmtpConfiguration(BaseModel):
    model_config = ConfigDict(extra="forbid")

    host: str = Field(min_length=1, max_length=253)
    port: int = Field(default=587, ge=1, le=65535)
    tls: Literal["starttls", "implicit"] = "starttls"
    sender: str
    username: str | None = None
    password: SecretStr | None = None
    recipients: dict[str, str]

    @model_validator(mode="after")
    def validate_addresses_and_credentials(self):
        for value in (self.sender, *self.recipients.values()):
            try:
                address = Address(addr_spec=value)
            except (HeaderParseError, ValueError):
                raise ValueError("An SMTP mailbox must contain a valid address") from None
            if not address.username or not address.domain:
                raise ValueError("An SMTP mailbox must include a local part and domain")
        if bool(self.username) != bool(self.password and self.password.get_secret_value()):
            raise ValueError("Supply both SMTP username and password, or neither")
        return self


def smtp_configuration(path: Path | None) -> SmtpConfiguration | None:
    if path is None:
        return None
    try:
        return SmtpConfiguration.model_validate_json(path.read_bytes())
    except (OSError, ValidationError):
        raise ValueError("Configure a valid private SMTP configuration file") from None


def send_via_smtp(config, message):
    context = ssl.create_default_context()
    if config.tls == "implicit":
        relay = smtplib.SMTP_SSL(config.host, config.port, timeout=10, context=context)
    else:
        relay = smtplib.SMTP(config.host, config.port, timeout=10)
    try:
        if config.tls == "starttls":
            relay.starttls(context=context)
        if config.username:
            relay.login(config.username, config.password.get_secret_value())
        if relay.send_message(message):
            raise smtplib.SMTPException("SMTP recipient refused")
    finally:
        relay.close()


class NotificationDispatcher:
    def __init__(self, engine, config, clock, send=None):
        self.engine = engine
        self.config = config
        self.clock = clock
        self.send = send if send is not None else self.send_message

    def send_message(self, message):
        send_via_smtp(self.config, message)

    def prepare(self, event, recipient):
        message = EmailMessage()
        message["From"] = Address(addr_spec=self.config.sender)
        message["To"] = Address(addr_spec=recipient)
        message["Subject"] = "Campus resource notification"
        identity = f"{event['source']}:{event['event_id']}".encode()
        sender = Address(addr_spec=self.config.sender)
        message["Message-ID"] = f"<{hashlib.sha256(identity).hexdigest()}@{sender.domain}>"
        description = MESSAGE_TEXT.get(
            event["template"], "There is an update in the campus portal."
        )
        message.set_content(
            f"{description}\n\nOpen the campus portal for details.\n"
            f"Reference: {event['subject_id']}\n"
        )
        return message

    def deliver_one(self):
        now = self.clock()
        with self.engine.begin() as connection:
            event = (
                connection.execute(
                    text("""SELECT n.source, n.event_id, n.recipient_id, n.template, n.subject_id,
                               n.valid_until, u.active
                        FROM d.notification_events n JOIN d.users u ON u.id = n.recipient_id
                        WHERE n.state = 'queued' AND n.delivered_at IS NULL
                          AND n.delivery_suppressed_at IS NULL
                          AND (n.next_delivery_attempt_at IS NULL
                               OR n.next_delivery_attempt_at <= :now)
                        ORDER BY COALESCE(n.next_delivery_attempt_at, n.accepted_at),
                                 n.source, n.event_id
                        LIMIT 1 FOR UPDATE OF n SKIP LOCKED"""),
                    {"now": now},
                )
                .mappings()
                .one_or_none()
            )
            if event is None:
                return False
            recipient = self.config.recipients.get(event["recipient_id"])
            error = None
            suppressed = False
            if not event["active"]:
                error = "RECIPIENT_INACTIVE"
                suppressed = True
            elif event["valid_until"] is not None and event["valid_until"] <= now:
                error = "EVENT_EXPIRED"
                suppressed = True
            elif event["template"] in REMINDERS and event["valid_until"] is None:
                error = "REMINDER_MISSING_EXPIRY"
                suppressed = True
            elif not recipient:
                error = "RECIPIENT_UNMAPPED"
            else:
                try:
                    self.send(self.prepare(event, recipient))
                except (OSError, smtplib.SMTPException):
                    error = "SMTP_DELIVERY_FAILED"

            connection.execute(
                text("""UPDATE d.notification_events
                        SET delivered_at=:delivered, delivery_suppressed_at=:suppressed,
                            next_delivery_attempt_at=:retry, last_delivery_error=:error
                        WHERE source=:source AND event_id=:event_id"""),
                {
                    "source": event["source"],
                    "event_id": event["event_id"],
                    "delivered": self.clock() if not error else None,
                    "suppressed": now if suppressed else None,
                    "retry": now + timedelta(minutes=5) if error and not suppressed else None,
                    "error": error,
                },
            )
        return True

    async def run(self, stop):
        while not stop.is_set():
            try:
                if await asyncio.to_thread(self.deliver_one):
                    continue
            except SQLAlchemyError:
                LOGGER.warning("D notification database unavailable; retrying.")
            try:
                await asyncio.wait_for(stop.wait(), timeout=5)
            except TimeoutError:
                pass
