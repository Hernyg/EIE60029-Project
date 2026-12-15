from datetime import UTC, datetime

import httpx
import pytest

from app.classroom_client import ClassroomClient, ClassroomRejected
from app.clients import Unavailable

START = datetime(2026, 12, 10, 9, tzinfo=UTC)


def page(offset, token="snapshot", *, total=2):
    return {
        "room_id": "room-1",
        "starts_at": START.isoformat(),
        "ends_at": None,
        "items": [
            {
                "application_id": f"application-{offset}",
                "approval_attempt_id": f"attempt-{offset}",
                "version": 1,
                "status": "approved",
                "starts_at": START.isoformat(),
                "ends_at": "2026-12-10T10:00:00Z",
            }
        ],
        "total": total,
        "offset": offset,
        "limit": 100,
        "conflict_token": token,
    }


def test_preview_binds_ticket_and_reads_every_page_under_one_token():
    def handle(request):
        assert request.url.path == "/api/v1/repair-coordination/conflicts"
        assert request.headers["X-Service-Token"] == "test-service"
        assert request.headers["Authorization"] == "Bearer test-session"
        assert request.url.params["ticket_id"] == "repair-1"
        offset = int(request.url.params["offset"])
        assert request.url.params.get("expected_conflict_token") == ("snapshot" if offset else None)
        return httpx.Response(200, json=page(offset))

    with httpx.Client(transport=httpx.MockTransport(handle)) as http:
        m2 = ClassroomClient("http://m2", http, "test-service")
        preview = m2.preview("repair-1", "room-1", START, "Bearer test-session")
    assert preview.conflict_token == "snapshot"
    assert [item.application_id for item in preview.items] == ["application-0", "application-1"]


@pytest.mark.parametrize("defect", ["mixed-token", "missing-item", "wrong-room"])
def test_preview_discarded_when_page_cannot_be_trusted(defect):
    def handle(request):
        offset = int(request.url.params["offset"])
        body = page(offset)
        if offset:
            if defect == "mixed-token":
                body["conflict_token"] = "different"
            elif defect == "missing-item":
                body["items"] = []
            else:
                body["room_id"] = "wrong"
        return httpx.Response(200, json=body)

    with httpx.Client(transport=httpx.MockTransport(handle)) as http:
        m2 = ClassroomClient("http://m2", http, "test-service")
        with pytest.raises(Unavailable):
            m2.preview("repair-1", "room-1", START, "Bearer test-session")


def test_command_and_recovery_use_separate_credentials_and_keep_pending():
    payload = {
        "ticket_id": "repair-1",
        "room_id": "room-1",
        "starts_at": START.isoformat(),
        "ends_at": None,
        "m3_restriction_id": "repair-1",
        "applications": [],
        "conflict_token": "snapshot",
        "reason": "Repair",
    }

    def handle(request):
        assert request.url.path == "/api/v1/repair-coordination/cancellations/op-1"
        assert request.headers["X-Service-Token"] == "test-service"
        if request.method == "POST":
            assert request.headers["Authorization"] == "Bearer test-session"
            assert b"test-session" not in request.content
        else:
            assert "Authorization" not in request.headers
        return httpx.Response(
            200,
            json={
                "operation_id": "op-1",
                "status": "pending",
                "room_id": "room-1",
                "ticket_id": "repair-1",
                "m3_restriction_id": "repair-1",
                "starts_at": START.isoformat(),
                "ends_at": None,
                "created_at": START.isoformat(),
                "confirmed_at": None,
                "items": [],
            },
        )

    with httpx.Client(transport=httpx.MockTransport(handle)) as http:
        m2 = ClassroomClient("http://m2", http, "test-service")
        assert m2.cancel("op-1", payload, "Bearer test-session").status == "pending"
        assert m2.status("op-1").status == "pending"


def test_status_distinguishes_definitive_missing_operation_from_service_failure():
    for code, error in [(404, ClassroomRejected), (503, Unavailable)]:
        reply = httpx.Response(code, json={"error": {"code": "OPERATION_NOT_FOUND"}})
        with httpx.Client(transport=httpx.MockTransport(lambda _: reply)) as http:
            with pytest.raises(error) as caught:
                ClassroomClient("http://m2", http, "test-service").status("op-1")
        if code == 404:
            assert caught.value.code == "OPERATION_NOT_FOUND"


def test_m2_rejection_requires_a_new_preview_when_conflicts_change():
    with httpx.Client(
        transport=httpx.MockTransport(
            lambda _: httpx.Response(409, json={"error": {"code": "CONFLICTS_CHANGED"}})
        )
    ) as http:
        with pytest.raises(ClassroomRejected) as caught:
            ClassroomClient("http://m2", http, "test-service").preview(
                "repair-1", "room-1", START, "Bearer test-session"
            )
        assert (caught.value.status, caught.value.code) == (409, "CONFLICTS_CHANGED")


def test_disabled_client_and_missing_technician_session_send_no_request():
    def unexpected(_request):
        pytest.fail("No request should have been sent")

    with httpx.Client(transport=httpx.MockTransport(unexpected)) as http:
        with pytest.raises(Unavailable):
            ClassroomClient("", http, "").status("op-1")
        with pytest.raises(ClassroomRejected):
            ClassroomClient("http://m2", http, "test-service").preview(
                "repair-1", "room-1", START, None
            )


def test_status_refuses_confirmation_with_pending_items():
    body = {
        "operation_id": "op-1",
        "status": "confirmed",
        "room_id": "room-1",
        "ticket_id": "repair-1",
        "m3_restriction_id": "repair-1",
        "starts_at": START.isoformat(),
        "ends_at": None,
        "created_at": START.isoformat(),
        "confirmed_at": START.isoformat(),
        "items": [
            {"application_id": "app-1", "approval_attempt_id": "attempt-1", "status": "pending"}
        ],
    }
    with httpx.Client(
        transport=httpx.MockTransport(lambda _: httpx.Response(200, json=body))
    ) as http:
        with pytest.raises(Unavailable):
            ClassroomClient("http://m2", http, "test-service").status("op-1")
