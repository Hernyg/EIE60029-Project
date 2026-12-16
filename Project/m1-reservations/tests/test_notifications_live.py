"""Opt-in cross-service delivery check against a synthetic D capture environment."""

import json
import os
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import httpx
import pytest
from conftest import setting
from test_notifications import make_booking, outbox

ORIGIN = os.getenv("TEST_D_NOTIFICATION_CAPTURE_ORIGIN")


@pytest.mark.skipif(not ORIGIN, reason="Requires a local D notification capture environment")
def test_m1_outbox_receives_a_real_idempotent_d_capture_receipt(app, api, owner, clock):
    next_slot = (datetime.now(ZoneInfo("Asia/Shanghai")) + timedelta(hours=2)).replace(
        minute=0, second=0, microsecond=0
    )
    while next_slot.weekday() >= 5 or not 9 <= next_slot.hour <= 18:
        next_slot += timedelta(hours=1)
    booking_id, starts = make_booking(api, clock, next_slot)
    notifications = app.state.notifications
    notifications.settings.d_base_url = ORIGIN
    notifications.settings.d_service_token = setting("M1_D_SERVICE_TOKEN")
    clock.set(starts - timedelta(minutes=15))
    assert notifications.enqueue_due() == 1

    receipts = []
    events = []

    def inspect_request(request):
        events.append(json.loads(request.content))

    def inspect_receipt(response):
        response.read()
        response.raise_for_status()
        receipts.append(response.json())

    with httpx.Client(
        event_hooks={"request": [inspect_request], "response": [inspect_receipt]}
    ) as http:
        assert notifications.deliver_pending(http) == 1
    (receipt,) = receipts
    (event,) = events
    assert receipt == {"source": "m1", "event_id": event["event_id"], "state": "captured"}
    assert event["subject_id"] == booking_id
    assert datetime.fromisoformat(event["valid_until"]) == starts
    assert outbox(owner)[0]["delivered_at"] == clock()

    # Simulate an acknowledgement lost at the caller using the same event, without requeueing D.
    with httpx.Client() as http:
        retry = http.post(
            f"{ORIGIN}/api/v1/internal/notifications",
            headers={"X-Service-Token": setting("M1_D_SERVICE_TOKEN")},
            json=event,
        )
    assert retry.status_code == 200 and retry.json() == receipt
