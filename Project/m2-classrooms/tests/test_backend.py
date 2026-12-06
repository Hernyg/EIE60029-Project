"""Run with M2_TEST_DATABASE_URL pointing at a disposable, migrated PostgreSQL database."""

import os
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from threading import Event

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from app.main import create_app
from app.settings import Settings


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
        self.before_m1_write = None
        self.on_teacher_auth = None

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
                        "starts_at": "2027-01-05T09:00:00+08:00",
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
            assert request.headers["X-Acting-User"] == "campus"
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
        return 2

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


@pytest.fixture
def scenario():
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
    )
    with app.state.engine.begin() as connection:
        connection.execute(text("TRUNCATE m2.application_events, m2.applications"))
    with TestClient(app) as scenario.client:
        scenario.app = app
        yield scenario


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
