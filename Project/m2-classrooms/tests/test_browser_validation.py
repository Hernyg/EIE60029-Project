"""Browser regression for the synthetic M2 teacher preview; no campus services or credentials."""

import os
from datetime import datetime, timedelta
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread
from zoneinfo import ZoneInfo

import pytest

playwright = pytest.importorskip("playwright.sync_api")


class QuietHandler(SimpleHTTPRequestHandler):
    def log_message(self, *_args):
        pass


@pytest.fixture
def preview():
    root = Path(__file__).resolve().parents[1]
    server = ThreadingHTTPServer(("127.0.0.1", 0), partial(QuietHandler, directory=str(root)))
    thread = Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{server.server_port}/preview/classroom-applications-demo.html"
    finally:
        server.shutdown()
        thread.join()
        server.server_close()


def choose_date(page, form, field, day):
    picker = form.locator(".date-time-field").nth(0 if field == "starts_at" else 1)
    label = "start" if field == "starts_at" else "end"
    picker.get_by_role("button", name=f"Choose available {label} date").click()
    month = datetime.now(ZoneInfo("Asia/Shanghai")).date().replace(day=1)
    while (month.year, month.month) < (day.year, day.month):
        picker.get_by_role("button", name="Next month").click()
        month = (month.replace(day=28) + timedelta(days=4)).replace(day=1)
    return picker


def test_calendar_validity_room_changes_and_keyboard(preview):
    with playwright.sync_playwright() as browser_api:
        browser = browser_api.chromium.launch(channel=os.getenv("M2_PLAYWRIGHT_CHANNEL") or None)
        try:
            page = browser.new_page(timezone_id="America/New_York")
            page.goto(preview)
            form = page.locator("#application-form")
            room = form.locator('select[name="room_id"]')
            room.select_option("room-demo-101")
            day = datetime.now(ZoneInfo("Asia/Shanghai")).date() + timedelta(days=2)
            end_before_start = choose_date(page, form, "ends_at", day)
            assert end_before_start.get_by_role("button", name=day.isoformat()).is_disabled()
            assert "Choose a start" in end_before_start.locator(".time-hint").inner_text()
            end_before_start.get_by_role("button", name="Choose available end date").click()
            start = choose_date(page, form, "starts_at", day)
            date = start.get_by_role("button", name=day.isoformat())
            assert date.is_enabled()
            date.focus()
            following = day + timedelta(days=1)
            if following.month == day.month:
                date.press("ArrowRight")
                next_date = start.get_by_role("button", name=following.isoformat())
                assert next_date.evaluate("element => element === document.activeElement")
            date.press("Enter")
            start.locator("select.time-choice").select_option("09:00")
            end = choose_date(page, form, "ends_at", day)
            assert end.get_by_role("button", name=day.isoformat()).is_enabled()
            previous = day - timedelta(days=1)
            if previous.month == day.month:
                assert end.get_by_role("button", name=previous.isoformat()).is_disabled()
            end.get_by_role("button", name=day.isoformat()).click()
            end.locator("select.time-choice").select_option("11:00")
            form.get_by_label("Purpose").fill("Synthetic browser check")
            assert form.get_by_role("button", name="Submit application").is_enabled()
            form.get_by_label("Ends at (Shanghai time)").fill(f"{day.isoformat()}T09:00")
            assert form.get_by_role("button", name="Submit application").is_disabled()
            field = form.get_by_label("Ends at (Shanghai time)")
            assert field.get_attribute("aria-invalid") == "true"
            assert page.locator(f"#{field.get_attribute('aria-describedby')}").is_visible()
            end.locator("select.time-choice").select_option("11:00")
            start.locator("select.time-choice").select_option("12:00")
            assert form.get_by_role("button", name="Submit application").is_disabled()
            start.locator("select.time-choice").select_option("08:30")
            assert form.get_by_role("button", name="Submit application").is_enabled()
            form.get_by_role("button", name="Load more rooms").click()
            room.select_option("room-demo-201")
            assert form.get_by_role("button", name="Submit application").is_disabled()
            sunday = day + timedelta(days=(6 - day.weekday()) % 7 + 7)
            if sunday.month != day.month:
                start.get_by_role("button", name="Next month").click()
            assert start.get_by_role("button", name=sunday.isoformat()).is_disabled()
            start.get_by_role("button", name="Next month").press("Escape")
            toggle = start.get_by_role("button", name="Choose available start date")
            assert toggle.get_attribute("aria-expanded") == "false"
            assert toggle.evaluate("element => element === document.activeElement")
            assert form.get_by_label("Starts at (Shanghai time)").get_attribute("type") == "text"
            room.select_option("room-demo-101")
            assert form.get_by_role("button", name="Submit application").is_enabled()
            assert form.evaluate("f => f.checkValidity()")
            form.get_by_role("button", name="Submit application").click()
            playwright.expect(form.get_by_label("Starts at (Shanghai time)")).to_have_value("")
            assert form.get_by_role("button", name="Submit application").is_disabled()
            toggle.click()
            selected = start.get_by_role("button", name=day.isoformat())
            assert selected.get_attribute("aria-pressed") == "false"
            assert start.locator("select.time-choice").input_value() == ""
        finally:
            browser.close()


