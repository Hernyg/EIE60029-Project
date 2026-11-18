"""M3-AC-R1..R5 plus permission and visibility rules."""

from concurrent.futures import ThreadPoolExecutor

import pytest
from conftest import auth
from tests_helpers import denied_codes


def test_r1_other_technician_cannot_start_or_complete(flow, m1, owner):
    ticket_id = flow.assigned()
    response = flow.start(ticket_id, 403, who="tech2")  # unrelated technician
    assert response.json()["error"]["code"] == "PERMISSION_DENIED"
    response = flow.start(ticket_id, 403, who="admin")  # can see the ticket but is no technician
    assert response.json()["error"]["code"] == "NOT_ASSIGNED_TECHNICIAN"
    assert flow.get(ticket_id)["status"] == "assigned" and m1.calls == []

    flow.start(ticket_id, 200)
    flow.call("tech2", "POST", f"/tickets/{ticket_id}/complete", 403, json={"note": "done"})
    assert flow.get(ticket_id)["status"] == "in_repair"
    assert denied_codes(owner, ticket_id) == [
        "PERMISSION_DENIED",
        "NOT_ASSIGNED_TECHNICIAN",
        "PERMISSION_DENIED",
    ]


def test_r2_conflicts_not_confirmed_or_stale_token_start_nothing(flow, m1):
    from conftest import booking

    m1.bookings = [booking("bk-1")]
    ticket_id = flow.assigned()
    flow.start(ticket_id, 409, confirm_cancellations=True, conflict_token="wrong")
    flow.start(ticket_id, 409, confirm_cancellations=False, conflict_token="tok:bk-1")
    assert flow.get(ticket_id)["status"] == "assigned"
    assert len(m1.bookings) == 1 and not m1.active(ticket_id)
    assert not [c for c in m1.calls if c[0] == "PUT"]


def test_r2b_bookings_changed_after_warning_forces_a_new_warning(flow, m1):
    from conftest import booking

    m1.bookings = [booking("bk-1")]
    ticket_id = flow.assigned()
    token = flow.start(ticket_id, 409).json()["error"]["details"]["conflict_token"]
    m1.bookings.append(booking("bk-2"))  # a booking appears between warning and confirmation

    # The preview inside start() sees the new booking, so the old token no longer matches.
    again = flow.start(ticket_id, 409, confirm_cancellations=True, conflict_token=token).json()
    assert {b["booking_id"] for b in again["error"]["details"]["bookings"]} == {"bk-1", "bk-2"}
    assert len(m1.bookings) == 2 and not m1.active(ticket_id)


def test_r3_requester_cannot_cancel_after_repair_starts_admin_can(flow, m1):
    ticket_id = flow.started()
    refused = flow.call("student", "POST", f"/tickets/{ticket_id}/cancel", 403, json={})
    assert refused.json()["error"]["code"] == "ADMIN_ONLY_AFTER_REPAIR_START"
    assert flow.get(ticket_id)["status"] == "in_repair" and m1.active(ticket_id)

    flow.call("admin", "POST", f"/tickets/{ticket_id}/cancel", 422, json={})  # reason required
    cancelled = flow.call(
        "admin", "POST", f"/tickets/{ticket_id}/cancel", 200, json={"reason": "Duplicate report"}
    ).json()
    assert cancelled["status"] == "cancelled" and not m1.active(ticket_id)
    assert [c[3] for c in m1.calls if c[0] == "DELETE"] == [{"reason": "M3_CANCELLED"}]


def test_r4_decision_after_auto_accept_is_refused_followup_allowed_for_seven_days(
    flow, repairs, clock
):
    ticket_id = flow.pending()
    clock.advance(hours=48)
    repairs.sweep()
    refused = flow.call(
        "student", "POST", f"/tickets/{ticket_id}/reject", 409, json={"reason": "Still broken"}
    )
    assert refused.json()["error"]["code"] == "ALREADY_CLOSED"

    follow = flow.call(
        "student",
        "POST",
        f"/tickets/{ticket_id}/followup",
        201,
        json={"description": "Light still flickers"},
    ).json()
    assert follow["linked_ticket_id"] == ticket_id and follow["status"] == "submitted"
    assert flow.get(ticket_id)["status"] == "closed"  # the original stays closed

    clock.advance(days=7, minutes=1)
    late = flow.call(
        "student", "POST", f"/tickets/{ticket_id}/followup", 409, json={"description": "Too late"}
    )
    assert late.json()["error"]["code"] == "FOLLOWUP_WINDOW_CLOSED"


def test_r4b_decision_between_deadline_and_sweep_is_refused(flow, clock, m1):
    ticket_id = flow.pending()
    clock.advance(hours=48)
    response = flow.call("student", "POST", f"/tickets/{ticket_id}/accept", 409)
    assert response.json()["error"]["code"] == "DEADLINE_PASSED"
    assert m1.active(ticket_id)  # still blocked until the sweep closes it


def test_r5_simultaneous_accepts_close_once_and_release_once(flow, repairs, m1):
    ticket_id = flow.pending()
    user = {"id": "user-student", "roles": ["student"], "authorization": auth("student")}

    def attempt(_):
        try:
            return repairs.accept(user, {"report"}, ticket_id)["status"]
        except Exception as exc:  # noqa: BLE001
            return getattr(exc, "code", repr(exc))

    with ThreadPoolExecutor(2) as pool:
        outcomes = sorted(pool.map(attempt, range(2)))
    assert outcomes == ["ALREADY_CLOSED", "closed"]
    assert len([c for c in m1.calls if c[0] == "DELETE"]) == 1


