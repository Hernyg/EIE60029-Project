"""M3-AC-F1, F3 and recovery behaviour when M1 or D misbehave."""

from conftest import booking
from sqlalchemy import text
from tests_helpers import denied_codes  # noqa: F401


def event_outcomes(owner, ticket_id, transition):
    with owner.connect() as conn:
        return [
            r[0]
            for r in conn.execute(
                text("""SELECT outcome FROM m3.ticket_events
                    WHERE ticket_id=:id AND transition=:t ORDER BY id"""),
                {"id": ticket_id, "t": transition},
            )
        ]


def test_f1_m1_down_at_start_keeps_ticket_assigned_and_retry_succeeds(flow, m1, owner):
    ticket_id = flow.assigned()
    m1.down = True
    error = flow.start(ticket_id, 503).json()["error"]
    assert error["code"] == "AVAILABILITY_UNAVAILABLE"
    assert flow.get(ticket_id)["status"] == "assigned" and not m1.active(ticket_id)
    assert event_outcomes(owner, ticket_id, "M3-W-T04") == ["failed"]

    m1.down = False
    assert flow.start(ticket_id, 200).json()["status"] == "in_repair"
    assert m1.active(ticket_id)
    assert event_outcomes(owner, ticket_id, "M3-W-T04") == ["failed", "allowed"]


def test_f1b_lost_response_after_m1_committed_is_recovered_without_repeating(flow, m1):
    m1.bookings = [booking("bk-1")]
    ticket_id = flow.assigned()
    token = flow.start(ticket_id, 409).json()["error"]["details"]["conflict_token"]
    m1.lose_next_put_response = True
    flow.start(ticket_id, 503, confirm_cancellations=True, conflict_token=token)
    assert m1.active(ticket_id) and flow.get(ticket_id)["status"] == "assigned"  # uncertain

    # The retry finds M1's existing restriction (GET status) and adopts it.
    adopted = flow.start(ticket_id, 200, confirm_cancellations=True, conflict_token=token).json()
    assert adopted["status"] == "in_repair"
    assert [b["booking_id"] for b in adopted["cancelled_bookings"]] == ["bk-1"]
    assert len([c for c in m1.calls if c[0] == "PUT"]) == 1  # no second request


def test_f1c_d_down_blocks_all_actions_without_state_change(flow, d):
    ticket_id = flow.assigned()
    d.down = True
    response = flow.call(
        "tech",
        "POST",
        f"/tickets/{ticket_id}/start",
        None,
        json={"expected_completion": "2030-01-01T00:00:00+00:00"},
    )
    assert response.status_code == 503
    d.down = False
    assert flow.get(ticket_id)["status"] == "assigned"


def test_accept_fails_closed_when_m1_cannot_release(flow, m1, owner):
    ticket_id = flow.pending()
    m1.fail_release = True
    refused = flow.call("student", "POST", f"/tickets/{ticket_id}/accept", 503)
    assert refused.json()["error"]["code"] == "AVAILABILITY_UNAVAILABLE"
    assert flow.get(ticket_id)["status"] == "pending_acceptance" and m1.active(ticket_id)
    assert event_outcomes(owner, ticket_id, "M3-W-T06") == ["failed"]

    m1.fail_release = False
    flow.call("student", "POST", f"/tickets/{ticket_id}/accept", 200)
    assert not m1.active(ticket_id)


def test_sweep_leaves_ticket_pending_when_m1_cannot_release_then_retries(flow, repairs, m1, clock):
    ticket_id = flow.pending()
    clock.advance(hours=48)
    m1.fail_release = True
    assert repairs.sweep() == {
        "auto_accepted": 0,
        "auto_accept_failed": 1,
        "escalated": 0,
        "overruns": 0,
    }
    assert flow.get(ticket_id)["status"] == "pending_acceptance" and m1.active(ticket_id)
    m1.fail_release = False
    assert repairs.sweep()["auto_accepted"] == 1
    assert flow.get(ticket_id)["status"] == "closed"


def test_admin_cancel_in_repair_fails_closed_when_release_fails(flow, m1):
    ticket_id = flow.started()
    m1.fail_release = True
    flow.call("admin", "POST", f"/tickets/{ticket_id}/cancel", 503, json={"reason": "Duplicate"})
    assert flow.get(ticket_id)["status"] == "in_repair" and m1.active(ticket_id)


def test_f3_rejection_reopens_keeps_room_blocked_and_second_rejection_escalates(flow, m1, owner):
    ticket_id = flow.pending()
    first = flow.call(
        "student", "POST", f"/tickets/{ticket_id}/reject", 200, json={"reason": "Light still dark"}
    ).json()
    assert first["status"] == "in_repair" and first["reopen_count"] == 1
    assert first["escalation_level"] == 0
    assert m1.active(ticket_id) and not [c for c in m1.calls if c[0] == "DELETE"]

    flow.call("tech", "POST", f"/tickets/{ticket_id}/complete", 200, json={"note": "Retried"})
    second = flow.call(
        "student", "POST", f"/tickets/{ticket_id}/reject", 200, json={"reason": "Still dark"}
    ).json()
    assert second["reopen_count"] == 2 and second["escalation_level"] == 2
    with owner.connect() as conn:
        kinds = {
            (r.kind, r.recipient_role)
            for r in conn.execute(text("SELECT kind, recipient_role FROM m3.notification_outbox"))
        }
    assert ("escalation_level_2", "administrator") in kinds
    assert ("repair_rejected", "dispatcher") in kinds
    assert m1.active(ticket_id)


def test_reject_needs_a_reason(flow):
    ticket_id = flow.pending()
    flow.call("student", "POST", f"/tickets/{ticket_id}/reject", 422, json={"reason": ""})
    assert flow.get(ticket_id)["status"] == "pending_acceptance"


def test_two_open_tickets_for_one_room_are_independent(flow, m1):
    first, second = flow.started(), flow.started()
    flow.call("tech", "POST", f"/tickets/{first}/complete", 200, json={"note": "done"})
    flow.call("student", "POST", f"/tickets/{first}/accept", 200)
    assert not m1.active(first) and m1.active(second)  # closing one releases only its own
