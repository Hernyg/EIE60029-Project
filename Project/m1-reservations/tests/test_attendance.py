"""Check-in, checkout and no-show handling (EIE-72; M1-R05, M1-R06, M1-R07, P-06, P-07, P-08).

Times are local Asia/Shanghai on 3 November 2026 unless stated; the clock is controllable.
"""

import json
import time
from datetime import datetime

import fakes
import httpx
from conftest import at, error_code, service, user
from fastapi.testclient import TestClient
from sqlalchemy import text

from app.main import create_app

ROOM = "room-demo-101"
SEAT, OTHER_SEAT = "seat-demo-101-01", "seat-demo-101-02"


def instant(value):
    """Compare moments, not strings: the database may answer in any UTC offset."""
    return datetime.fromisoformat(value)


def code(client, room=ROOM, who="admin", expect=200):
    response = client.get(f"/api/v1/rooms/{room}/check-in-code", headers=user(who))
    assert response.status_code == expect, response.text
    return response.json()["code"] if expect == 200 else response


def check_in(client, booking_id, room_code, who="student", expect=None):
    response = client.post(
        f"/api/v1/bookings/{booking_id}/check-in", headers=user(who), json={"code": room_code}
    )
    if expect is not None:
        assert response.status_code == expect, response.text
    return response


def checkout(client, booking_id, who="student", expect=None):
    response = client.post(f"/api/v1/bookings/{booking_id}/checkout", headers=user(who))
    if expect is not None:
        assert response.status_code == expect, response.text
    return response


def sweep(client, expect=200):
    response = client.post("/api/v1/maintenance/sweep", headers=user("admin"))
    assert response.status_code == expect, response.text
    return response.json() if expect == 200 else response


def violations(owner):
    with owner.connect() as conn:
        rows = conn.execute(text("SELECT * FROM m1.violations ORDER BY id")).mappings()
        return [dict(r) for r in rows]


def outbox(owner, kind):
    with owner.connect() as conn:
        return (
            conn.execute(
                text("SELECT booking_id FROM m1.notification_outbox WHERE kind = :kind"),
                {"kind": kind},
            )
            .scalars()
            .all()
        )


def booked(api, starts=None, ends=None, seat=SEAT, who="student"):
    return api.book(who, seat, starts or at(3, 9), ends or at(3, 11), 201).json()


# ---- check-in (M1-R05, P-06, P-07) --------------------------------------------------------


def test_check_in_opens_ten_minutes_before_and_needs_todays_code(api, client, clock):
    booking = booked(api)
    clock.set(at(3, 8, 49))
    today = code(client)
    early = check_in(client, booking["id"], today, expect=409)
    assert error_code(early) == "CHECK_IN_NOT_OPEN"
    clock.set(at(3, 8, 50))
    wrong = check_in(client, booking["id"], "000000" if today != "000000" else "111111", expect=422)
    assert error_code(wrong) == "INVALID_CHECK_IN_CODE"
    done = check_in(client, booking["id"], today, expect=200).json()
    assert done["status"] == "checked_in"
    # A retry, even after the window, returns the original attendance unchanged.
    clock.set(at(3, 9, 30))
    again = check_in(client, booking["id"], today, expect=200).json()
    assert again["checked_in_at"] == done["checked_in_at"]


def test_check_in_closes_at_fifteen_minutes_past_start(api, client, clock):
    booking = booked(api)
    clock.set(at(3, 9, 15))  # half-open window: exactly T+15 is already closed
    late = check_in(client, booking["id"], code(client), expect=409)
    assert error_code(late) == "CHECK_IN_CLOSED"


def test_room_code_changes_daily_and_differs_by_room(api, client, clock):
    clock.set(at(3, 12))
    monday, other_room = code(client), code(client, room="room-demo-201")
    assert len(monday) == 6 and monday.isdigit()
    assert other_room != monday
    clock.set(at(4, 7))
    booking = booked(api, at(4, 8), at(4, 9))
    clock.set(at(4, 7, 55))
    tuesday = code(client)
    assert tuesday != monday
    stale = check_in(client, booking["id"], monday, expect=422)
    assert error_code(stale) == "INVALID_CHECK_IN_CODE"
    check_in(client, booking["id"], tuesday, expect=200)


