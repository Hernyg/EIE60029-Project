"""480-minute rolling allowance (EIE-75; M1-R12, examples A1-A6 in
Notes/requirements/m1-seat-booking.md).

As in A1-A6: D = Tuesday 3 November 2026, Asia/Shanghai, rooms open 07:00-23:00 every day.
History is built through the public API with a controllable clock: book, check in, then let the
sweep complete the booking. Charged time is observed through what M1 accepts or refuses, and
through the refused window's `minutes_in_window`.
"""

from datetime import datetime, timedelta

import fakes
import pytest
from conftest import at, error_code, user
from sqlalchemy import text
from test_concurrency import ROUNDS, codes, race, request, who

ROOM, OTHER_ROOM = "room-demo-101", "room-demo-201"
SEAT, SEAT_B, SEAT_C = "seat-demo-101-01", "seat-demo-101-02", "seat-demo-101-03"
ELSEWHERE, ELSEWHERE_B = "seat-demo-201-01", "seat-demo-201-02"
DAYS = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]


@pytest.fixture(autouse=True)
def open_07_to_23(monkeypatch):
    hours = {day: [{"opens": "07:00", "closes": "23:00"}] for day in DAYS}
    for room in fakes.ROOMS:
        monkeypatch.setitem(room, "opening_hours", hours)


def instant(value):
    return datetime.fromisoformat(value)


def book(api, starts, ends, seat=SEAT, who="student", expect=201):
    response = api.book(who, seat, starts, ends, expect)
    return response.json()


def refused(api, starts, ends, seat=SEAT, who="student"):
    """The booking is refused for allowance; returns the reported window's details."""
    response = api.book(who, seat, starts, ends, 409)
    assert error_code(response) == "ALLOWANCE_EXCEEDED", response.text
    details = response.json()["error"]["details"]
    assert details["limit_minutes"] == 480
    return details


def check_in(client, booking, who="student"):
    room = booking["room_id"]
    code = client.get(f"/api/v1/rooms/{room}/check-in-code", headers=user("admin")).json()["code"]
    response = client.post(
        f"/api/v1/bookings/{booking['id']}/check-in", headers=user(who), json={"code": code}
    )
    assert response.status_code == 200, response.text


def checkout(client, booking, who="student"):
    response = client.post(f"/api/v1/bookings/{booking['id']}/checkout", headers=user(who))
    assert response.status_code == 200, response.text
    return response.json()


def sweep(client):
    response = client.post("/api/v1/maintenance/sweep", headers=user("admin"))
    assert response.status_code == 200, response.text


def completed(api, client, clock, starts, ends, seat=SEAT):
    """Book now, check in at the start and let the sweep complete it at the end."""
    booking = book(api, starts, ends, seat)
    clock.set(starts)
    check_in(client, booking)
    clock.set(ends)
    sweep(client)
    return booking


# ---- A1: future bookings and active slots ---------------------------------------------------


def test_a1_two_four_hour_bookings_then_the_active_limit(api, clock):
    book(api, at(3, 8), at(3, 12))
    book(api, at(3, 13), at(3, 17), seat=SEAT_B)
    response = api.book("student", SEAT_C, at(4, 9), at(4, 10), 409)
    assert error_code(response) == "ACTIVE_BOOKING_LIMIT"


# ---- A2: future windows and boundaries ------------------------------------------------------


@pytest.fixture
def a2(api, client, clock):
    completed(api, client, clock, at(3, 10), at(3, 14))
    completed(api, client, clock, at(3, 15), at(3, 19))
    clock.set(at(3, 20))


def test_a2_a_later_booking_is_checked_against_the_windows_around_it(api, a2):
    details = refused(api, at(4, 9), at(4, 10))
    assert instant(details["window_starts_at"]) == at(3, 10)
    assert details["minutes_in_window"] == 540


def test_a2_a_quarter_hour_overlap_is_counted_to_the_minute(api, a2):
    details = refused(api, at(4, 9, 45), at(4, 10, 45))
    assert instant(details["window_starts_at"]) == at(3, 10)
    assert details["minutes_in_window"] == 495


def test_a2_exactly_480_is_allowed_and_old_hours_age_out(api, a2):
    book(api, at(4, 10), at(4, 11))
    book(api, at(5, 9), at(5, 13), seat=SEAT_B)


# ---- A3: early checkout -------------------------------------------------------------------


@pytest.fixture
def a3(api, client, clock):
    first = book(api, at(3, 8), at(3, 12))
    book(api, at(3, 13), at(3, 17), seat=SEAT_B)
    assert error_code(api.book("student", SEAT_C, at(3, 18), at(3, 19), 409)) == (
        "ACTIVE_BOOKING_LIMIT"
    )
    clock.set(at(3, 8))
    check_in(client, first)
    return first


