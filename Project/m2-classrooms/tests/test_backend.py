"""Run with M2_TEST_DATABASE_URL pointing at a disposable, migrated PostgreSQL database."""

import os
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from threading import Event

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import insert, text

from app.deadlines import CalendarUnavailable
from app.errors import Problem
from app.main import create_app
from app.settings import Settings
from app.store import repair_cancellations


class Scenario:
    now = datetime(2027, 1, 5, 1, tzinfo=UTC)
    application = {
        "room_id": "room-1",
        "starts_at": "2027-01-06T09:00:00+08:00",
        "ends_at": "2027-01-06T10:00:00+08:00",
        "purpose": "Class",
    }
    rooms = "/api/v1/applications"

    def __init__(self):
        self.restrictions = {}
        self.writes = []
        self.release_reasons = []
        self.lose_response = False
        self.lose_release = False
        self.status_unavailable = False
        self.identity_unavailable = False
        self.repair = False
        self.repair_starts_at = "2027-01-05T09:00:00+08:00"
        self.before_m1_write = None
        self.on_teacher_auth = None
        self.required_levels = 2

    def request(self, request):
        token = request.headers["Authorization"].removeprefix("Bearer ")
        if request.url.host == "d.test":
            if self.identity_unavailable:
                return httpx.Response(503)
            if token not in ("teacher", "admin", "campus", "student"):
                return httpx.Response(401)
            if request.url.path.endswith("/rooms"):
                return httpx.Response(
                    200,
                    json={
                        "items": [
                            {
                                "id": "room-1",
                                "active": True,
                                "booking_modes": ["whole_room"],
                                "time_zone": "Asia/Shanghai",
                                "opening_hours": {
                                    "wednesday": [{"opens": "08:00", "closes": "18:00"}]
                                },
                            }
                        ],
                        "total": 1,
                    },
                )
            if token == "teacher" and self.on_teacher_auth is not None:
                self.on_teacher_auth()
            return httpx.Response(
                200,
                json={
                    "id": token,
                    "roles": [token],
                    "password_change_required": False,
                },
            )
        assert token == "m1-secret"
        if request.url.path.endswith("/conflicts"):
            restrictions = (
                [
                    {
                        "source_module": "M3_REPAIR",
                        "source_record_id": "repair-1",
                        "starts_at": self.repair_starts_at,
                        "ends_at": None,
                    }
                ]
                if self.repair
                else []
            )
            return httpx.Response(
                200,
                json={
                    "room_id": "room-1",
                    "bookings": [],
                    "restrictions": restrictions,
                    "conflict_token": "test",
                },
            )
        source, record = request.url.path.split("/")[-2:]
        assert source == "M2_APPROVAL"
        if request.method == "PUT":
            import json

            self.writes.append(record)
            if self.before_m1_write is not None:
                self.before_m1_write()
            if self.repair:
                return httpx.Response(409, json={"error": {"code": "ROOM_UNDER_REPAIR"}})
            body = json.loads(request.content)
            assert body["on_booking_conflict"] == "reject"
            assert request.headers["X-Acting-User"] in ("admin", "campus")
            state = self.restrictions.get(record, {})
            if state.get("status") == "released":
                return httpx.Response(409, json={"error": {"code": "ALREADY_RELEASED"}})
            self.restrictions[record] = {
                **body,
                "reason": None,
                "source_module": source,
                "source_record_id": record,
                "status": "active",
            }
            if self.lose_response:
                self.lose_response = False
                raise httpx.ReadTimeout("response lost")
            return httpx.Response(200 if state else 201, json=self.restrictions[record])
        if request.method == "DELETE":
            self.release_reasons.append(request.url.params["reason"])
            self.restrictions[record] = {
                "source_module": source,
                "source_record_id": record,
                "status": "released",
                "release_reason": request.url.params["reason"],
            }
            if self.lose_release:
                self.lose_release = False
                raise httpx.ReadTimeout("release response lost")
            return httpx.Response(204)
        if self.status_unavailable:
            return httpx.Response(503)
        if record not in self.restrictions:
            return httpx.Response(404, json={"error": {"code": "RESTRICTION_NOT_FOUND"}})
        return httpx.Response(200, json=self.restrictions[record])

    def can_submit(self, actor, request):
        return actor.id == "teacher" and request.room_id == "room-1"

    def can_decide(self, actor, room_id, stage):
        return room_id == "room-1" and (actor.id, stage) in {("admin", 1), ("campus", 2)}

    def approval_levels(self, actor, room_id):
        return self.required_levels

    def can_withdraw(self, actor, application):
        return actor.id == application.applicant_id

    def call(self, method, path="", *, actor="teacher", **kwargs):
        return self.client.request(
            method,
            self.rooms + path,
            headers={"Authorization": f"Bearer {actor}"},
            **kwargs,
        )

    def advance_to_level_two(self):
        created = self.call("POST", json=self.application)
        assert created.status_code == 201, created.text
        path = "/" + created.json()["application_id"]
        first = self.call("POST", path + "/approve", actor="admin", json={"stage": 1})
        assert first.status_code == 200, first.text
        assert first.json()["status"] == "pending_level_2"
        return path