def test_only_the_booking_holder_checks_in_and_only_live_bookings(api, client, clock):
    booking = booked(api)
    clock.set(at(3, 8, 55))
    today = code(client)
    assert check_in(client, booking["id"], today, who="student2", expect=404).status_code == 404
    other = booked(api, seat=OTHER_SEAT, who="teacher")
    client.post(f"/api/v1/bookings/{other['id']}/cancel", headers=user("teacher"))
    cancelled = check_in(client, other["id"], today, who="teacher", expect=409)
    assert error_code(cancelled) == "INVALID_STATE"


def test_room_code_is_for_administrators_only(client):
    denied = code(client, who="student", expect=403)
    assert error_code(denied) == "PERMISSION_DENIED"
    assert error_code(code(client, room="room-unknown", expect=404)) == "ROOM_NOT_FOUND"


def test_check_in_fails_closed_without_a_configured_secret(owner, settings, clock, d):
    unconfigured = settings.model_copy(update={"check_in_secret": ""})
    http = httpx.Client(transport=httpx.MockTransport(d.handle))
    with TestClient(create_app(settings=unconfigured, clock=clock, http=http)) as client:
        response = code(client, expect=503)
        assert error_code(response) == "CHECK_IN_UNAVAILABLE"


# ---- checkout (M1-R06) --------------------------------------------------------------------


def test_early_checkout_frees_the_seat_and_is_idempotent(api, client, clock):
    booking = booked(api)
    clock.set(at(3, 8, 55))
    check_in(client, booking["id"], code(client), expect=200)
    clock.set(at(3, 9, 40).replace(second=20))
    first = checkout(client, booking["id"], expect=200).json()
    assert first["status"] == "completed"
    assert instant(first["ended_at"]) == at(3, 9, 41)  # 09:40:20 rounded up
    assert api.availability("student2", ROOM, at(3, 10), at(3, 11))[SEAT]["reservable"]
    api.book("student2", SEAT, at(3, 10), at(3, 11), 201)
    clock.advance(minutes=5)
    again = checkout(client, booking["id"], expect=200).json()
    assert again["ended_at"] == first["ended_at"]


def test_checkout_needs_a_check_in(api, client, clock):
    booking = booked(api)
    clock.set(at(3, 9, 5))
    response = checkout(client, booking["id"], expect=409)
    assert error_code(response) == "NOT_CHECKED_IN"


# ---- sweep: no-shows and automatic completion (M1-R06, M1-R07, P-06, P-08) -----------------


def test_no_show_at_fifteen_minutes_frees_the_seat_and_records_one_violation(
    api, client, clock, owner
):
    booking = booked(api)
    clock.set(at(3, 9, 14))
    assert sweep(client)["no_shows"] == 0
    clock.set(at(3, 9, 15))
    assert sweep(client)["no_shows"] == 1
    listed = client.get(f"/api/v1/bookings/{booking['id']}", headers=user("student")).json()
    assert listed["status"] == "no_show"
    assert instant(listed["ended_at"]) == at(3, 9, 15)
    assert [v["booking_id"] for v in violations(owner)] == [booking["id"]]
    assert outbox(owner, "booking_no_show") == [booking["id"]]
    assert api.availability("student2", ROOM, at(3, 9, 30), at(3, 10, 30))[SEAT]["reservable"]
    # Retries and restarts change nothing.
    clock.set(at(3, 9, 30))
    assert sweep(client)["no_shows"] == 0
    assert len(violations(owner)) == 1 and len(outbox(owner, "booking_no_show")) == 1
    late = check_in(client, booking["id"], code(client), expect=409)
    assert error_code(late) == "INVALID_STATE"
    cancel = client.post(f"/api/v1/bookings/{booking['id']}/cancel", headers=user("student"))
    assert cancel.status_code == 409


def test_a_missed_sweep_is_processed_late_with_the_original_time(api, client, clock):
    booking = booked(api)
    clock.set(at(3, 13))  # the service was down at 09:15
    assert sweep(client)["no_shows"] == 1
    listed = client.get(f"/api/v1/bookings/{booking['id']}", headers=user("student")).json()
    assert listed["status"] == "no_show"
    assert instant(listed["ended_at"]) == at(3, 9, 15)


