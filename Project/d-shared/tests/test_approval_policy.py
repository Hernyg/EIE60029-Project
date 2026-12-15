"""EIE-69: room approval policy and current approver authority for M2.

Policy reads are service-only (M2's service credential). Authority checks need both M2's
service credential and the deciding approver's own D session.
"""

from datetime import timedelta

import pytest
from conftest import M2_SERVICE_TOKEN, bearer
from fastapi.testclient import TestClient
from sqlalchemy import text

from app.main import create_app
from app.settings import Settings

ROOM_ONE = "room-demo-101"
ROOM_TWO = "room-demo-201"
ROOM_DEFAULT = "room-demo-301"
ROOM_APPROVER = "DEMO-ROOM-APPROVER-001"
CAMPUS_APPROVER = "DEMO-CAMPUS-APPROVER-001"
TEACHER = "DEMO-TEACHER-001"
SERVICE = {"X-Service-Token": M2_SERVICE_TOKEN}


def lookup(client, room, headers=SERVICE):
    return client.get(f"/api/v1/rooms/{room}/approval-policy", headers=headers)


def authority(client, room, stage, actor=None, service=SERVICE, **params):
    return client.get(
        f"/api/v1/rooms/{room}/approval-authority",
        headers={**(service or {}), **(actor or {})},
        params={"stage": stage, **params},
    )


def assert_error(response, status, code):
    assert response.status_code == status, response.text
    assert response.json()["error"]["code"] == code
    assert response.headers["cache-control"] == "no-store"


def execute(owner, statement, **params):
    with owner.begin() as connection:
        connection.execute(text(statement), params)


@pytest.mark.parametrize("room,stages", [(ROOM_ONE, [1]), (ROOM_TWO, [1, 2]), (ROOM_DEFAULT, [1])])
def test_m2_service_reads_policy_without_a_user_session(client, room, stages):
    response = lookup(client, room)
    assert response.status_code == 200, response.text
    assert response.json() == {"room_id": room, "policy_revision": 1, "required_stages": stages}
    assert response.headers["cache-control"] == "no-store"


def test_policy_revision_tracks_stage_and_campus_changes_only(client, owner):
    execute(owner, "UPDATE d.rooms SET approval_stage_count=1 WHERE id=:room", room=ROOM_TWO)
    assert lookup(client, ROOM_TWO).json() == {
        "room_id": ROOM_TWO,
        "policy_revision": 2,
        "required_stages": [1],
    }
    execute(owner, "UPDATE d.rooms SET name='Renamed' WHERE id=:room", room=ROOM_TWO)
    execute(owner, "UPDATE d.rooms SET approval_policy_revision=99 WHERE id=:room", room=ROOM_TWO)
    assert lookup(client, ROOM_TWO).json()["policy_revision"] == 2
    execute(
        owner,
        "UPDATE d.rooms SET campus_id='campus-demo-east', approval_stage_count=2 WHERE id=:room",
        room=ROOM_TWO,
    )
    assert lookup(client, ROOM_TWO).json() == {
        "room_id": ROOM_TWO,
        "policy_revision": 3,
        "required_stages": [1, 2],
    }


@pytest.mark.parametrize(
    "headers",
    [
        None,
        {"X-Service-Token": ""},
        {"X-Service-Token": "wrong-" + M2_SERVICE_TOKEN},
        {"Authorization": "Bearer user-session-only"},
    ],
)
def test_policy_read_requires_the_m2_service_credential(client, headers):
    assert_error(lookup(client, ROOM_ONE, headers), 401, "SERVICE_UNAUTHENTICATED")


def test_user_session_cannot_replace_the_service_credential(client):
    assert_error(lookup(client, ROOM_ONE, bearer(client, TEACHER)), 401, "SERVICE_UNAUTHENTICATED")
    assert_error(
        authority(client, ROOM_ONE, 1, bearer(client, ROOM_APPROVER), service=None),
        401,
        "SERVICE_UNAUTHENTICATED",
    )