class ScriptedDeadline:
    def __init__(self, *hours):
        self.hours = list(hours)

    def deadline_for_stage(self, entered_at):
        hours = self.hours.pop(0)
        if hours is None:
            raise CalendarUnavailable("Authoritative calendar data is unavailable.")
        if hours == "invalid":
            return None
        return entered_at + timedelta(hours=hours)


@pytest.fixture
def scenario(request):
    url = os.getenv("M2_TEST_DATABASE_URL")
    if not url:
        pytest.skip("Set M2_TEST_DATABASE_URL to run the PostgreSQL integration tests")
    scenario = Scenario()
    settings = Settings(
        database_url=url,
        d_base_url="http://d.test",
        m1_base_url="http://m1.test",
        m1_service_token="m1-secret",
        sweep_seconds=0,
    )
    app = create_app(
        settings,
        policy=scenario,
        transport=httpx.MockTransport(scenario.request),
        clock=lambda: scenario.now,
        deadline_calculator=getattr(request, "param", None),
    )
    with app.state.engine.begin() as connection:
        connection.execute(
            text(
                "TRUNCATE m2.repair_cancellation_items, m2.repair_cancellations, "
                "m2.application_events, m2.applications"
            )
        )
    with TestClient(app) as scenario.client:
        scenario.app = app
        yield scenario


@pytest.mark.parametrize("scenario", [ScriptedDeadline(48, 72)], indirect=True)
def test_injected_deadlines_apply_when_each_approval_stage_begins(scenario):
    created = scenario.call("POST", json=scenario.application)
    assert created.status_code == 201, created.text
    first = created.json()
    assert datetime.fromisoformat(first["stage_deadline"]) == scenario.now + timedelta(hours=48)

    advanced = scenario.call(
        "POST", f"/{first['application_id']}/approve", actor="admin", json={"stage": 1}
    )
    assert advanced.status_code == 200, advanced.text
    second = advanced.json()
    assert second["status"] == "pending_level_2"
    assert second["version"] == first["version"] + 1
    assert datetime.fromisoformat(second["stage_deadline"]) == scenario.now + timedelta(hours=72)
    assert scenario.writes == []


@pytest.mark.parametrize(
    "scenario", [ScriptedDeadline(None), ScriptedDeadline("invalid")], indirect=True
)
def test_missing_initial_deadline_rolls_back_submission(scenario):
    response = scenario.call("POST", json=scenario.application)
    assert response.status_code == 503
    assert response.json()["error"]["code"] == "DEADLINE_UNAVAILABLE"
    assert scenario.call("GET").json()["items"] == []
    with scenario.app.state.engine.connect() as connection:
        assert connection.scalar(text("SELECT count(*) FROM m2.application_events")) == 0
    assert scenario.writes == []


