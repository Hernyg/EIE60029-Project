"""Live M3 repair start with technician-confirmed M2 cancellation."""

import os
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import httpx2 as httpx
import pytest
from playwright.sync_api import expect as browser_expect
from playwright.sync_api import sync_playwright
from test_classroom_applicant_ui import sign_in
from test_d_m3 import load_config
from test_m2_m1 import expect, login
from test_m3_m1 import SHANGHAI, next_slot


def test_m3_starts_only_after_m2_confirms_classroom_release():
    if not os.getenv("M3_TEST_CLASSROOM_COORDINATION"):
        pytest.skip("Enable M2 repair coordination on all services in a disposable stack")
    config = load_config()
    origin = f"http://127.0.0.1:{config.get('D_PORT') or 8000}"
    base = "http://127.0.0.1:{}/api/v1"
    with (
        httpx.Client(base_url=base.format(config.get("D_PORT") or 8000)) as d,
        httpx.Client(base_url=base.format(config.get("M1_PORT") or 8001)) as m1,
        httpx.Client(
            base_url=base.format(os.getenv("M2_PORT") or config.get("M2_PORT") or 8003)
        ) as m2,
        httpx.Client(base_url=base.format(config.get("M3_PORT") or 8002)) as m3,
    ):
        teacher = login(d, config, "TEACHER")
        approver = login(d, config, "ROOM-APPROVER")
        dispatcher = login(d, config, "DISPATCHER")
        technician = login(d, config, "TECHNICIAN")
        admin = login(d, config, "ADMIN")
        student = login(d, config, "STUDENT")
        now = datetime.now(UTC)
        slot = next_slot(now)
        window = {
            "room_id": "room-demo-101",
            "starts_at": slot.isoformat(),
            "ends_at": (slot + timedelta(hours=1)).isoformat(),
        }
        application = expect(
            m2.post(
                "applications", headers=teacher, json={**window, "purpose": "Synthetic live repair"}
            ),
            201,
        )
        application_path = f"applications/{application['application_id']}"
        approved = expect(
            m2.post(f"{application_path}/approve", headers=approver, json={"stage": 1}), 200
        )
        description = f"Synthetic repair {uuid4()}"
        ticket = expect(
            m3.post(
                "tickets",
                headers=dispatcher,
                json={"room_id": window["room_id"], "description": description},
            ),
            201,
        )
        ticket_path = f"tickets/{ticket['id']}"
        expect(
            m3.post(
                f"{ticket_path}/dispatch",
                headers=dispatcher,
                json={"technician_id": "user-technician"},
            ),
            200,
        )
        start_path = f"{ticket_path}/start"
        body = {"expected_completion": (now + timedelta(hours=3)).isoformat()}
        warning = expect(m3.post(start_path, headers=technician, json=body), 409)["error"]
        assert warning["code"] == "CLASSROOM_CONFIRMATION_REQUIRED"
        assert (
            warning["details"]["classroom_applications"][0]["application_id"]
            == application["application_id"]
        )
        before = expect(m1.get("availability", params=window, headers=student), 200)["seats"]
        assert before
        m3_source = {"source": "M3_REPAIR", "record_id": ticket["id"]}
        m2_source = {"source": "M2_APPROVAL", "record_id": approved["approval_attempt_id"]}
        assert all(m2_source in seat["reasons"] and m3_source in seat["reasons"] for seat in before)
        assert expect(m3.get(ticket_path, headers=technician), 200)["status"] == "assigned"

        with sync_playwright() as playwright:
            browser = playwright.chromium.launch()
            try:
                page = browser.new_page()
                page.goto(origin)
                sign_in(page, config, "TECHNICIAN")
                page.get_by_role("link", name="Repairs", exact=True).click()
                page.get_by_role("row", name=description).get_by_role("button", name="View").click()
                page.get_by_label("Expected completion (Shanghai time)").fill(
                    (now.astimezone(SHANGHAI) + timedelta(hours=3)).strftime("%Y-%m-%dT%H:%M")
                )
                button = page.get_by_role("button", name="Start repair", exact=True)
                button.click()
                browser_expect(page.locator("#classroom-reservations")).to_contain_text(
                    application["application_id"]
                )
                button.click()
                browser_expect(
                    page.get_by_text("Confirm the listed classroom cancellations,", exact=False)
                ).to_be_visible()
                assert (
                    expect(m2.get(application_path, headers=teacher), 200)["status"] == "approved"
                )
                page.get_by_role(
                    "checkbox", name="I confirm cancellation of the listed classroom applications."
                ).check()
                button.click()
                browser_expect(
                    page.get_by_role("button", name="Mark repair complete")
                ).to_be_visible()
            finally:
                browser.close()
        started = expect(m3.get(ticket_path, headers=technician), 200)
        assert started["status"] == "in_repair"
        assert (
            expect(m2.get(application_path, headers=teacher), 200)["status"] == "repair_cancelled"
        )
        after = expect(m1.get("availability", params=window, headers=student), 200)["seats"]
        assert after and all(
            not seat["reservable"]
            and m2_source not in seat["reasons"]
            and m3_source in seat["reasons"]
            for seat in after
        )
        cancelled = m3.post(f"{ticket_path}/cancel", headers=admin, json={"reason": "End test"})
        assert expect(cancelled, 200)["status"] == "cancelled"
        assert (
            expect(m2.get(application_path, headers=teacher), 200)["status"] == "repair_cancelled"
        )