def test_r5b_sweep_and_late_accept_cannot_both_win(flow, repairs, clock, m1):
    ticket_id = flow.pending()
    clock.advance(hours=48)
    repairs.sweep()
    flow.call("student", "POST", f"/tickets/{ticket_id}/accept", 409)
    assert len([c for c in m1.calls if c[0] == "DELETE"]) == 1


@pytest.mark.parametrize("path,body", [("accept", None), ("reject", {"reason": "x"})])
def test_only_original_requester_decides(flow, m1, path, body, owner):
    ticket_id = flow.pending()
    for who in ("student2", "teacher", "tech", "admin"):
        response = flow.call(who, "POST", f"/tickets/{ticket_id}/{path}", None, json=body)
        assert response.status_code in (403, 404)
    assert flow.get(ticket_id)["status"] == "pending_acceptance" and m1.active(ticket_id)
    assert "NOT_ORIGINAL_REQUESTER" in denied_codes(owner, ticket_id)  # admin can see it, denied


def test_permissions_and_visibility(flow):
    ticket_id = flow.report()
    flow.call(
        "student",
        "POST",
        f"/tickets/{ticket_id}/dispatch",
        403,
        json={"technician_id": "user-technician"},
    )
    flow.call(
        "tech",
        "POST",
        f"/tickets/{ticket_id}/dispatch",
        403,
        json={"technician_id": "user-technician"},
    )  # unrelated technician: refused and audited
    flow.call("student2", "GET", f"/tickets/{ticket_id}", 404)
    flow.call(
        "denied", "POST", "/tickets", 403, json={"room_id": "room-demo-101", "description": "x"}
    )
    flow.call("student", "POST", "/tickets", 404, json={"room_id": "room-nope", "description": "x"})
    flow.call(
        "student",
        "POST",
        "/tickets",
        403,
        json={"room_id": "room-demo-101", "description": "x", "requester_id": "user-teacher"},
    )
    on_behalf = flow.call(
        "dispatcher",
        "POST",
        "/tickets",
        201,
        json={
            "room_id": "room-demo-101",
            "description": "Phone report",
            "requester_id": "user-teacher",
        },
    ).json()
    assert on_behalf["requester_id"] == "user-teacher"

    assert flow.call("student2", "GET", "/tickets", 200).json()["total"] == 0
    assert flow.call("student", "GET", "/tickets", 200).json()["total"] == 1
    assert flow.call("dispatcher", "GET", "/tickets", 200).json()["total"] == 2
    flow.call("student", "POST", "/maintenance/sweep", 403)


def test_safety_hazard_forbids_occupants_remaining(flow, m1):
    ticket_id = flow.assigned(severity="safety_hazard")
    response = flow.start(ticket_id, 422, occupant_decision="remain")
    assert response.json()["error"]["code"] == "REMAIN_NOT_ALLOWED"
    assert flow.get(ticket_id)["status"] == "assigned" and m1.calls == []
    flow.start(ticket_id, 200, occupant_decision="leave")


def test_invalid_input_never_changes_state(flow):
    ticket_id = flow.assigned()
    flow.start(ticket_id, 422, hours=-1)
    flow.call("tech", "POST", f"/tickets/{ticket_id}/complete", 409, json={"note": "early"})
    flow.call("student", "POST", f"/tickets/{ticket_id}/accept", 409)
    flow.call("tech", "POST", f"/tickets/{ticket_id}/start", 422, json={"expected_completion": "x"})
    assert flow.get(ticket_id)["status"] == "assigned"


def test_whitespace_is_not_a_report_or_completion_or_rejection(flow):
    flow.call(
        "student", "POST", "/tickets", 422, json={"room_id": "room-demo-101", "description": "   "}
    )
    ticket = flow.started()
    flow.call("tech", "POST", f"/tickets/{ticket}/complete", 422, json={"note": " \t "})
    flow.call("tech", "POST", f"/tickets/{ticket}/complete", 200, json={"note": "Fixed"})
    flow.call("student", "POST", f"/tickets/{ticket}/reject", 422, json={"reason": "   "})
    assert flow.get(ticket)["status"] == "pending_acceptance"


def test_dispatch_resolves_login_and_rejects_non_technicians(flow, d):
    ticket = flow.report()
    for reference in ["missing-user", "user-student"]:
        response = flow.call(
            "dispatcher",
            "POST",
            f"/tickets/{ticket}/dispatch",
            422,
            json={"technician_id": reference},
        )
        assert response.json()["error"]["code"] == "TECHNICIAN_NOT_FOUND"
        assert flow.get(ticket)["status"] == "submitted"
    d.down = True
    flow.call(
        "dispatcher",
        "POST",
        f"/tickets/{ticket}/dispatch",
        503,
        json={"technician_id": "user-technician"},
    )
    d.down = False
    assigned = flow.call(
        "dispatcher",
        "POST",
        f"/tickets/{ticket}/dispatch",
        200,
        json={"technician_id": "DEMO-TECH-001"},
    ).json()
    assert assigned["technician_id"] == "user-technician"
    assert flow.get(ticket, who="tech")["id"] == ticket
