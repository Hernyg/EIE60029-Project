"""Boundary checks for the pure booking rules (M1-R01, M1-R02, P-01, P-03, P-10)."""

from datetime import timedelta

import pytest
from conftest import at
from fakes import HOURS

from app import rules

TZ = "Asia/Shanghai"


@pytest.mark.parametrize(
    ("hours", "minutes", "expected"),
    [
        (1, 0, None),
        (4, 0, None),
        (0, 45, "INVALID_DURATION"),
        (1, 30, "INVALID_DURATION"),
        (5, 0, "INVALID_DURATION"),
        (0, 0, "INVALID_DURATION"),
    ],
)
def test_duration_is_one_to_four_whole_hours(hours, minutes, expected):
    start = at(3, 10)
    assert (
        rules.duration_error(start, start + timedelta(hours=hours, minutes=minutes), 4) == expected
    )


@pytest.mark.parametrize(
    ("minute", "expected"),
    [
        (0, None),
        (15, None),
        (30, None),
        (45, None),
        (10, "INVALID_START_TIME"),
        (59, "INVALID_START_TIME"),
    ],
)
def test_start_on_quarter_hours(minute, expected):
    assert rules.start_error(at(3, 14, minute), TZ) == expected


def test_start_with_seconds_is_rejected():
    assert rules.start_error(at(3, 14).replace(second=1), TZ) == "INVALID_START_TIME"


def test_quarter_hours_are_judged_in_local_time():
    # 14:45 Shanghai expressed in UTC is still a valid start.
    assert rules.start_error(at(3, 14, 45).astimezone(tz=None), TZ) is None


def test_booking_window_boundaries():
    now = at(3, 8)
    assert rules.window_error(now, now, 72) is None
    assert rules.window_error(now + timedelta(hours=72), now, 72) is None
    assert (
        rules.window_error(now + timedelta(hours=72, minutes=15), now, 72)
        == "OUTSIDE_BOOKING_WINDOW"
    )
    assert rules.window_error(now - timedelta(minutes=15), now, 72) == "OUTSIDE_BOOKING_WINDOW"


def test_opening_hours_use_half_open_interval():
    assert rules.opening_error(at(3, 8), at(3, 12), HOURS, TZ) is None
    assert rules.opening_error(at(3, 18), at(3, 22), HOURS, TZ) is None  # ends exactly at closing
    assert rules.opening_error(at(3, 19), at(3, 23), HOURS, TZ) == "OUTSIDE_OPENING_HOURS"
    assert rules.opening_error(at(3, 7), at(3, 9), HOURS, TZ) == "OUTSIDE_OPENING_HOURS"


def test_closed_day_and_cross_midnight_are_rejected():
    assert rules.opening_error(at(7, 10), at(7, 11), HOURS, TZ) == "OUTSIDE_OPENING_HOURS"  # Sat
    all_day = {day: [{"opens": "00:00", "closes": "23:59"}] for day in rules.WEEKDAYS}
    assert rules.opening_error(at(3, 23), at(4, 1), all_day, TZ) == "OUTSIDE_OPENING_HOURS"


def test_department_eligibility():
    department_room = {"ownership": "department", "department_id": "department-a"}
    university_room = {"ownership": "university", "department_id": None}
    assert rules.eligibility_error({"department_id": "department-a"}, department_room) is None
    assert (
        rules.eligibility_error({"department_id": "department-b"}, department_room)
        == "DEPARTMENT_NOT_ALLOWED"
    )
    assert rules.eligibility_error({"department_id": None}, department_room) == "DEPARTMENT_UNKNOWN"
    assert rules.eligibility_error({"department_id": None}, university_room) is None


def test_half_open_overlap():
    assert not rules.overlaps(at(3, 8), at(3, 12), at(3, 12), at(3, 16))
    assert rules.overlaps(at(3, 8), at(3, 12), at(3, 11), at(3, 13))
    assert rules.overlaps(at(3, 8), at(3, 12), at(3, 10), None)  # open-ended restriction
