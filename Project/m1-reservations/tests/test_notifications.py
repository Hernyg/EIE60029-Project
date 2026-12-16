"""Scheduled reminder behavior (M1-R07) against a migrated PostgreSQL database."""

import json
from datetime import datetime, timedelta

import httpx
from conftest import at, user
from sqlalchemy import text

SEAT = "seat-demo-101-01"
PRE = "booking_start_reminder"
LATE = "booking_check_in_reminder"


def make_booking(api, clock, starts=None):
    starts = starts or at(3, 10)
    clock.set(starts - timedelta(hours=1))
    booking = api.book("student", SEAT, starts, starts + timedelta(hours=1), 201).json()
    return booking["id"], starts


def outbox(owner):
    with owner.connect() as connection:
        return (
            connection.execute(
                text("""SELECT id, booking_id, recipient_user_id, kind, delivered_at
                    FROM m1.notification_outbox ORDER BY id""")
            )
            .mappings()
            .all()
        )


def test_reminders_are_queued_once_at_each_deadline(api, app, owner, clock):
    booking, starts = make_booking(api, clock)
    notifications = app.state.notifications

    clock.set(starts - timedelta(minutes=15, seconds=1))
    assert notifications.enqueue_due() == 0
    clock.advance(seconds=1)
    assert notifications.enqueue_due() == 1
    assert notifications.enqueue_due() == 0
    clock.set(starts + timedelta(minutes=9, seconds=59))
    assert notifications.enqueue_due() == 0
    clock.advance(seconds=1)
    assert notifications.enqueue_due() == 1
    assert notifications.enqueue_due() == 0
    assert [(item["booking_id"], item["kind"]) for item in outbox(owner)] == [
        (booking, PRE),
        (booking, LATE),
    ]


def test_checked_in_cancelled_and_expired_bookings_do_not_queue_reminders(api, app, owner, clock):
    booking, starts = make_booking(api, clock)
    cancelled = api.book("student2", "seat-demo-101-02", starts, starts + timedelta(hours=1), 201)
    other = api.book("teacher", "seat-demo-101-03", starts, starts + timedelta(hours=1), 201)
    assert (
        api.client.post(
            f"/api/v1/bookings/{cancelled.json()['id']}/cancel", headers=user("student2")
        ).status_code
        == 200
    )
    # An existing check-in written by the attendance feature. We only exercise reminder logic.
    with owner.begin() as connection:
        connection.execute(
            text("UPDATE m1.bookings SET status='checked_in' WHERE id=:id"), {"id": booking}
        )
    notifications = app.state.notifications
    clock.set(starts + timedelta(minutes=10))
    assert notifications.enqueue_due() == 1
    assert [(item["booking_id"], item["kind"]) for item in outbox(owner)] == [
        (other.json()["id"], LATE)
    ]
    clock.set(starts + timedelta(minutes=15))
    assert notifications.enqueue_due() == 0


def test_failed_receipt_resumes_with_the_same_key_and_never_marks_a_stale_reminder(
    api, app, owner, clock
):
    booking, starts = make_booking(api, clock)
    notifications = app.state.notifications
    calls = []

    def intake(request):
        assert request.url.path == "/api/v1/internal/notifications"
        assert request.headers["X-Service-Token"] == "test-m1-d-token"
        body = json.loads(request.content)
        assert body["template"] == PRE
        assert body["recipient_id"] == "user-student"
        assert body["subject_id"] == booking
        assert datetime.fromisoformat(body["valid_until"]) == starts
        calls.append(body)
        if len(calls) == 1:
            return httpx.Response(503)
        return httpx.Response(
            200, json={"source": "m1", "event_id": body["event_id"], "state": "queued"}
        )

    clock.set(starts - timedelta(minutes=15))
    assert notifications.enqueue_due() == 1
    with httpx.Client(transport=httpx.MockTransport(intake)) as http:
        assert notifications.deliver_pending(http) == 0
        assert outbox(owner)[0]["delivered_at"] is None
        assert notifications.deliver_pending(http) == 1
        assert outbox(owner)[0]["delivered_at"] == clock()
        assert notifications.deliver_pending(http) == 0
        clock.set(starts + timedelta(minutes=10))
        assert notifications.enqueue_due() == 1
        clock.set(starts + timedelta(minutes=15))
        assert notifications.deliver_pending(http) == 0
        assert outbox(owner)[1]["delivered_at"] is None
    assert len(calls) == 2 and calls[0] == calls[1]