def test_unconfigured_service_credential_fails_closed(owner, database_urls, clock):
    settings = Settings(
        database_url=database_urls[1], csrf_secret="test-key-" * 8, origin="http://testserver"
    )
    with TestClient(create_app(settings=settings, clock=clock)) as client:
        for headers in [None, {"X-Service-Token": ""}, SERVICE]:
            assert_error(lookup(client, ROOM_ONE, headers), 401, "SERVICE_UNAUTHENTICATED")
        actor = bearer(client, ROOM_APPROVER)
        assert_error(authority(client, ROOM_ONE, 1, actor), 401, "SERVICE_UNAUTHENTICATED")


def test_short_service_credential_is_rejected_at_startup():
    with pytest.raises(ValueError, match="D_M2_SERVICE_TOKEN"):
        Settings(csrf_secret="test-key-" * 8, m2_service_token="too-short")


def test_teacher_gets_submit_permission_separately_from_approval(client):
    teacher = client.get("/api/v1/auth/me", headers=bearer(client, TEACHER)).json()
    assert "classroom.application.submit" in teacher["permissions"]
    assert "classroom.approval.decide" not in teacher["permissions"]
    approver = client.get("/api/v1/auth/me", headers=bearer(client, ROOM_APPROVER)).json()
    assert "classroom.approval.decide" in approver["permissions"]
    assert "classroom.application.submit" not in approver["permissions"]
    assert_error(authority(client, ROOM_ONE, 1, bearer(client, TEACHER)), 403, "PERMISSION_DENIED")


@pytest.mark.parametrize("room", ["unknown", "room-demo-401"])
def test_unknown_and_inactive_rooms_fail_closed(client, room):
    assert_error(lookup(client, room), 404, "ROOM_APPROVAL_POLICY_NOT_FOUND")
    assert_error(
        authority(client, room, 1, bearer(client, ROOM_APPROVER)),
        404,
        "ROOM_APPROVAL_POLICY_NOT_FOUND",
    )


def test_catalogue_booking_mode_gates_policy_and_authority(client, owner):
    execute(owner, "UPDATE d.rooms SET booking_modes='[\"seat\"]' WHERE id=:room", room=ROOM_TWO)
    assert_error(lookup(client, ROOM_TWO), 404, "ROOM_APPROVAL_POLICY_NOT_FOUND")
    assert_error(
        authority(client, ROOM_TWO, 2, bearer(client, CAMPUS_APPROVER)),
        404,
        "ROOM_APPROVAL_POLICY_NOT_FOUND",
    )


def test_room_and_campus_scope_is_resolved_by_d(client, owner):
    room_actor = bearer(client, ROOM_APPROVER)
    campus_actor = bearer(client, CAMPUS_APPROVER)
    for room, stage, actor in [
        (ROOM_ONE, 1, room_actor),
        (ROOM_TWO, 1, room_actor),
        (ROOM_TWO, 2, campus_actor),
    ]:
        response = authority(client, room, stage, actor)
        assert response.status_code == 200, response.text
        assert response.json() == {"room_id": room, "stage": stage, "allowed": True}
    assert_error(authority(client, ROOM_TWO, 2, room_actor), 403, "PERMISSION_DENIED")
    assert_error(authority(client, ROOM_TWO, 1, campus_actor), 403, "PERMISSION_DENIED")
    # Room 301 belongs to the east campus; the west campus approver has no scope there.
    execute(owner, "UPDATE d.rooms SET approval_stage_count=2 WHERE id=:room", room=ROOM_DEFAULT)
    assert_error(authority(client, ROOM_DEFAULT, 1, room_actor), 403, "PERMISSION_DENIED")
    assert_error(
        authority(client, ROOM_DEFAULT, 2, campus_actor, campus_id="campus-demo-west"),
        403,
        "PERMISSION_DENIED",
    )
    admin = {**bearer(client, "DEMO-ADMIN-001"), "X-Acting-User": "user-room-approver"}
    assert_error(authority(client, ROOM_ONE, 1, admin), 403, "PERMISSION_DENIED")
    # Moving the room to another campus moves stage 2 authority with it.
    execute(owner, "UPDATE d.rooms SET campus_id='campus-demo-east' WHERE id=:room", room=ROOM_TWO)
    assert_error(authority(client, ROOM_TWO, 2, campus_actor), 403, "PERMISSION_DENIED")


