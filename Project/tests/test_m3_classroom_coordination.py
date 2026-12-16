"""Real M1 source restrictions and M3 UI; does not claim a running M2 workflow."""

import os
from contextlib import ExitStack
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import httpx2 as httpx
import pytest
from playwright.sync_api import expect, sync_playwright
from test_d_m3 import load_config
from test_m3_m1 import ROOM, next_slot


def test_classroom_block_is_visible_and_only_its_owner_can_release_it():
    # With M2 coordination on, M3 asks M2 to reconcile and refuses an M1 block M2 never
    # approved; test_m3_m2_start covers that stack.
    if os.getenv("M3_TEST_CLASSROOM_COORDINATION"):
        pytest.skip("Covers M3 without M2 coordination")
    config = load_config()
    origin = f"http://127.0.0.1:{config.get('D_PORT') or 8000}"
    m1 = f"http://127.0.0.1:{config.get('M1_PORT') or 8001}/api/v1"
    m3 = f"http://127.0.0.1:{config.get('M3_PORT') or 8002}/api/v1"
    record = "classroom-check-" + uuid4().hex
    problem = "Synthetic classroom coordination " + uuid4().hex
    with httpx.Client() as http, ExitStack() as cleanup:

        def login(identifier):
            result = http.post(
                f"{origin}/api/v1/auth/login",
                json={
                    "identifier": identifier,
                    "password": config["D_SEED_PASSWORD"],
                    "transport": "bearer",
                },
            )
            assert result.status_code == 200
            return result.json()["access_token"]

        admin = {"Authorization": "Bearer " + login("DEMO-ADMIN-001")}
        technician = login("DEMO-TECHNICIAN-001")
        classroom_auth = {
            "Authorization": "Bearer " + config["M2_M1_SERVICE_TOKEN"],
            "X-Acting-User": "user-admin",
        }
        repair_auth = {
            "Authorization": "Bearer " + config["M3_M1_SERVICE_TOKEN"],
            "X-Acting-User": "user-admin",
        }
        starts = next_slot(datetime.now(UTC))
        payload = {
            "room_id": ROOM,
            "starts_at": starts.isoformat(),
            "ends_at": (starts + timedelta(hours=1)).isoformat(),
        }
        created = http.put(
            f"{m1}/restrictions/M2_APPROVAL/{record}", headers=classroom_auth, json=payload
        )
        assert created.status_code == 201, created.text
        cleanup.callback(
            http.delete,
            f"{m1}/restrictions/M2_APPROVAL/{record}",
            headers=classroom_auth,
            params={"reason": "M2_WITHDRAWN"},
        )
        reported = http.post(
            f"{m3}/tickets", headers=admin, json={"room_id": ROOM, "description": problem}
        )
        assert reported.status_code == 201, reported.text
        ticket = reported.json()["id"]
        cleanup.callback(
            http.delete,
            f"{m1}/restrictions/M3_REPAIR/{ticket}",
            headers=repair_auth,
            params={"reason": "M3_CANCELLED"},
        )
        assert (
            http.post(
                f"{m3}/tickets/{ticket}/dispatch",
                headers=admin,
                json={"technician_id": "DEMO-TECHNICIAN-001"},
            ).status_code
            == 200
        )
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch()
            context = browser.new_context()
            context.add_cookies(
                [
                    {
                        "name": "campus_session",
                        "value": technician,
                        "url": origin,
                        "httpOnly": True,
                        "sameSite": "Lax",
                    }
                ]
            )
            page = context.new_page()
            page.goto(f"{origin}/repairs")
            page.get_by_role("row", name=problem).get_by_role("button", name="View").click()
            expected = (datetime.now(UTC) + timedelta(hours=11)).strftime("%Y-%m-%dT%H:%M")
            page.get_by_label("Expected completion (Shanghai time)").fill(expected)
            page.get_by_role("button", name="Start repair", exact=True).click()
            expect(page.locator("#classroom-warning")).to_be_visible()
            expect(page.locator("#classroom-reservations")).to_contain_text(record)
            expect(page.locator("#classroom-guidance")).to_contain_text(
                "no bookings were cancelled"
            )
            expect(page.locator("#conflict-warning")).to_be_hidden()
            assert http.get(f"{m3}/tickets/{ticket}", headers=admin).json()["status"] == "assigned"
            assert (
                http.get(f"{m1}/restrictions/M3_REPAIR/{ticket}", headers=repair_auth).status_code
                == 404
            )
            refused = http.delete(
                f"{m1}/restrictions/M2_APPROVAL/{record}",
                headers=repair_auth,
                params={"reason": "M2_WITHDRAWN"},
            )
            assert refused.status_code == 403
            assert (
                http.get(f"{m1}/restrictions/M2_APPROVAL/{record}", headers=classroom_auth).json()[
                    "status"
                ]
                == "active"
            )
            released = http.delete(
                f"{m1}/restrictions/M2_APPROVAL/{record}",
                headers=classroom_auth,
                params={"reason": "M2_WITHDRAWN"},
            )
            assert released.status_code == 204
            page.get_by_role("button", name="Start repair", exact=True).click()
            expect(page.locator("#detail")).to_contain_text("In repair")
            new_approval = http.put(
                f"{m1}/restrictions/M2_APPROVAL/{record}-raced",
                headers=classroom_auth,
                json=payload,
            )
            assert new_approval.status_code == 409
            assert new_approval.json()["error"]["code"] == "ROOM_UNDER_REPAIR"
            page.get_by_label("Completion note").fill("Synthetic coordination verified")
            page.get_by_role("button", name="Mark repair complete").click()
            expect(page.locator("#detail")).to_contain_text("Awaiting acceptance")
            browser.close()
        accepted = http.post(f"{m3}/tickets/{ticket}/accept", headers=admin)
        assert accepted.status_code == 200, accepted.text