def test_edit_keeps_exact_times_and_revalidates(preview):
    with playwright.sync_playwright() as browser_api:
        browser = browser_api.chromium.launch(channel=os.getenv("M2_PLAYWRIGHT_CHANNEL") or None)
        try:
            page = browser.new_page(timezone_id="UTC")
            page.goto(preview)
            page.wait_for_function("typeof window.__m2PreviewReadApplication === 'function'")
            before = page.evaluate("window.__m2PreviewReadApplication('sample-1')")
            page.locator("#application-list .application-row").first.click()
            page.get_by_role("button", name="Edit application").click()
            edit = page.locator("#application-detail form")
            edit.get_by_label("Purpose").fill("Updated synthetic purpose")
            playwright.expect(edit.get_by_role("button", name="Save changes")).to_be_enabled()
            edit.get_by_role("button", name="Save changes").click()
            page.get_by_text("Updated synthetic purpose", exact=True).first.wait_for()
            after = page.evaluate("window.__m2PreviewReadApplication('sample-1')")
            assert after["starts_at"] == before["starts_at"]
            assert after["ends_at"] == before["ends_at"]
            page.get_by_role("button", name="Edit application").click()
            edit = page.locator("#application-detail form")
            edit.get_by_label("Starts at (Shanghai time)").fill("2020-01-01T09:00")
            assert edit.get_by_role("button", name="Save changes").is_disabled()
        finally:
            browser.close()


def test_typed_date_opens_its_month_and_keeps_partial_input(preview):
    with playwright.sync_playwright() as browser_api:
        browser = browser_api.chromium.launch(channel=os.getenv("M2_PLAYWRIGHT_CHANNEL") or None)
        try:
            page = browser.new_page(timezone_id="UTC")
            page.goto(preview)
            form = page.locator("#application-form")
            form.locator('select[name="room_id"]').select_option("room-demo-101")
            next_month = (
                datetime.now(ZoneInfo("Asia/Shanghai")).date().replace(day=28) + timedelta(days=4)
            ).replace(day=10)
            start_input = form.get_by_label("Starts at (Shanghai time)")
            start_input.fill(f"{next_month.isoformat()}T09:00")
            start = form.locator(".date-time-field").first
            start.get_by_role("button", name="Choose available start date").click()
            assert start.locator('[role="group"]').get_attribute("aria-label") == (
                f"{next_month.strftime('%B %Y')} available dates"
            )
            assert (
                start.get_by_role("button", name=next_month.isoformat()).get_attribute(
                    "aria-pressed"
                )
                == "true"
            )
            start_input.fill("2027-99")
            assert start_input.input_value() == "2027-99"
        finally:
            browser.close()


def test_calendar_time_options_exclude_closed_gap_and_keep_minutes(preview):
    with playwright.sync_playwright() as browser_api:
        browser = browser_api.chromium.launch(channel=os.getenv("M2_PLAYWRIGHT_CHANNEL") or None)
        try:
            page = browser.new_page(timezone_id="UTC")
            page.goto(preview)
            form = page.locator("#application-form")
            form.get_by_role("button", name="Load more rooms").click()
            form.locator('select[name="room_id"]').select_option("room-demo-201")
            today = datetime.now(ZoneInfo("Asia/Shanghai")).date() + timedelta(days=2)
            day = today + timedelta(days=(0 - today.weekday()) % 7)
            start = choose_date(page, form, "starts_at", day)
            start.get_by_role("button", name=day.isoformat()).click()
            choices = start.locator("select.time-choice option").evaluate_all(
                "options => options.map(option => option.value)"
            )
            assert "10:01" in choices
            assert "11:59" in choices
            assert "12:30" not in choices
            assert "13:00" in choices
            start.locator("select.time-choice").select_option("13:01")
            assert form.get_by_label("Starts at (Shanghai time)").input_value() == (
                f"{day.isoformat()}T13:01"
            )
            end = choose_date(page, form, "ends_at", day)
            end.get_by_role("button", name=day.isoformat()).click()
            end_choices = end.locator("select.time-choice option").evaluate_all(
                "options => options.map(option => option.value)"
            )
            assert "13:02" in end_choices
            assert "18:00" in end_choices
            assert "12:30" not in end_choices
            start.locator("select.time-choice").select_option("11:00")
            end_choices = end.locator("select.time-choice option").evaluate_all(
                "options => options.map(option => option.value)"
            )
            assert "11:01" in end_choices
            assert "12:00" in end_choices
            assert "13:00" not in end_choices
            form.get_by_label("Starts at (Shanghai time)").fill(f"{day.isoformat()}T12:30")
            form.get_by_label("Ends at (Shanghai time)").fill(f"{day.isoformat()}T13:30")
            assert form.get_by_role("button", name="Submit application").is_disabled()
        finally:
            browser.close()