@pytest.mark.parametrize("scenario", [ScriptedDeadline(48, None)], indirect=True)
def test_missing_next_stage_deadline_rolls_back_decision(scenario):
    created = scenario.call("POST", json=scenario.application)
    assert created.status_code == 201, created.text
    before = created.json()
    path = f"/{before['application_id']}"

    response = scenario.call("POST", path + "/approve", actor="admin", json={"stage": 1})
    assert response.status_code == 503
    assert response.json()["error"]["code"] == "DEADLINE_UNAVAILABLE"
    after = scenario.call("GET", path).json()
    assert after["status"] == before["status"]
    assert after["version"] == before["version"]
    assert after["stage_deadline"] == before["stage_deadline"]
    actions = scenario.call("GET", path + "/events").json()["items"]
    assert [event["action"] for event in actions] == ["submitted"]
    assert scenario.writes == []


def test_multilevel_approval_recovers_lost_response_and_withdraws(scenario):
    path = scenario.advance_to_level_two()
    assert scenario.call("GET", path, actor="student").status_code == 404
    assert scenario.call("GET").json()["items"][0]["status"] == "pending_level_2"
    assert (
        scenario.call("POST", path + "/approve", actor="admin", json={"stage": 2}).status_code
        == 403
    )
    scenario.lose_response = True
    final = scenario.call("POST", path + "/approve", actor="campus", json={"stage": 2})
    assert final.status_code == 200, final.text
    assert final.json()["status"] == "approved"
    assert scenario.writes == [final.json()["approval_attempt_id"]]
    scenario.lose_release = True
    scenario.status_unavailable = True
    assert scenario.call("POST", path + "/withdraw").status_code == 503
    assert scenario.call("GET", path).json()["pending_action"] == "withdrawn"
    scenario.status_unavailable = False
    assert scenario.call("POST", path + "/withdraw").json()["status"] == "withdrawn"
    assert scenario.release_reasons == ["M2_WITHDRAWN", "M2_WITHDRAWN"]
    with scenario.app.state.engine.connect() as connection:
        events = connection.execute(text("SELECT action FROM m2.application_events ORDER BY id"))
        assert events.scalars().all() == [
            "submitted",
            "approved_level_1",
            "approval_attempt_started",
            "approved",
            "withdrawn_requested",
            "withdrawn",
        ]


def test_conflict_keeps_pending_and_expiry_fences_the_attempt(scenario):
    path = scenario.advance_to_level_two()
    scenario.repair = True
    final = scenario.call("POST", path + "/approve", actor="campus", json={"stage": 2})
    assert final.status_code == 409
    assert final.json()["error"]["code"] == "ROOM_UNDER_REPAIR"
    scenario.now += timedelta(hours=24)
    expired = scenario.call("POST", path + "/approve", actor="campus", json={"stage": 2})
    assert expired.status_code == 409
    assert scenario.call("GET", path).json()["status"] == "expired"
    assert scenario.release_reasons == ["M2_TIMEOUT"]


def test_d_outage_and_room_repair_fail_closed(scenario):
    scenario.identity_unavailable = True
    assert scenario.call("POST", json=scenario.application).status_code == 503
    scenario.identity_unavailable = False
    assert scenario.call("POST", actor="student", json=scenario.application).status_code == 403
    scenario.repair = True
    assert scenario.call("POST", json=scenario.application).status_code == 409
    assert scenario.call("GET").json()["items"] == []


def test_unknown_approval_reuses_attempt_and_rejection_fences_it(scenario):
    path = scenario.advance_to_level_two()
    scenario.lose_response = scenario.status_unavailable = True
    decision = {"actor": "campus", "json": {"stage": 2}}
    assert scenario.call("POST", path + "/approve", **decision).status_code == 503
    pending = scenario.call("GET", path).json()
    assert pending["status"] == "pending_level_2"
    assert pending["approval_attempt_id"] == scenario.writes[0]

    scenario.lose_response = True
    assert scenario.call("POST", path + "/approve", **decision).status_code == 503
    assert scenario.writes == [pending["approval_attempt_id"]] * 2

    rejection = scenario.call(
        "POST", path + "/reject", actor="campus", json={"stage": 2, "reason": "Room needed"}
    )
    assert rejection.status_code == 200, rejection.text
    assert rejection.json()["status"] == "rejected"
    assert rejection.json()["rejection_reason"] == "Room needed"
    assert scenario.release_reasons == ["M2_REJECTED"]
    assert scenario.call("POST", path + "/approve", **decision).status_code == 409