def test_a3_early_checkout_returns_the_unused_time(api, client, clock, a3):
    clock.set(at(3, 10))
    ended = checkout(client, a3)
    # A repeated checkout returns the same result and refunds nothing more.
    clock.set(at(3, 10, 30))
    assert checkout(client, a3) == ended
    assert refused(api, at(3, 18), at(3, 21), seat=SEAT_C)["minutes_in_window"] == 540
    book(api, at(3, 18), at(3, 20), seat=SEAT_C)  # exactly 480


def test_a3_returned_time_is_not_more_than_was_unused(api, client, clock, a3):
    clock.set(at(3, 10))
    checkout(client, a3)
    assert refused(api, at(3, 18), at(3, 21), seat=SEAT_C)["minutes_in_window"] == 540


def test_a3_checkout_mid_minute_is_charged_to_the_next_minute(api, client, clock, a3):
    clock.set(at(3, 10, 7) + timedelta(seconds=20))
    checkout(client, a3)
    assert refused(api, at(3, 18), at(3, 20), seat=SEAT_C)["minutes_in_window"] == 488
    book(api, at(3, 18), at(3, 19), seat=SEAT_C)


# ---- A4: completed hours ageing -----------------------------------------------------------


@pytest.fixture
def a4(api, client, clock):
    completed(api, client, clock, at(3, 8), at(3, 12))
    completed(api, client, clock, at(3, 12), at(3, 16), seat=SEAT_B)
    clock.set(at(3, 16))


def test_a4_no_allowance_returns_when_a_booking_ends(api, a4):
    details = refused(api, at(3, 16), at(3, 17))
    assert instant(details["window_starts_at"]) == at(2, 17)
    assert details["minutes_in_window"] == 540


def test_a4_hours_count_for_exactly_24_hours(api, a4):
    assert refused(api, at(4, 7, 45), at(4, 8, 45))["minutes_in_window"] == 495


@pytest.mark.parametrize("starts,ends", [((4, 8), (4, 9)), ((4, 8), (4, 12)), ((4, 9), (4, 10))])
def test_a4_the_next_day_from_08_00_is_allowed(api, a4, starts, ends):
    book(api, at(*starts), at(*ends))


# ---- A5: concurrent requests --------------------------------------------------------------


@pytest.mark.parametrize("round_", range(ROUNDS))
def test_a5_two_requests_cannot_together_exceed_the_allowance(app, api, client, clock, round_):
    completed(api, client, clock, at(3, 8), at(3, 12))
    clock.set(at(3, 12, 30))
    bookings = app.state.bookings
    s = who(bookings, "student")
    results = race(
        lambda: bookings.create(s, request(SEAT, at(3, 13), at(3, 17))),
        lambda: bookings.create(s, request(SEAT_B, at(3, 18), at(3, 22))),
    )
    assert codes(results) == ["201", "ALLOWANCE_EXCEEDED"]
    assert [r.details["minutes_in_window"] for r in results if not isinstance(r, tuple)] == [720]


# ---- A6: cancellations and no-shows -------------------------------------------------------


@pytest.fixture
def held(api):
    return book(api, at(3, 14), at(3, 16))


def violations(owner):
    with owner.connect() as conn:
        return conn.execute(text("SELECT booking_id FROM m1.violations")).scalars().all()


def test_a6_cancelling_before_the_start_charges_nothing(api, client, clock, held):
    clock.set(at(3, 12))
    cancel = client.post(f"/api/v1/bookings/{held['id']}/cancel", headers=user("student"))
    assert cancel.status_code == 200, cancel.text
    book(api, at(3, 12, 30), at(3, 16, 30))
    book(api, at(3, 17), at(3, 21), seat=SEAT_B)  # 480 minutes in total


def test_a6_cancelling_after_the_start_charges_the_minutes_used(api, client, clock, owner, held):
    clock.set(at(3, 14, 5))
    cancel = client.post(f"/api/v1/bookings/{held['id']}/cancel", headers=user("student"))
    assert cancel.status_code == 200, cancel.text
    book(api, at(3, 14, 15), at(3, 18, 15), seat=SEAT_B)
    assert refused(api, at(3, 19), at(3, 23), seat=SEAT_C)["minutes_in_window"] == 485
    assert violations(owner) == []


def test_a6_a_no_show_charges_fifteen_minutes_even_before_the_sweep(api, clock, owner, held):
    clock.set(at(3, 14, 15))  # T+15, no sweep has run; the next bookings are in another room
    book(api, at(3, 14, 30), at(3, 18, 30), seat=ELSEWHERE)
    assert refused(api, at(3, 18, 30), at(3, 22, 30), seat=ELSEWHERE_B)["minutes_in_window"] == 495