def test_policy_change_does_not_block_stage_two_of_an_existing_request(client, owner):
    campus_actor = bearer(client, CAMPUS_APPROVER)
    execute(owner, "UPDATE d.rooms SET approval_stage_count=1 WHERE id=:room", room=ROOM_TWO)
    assert lookup(client, ROOM_TWO).json()["required_stages"] == [1]
    response = authority(client, ROOM_TWO, 2, campus_actor)
    assert response.status_code == 200, response.text
    assert response.json() == {"room_id": ROOM_TWO, "stage": 2, "allowed": True}
    assert_error(
        authority(client, ROOM_TWO, 2, bearer(client, ROOM_APPROVER)), 403, "PERMISSION_DENIED"
    )


def test_revoked_assignments_apply_to_existing_sessions(client, owner):
    room_actor = bearer(client, ROOM_APPROVER)
    campus_actor = bearer(client, CAMPUS_APPROVER)
    assert authority(client, ROOM_ONE, 1, room_actor).status_code == 200
    assert authority(client, ROOM_TWO, 2, campus_actor).status_code == 200
    execute(owner, "DELETE FROM d.room_approvers WHERE room_id=:room", room=ROOM_ONE)
    execute(owner, "DELETE FROM d.campus_approvers WHERE user_id='user-campus-approver'")
    assert_error(authority(client, ROOM_ONE, 1, room_actor), 403, "PERMISSION_DENIED")
    assert_error(authority(client, ROOM_TWO, 2, campus_actor), 403, "PERMISSION_DENIED")
    assert authority(client, ROOM_TWO, 1, room_actor).status_code == 200


def test_assigned_approver_still_needs_live_decision_permission(client, owner):
    approver = bearer(client, ROOM_APPROVER)
    execute(owner, "DELETE FROM d.role_permissions WHERE permission_id='classroom.approval.decide'")
    assert_error(authority(client, ROOM_ONE, 1, approver), 403, "PERMISSION_DENIED")


def test_authority_requires_a_usable_approver_session(client, owner, clock):
    approver = bearer(client, ROOM_APPROVER)
    for actor in [None, {"Authorization": "Bearer invalid"}]:
        assert_error(authority(client, ROOM_ONE, 1, actor), 401, "UNAUTHENTICATED")
    execute(owner, "UPDATE d.users SET password_change_required=true WHERE id='user-room-approver'")
    assert_error(authority(client, ROOM_ONE, 1, approver), 403, "PASSWORD_CHANGE_REQUIRED")
    execute(
        owner,
        """UPDATE d.users SET password_change_required=false, active=false
           WHERE id='user-room-approver'""",
    )
    assert_error(authority(client, ROOM_ONE, 1, approver), 401, "UNAUTHENTICATED")
    campus_actor = bearer(client, CAMPUS_APPROVER)
    clock.now += timedelta(days=8)
    assert_error(authority(client, ROOM_TWO, 2, campus_actor), 401, "UNAUTHENTICATED")


@pytest.mark.parametrize("stage", [0, 3, "wrong", ""])
def test_invalid_stage_returns_validation_error(client, stage):
    assert_error(
        authority(client, ROOM_ONE, stage, bearer(client, ROOM_APPROVER)),
        422,
        "VALIDATION_ERROR",
    )