def test_withdrawal_replays_original_version_after_uncertain_m1_release(scenario):
    path = scenario.advance_to_level_two()
    scenario.lose_response = scenario.status_unavailable = True
    approval = scenario.call("POST", path + "/approve", actor="campus", json={"stage": 2})
    assert approval.status_code == 503
    pending_approval = scenario.call("GET", path).json()
    attempt = pending_approval["approval_attempt_id"]
    assert scenario.restrictions[attempt]["status"] == "active"

    scenario.lose_release = True
    expected_version = pending_approval["version"]
    body = {"expected_version": expected_version}
    first = scenario.call("POST", path + "/withdraw", json=body)
    assert first.status_code == 503
    intent = scenario.call("GET", path).json()
    assert intent["pending_action"] == "withdrawn"
    assert intent["version"] == expected_version + 1
    blocked = scenario.call("POST", path + "/approve", actor="campus", json={"stage": 2})
    assert blocked.status_code == 409

    scenario.status_unavailable = False
    retried = scenario.call("POST", path + "/withdraw", json=body)
    assert retried.status_code == 200, retried.text
    assert retried.json()["status"] == "withdrawn"
    assert scenario.restrictions[attempt]["status"] == "released"
    assert scenario.release_reasons == ["M2_WITHDRAWN", "M2_WITHDRAWN"]
    actions = scenario.call("GET", path + "/events").json()["items"]
    assert [event["action"] for event in actions].count("withdrawn_requested") == 1


def test_withdrawal_fences_attempt_when_m1_confirmed_no_hold(scenario):
    path = scenario.advance_to_level_two()
    scenario.repair = True
    refused = scenario.call("POST", path + "/approve", actor="campus", json={"stage": 2})
    assert refused.status_code == 409
    attempt = scenario.call("GET", path).json()["approval_attempt_id"]
    assert attempt not in scenario.restrictions
    withdrawn = scenario.call("POST", path + "/withdraw")
    assert withdrawn.status_code == 200, withdrawn.text
    assert withdrawn.json()["status"] == "withdrawn"
    assert scenario.restrictions[attempt]["status"] == "released"
    assert scenario.release_reasons == ["M2_WITHDRAWN"]


def test_sweep_expires_pending_rows_at_the_deadline(scenario):
    path = scenario.advance_to_level_two()
    scenario.now += timedelta(hours=24)
    scenario.app.state.workflow.sweep()
    scenario.app.state.workflow.sweep()
    assert scenario.call("GET", path).json()["status"] == "expired"
    assert scenario.release_reasons == []


def test_default_policy_refuses_to_authorize_a_teacher(scenario):
    settings = Settings(
        database_url=os.environ["M2_TEST_DATABASE_URL"],
        d_base_url="http://d.test",
        sweep_seconds=0,
    )
    with TestClient(
        create_app(settings, transport=httpx.MockTransport(scenario.request))
    ) as client:
        response = client.post(
            scenario.rooms, json=scenario.application, headers={"Authorization": "Bearer teacher"}
        )
    assert response.status_code == 503
    assert response.json()["error"]["code"] == "ROOM_POLICY_UNAVAILABLE"
    assert scenario.call("GET").json()["items"] == []


def test_withdrawal_racing_final_approval_releases_only_its_attempt(scenario):
    path = scenario.advance_to_level_two()
    writing = Event()
    withdrawal_authenticated = Event()
    unblock = Event()

    def pause_write():
        writing.set()
        assert unblock.wait(timeout=5)

    scenario.before_m1_write = pause_write
    scenario.on_teacher_auth = withdrawal_authenticated.set
    with ThreadPoolExecutor(max_workers=2) as pool:
        approval = pool.submit(
            scenario.call, "POST", path + "/approve", actor="campus", json={"stage": 2}
        )
        try:
            assert writing.wait(timeout=5)
            withdrawal = pool.submit(scenario.call, "POST", path + "/withdraw")
            assert withdrawal_authenticated.wait(timeout=5)
        finally:
            unblock.set()
        approved = approval.result(timeout=5)
        withdrawn = withdrawal.result(timeout=5)

    assert approved.status_code == 200 and approved.json()["status"] == "approved"
    assert withdrawn.status_code == 200 and withdrawn.json()["status"] == "withdrawn"
    attempt = approved.json()["approval_attempt_id"]
    assert scenario.writes == [attempt]
    assert scenario.restrictions[attempt]["status"] == "released"
    assert scenario.release_reasons == ["M2_WITHDRAWN"]


