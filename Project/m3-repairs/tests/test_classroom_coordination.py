import json

import httpx
from conftest import booking
from fakes import USERS
from sqlalchemy import text

from app.classroom_client import CancellationRequest, ClassroomClient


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


def test_lost_classroom_cancellation_holds_protection_until_confirmed(flow, m1, repairs, owner):
    ticket = flow.assigned()
    m1.classrooms = [classroom()]
    commands = []
    status = "missing"

    def m2(request):
        assert request.headers["x-service-token"] == "synthetic-coordination-token"
        if request.url.path.endswith("/conflicts"):
            source = classroom()
            assert request.headers["authorization"] == "Bearer tok-tech"
            assert request.url.params["ticket_id"] == ticket
            return httpx.Response(
                200,
                json={
                    "room_id": source["room_id"],
                    "starts_at": request.url.params["starts_at"],
                    "ends_at": None,
                    "total": 1,
                    "limit": 100,
                    "offset": 0,
                    "conflict_token": "reviewed-batch",
                    "items": [
                        {
                            "application_id": "application-12",
                            "approval_attempt_id": source["source_record_id"],
                            "status": "approved",
                            "version": 2,
                            "starts_at": source["starts_at"],
                            "ends_at": source["ends_at"],
                        }
                    ],
                },
            )
        if request.method == "POST":
            assert m1.active(ticket)
            assert request.headers["authorization"] == "Bearer tok-tech"
            commands.append((request.url.path, json.loads(request.content)))
            raise httpx.ReadTimeout("simulated lost response")
        assert "authorization" not in request.headers
        assert request.url.path == commands[0][0]
        if status == "missing":
            return httpx.Response(404, json={"error": {"code": "OPERATION_NOT_FOUND"}})
        _, command = commands[0]
        rejected_scope = status == "wrong-scope"
        result_status = "confirmed" if rejected_scope else status
        return httpx.Response(
            200,
            json={
                **command,
                "operation_id": request.url.path.rsplit("/", 1)[1],
                "room_id": "different-room" if rejected_scope else command["room_id"],
                "status": result_status,
                "items": [{**item, "status": result_status} for item in command["applications"]],
                "created_at": command["starts_at"],
                "confirmed_at": command["starts_at"] if result_status == "confirmed" else None,
            },
        )

    with httpx.Client(transport=httpx.MockTransport(m2)) as http:
        repairs.classroom = ClassroomClient("http://m2.test", http, "synthetic-coordination-token")
        prompt = flow.start(ticket, 409).json()["error"]
        assert prompt["code"] == "CLASSROOM_CONFIRMATION_REQUIRED"
        assert prompt["details"]["classroom_applications"][0]["application_id"] == "application-12"
        assert not commands and flow.get(ticket)["status"] == "assigned"
        confirm = {
            "confirm_classroom_cancellations": True,
            "classroom_conflict_token": prompt["details"]["classroom_conflict_token"],
        }
        lost = flow.start(ticket, 409, **confirm).json()["error"]
        assert lost["code"] == "CLASSROOM_CANCELLATION_PENDING"
        assert m1.active(ticket) and flow.get(ticket)["status"] == "assigned"
        with owner.connect() as conn:
            stored = conn.execute(
                text("SELECT classroom_cancellation FROM m3.tickets WHERE id=:id"), {"id": ticket}
            ).scalar_one()
        assert stored["id"] == lost["details"]["operation_id"]
        assert (
            CancellationRequest.model_validate(stored["command"]).model_dump(mode="json")
            == commands[0][1]
        )
        assert "Bearer " not in json.dumps(stored)
        denied = flow.call(
            "admin", "POST", f"/tickets/{ticket}/cancel", 409, json={"reason": "Abort"}
        ).json()["error"]
        assert denied["code"] == "CLASSROOM_CANCELLATION_PENDING"
        assert len(commands) == 1 and m1.active(ticket)
        flow.start(ticket, 409)
        assert commands[0] == commands[1]
        reassigned = flow.call(
            "dispatcher",
            "POST",
            f"/tickets/{ticket}/dispatch",
            200,
            json={"technician_id": USERS["tech2"]["id"]},
        ).json()
        assert reassigned["technician_id"] == USERS["tech2"]["id"]
        flow.start(ticket, 403)
        still_pending = flow.start(ticket, 409, who="tech2").json()["error"]
        assert still_pending == lost
        abort = flow.call(
            "admin", "POST", f"/tickets/{ticket}/cancel", 409, json={"reason": "Abort"}
        ).json()["error"]
        assert abort == lost
        assert len(commands) == 2 and m1.active(ticket) and flow.get(ticket)["status"] == "assigned"
        status = "pending"
        flow.start(ticket, 409, who="tech2")
        assert len(commands) == 2 and m1.active(ticket)
        status = "wrong-scope"
        flow.call("admin", "POST", f"/tickets/{ticket}/cancel", 409, json={"reason": "Abort"})
        assert len(commands) == 2 and m1.active(ticket)
        status = "confirmed"
        m1.classrooms.clear()
        flow.start(ticket, 200, who="tech2")
        assert len(commands) == 2
        assert m1.active(ticket) and flow.get(ticket)["status"] == "in_repair"
        flow.call("admin", "POST", f"/tickets/{ticket}/cancel", 200, json={"reason": "Abort"})
        assert not m1.active(ticket)
