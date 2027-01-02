from datetime import datetime

import httpx
import pytest

from app.d_calendar import DWorkingHoursDeadline
from app.deadlines import CalendarUnavailable


def intervals(day):
    return [
        {"starts_at": f"{day}T09:00:00+08:00", "ends_at": f"{day}T17:00:00+08:00"},
    ]


def calculator(response):
    def request(req):
        assert req.url.path == "/api/v1/approval-calendar"
        assert req.headers["X-Service-Token"] == "synthetic-calendar-token"
        return response

    return DWorkingHoursDeadline(
        httpx.Client(transport=httpx.MockTransport(request)),
        "http://d.test",
        "synthetic-calendar-token",
    )


def test_counts_working_hours_across_a_closed_day_and_a_makeup_day():
    days = {
        "2026-12-18": intervals("2026-12-18"),
        "2026-12-19": [],
        "2026-12-20": intervals("2026-12-20"),
        "2026-12-21": intervals("2026-12-21"),
        "2026-12-22": intervals("2026-12-22"),
    }
    deadline = calculator(httpx.Response(200, json={"revision": "test", "days": days}))
    result = deadline.deadline_for_stage(datetime.fromisoformat("2026-12-18T10:00:00+08:00"))
    assert result == datetime.fromisoformat("2026-12-22T10:00:00+08:00")


@pytest.mark.parametrize(
    "response",
    [
        httpx.Response(503),
        httpx.Response(200, json={"revision": "test", "days": {"2026-12-18": []}}),
        httpx.Response(
            200,
            json={
                "revision": "test",
                "days": {
                    "2026-12-18": [
                        {"starts_at": "2026-12-18T09:00:00", "ends_at": "2026-12-18T17:00:00"}
                    ]
                },
            },
        ),
    ],
)
def test_refuses_unavailable_incomplete_or_invalid_calendar(response):
    deadline = calculator(response)
    with pytest.raises(CalendarUnavailable):
        deadline.deadline_for_stage(datetime.fromisoformat("2026-12-18T10:00:00+08:00"))