def test_same_stage_stale_decision_after_m1_attempt(scenario):
    path = scenario.advance_to_level_two()
    version = scenario.call("GET", path).json()["version"]
    scenario.repair = True
    decision = {"stage": 2, "expected_version": version}
    refused = scenario.call("POST", path + "/approve", actor="campus", json=decision)
    assert refused.json()["error"]["code"] == "ROOM_UNDER_REPAIR"
    withdrawal = scenario.call("POST", path + "/withdraw", json={"expected_version": version})
    assert withdrawal.status_code == 409
    assert withdrawal.json()["error"]["code"] == "STALE_APPLICATION"
    decision["reason"] = "Scheduling conflict"
    stale = scenario.call("POST", path + "/reject", actor="campus", json=decision)
    assert stale.status_code == 409
    assert stale.json()["error"]["code"] == "STALE_APPLICATION"
    assert scenario.release_reasons == []
    current = scenario.call("GET", path).json()
    assert current["version"] == version + 1
    decision["expected_version"] = current["version"]
    rejected = scenario.call("POST", path + "/reject", actor="campus", json=decision)
    assert rejected.json()["status"] == "rejected"
    assert rejected.json()["version"] == current["version"] + 2
    with scenario.app.state.engine.connect() as connection:
        versions = (
            connection.execute(
                text(
                    "SELECT application_version FROM m2.application_events "
                    "WHERE application_id = :application_id ORDER BY id"
                ),
                {"application_id": current["application_id"]},
            )
            .scalars()
            .all()
        )
    assert versions == [1, 2, 3, 3, 4, 5]


def test_submitted_two_stage_snapshot_survives_policy_change(scenario):
    created = scenario.call("POST", json=scenario.application)
    assert created.status_code == 201, created.text
    application_id = created.json()["application_id"]
    with scenario.app.state.engine.connect() as connection:
        stages = connection.execute(
            text("SELECT required_stages FROM m2.applications WHERE application_id = :id"),
            {"id": application_id},
        ).scalar_one()
    assert stages == [1, 2]

    scenario.required_levels = 1
    path = "/" + application_id
    first = scenario.call("POST", path + "/approve", actor="admin", json={"stage": 1})
    assert first.status_code == 200, first.text
    assert first.json()["status"] == "pending_level_2"
    assert scenario.writes == []
    final = scenario.call("POST", path + "/approve", actor="campus", json={"stage": 2})
    assert final.status_code == 200, final.text
    assert final.json()["status"] == "approved"


def test_submitted_one_stage_snapshot_survives_policy_change(scenario):
    scenario.required_levels = 1
    created = scenario.call("POST", json=scenario.application)
    assert created.status_code == 201, created.text
    application_id = created.json()["application_id"]
    with scenario.app.state.engine.connect() as connection:
        stages = connection.execute(
            text("SELECT required_stages FROM m2.applications WHERE application_id = :id"),
            {"id": application_id},
        ).scalar_one()
    assert stages == [1]

    scenario.required_levels = 2
    approved = scenario.call(
        "POST", "/" + application_id + "/approve", actor="admin", json={"stage": 1}
    )
    assert approved.status_code == 200, approved.text
    assert approved.json()["status"] == "approved"
    assert len(scenario.writes) == 1


def test_unknown_historical_stages_block_decisions_without_disabling_expiry(scenario):
    created = scenario.call("POST", json=scenario.application)
    assert created.status_code == 201, created.text
    application_id = created.json()["application_id"]
    with scenario.app.state.engine.begin() as connection:
        connection.execute(
            text("UPDATE m2.applications SET required_stages = NULL WHERE application_id = :id"),
            {"id": application_id},
        )
    path = "/" + application_id
    for action, body in (
        ("approve", {"stage": 1}),
        ("reject", {"stage": 1, "reason": "Unavailable"}),
    ):
        response = scenario.call("POST", path + "/" + action, actor="admin", json=body)
        assert response.status_code == 503
        assert response.json()["error"]["code"] == "APPROVAL_STAGES_UNAVAILABLE"
    assert scenario.call("GET", path).json()["status"] == "pending_level_1"
    assert scenario.writes == []
    assert [item["action"] for item in scenario.call("GET", path + "/events").json()["items"]] == [
        "submitted"
    ]
    scenario.now += timedelta(hours=24)
    scenario.app.state.workflow.sweep()
    assert scenario.call("GET", path).json()["status"] == "expired"


