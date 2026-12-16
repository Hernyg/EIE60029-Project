from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

import pytest

from app.deadlines import (
    CalendarUnavailable,
    ElapsedHoursDeadline,
    WorkingHoursDeadline,
    WorkingInterval,
)

ZONE = ZoneInfo("Asia/Shanghai")


class ExplicitCalendar:
    def __init__(self, days):
        self.days = days

    def intervals_for(self, day):
        return self.days.get(day)


def interval(day, start, end):
    return WorkingInterval(
        datetime.combine(day, start, ZONE),
        datetime.combine(day, end, ZONE),
    )


def test_explicit_calendar_honors_closed_days_and_makeup_workday():
    friday = date(2027, 1, 8)
    saturday = friday + timedelta(days=1)
    calendar = ExplicitCalendar(
        {
            friday: [interval(friday, time(9), time(17))],
            saturday: [interval(saturday, time(9), time(12))],
        }
    )
    entered = datetime.combine(friday, time(16), ZONE)
    assert WorkingHoursDeadline(4, calendar, ZONE).deadline_for_stage(entered) == (
        datetime.combine(saturday, time(12), ZONE)
    )
    assert ElapsedHoursDeadline().deadline_for_stage(entered) == entered + timedelta(hours=24)


def test_missing_calendar_day_fails_instead_of_guessing_weekends_or_holidays():
    friday = date(2027, 1, 8)
    calendar = ExplicitCalendar({friday: [interval(friday, time(9), time(17))]})
    with pytest.raises(CalendarUnavailable):
        WorkingHoursDeadline(2, calendar, ZONE).deadline_for_stage(
            datetime.combine(friday, time(16), ZONE)
        )
