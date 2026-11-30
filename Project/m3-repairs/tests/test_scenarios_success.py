"""M3-AC-S1..S4 (Notes/meetings/m3-repair-workflow-draft.md section 11)."""

from datetime import datetime, timedelta

from conftest import auth, booking
from sqlalchemy import text


def events(owner, ticket_id):
    with owner.connect() as conn:
        return [
            dict(r)
            for r in conn.execute(
                text("SELECT * FROM m3.ticket_events WHERE ticket_id=:id ORDER BY id"),
                {"id": ticket_id},
            ).mappings()
        ]


def test_s1_happy_path_blocks_room_until_acceptance(flow, m1, clock, owner):
    ticket_id = flow.assigned()
    assert not m1.active(ticket_id)  # not blocked before repair starts

    started = flow.start(ticket_id, 200).json()
    assert started["status"] == "in_repair" and m1.active(ticket_id)
    put = next(c for c in m1.calls if c[0] == "PUT")
    assert put[1] == f"/api/v1/restrictions/M3_REPAIR/{ticket_id}"
    assert put[2]["x-acting-user"] == "user-technician"
    assert put[4]["room_id"] == "room-demo-101" and put[4]["ends_at"] is None
    assert put[4]["on_booking_conflict"] == "cancel"
    assert put[4]["checked_in_occupants"] == "end"  # default occupant decision is "leave"

    clock.advance(hours=2)
    done = flow.call(
        "tech", "POST", f"/tickets/{ticket_id}/complete", 200, json={"note": "Replaced fitting"}
    ).json()
    assert done["status"] == "pending_acceptance"
    assert datetime.fromisoformat(done["acceptance_deadline"]) == clock.now + timedelta(hours=48)
    assert m1.active(ticket_id)  # completion alone does not reopen the room

    accepted = flow.call("student", "POST", f"/tickets/{ticket_id}/accept", 200).json()
    assert accepted["status"] == "closed" and accepted["closure_reason"] == "accepted"
    assert not m1.active(ticket_id)
    delete = [c for c in m1.calls if c[0] == "DELETE"]
    assert len(delete) == 1 and delete[0][3] == {"reason": "M3_ACCEPTED"}
    assert [e["transition"] for e in events(owner, ticket_id)] == [
        "M3-W-T01",
        "M3-W-T02",
        "M3-W-T04",
        "M3-W-T05",
        "M3-W-T06",
    ]


def test_s2_conflicts_need_explicit_confirmation(flow, m1, owner):
    m1.bookings = [booking("bk-1001"), booking("bk-1002")]
    ticket_id = flow.assigned()

    warning = flow.start(ticket_id, 409).json()["error"]
    assert warning["code"] == "CONFLICTS_REQUIRE_CONFIRMATION"
    assert {b["booking_id"] for b in warning["details"]["bookings"]} == {"bk-1001", "bk-1002"}
    assert flow.get(ticket_id)["status"] == "assigned"
    assert len(m1.bookings) == 2 and not m1.active(ticket_id)  # nothing cancelled or blocked

    started = flow.start(
        ticket_id,
        200,
        confirm_cancellations=True,
        conflict_token=warning["details"]["conflict_token"],
        occupant_decision="remain",
    ).json()
    assert started["status"] == "in_repair" and started["occupant_decision"] == "remain"
    assert {b["booking_id"] for b in started["cancelled_bookings"]} == {"bk-1001", "bk-1002"}
    assert started["cancellations_confirmed_by"] == "user-technician"
    assert m1.bookings == []
    put = next(c for c in m1.calls if c[0] == "PUT")
    assert put[4]["checked_in_occupants"] == "remain"
    allowed = [e for e in events(owner, ticket_id) if e["transition"] == "M3-W-T04"]
    assert allowed[0]["detail"]["cancelled_booking_ids"] == ["bk-1001", "bk-1002"]


def test_s3_auto_accept_only_after_deadline(flow, repairs, m1, clock, owner):
    ticket_id = flow.pending()
    clock.advance(hours=47, minutes=59)
    assert repairs.sweep()["auto_accepted"] == 0
    assert flow.get(ticket_id)["status"] == "pending_acceptance" and m1.active(ticket_id)

    clock.advance(minutes=1)
    assert repairs.sweep()["auto_accepted"] == 1
    ticket = flow.get(ticket_id)
    assert ticket["status"] == "closed" and ticket["closure_reason"] == "auto_accepted"
    assert not m1.active(ticket_id)
    assert [c[3] for c in m1.calls if c[0] == "DELETE"] == [{"reason": "M3_AUTO_ACCEPTED"}]
    closing = events(owner, ticket_id)[-1]
    assert closing["transition"] == "M3-W-T07" and closing["actor_id"] is None
    assert repairs.sweep()["auto_accepted"] == 0  # a second sweep changes nothing


def test_s4_withdrawal_before_repair_fences_its_own_m1_source(flow, m1):
    ticket_id = flow.assigned()
    cancelled = flow.call("student", "POST", f"/tickets/{ticket_id}/cancel", 200, json={}).json()
    assert cancelled["status"] == "cancelled" and cancelled["cancelled_by"] == "user-student"
    assert [(call[0], call[1]) for call in m1.calls] == [
        ("DELETE", f"/api/v1/restrictions/M3_REPAIR/{ticket_id}")
    ]
    assert ticket_id in m1.tombstones


def test_withdrawal_before_assignment_never_touches_m1(flow, m1):
    ticket = flow.report()
    flow.call("student", "POST", f"/tickets/{ticket}/cancel", 200, json={})
    assert not m1.calls


def test_dispatcher_can_reassign_and_notifications_are_queued(flow, owner):
    ticket_id = flow.assigned()
    flow.call(
        "dispatcher",
        "POST",
        f"/tickets/{ticket_id}/dispatch",
        200,
        json={"technician_id": "user-technician2"},
    )
    assert flow.get(ticket_id)["technician_id"] == "user-technician2"
    with owner.connect() as conn:
        kinds = {
            (r.kind, r.recipient_user_id, r.recipient_role)
            for r in conn.execute(
                text("SELECT kind, recipient_user_id, recipient_role FROM m3.notification_outbox")
            )
        }
    assert ("ticket_reported", None, "dispatcher") in kinds
    assert ("ticket_assigned", "user-technician2", None) in kinds
    assert ("ticket_reassigned_away", "user-technician", None) in kinds


def test_rating_once_within_window_by_requester_only(flow, repairs, clock):
    ticket_id = flow.pending()
    flow.call("student", "POST", f"/tickets/{ticket_id}/accept", 200)
    flow.call("student2", "POST", f"/tickets/{ticket_id}/rating", 403, json={"rating": 5})
    flow.call(
        "student",
        "POST",
        f"/tickets/{ticket_id}/rating",
        200,
        json={"rating": 4, "comment": "Fixed"},
    )
    assert (
        flow.call(
            "student", "POST", f"/tickets/{ticket_id}/rating", 409, json={"rating": 5}
        ).json()["error"]["code"]
        == "ALREADY_RATED"
    )

    late = flow.pending()
    flow.call("student", "POST", f"/tickets/{late}/accept", 200)
    clock.advance(days=7, minutes=1)
    assert (
        flow.call("student", "POST", f"/tickets/{late}/rating", 409, json={"rating": 3}).json()[
            "error"
        ]["code"]
        == "RATING_WINDOW_CLOSED"
    )


def test_unauthenticated_requests_are_refused(client):
    assert client.get("/api/v1/tickets").status_code == 401
    assert client.get("/api/v1/tickets", headers=auth("nobody")).status_code == 401