def test_lost_release_response_is_confirmed_by_m1_status(scenario):
    path = scenario.advance_to_level_two()
    approved = scenario.call("POST", path + "/approve", actor="campus", json={"stage": 2})
    assert approved.status_code == 200
    scenario.lose_release = True
    withdrawn = scenario.call("POST", path + "/withdraw")
    assert withdrawn.status_code == 200
    assert withdrawn.json()["status"] == "withdrawn"
    assert withdrawn.json()["pending_action"] is None
    assert scenario.release_reasons == ["M2_WITHDRAWN"]


def test_applicant_reads_decision_history_without_exposing_it_to_others(scenario):
    path = scenario.advance_to_level_two()
    history = scenario.call("GET", path + "/events")
    assert history.status_code == 200
    assert [entry["action"] for entry in history.json()["items"]] == [
        "submitted",
        "approved_level_1",
    ]
    assert scenario.call("GET", path + "/events", actor="student").status_code == 404
    assert scenario.call("GET", path + "/events", actor="admin").status_code == 404


def test_current_scoped_approver_reads_history(scenario):
    path = scenario.advance_to_level_two()
    application_id = path.removeprefix("/")
    queue = scenario.call("GET", actor="campus", params={"room_id": "room-1", "stage": 2})
    assert queue.status_code == 200
    assert [item["application_id"] for item in queue.json()["items"]] == [application_id]
    history = scenario.call("GET", path + "/events", actor="campus")
    assert history.status_code == 200
    assert [entry["action"] for entry in history.json()["items"]] == [
        "submitted",
        "approved_level_1",
    ]
    assert scenario.call("GET", path + "/events", actor="admin").status_code == 404


def test_approval_queue_excludes_own_application_even_with_room_permission(scenario):
    created = scenario.call("POST", json=scenario.application)
    assert created.status_code == 201
    scenario.can_decide = lambda actor, room_id, stage: (
        actor.id == "teacher" and room_id == "room-1" and stage == 1
    )
    queue = scenario.call("GET", actor="teacher", params={"room_id": "room-1", "stage": 1})
    assert queue.status_code == 200
    assert queue.json()["items"] == []
    assert queue.json()["total"] == 0


class TestRepairAuthorizer:
    __test__ = False

    def authorize(self, request, *, ticket_id, room_id):
        actor = request.headers.get("X-Test-Repair-Actor")
        if actor not in ("technician-1", "technician-2"):
            raise Problem(403, "FORBIDDEN", "Repair coordination denied.")
        return actor

    def authorize_service(self, request):
        return self.authorize(request, ticket_id=None, room_id=None)


def repair_client(scenario, *, release_supported=True):
    app = create_app(
        Settings(
            database_url=scenario.app.state.engine.url.render_as_string(hide_password=False),
            d_base_url="http://d.test",
            m1_base_url="http://m1.test",
            m1_service_token="m1-secret",
            coordination_secret="test-only-coordination-secret",
            m1_repair_cancel_supported=release_supported,
            sweep_seconds=0,
        ),
        policy=scenario,
        repair_authorizer=TestRepairAuthorizer(),
        transport=httpx.MockTransport(scenario.request),
        clock=lambda: scenario.now,
    )
    return app, TestClient(app)


