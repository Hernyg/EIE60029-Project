from conftest import booking
from fakes import USERS


def classroom():
    return {
        "source_module": "M2_APPROVAL",
        "source_record_id": "application-12-attempt-1",
        "room_id": "room-demo-101",
        "starts_at": "2026-11-09T10:00:00+00:00",
        "ends_at": "2026-11-09T11:00:00+00:00",
        "status": "active",
    }


def test_existing_classroom_requires_coordination_without_cancelling_seats(flow, m1):
    ticket = flow.assigned()
    m1.classrooms = [classroom()]
    m1.bookings = [booking("seat-booking")]
    error = flow.start(ticket, 409).json()["error"]
    assert error["code"] == "CLASSROOM_COORDINATION_REQUIRED"
    assert error["details"]["classroom_reservations"] == m1.classrooms
    assert error["details"]["room_protected"] is False
    assert flow.get(ticket)["status"] == "assigned"
    assert m1.bookings == [booking("seat-booking")]
    assert not any(call[0] in ("PUT", "DELETE") for call in m1.calls)


def test_concurrent_classroom_keeps_protection_and_retry_waits_for_m2(flow, m1):
    ticket = flow.assigned()
    m1.classroom_after_put = classroom()
    error = flow.start(ticket, 409).json()["error"]
    assert error["code"] == "CLASSROOM_COORDINATION_REQUIRED"
    assert error["details"]["room_protected"] is True
    assert m1.active(ticket) and flow.get(ticket)["status"] == "assigned"
    flow.start(ticket, 409)
    assert len([call for call in m1.calls if call[0] == "PUT"]) == 1
    m1.classrooms.clear()
    flow.start(ticket, 200)
    assert flow.get(ticket)["status"] == "in_repair"
    assert len([call for call in m1.calls if call[0] == "PUT"]) == 1


def test_cancel_after_uncertain_start_releases_only_own_repair(flow, m1):
    ticket = flow.assigned()
    m1.lose_next_put_response = True
    flow.start(ticket, 503)
    assert m1.active(ticket)
    m1.classrooms = [classroom()]
    m1.fail_release = True
    flow.call("admin", "POST", f"/tickets/{ticket}/cancel", 503, json={"reason": "Abort"})
    assert m1.active(ticket) and flow.get(ticket)["status"] == "assigned"
    m1.fail_release = False
    flow.call("admin", "POST", f"/tickets/{ticket}/cancel", 200, json={"reason": "Abort"})
    assert not m1.active(ticket) and m1.classrooms == [classroom()]


def test_lost_start_response_preserves_original_occupant_instruction(flow, m1, clock):
    ticket = flow.assigned()
    m1.lose_next_put_response = True
    flow.start(ticket, 503, occupant_decision="leave")
    original = clock.now
    clock.advance(minutes=10)
    recovered = flow.start(ticket, 200, occupant_decision="remain").json()
    assert recovered["occupant_decision"] == "leave"
    assert recovered["started_at"].replace("Z", "+00:00") == original.isoformat()


def test_password_change_required_session_cannot_use_m3(flow, monkeypatch, m1):
    ticket = flow.assigned()
    monkeypatch.setitem(USERS["tech"], "password_change_required", True)
    response = flow.start(ticket, 403)
    assert response.json()["error"]["code"] == "PASSWORD_CHANGE_REQUIRED"
    assert not m1.calls
    assert flow.get(ticket)["status"] == "assigned"


def test_missing_classroom_list_is_not_treated_as_no_conflicts(flow, monkeypatch, m1):
    ticket = flow.assigned()
    monkeypatch.setattr(m1, "conflicts", lambda _: {"bookings": [], "conflict_token": "token"})
    flow.start(ticket, 503)
    assert flow.get(ticket)["status"] == "assigned" and not m1.active(ticket)
