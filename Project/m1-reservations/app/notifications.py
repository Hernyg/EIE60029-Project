"""Queue M1-R07 reminders and forward M1 notification events to D."""

import hashlib
import logging
from datetime import UTC

import httpx
from sqlalchemy import text

logger = logging.getLogger(__name__)


class Notifications:
    def __init__(self, engine, settings, clock):
        self.engine = engine
        self.settings = settings
        self.clock = clock
        self.cursor = 0

    def enqueue_due(self):
        now = self.clock()
        with self.engine.begin() as connection:
            return connection.execute(
                text("""
                    WITH due AS (
                        SELECT id, user_id, starts_at,
                               CASE WHEN starts_at > :now THEN 'booking_start_reminder'
                                    ELSE 'booking_check_in_reminder' END AS kind
                        FROM m1.bookings
                        WHERE status = 'upcoming' AND (
                            (starts_at > :now AND starts_at - interval '15 minutes' <= :now
                             AND created_at <= starts_at - interval '15 minutes')
                            OR
                            (starts_at + interval '10 minutes' <= :now
                             AND starts_at + interval '15 minutes' > :now)
                        )
                        ORDER BY id
                        FOR UPDATE SKIP LOCKED
                    )
                    INSERT INTO m1.notification_outbox
                        (created_at, booking_id, recipient_user_id, kind, payload)
                    SELECT :now, id, user_id, kind, jsonb_build_object('starts_at', starts_at)
                    FROM due
                    ON CONFLICT (booking_id, kind) DO NOTHING
                """),
                {"now": now},
            ).rowcount

    def deliver_pending(self, http, should_stop=lambda: False):
        if not self.settings.d_service_token:
            return 0
        with self.engine.connect() as connection:
            # Already obsolete reminders stay in the outbox, but are not offered to D.
            pending = (
                connection.execute(
                    text("""
                    SELECT o.id, o.created_at, o.booking_id, o.recipient_user_id, o.kind,
                           CASE o.kind
                           WHEN 'booking_start_reminder' THEN b.starts_at
                           WHEN 'booking_check_in_reminder' THEN b.starts_at + interval '15 minutes'
                           END AS expires_at
                    FROM m1.notification_outbox o
                    JOIN m1.bookings b ON b.id = o.booking_id
                    WHERE o.delivered_at IS NULL AND (
                        CASE o.kind
                        WHEN 'booking_start_reminder' THEN
                            b.status = 'upcoming' AND b.starts_at > :now
                        WHEN 'booking_check_in_reminder' THEN
                            b.status = 'upcoming' AND b.starts_at + interval '15 minutes' > :now
                        ELSE TRUE
                        END
                    )
                    ORDER BY CASE WHEN o.id > :cursor THEN 0 ELSE 1 END, o.id
                    LIMIT 20
                """),
                    {"now": self.clock(), "cursor": self.cursor},
                )
                .mappings()
                .all()
            )

        delivered = 0
        endpoint = f"{self.settings.d_base_url.rstrip('/')}/api/v1/internal/notifications"
        for event in pending:
            if should_stop():
                break
            self.cursor = event["id"]
            expires_at = event["expires_at"]
            if expires_at is not None and expires_at <= self.clock():
                continue
            created_at = event["created_at"].astimezone(UTC).isoformat()
            material = f"{event['id']}:{created_at}".encode()
            event_id = f"m1-{hashlib.sha256(material).hexdigest()}"
            payload = {
                "event_id": event_id,
                "recipient_id": event["recipient_user_id"],
                "template": event["kind"],
                "subject_id": event["booking_id"],
            }
            if expires_at is not None:
                payload["valid_until"] = expires_at.astimezone(UTC).isoformat()
            try:
                response = http.post(
                    endpoint,
                    headers={"X-Service-Token": self.settings.d_service_token},
                    json=payload,
                )
                if response.status_code >= 500:
                    logger.warning("D notification intake unavailable; retrying.")
                    break
                if response.status_code not in (200, 201):
                    logger.warning("D rejected an M1 notification (%s).", response.status_code)
                    continue
                receipt = response.json()
            except httpx.RequestError:
                logger.warning("D notification intake unreachable; retrying.")
                break
            except ValueError:
                logger.warning("D returned an invalid notification receipt; retrying.")
                continue
            if (
                not isinstance(receipt, dict)
                or receipt.get("source") != "m1"
                or receipt.get("event_id") != event_id
                or receipt.get("state") not in ("queued", "captured")
            ):
                logger.warning("D notification receipt mismatch; retrying.")
                continue
            with self.engine.begin() as connection:
                delivered += connection.execute(
                    text("""UPDATE m1.notification_outbox SET delivered_at = :now
                            WHERE id = :id AND delivered_at IS NULL"""),
                    {"now": self.clock(), "id": event["id"]},
                ).rowcount
        return delivered

    def run(self, stop, http):
        while not stop.wait(self.settings.notification_poll_seconds):
            try:
                self.enqueue_due()
                self.deliver_pending(http, stop.is_set)
            except Exception as exc:
                logger.error("M1 notification sweep failed (%s); retrying.", type(exc).__name__)