def approved_repair_request(scenario, client):
    path = scenario.advance_to_level_two()
    approved = scenario.call("POST", path + "/approve", actor="campus", json={"stage": 2})
    assert approved.status_code == 200, approved.text
    scenario.repair = True
    params = {
        "ticket_id": "repair-1",
        "room_id": "room-1",
        "starts_at": scenario.application["starts_at"],
        "ends_at": scenario.application["ends_at"],
    }
    headers = {"X-Test-Repair-Actor": "technician-1"}
    preview = client.get("/api/v1/repair-coordination/conflicts", params=params, headers=headers)
    assert preview.status_code == 200, preview.text
    assert preview.json()["total"] == 1
    body = {
        **params,
        "m3_restriction_id": "repair-1",
        "applications": [
            {
                "application_id": item["application_id"],
                "version": item["version"],
                "approval_attempt_id": item["approval_attempt_id"],
            }
            for item in preview.json()["items"]
        ],
        "conflict_token": preview.json()["conflict_token"],
        "reason": "Confirmed classroom repair",
    }
    return path, headers, body


def test_repair_cancellation_fails_closed_and_releases_only_m2(scenario):
    unauthenticated = scenario.client.get(
        "/api/v1/repair-coordination/conflicts",
        params={
            "ticket_id": "repair-1",
            "room_id": "room-1",
            "starts_at": scenario.application["starts_at"],
        },
    )
    assert unauthenticated.status_code == 503
    app, client = repair_client(scenario)
    with client:
        path, headers, body = approved_repair_request(scenario, client)
        assert (
            client.post("/api/v1/repair-coordination/cancellations/op-1", json=body).status_code
            == 403
        )
        scenario.repair_starts_at = "2027-01-06T09:30:00+08:00"
        uncovered = client.post(
            "/api/v1/repair-coordination/cancellations/op-1", json=body, headers=headers
        )
        assert uncovered.status_code == 409
        assert uncovered.json()["error"]["code"] == "REPAIR_PROTECTION_REQUIRED"
        scenario.repair_starts_at = "2027-01-05T09:00:00+08:00"
        result = client.post(
            "/api/v1/repair-coordination/cancellations/op-1", json=body, headers=headers
        )
        assert result.status_code == 200, result.text
        assert result.json()["status"] == "confirmed"
        assert result.json()["items"][0]["status"] == "confirmed"
        with app.state.engine.connect() as connection:
            confirmed_at = connection.execute(
                text("SELECT confirmed_at FROM m2.repair_cancellations WHERE operation_id = 'op-1'")
            ).scalar_one()
        assert scenario.call("GET", path).json()["status"] == "repair_cancelled"
        assert scenario.release_reasons == ["M2_REPAIR_CANCELLED"]
        assert (
            client.get("/api/v1/repair-coordination/cancellations/op-1", headers=headers).json()
            == result.json()
        )
        scenario.now += timedelta(hours=1)
        assert (
            client.post(
                "/api/v1/repair-coordination/cancellations/op-1", json=body, headers=headers
            ).json()
            == result.json()
        )
        with app.state.engine.connect() as connection:
            assert (
                connection.execute(
                    text(
                        "SELECT confirmed_at FROM m2.repair_cancellations "
                        "WHERE operation_id = 'op-1'"
                    )
                ).scalar_one()
                == confirmed_at
            )
        other_actor = {"X-Test-Repair-Actor": "technician-2"}
        assert (
            client.post(
                "/api/v1/repair-coordination/cancellations/op-1",
                json={**body, "reason": "Different reason"},
                headers=other_actor,
            ).status_code
            == 404
        )
        assert scenario.release_reasons == ["M2_REPAIR_CANCELLED"]
        with app.state.engine.connect() as connection:
            actions = (
                connection.execute(
                    text(
                        "SELECT action FROM m2.application_events "
                        "WHERE application_id = :application_id ORDER BY id"
                    ),
                    {"application_id": body["applications"][0]["application_id"]},
                )
                .scalars()
                .all()
            )
        assert actions[-2:] == ["repair_cancellation_requested", "repair_cancelled"]