def test_checked_in_users_avoid_no_show_and_complete_at_the_end(api, client, clock, owner):
    booking = booked(api)
    clock.set(at(3, 9, 14))
    check_in(client, booking["id"], code(client), expect=200)
    clock.set(at(3, 9, 15))
    assert sweep(client)["no_shows"] == 0
    clock.set(at(3, 10, 59))
    assert sweep(client)["completed"] == 0
    clock.set(at(3, 11))
    assert sweep(client)["completed"] == 1
    listed = client.get(f"/api/v1/bookings/{booking['id']}", headers=user("student")).json()
    assert listed["status"] == "completed"
    assert instant(listed["ended_at"]) == at(3, 11)
    assert violations(owner) == []


def test_sweep_endpoint_is_for_administrators_only(client):
    response = client.post("/api/v1/maintenance/sweep", headers=user("student"))
    assert response.status_code == 403 and error_code(response) == "PERMISSION_DENIED"


def test_startup_sweep_and_notification_worker_process_an_overdue_booking(
    api, owner, settings, clock, d
):
    booking = booked(api)
    clock.set(at(3, 13))  # M1 was down at 09:15
    configured = settings.model_copy(update={"sweep_seconds": 3600, "notification_poll_seconds": 1})

    def handle(request):
        if request.url.path != "/api/v1/internal/notifications":
            return d.handle(request)
        event = json.loads(request.content)
        assert event["template"] == "booking_no_show"
        assert event["subject_id"] == booking["id"]
        return httpx.Response(
            201, json={"source": "m1", "event_id": event["event_id"], "state": "queued"}
        )

    def delivered():
        with owner.connect() as connection:
            return connection.execute(
                text("""SELECT delivered_at FROM m1.notification_outbox
                        WHERE booking_id = :booking AND kind = 'booking_no_show'"""),
                {"booking": booking["id"]},
            ).scalar_one_or_none()

    with (
        httpx.Client(transport=httpx.MockTransport(handle)) as http,
        TestClient(create_app(settings=configured, clock=clock, http=http)),
    ):
        deadline = time.monotonic() + 8
        while delivered() is None and time.monotonic() < deadline:
            time.sleep(0.05)

    assert status_of(owner, booking["id"]) == "no_show"
    assert delivered() == clock()


def test_attendance_never_changes_a_classroom_hold(api, client, clock):
    """M2's question on EIE-72: no-shows and completions leave an M2_APPROVAL hold as it was."""
    no_show = booked(api)
    stays = booked(api, seat=OTHER_SEAT, who="student2")
    body = {
        "room_id": ROOM,
        "starts_at": at(3, 11).isoformat(),
        "ends_at": at(3, 13).isoformat(),
        "on_booking_conflict": "reject",
    }
    api.restrict("M2_APPROVAL", "app-0060", body, 201)
    path = "/api/v1/restrictions/M2_APPROVAL/app-0060"

    def hold():
        response = client.get(path, headers=service("M2_APPROVAL"))
        assert response.status_code == 200, response.text
        return response.json()

    before = hold()
    clock.set(at(3, 9, 5))
    check_in(client, stays["id"], code(client), who="student2", expect=200)
    clock.set(at(3, 9, 15))
    assert sweep(client)["no_shows"] == 1
    clock.set(at(3, 11))
    assert sweep(client)["completed"] == 1
    assert hold() == before and before["status"] == "active"
    seats = api.availability("admin", ROOM, at(3, 11, 30), at(3, 12))
    reason = {"source": "M2_APPROVAL", "record_id": "app-0060"}
    assert all(reason in seat["reasons"] for seat in seats.values())
    assert status_of_api(client, no_show["id"]) == "no_show"


def status_of(owner, booking_id):
    with owner.connect() as conn:
        return conn.execute(
            text("SELECT status FROM m1.bookings WHERE id = :id"), {"id": booking_id}
        ).scalar_one()


def status_of_api(client, booking_id):
    return client.get(f"/api/v1/bookings/{booking_id}", headers=user("student")).json()["status"]


# ---- PR 19 review (Herman, 9 Dec) ----------------------------------------------------------


