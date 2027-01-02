"""EIE-74: the approved Fudan working calendar snapshot gives the expected M2 deadlines."""

from datetime import date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest

from app.d_calendar import Snapshot
from app.deadlines import CalendarUnavailable, WorkingHoursDeadline

SHANGHAI = ZoneInfo("Asia/Shanghai")
FILE = Path(__file__).parents[2] / "deploy" / "working-calendar" / "fudan-2026-2027.json"
FIRST, LAST = date(2026, 12, 1), date(2027, 6, 26)


def snapshot():
    return Snapshot.model_validate_json(FILE.read_bytes())


def deadline(*entered):
    entry = datetime(*entered, tzinfo=SHANGHAI)
    return WorkingHoursDeadline(24, snapshot(), SHANGHAI).deadline_for_stage(entry)


def at(*parts):
    return datetime(*parts, tzinfo=SHANGHAI)


def test_every_covered_date_is_present_and_nothing_outside_the_range():
    days = snapshot().days
    expected = {FIRST + timedelta(n) for n in range((LAST - FIRST).days + 1)}
    assert set(days) == expected
    assert snapshot().revision


def test_a_working_day_runs_until_the_next_midnight():
    assert [(i.starts_at, i.ends_at) for i in snapshot().days[date(2026, 12, 22)]] == [
        (at(2026, 12, 22, 0), at(2026, 12, 23, 0)),
    ]


def test_elapsed_time_pauses_only_on_closed_days():
    assert deadline(2026, 12, 22, 9) == at(2026, 12, 23, 9)
    assert deadline(2026, 12, 18, 15) == at(2026, 12, 21, 15)
    assert deadline(2026, 12, 19, 15) == at(2026, 12, 22, 0)


def test_weekday_holiday_is_closed():
    # Dragon Boat Festival, Wed 9 June 2027 (State Council notice 国办发明电〔2026〕10号).
    assert snapshot().days[date(2027, 6, 9)] == []
    assert deadline(2027, 6, 8, 8) == at(2027, 6, 10, 8)


def test_make_up_workday_is_open():
    # Sat 8 May 2027 is a working day after the Labour Day holiday.
    assert snapshot().days[date(2027, 5, 8)] != []
    assert deadline(2027, 5, 7, 8) == at(2027, 5, 8, 8)


def test_winter_break_is_closed_including_its_make_up_day():
    # Team decision: winter break 10 Jan - 13 Feb 2027 is closed, so Sun 31 Jan is too.
    for day in (date(2027, 1, 10), date(2027, 1, 31), date(2027, 2, 13)):
        assert snapshot().days[day] == []
    # Fri 8 Jan gives 16 h; work resumes Sun 14 Feb (term start and make-up day).
    assert deadline(2027, 1, 8, 8) == at(2027, 2, 14, 8)
    assert deadline(2027, 2, 14, 15) == at(2027, 2, 15, 15)


def test_new_year_holiday_is_closed():
    assert snapshot().days[date(2027, 1, 1)] == []


@pytest.mark.parametrize("entered", [(2027, 6, 25, 8), (2026, 11, 30, 9)])
def test_dates_outside_the_snapshot_fail_closed(entered):
    with pytest.raises(CalendarUnavailable):
        deadline(*entered)
