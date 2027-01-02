"""Live browser checks with synthetic D and M2 services."""

from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest
from playwright.sync_api import expect, sync_playwright
from test_d_m3 import load_config
from test_m3_m1 import next_slot


def sign_in(page, config, role):
    page.get_by_label("Login number").fill(f"DEMO-{role}-001")
    page.get_by_label("Password", exact=True).fill(config["D_SEED_PASSWORD"])
    page.get_by_role("button", name="Log in", exact=True).click()
    expect(page.get_by_role("button", name="Log out", exact=True)).to_be_visible()


def submit_application(page, purpose, start, end):
    create = page.locator("#application-form")
    create.get_by_label("Room").select_option("room-demo-101")
    create.get_by_label("Starts at (Shanghai time)").fill(start.strftime("%Y-%m-%dT%H:%M"))
    create.get_by_label("Ends at (Shanghai time)").fill(end.strftime("%Y-%m-%dT%H:%M"))
    create.get_by_label("Purpose").fill(purpose)
    create.get_by_role("button", name="Submit application").click()
    detail = page.locator("#application-detail")
    expect(detail.get_by_text(purpose, exact=True)).to_be_visible()
    return detail


@pytest.mark.parametrize("prefix", ["", "/campus"])
def test_teacher_creates_edits_and_withdraws_through_the_shared_browser_relay(prefix):
    config = load_config()
    origin = f"http://127.0.0.1:{config.get('D_PORT') or 8000}"
    start = next_slot(datetime.now(UTC))
    end = start + timedelta(hours=1)
    purpose = f"Synthetic browser request {uuid4().hex}"

    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        try:
            page = browser.new_page(timezone_id="America/New_York")
            if prefix:
                # Reproduce the public proxy's literal API rewrite in both JS bundles.
                def prefix_api(route):
                    response = route.fetch()
                    route.fulfill(
                        response=response,
                        body=response.text().replace("/api/v1/", f"{prefix}/api/v1/"),
                    )

                page.route("**/*.js", prefix_api)
                page.route(
                    f"{origin}{prefix}/api/**",
                    lambda route: route.continue_(url=route.request.url.replace(prefix, "", 1)),
                )

            page.goto(f"{origin}/classrooms")
            expect(page).to_have_url(f"{origin}/")
            sign_in(page, config, "TEACHER")
            with page.expect_response(lambda r: "applications?limit=20&offset=0" in r.url) as queue:
                page.get_by_role("link", name="Classrooms", exact=True).click()
            assert queue.value.status == 200, queue.value.url
            expect(page).to_have_url(f"{origin}/classrooms")

            if prefix:
                # Force one transient failure and let Retry hit the real D relay.
                queue_url = f"{origin}{prefix}/api/v1/classrooms/applications?limit=20&offset=0"
                page.route(queue_url, lambda route: route.fulfill(status=503, json={}), times=1)
                page.reload()
                expect(
                    page.get_by_role("button", name="Retry loading applications")
                ).to_be_visible()
                with page.expect_response(
                    lambda r: "applications?limit=20&offset=0" in r.url
                ) as retry:
                    page.get_by_role("button", name="Retry loading applications").click(
                        timeout=5000
                    )
                assert retry.value.status == 200

            detail = submit_application(page, purpose, start, end)
            detail.get_by_role("button", name="Edit application").click()
            edit = detail.locator("form")
            expect(edit.get_by_label("Room")).to_have_value("room-demo-101")
            expect(edit.get_by_label("Starts at (Shanghai time)")).to_have_value(
                start.strftime("%Y-%m-%dT%H:%M")
            )
            changed = f"{purpose} revised"
            edit.get_by_label("Purpose").fill(changed)
            edit.get_by_role("button", name="Save changes").click()
            expect(detail.get_by_text(changed, exact=True)).to_be_visible()
            expect(detail.get_by_text("Awaiting room administrator")).to_be_visible()

            detail.get_by_role("button", name="Withdraw application").click()
            detail.get_by_role("button", name="Confirm withdrawal").click()
            expect(detail.get_by_text("Withdrawn", exact=True)).to_be_visible()
            expect(detail.get_by_role("button", name="Edit application")).to_have_count(0)

            page.get_by_role("button", name="Log out", exact=True).click()
            expect(page).to_have_url(f"{origin}/")
            page.goto(f"{origin}/classrooms")
            expect(page).to_have_url(f"{origin}/")
        finally:
            browser.close()


def test_room_approver_can_decide_but_generic_admin_cannot_load_the_queue():
    config = load_config()
    origin = f"http://127.0.0.1:{config.get('D_PORT') or 8000}"
    start = next_slot(datetime.now(UTC))
    end = start + timedelta(hours=1)
    prefix = f"Synthetic decision {uuid4().hex}"

    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        try:
            admin = browser.new_page()
            admin.goto(origin)
            sign_in(admin, config, "ADMIN")
            expect(admin.get_by_role("link", name="Classroom approvals")).to_be_hidden()
            admin.goto(f"{origin}/classrooms/approvals")
            admin.locator("#approval-room-picker select").select_option("room-demo-101")
            admin.get_by_role("button", name="Load approval queue").click()
            expect(
                admin.get_by_text("Your account is not authorized for this action.")
            ).to_be_visible()
            expect(admin.locator("#approval-queue-list button")).to_have_count(0)
            admin.close()

            teacher = browser.new_page()
            teacher.goto(origin)
            sign_in(teacher, config, "TEACHER")
            teacher.get_by_role("link", name="Classrooms", exact=True).click()
            approver = browser.new_page()
            approver.goto(origin)
            sign_in(approver, config, "ROOM-APPROVER")
            approver.get_by_role("link", name="Classroom approvals", exact=True).click()
            expect(approver).to_have_url(f"{origin}/classrooms/approvals")
            approver.locator("#approval-room-picker select").select_option("room-demo-101")
            detail = approver.locator("#approval-detail")

            submit_application(teacher, f"{prefix} reject", start, end)
            approver.get_by_role("button", name="Load approval queue").click()
            approver.locator("#approval-queue-list button").first.click()
            expect(detail.get_by_text(f"Purpose: {prefix} reject", exact=True)).to_be_visible()
            detail.get_by_label("Rejection reason").fill("Synthetic review reason")
            detail.get_by_role("button", name="Reject application").click()
            expect(detail.get_by_text("Rejection recorded.", exact=True)).to_be_visible()

            approved = submit_application(teacher, f"{prefix} approve", start, end)
            approver.get_by_role("button", name="Load approval queue").click()
            approver.locator("#approval-queue-list button").first.click()
            expect(detail.get_by_text(f"Purpose: {prefix} approve", exact=True)).to_be_visible()
            detail.get_by_role("button", name="Approve application").click()
            expect(detail.get_by_text("Approval recorded.", exact=True)).to_be_visible()

            teacher.reload()
            # List rows show room, time and status only; the rejected twin is not "Approved".
            teacher.locator("#application-list .application-row").filter(
                has_text="Approved"
            ).first.click()
            expect(approved.get_by_text("Approved", exact=True)).to_be_visible()
            approved.get_by_role("button", name="Withdraw application").click()
            approved.get_by_role("button", name="Confirm withdrawal").click()
            expect(approved.get_by_text("Withdrawn", exact=True)).to_be_visible()
        finally:
            browser.close()
