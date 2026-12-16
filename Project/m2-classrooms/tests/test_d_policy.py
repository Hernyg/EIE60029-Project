"""Focused checks for M2's real D approval-policy HTTP boundary."""

import httpx
import pytest

from app.clients import Actor
from app.d_policy import DRoomPolicy
from app.errors import Problem


def policy(handler):
    client = httpx.Client(transport=httpx.MockTransport(handler), timeout=0.1)
    return DRoomPolicy(client, "http://d.test", "server-secret")


def actor():
    return Actor(id="approver-1", roles=["admin"], password_change_required=False)


def test_policy_read_uses_only_service_token_and_validates_snapshot():
    def respond(request):
        assert request.url.path == "/api/v1/rooms/room-1/approval-policy"
        assert request.headers["X-Service-Token"] == "server-secret"
        assert "Authorization" not in request.headers
        return httpx.Response(
            200,
            json={"room_id": "room-1", "policy_revision": 4, "required_stages": [1, 2]},
        )

    snapshot = policy(respond).approval_snapshot("room-1")
    assert snapshot.policy_revision == 4
    assert snapshot.required_stages == [1, 2]


def test_authority_uses_current_session_and_checks_response_binding():
    def respond(request):
        assert request.url.path == "/api/v1/rooms/room-1/approval-authority"
        assert request.url.params["stage"] == "2"
        assert request.headers["X-Service-Token"] == "server-secret"
        assert request.headers["Authorization"] == "Bearer current-session"
        return httpx.Response(200, json={"room_id": "room-1", "stage": 2, "allowed": True})

    assert policy(respond).can_decide(actor(), "current-session", "room-1", 2)


@pytest.mark.parametrize(
    "body",
    [
        {"room_id": "other", "policy_revision": 1, "required_stages": [1]},
        {"room_id": "room-1", "policy_revision": 0, "required_stages": [1]},
        {"room_id": "room-1", "policy_revision": 1, "required_stages": [2]},
        {"room_id": "room-1", "policy_revision": 1, "required_stages": [1, 2, 2]},
        {"room_id": "room-1", "policy_revision": 1, "required_stages": [True]},
    ],
)
def test_malformed_policy_fails_closed(body):
    client = policy(lambda _request: httpx.Response(200, json=body))
    with pytest.raises(Problem) as error:
        client.approval_snapshot("room-1")
    assert error.value.code == "ROOM_POLICY_UNAVAILABLE"


@pytest.mark.parametrize(
    "body",
    [
        {"room_id": "other", "stage": 1, "allowed": True},
        {"room_id": "room-1", "stage": 2, "allowed": True},
        {"room_id": "room-1", "stage": 1, "allowed": False},
    ],
)
def test_malformed_authority_fails_closed(body):
    client = policy(lambda _request: httpx.Response(200, json=body))
    with pytest.raises(Problem) as error:
        client.can_decide(actor(), "current-session", "room-1", 1)
    assert error.value.code == "ROOM_POLICY_UNAVAILABLE"


@pytest.mark.parametrize(
    ("status", "code", "expected"),
    [
        (401, "UNAUTHENTICATED", "UNAUTHENTICATED"),
        (401, "SERVICE_UNAUTHENTICATED", "ROOM_POLICY_UNAVAILABLE"),
        (403, "PASSWORD_CHANGE_REQUIRED", "PASSWORD_CHANGE_REQUIRED"),
        (404, "ROOM_APPROVAL_POLICY_NOT_FOUND", "ROOM_POLICY_UNAVAILABLE"),
        (503, "SERVICE_UNAVAILABLE", "ROOM_POLICY_UNAVAILABLE"),
    ],
)
def test_authority_failure_never_grants_access(status, code, expected):
    client = policy(lambda _request: httpx.Response(status, json={"error": {"code": code}}))
    with pytest.raises(Problem) as error:
        client.can_decide(actor(), "current-session", "room-1", 1)
    assert error.value.code == expected


def test_revoked_authority_returns_false():
    client = policy(
        lambda _request: httpx.Response(403, json={"error": {"code": "PERMISSION_DENIED"}})
    )
    assert client.can_decide(actor(), "current-session", "room-1", 1) is False


def test_timeout_fails_closed():
    def timeout(_request):
        raise httpx.ReadTimeout("unavailable")

    with pytest.raises(Problem) as error:
        policy(timeout).approval_snapshot("room-1")
    assert error.value.code == "ROOM_POLICY_UNAVAILABLE"