def test_five_wrong_codes_lock_check_in_for_that_booking(api, client, clock, owner):
    """Item 1: 25 minutes of scripted guessing must not get a student checked in."""
    booking = booked(api)
    other = booked(api, seat=OTHER_SEAT, who="student2")
    clock.set(at(3, 9, 5))
    right = code(client)
    wrong = f"{(int(right) + 1) % 10**6:06d}"
    for _ in range(5):
        assert error_code(check_in(client, booking["id"], wrong, expect=422)) == (
            "INVALID_CHECK_IN_CODE"
        )
    locked = check_in(client, booking["id"], right, expect=429)
    assert error_code(locked) == "CHECK_IN_LOCKED"
    assert status_of(owner, booking["id"]) == "upcoming"
    # Other bookings are unaffected.
    check_in(client, other["id"], right, who="student2", expect=200)


def test_wrong_codes_below_the_limit_do_not_block_the_right_one(api, client, clock):
    booking = booked(api)
    clock.set(at(3, 9, 5))
    right = code(client)
    for _ in range(4):
        check_in(client, booking["id"], "000000" if right != "000000" else "111111", expect=422)
    assert check_in(client, booking["id"], right, expect=200).json()["status"] == "checked_in"


def test_the_code_posted_before_midnight_still_works_just_after(api, client, clock, monkeypatch):
    """Nit: a check-in window that crosses 00:00 Shanghai time accepts the code posted when the
    window opened as well as the new day's code."""
    late = {"tuesday": [{"opens": "08:00", "closes": "23:59"}]}
    late["wednesday"] = [{"opens": "00:00", "closes": "02:00"}]
    monkeypatch.setitem(fakes.ROOMS[0], "opening_hours", fakes.HOURS | late)
    booking = booked(api, starts=at(4, 0), ends=at(4, 1))
    clock.set(at(3, 23, 55))
    posted = code(client)  # read off the room display before midnight
    clock.set(at(4, 0, 1))
    assert code(client) != posted
    check_in(client, booking["id"], posted, expect=200)


def test_an_overdue_booking_stops_counting_at_t15_before_any_sweep(api, client, clock, owner):
    """Item 3: from T+15 a missed booking frees its seat and is recorded as a no-show, even if
    the sweep has not run; a classroom approval then cannot erase that no-show."""
    missed = booked(api)
    later = booked(api, starts=at(3, 13), ends=at(3, 14), seat=OTHER_SEAT)  # at the limit (2)
    clock.set(at(3, 9, 15))
    assert api.availability("student2", ROOM, at(3, 9, 30), at(3, 10, 30))[SEAT]["reservable"]
    assert api.preview(ROOM, at(3, 9, 30), at(3, 11), source="M2_APPROVAL")["bookings"] == []
    # The student's limit no longer counts the missed booking.
    api.book("student", OTHER_SEAT, at(3, 15), at(3, 16), 201)
    # Another student takes the freed seat; M1 records the no-show first.
    api.book("student2", SEAT, at(3, 9, 30), at(3, 10, 30), 201)
    assert status_of(owner, missed["id"]) == "no_show"
    assert [v["booking_id"] for v in violations(owner)] == [missed["id"]]
    assert outbox(owner, "booking_no_show") == [missed["id"]]
    assert status_of(owner, later["id"]) == "upcoming"
    assert sweep(client)["no_shows"] == 0  # already settled; nothing is recorded twice


def test_a_cancelling_approval_records_the_no_show_instead_of_erasing_it(api, owner, clock):
    missed = booked(api)
    clock.set(at(3, 9, 16))
    token = api.preview(ROOM, at(3, 9, 30), at(3, 11), source="M2_APPROVAL")["conflict_token"]
    body = {
        "room_id": ROOM,
        "starts_at": at(3, 9, 30).isoformat(),
        "ends_at": at(3, 11).isoformat(),
        "on_booking_conflict": "cancel",
        "conflict_token": token,
    }
    result = api.restrict("M2_APPROVAL", "app-0061", body, 201).json()
    assert result["cancelled_bookings"] == []
    assert status_of(owner, missed["id"]) == "no_show"
    assert outbox(owner, "booking_cancelled_by_restriction") == []
    assert [v["booking_id"] for v in violations(owner)] == [missed["id"]]
