import json

import pytest
from fastapi.testclient import TestClient

from app.main import create_app
from app.settings import Settings

SECRET = "working-calendar-synthetic-token-1234"
PATH = "/api/v1/approval-calendar"


def settings(**kwargs):
    return Settings(
        csrf_secret="working-calendar-csrf-synthetic-678", m2_service_token=SECRET, **kwargs
    )


def test_calendar_distinguishes_closed_days_from_missing_dates_and_requires_service_token(tmp_path):
    calendar = tmp_path / "calendar.json"
    expected = {
        "revision": "synthetic-1",
        "days": {
            "2026-12-19": [],
            "2026-12-20": [
                {"starts_at": "2026-12-20T09:00:00+08:00", "ends_at": "2026-12-20T17:00:00+08:00"}
            ],
        },
    }
    calendar.write_text(json.dumps(expected), encoding="utf-8")
    with TestClient(create_app(settings(working_calendar_file=calendar))) as client:
        assert client.get(PATH).status_code == 401
        response = client.get(PATH, headers={"X-Service-Token": SECRET})
        assert response.status_code == 200
        assert response.json() == expected
        assert response.headers["Cache-Control"] == "no-store"


def test_unconfigured_calendar_reports_unavailability():
    with TestClient(create_app(settings())) as client:
        response = client.get(PATH, headers={"X-Service-Token": SECRET})
    assert response.status_code == 503
    assert response.json()["error"]["code"] == "WORKING_CALENDAR_UNAVAILABLE"


def test_required_calendar_prevents_startup_with_invalid_file(tmp_path):
    calendar = tmp_path / "invalid.json"
    calendar.write_text("{}", encoding="utf-8")
    with pytest.raises(ValueError, match="working calendar"):
        create_app(settings(working_calendar_required=True, working_calendar_file=calendar))