def test_repair_cancellation_stays_pending_until_protection_and_release_confirmed(scenario):
    app, client = repair_client(scenario)
    with client:
        path, headers, body = approved_repair_request(scenario, client)
        scenario.lose_release = scenario.status_unavailable = True
        pending = client.post(
            "/api/v1/repair-coordination/cancellations/op-2", json=body, headers=headers
        )
        assert pending.status_code == 200, pending.text
        assert pending.json()["status"] == "pending"
        assert scenario.call("GET", path).json()["pending_action"] == "repair_cancelled"
        changed = {**body, "reason": "Another reason"}
        assert (
            client.post(
                "/api/v1/repair-coordination/cancellations/op-2", json=changed, headers=headers
            ).status_code
            == 409
        )
        scenario.repair = False
        scenario.status_unavailable = False
        app.state.workflow.sweep()
        app.state.workflow.expire(body["applications"][0]["application_id"])
        app.state.repair_coordination.sweep()
        assert (
            client.get("/api/v1/repair-coordination/cancellations/op-2", headers=headers).json()[
                "status"
            ]
            == "pending"
        )
        scenario.repair = True
        # A stored intent can be recovered by the periodic worker after a lost response.
        app.state.repair_coordination.sweep()
        assert (
            client.get("/api/v1/repair-coordination/cancellations/op-2", headers=headers).json()[
                "status"
            ]
            == "confirmed"
        )
        assert scenario.call("GET", path).json()["status"] == "repair_cancelled"


def test_conflict_pages_require_the_same_full_snapshot(scenario):
    _app, client = repair_client(scenario)
    with client:
        first_path, headers, body = approved_repair_request(scenario, client)
        scenario.repair = False
        second_path = scenario.advance_to_level_two()
        scenario.repair = True
        refused = scenario.call("POST", second_path + "/approve", actor="campus", json={"stage": 2})
        assert refused.status_code == 409
        params = {
            "ticket_id": "repair-1",
            "room_id": "room-1",
            "starts_at": scenario.application["starts_at"],
            "ends_at": scenario.application["ends_at"],
            "limit": 1,
        }
        path = "/api/v1/repair-coordination/conflicts"
        first = client.get(path, params={**params, "offset": 0}, headers=headers)
        assert first.status_code == 200
        assert first.json()["total"] == 2
        token = first.json()["conflict_token"]
        second = client.get(
            path,
            params={**params, "offset": 1, "expected_conflict_token": token},
            headers=headers,
        )
        assert second.status_code == 200
        assert second.json()["conflict_token"] == token
        assert len(first.json()["items"] + second.json()["items"]) == 2
        invalid = client.get(
            path,
            params={**params, "offset": 1, "expected_conflict_token": "é"},
            headers=headers,
        )
        assert invalid.status_code == 409
        assert invalid.json()["error"]["code"] == "CONFLICTS_CHANGED"

        withdrawn = scenario.call("POST", first_path + "/withdraw")
        assert withdrawn.status_code == 200
        stale_page = client.get(
            path,
            params={**params, "offset": 1, "expected_conflict_token": token},
            headers=headers,
        )
        assert stale_page.status_code == 409
        assert stale_page.json()["error"]["code"] == "CONFLICTS_CHANGED"
        stale_batch = {
            **body,
            "applications": [
                {
                    "application_id": item["application_id"],
                    "version": item["version"],
                    "approval_attempt_id": item["approval_attempt_id"],
                }
                for item in first.json()["items"] + second.json()["items"]
            ],
            "conflict_token": token,
        }
        rejected = client.post(
            "/api/v1/repair-coordination/cancellations/op-stale",
            json=stale_batch,
            headers=headers,
        )
        assert rejected.status_code == 409
        assert rejected.json()["error"]["code"] == "CONFLICTS_CHANGED"


def test_repair_worker_visits_newer_operations_after_stuck_first_page(scenario):
    app, client = repair_client(scenario)
    with client:
        with app.state.engine.begin() as connection:
            connection.execute(
                insert(repair_cancellations),
                [
                    {
                        "operation_id": f"op-{number:03}",
                        "payload_hash": "x" * 64,
                        "ticket_id": "repair-1",
                        "room_id": "room-1",
                        "starts_at": scenario.now,
                        "m3_restriction_id": "repair-1",
                        "reason": "test",
                        "actor_id": "technician-1",
                        "status": "pending",
                        "created_at": scenario.now,
                    }
                    for number in range(101)
                ],
            )
        visited = []
        app.state.repair_coordination.resume = visited.append
        app.state.repair_coordination.sweep()
        assert visited == [f"op-{number:03}" for number in range(101)]
