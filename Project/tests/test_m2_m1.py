"""Exercise M2-R02/R04/R05 against real local D, M1 and M2 HTTP services."""

import os
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import httpx2 as httpx
import pytest
from test_d_m3 import load_config
from test_m3_m1 import next_slot

COORDINATION = "repair-coordination"


def bearer(token):
    return {"Authorization": f"Bearer {token}"}


def expect(response, status):
    assert response.status_code == status, response.text
    return response.json() if status != 204 else None


def login(client, config, role):
    response = client.post(
        "auth/login",
        json={
            "identifier": f"DEMO-{role}-001",
            "password": config["D_SEED_PASSWORD"],
            "transport": "bearer",
        },
    )
    return bearer(expect(response, 200)["access_token"])


@pytest.mark.parametrize("room, stages", [("room-demo-101", 1), ("room-demo-201", 2)])
def test_classroom_approval_writes_seat_sources_and_withdrawal_preserves_repair(room, stages):
    config = load_config()
    base = "http://127.0.0.1:{}/api/v1"
    with (
        httpx.Client(base_url=base.format(config.get("D_PORT") or 8000)) as d,
        httpx.Client(base_url=base.format(config.get("M1_PORT") or 8001)) as m1,
        httpx.Client(
            base_url=base.format(os.getenv("M2_PORT") or config.get("M2_PORT") or 8003)
        ) as m2,
    ):
        teacher = login(d, config, "TEACHER")
        room_approver = login(d, config, "ROOM-APPROVER")
        campus_approver = login(d, config, "CAMPUS-APPROVER")
        student = login(d, config, "STUDENT")
        start = next_slot(datetime.now(UTC))
        window = {
            "room_id": room,
            "starts_at": start.isoformat(),
            "ends_at": (start + timedelta(hours=1)).isoformat(),
        }

        def seats():
            result = expect(m1.get("availability", headers=student, params=window), 200)["seats"]
            assert len(result) >= 2
            return result

        def apply():
            response = m2.post(
                "applications",
                headers=teacher,
                json={**window, "purpose": f"Synthetic write-back check {uuid4()}"},
            )
            application = expect(response, 201)
            assert application["status"] == "pending_level_1"
            return f"applications/{application['application_id']}"

        baseline = seats()
        # D seeds Room 101 Seat 04 out of service. It must never become available.
        assert sum(s["reservable"] for s in baseline) == (3 if stages == 1 else 4)
        assert all(s["reservable"] == s["active"] for s in baseline)
        rejected = apply()
        result = m2.post(
            f"{rejected}/reject",
            headers=room_approver,
            json={"stage": 1, "reason": "Test rejection"},
        )
        assert expect(result, 200)["status"] == "rejected"
        assert seats() == baseline

        application = apply()
        stage_one = m2.post(f"{application}/approve", headers=room_approver, json={"stage": 1})
        approved = expect(stage_one, 200)
        if stages == 2:
            assert approved["status"] == "pending_level_2"
            assert seats() == baseline
            stage_two = m2.post(
                f"{application}/approve", headers=campus_approver, json={"stage": 2}
            )
            approved = expect(stage_two, 200)
        assert approved["status"] == "approved"
        attempt_id = approved["approval_attempt_id"]
        assert attempt_id
        approval_source = {"source": "M2_APPROVAL", "record_id": attempt_id}
        blocked = seats()
        assert all(
            not seat["reservable"] and approval_source in seat["reasons"] for seat in blocked
        )
        booking = m1.post(
            "bookings",
            headers=student,
            json={
                "seat_id": blocked[0]["id"],
                "starts_at": window["starts_at"],
                "ends_at": window["ends_at"],
            },
        )
        assert expect(booking, 409)["error"]["code"] == "SEAT_RESTRICTED"

        # Create an independent repair source at M1's public API boundary.
        repair_id = uuid4().hex
        repair_path = f"restrictions/M3_REPAIR/{repair_id}"
        repair_headers = {
            **bearer(config["M3_M1_SERVICE_TOKEN"]),
            "X-Acting-User": "user-technician",
        }
        expect(
            m1.put(
                repair_path,
                headers=repair_headers,
                json={
                    "room_id": room,
                    "starts_at": window["starts_at"],
                    "on_booking_conflict": "keep",
                },
            ),
            201,
        )
        try:
            withdrawal = m2.post(f"{application}/withdraw", headers=teacher)
            assert expect(withdrawal, 200)["status"] == "withdrawn"
            restriction = m1.get(
                f"restrictions/M2_APPROVAL/{attempt_id}",
                headers=bearer(config["M2_M1_SERVICE_TOKEN"]),
            )
            assert expect(restriction, 200)["status"] == "released"
            repair_source = {"source": "M3_REPAIR", "record_id": repair_id}
            assert all(
                not seat["reservable"]
                and approval_source not in seat["reasons"]
                and repair_source in seat["reasons"]
                for seat in seats()
            )
        finally:
            expect(
                m1.delete(repair_path, headers=repair_headers, params={"reason": "M3_CANCELLED"}),
                204,
            )
        assert seats() == baseline