def test_a6_a_repair_cancellation_charges_nothing(api, clock, owner, held):
    clock.set(at(3, 13))
    token = api.preview(ROOM, at(3, 13))["conflict_token"]
    body = {
        "room_id": ROOM,
        "starts_at": at(3, 13).isoformat(),
        "ends_at": None,
        "on_booking_conflict": "cancel",
        "checked_in_occupants": "remain",
        "conflict_token": token,
        "reason": "Ticket rp-0100: broken window",
    }
    api.restrict("M3_REPAIR", "rp-0100", body, 201)
    book(api, at(3, 13, 15), at(3, 17, 15), seat=ELSEWHERE)
    book(api, at(3, 17, 15), at(3, 21, 15), seat=ELSEWHERE_B)  # 480 minutes in total
    assert violations(owner) == []


def test_a_restriction_ending_a_checked_in_booking_charges_like_a_checkout(
    api, client, clock, held
):
    clock.set(at(3, 14))
    check_in(client, held)
    clock.set(at(3, 15) + timedelta(seconds=30))
    token = api.preview(ROOM, at(3, 15))["conflict_token"]
    body = {
        "room_id": ROOM,
        "starts_at": at(3, 15).isoformat(),
        "ends_at": None,
        "on_booking_conflict": "cancel",
        "checked_in_occupants": "end",
        "conflict_token": token,
        "reason": "Ticket rp-0101: power cut",
    }
    api.restrict("M3_REPAIR", "rp-0101", body, 201)
    book(api, at(3, 15, 15), at(3, 19, 15), seat=ELSEWHERE)  # charged 14:00-15:01 = 61
    assert refused(api, at(3, 19, 15), at(3, 22, 15), seat=ELSEWHERE_B)["minutes_in_window"] == 481


def test_other_students_have_their_own_allowance(api, a2):
    book(api, at(4, 9), at(4, 10), who="student2")


def test_the_allowance_is_checked_before_the_seat(api, client, clock, a4):
    """Check order (M1-R12): ... ACTIVE_BOOKING_LIMIT -> ALLOWANCE_EXCEEDED -> seat. The other
    half, the active limit first, is A3's opening request (it breaks both rules)."""
    book(api, at(3, 16), at(3, 17), who="student2")  # SEAT is taken
    response = api.book("student", SEAT, at(3, 16), at(3, 17), 409)
    assert error_code(response) == "ALLOWANCE_EXCEEDED"


# ---- what a student sees of their allowance (EIE-76, P-13) --------------------------------


def allowance(client, who="student"):
    response = client.get("/api/v1/me/standing", headers=user(who))
    assert response.status_code == 200, response.text
    return response.json()["allowance"]


def test_standing_shows_time_used_and_time_booked_ahead(api, client, clock, a3):
    clock.set(at(3, 9))  # checked in 08:00-12:00, and 13:00-17:00 booked
    assert allowance(client) == {
        "used_minutes": 60,
        "upcoming_minutes": 180 + 240,
        "busiest_minutes": 240 + 240,  # one 24 hours from 08:00 holds both
        "limit_minutes": 480,
        "window_hours": 24,
    }
    clock.set(at(3, 10))
    checkout(client, a3)  # the unused 10:00-12:00 is returned
    assert allowance(client)["used_minutes"] == 120
    assert allowance(client)["upcoming_minutes"] == 240


def test_standing_counts_only_the_last_24_hours(client, clock, a4):
    clock.set(at(4, 9))  # 08:00-16:00 yesterday was used; 09:00-16:00 is within 24 hours
    assert allowance(client)["used_minutes"] == 420
    assert allowance(client)["upcoming_minutes"] == 0
    clock.set(at(4, 16))
    assert allowance(client)["used_minutes"] == 0


def test_standing_shows_only_the_students_own_allowance(client, a4):
    assert allowance(client, "student2")["used_minutes"] == 0


def test_standing_reports_the_busiest_24_hours_not_the_sum_of_bookings(api, client):
    """EIE-76 review: the limit is per rolling 24 hours, so two 4-hour bookings a day apart
    total 8 hours but never share a 24-hour window with more than 4 hours of seat time."""
    book(api, at(3, 13), at(3, 17))
    book(api, at(4, 13), at(4, 17), seat=SEAT_B)
    standing = allowance(client)
    assert standing["upcoming_minutes"] == 480
    assert standing["busiest_minutes"] == 240
    book(api, at(4, 9), at(4, 12), seat=SEAT_C, who="student2")  # unrelated student
    assert allowance(client)["busiest_minutes"] == 240


def test_standing_busiest_is_zero_with_no_charged_time(client):
    assert allowance(client)["busiest_minutes"] == 0