def test_repair_cancellation_requires_protection_and_recovers_a_confirmed_result():
    config = load_config()
    coordination_token = config.get("M2_M3_SERVICE_TOKEN")
    if not coordination_token:
        pytest.skip("Configure the synthetic M2_M3_SERVICE_TOKEN and M2 repair capability")

    base = "http://127.0.0.1:{}/api/v1"
    with (
        httpx.Client(base_url=base.format(config.get("D_PORT") or 8000)) as d,
        httpx.Client(base_url=base.format(config.get("M1_PORT") or 8001)) as m1,
        httpx.Client(
            base_url=base.format(os.getenv("M2_PORT") or config.get("M2_PORT") or 8003)
        ) as m2,
    ):
        teacher = login(d, config, "TEACHER")
        approver = login(d, config, "ROOM-APPROVER")
        technician = login(d, config, "TECHNICIAN")
        service = {"X-Service-Token": coordination_token}
        delegated = {**service, **technician}
        start = next_slot(datetime.now(UTC))
        scope = {
            "room_id": "room-demo-101",  # One approval stage.
            "starts_at": start.isoformat(),
            "ends_at": (start + timedelta(hours=1)).isoformat(),
        }
        submitted = expect(
            m2.post("applications", headers=teacher, json={**scope, "purpose": "Repair test"}),
            201,
        )
        application = f"applications/{submitted['application_id']}"
        approved = expect(
            m2.post(f"{application}/approve", headers=approver, json={"stage": 1}), 200
        )
        ticket = uuid4().hex
        preview_path = f"{COORDINATION}/conflicts"
        preview_query = {"ticket_id": ticket, **scope}
        expect(m2.get(preview_path, params=preview_query, headers=service), 401)
        preview = expect(m2.get(preview_path, params=preview_query, headers=delegated), 200)
        assert preview["total"] == 1
        conflict = preview["items"][0]
        assert conflict["approval_attempt_id"] == approved["approval_attempt_id"]
        operation = f"{COORDINATION}/cancellations/{uuid4().hex}"
        command = {
            **preview_query,
            "m3_restriction_id": ticket,
            "applications": [
                {key: conflict[key] for key in ("application_id", "version", "approval_attempt_id")}
            ],
            "conflict_token": preview["conflict_token"],
            "reason": "Confirmed synthetic facility outage",
        }
        repair = f"restrictions/M3_REPAIR/{ticket}"
        repair_owner = {**bearer(config["M3_M1_SERVICE_TOKEN"]), "X-Acting-User": "user-technician"}
        refused = m2.post(operation, headers=delegated, json=command)
        assert expect(refused, 409)["error"]["code"] == "REPAIR_PROTECTION_REQUIRED"
        assert expect(m2.get(application, headers=teacher), 200)["status"] == "approved"
        expect(
            m1.put(repair, headers=repair_owner, json={**scope, "on_booking_conflict": "keep"}),
            201,
        )
        try:
            stale = m2.post(
                operation, headers=delegated, json={**command, "conflict_token": "stale"}
            )
            assert expect(stale, 409)["error"]["code"] == "CONFLICTS_CHANGED"
            result = expect(m2.post(operation, headers=delegated, json=command), 200)
            assert result["status"] == "confirmed"
            assert result["items"][0]["approval_attempt_id"] == approved["approval_attempt_id"]
            assert expect(m2.get(operation, headers=service), 200) == result
            assert expect(m2.post(operation, headers=delegated, json=command), 200) == result
            assert expect(m2.get(application, headers=teacher), 200)["status"] == "repair_cancelled"
            approval = f"restrictions/M2_APPROVAL/{approved['approval_attempt_id']}"
            released = expect(m1.get(approval, headers=bearer(config["M2_M1_SERVICE_TOKEN"])), 200)
            assert released["status"] == "released"
            assert released["release_reason"] == "M2_REPAIR_CANCELLED"
            assert expect(m1.get(repair, headers=repair_owner), 200)["status"] == "active"
        finally:
            expect(m1.delete(repair, headers=repair_owner, params={"reason": "M3_CANCELLED"}), 204)
