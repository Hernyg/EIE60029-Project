"""Calculate one M2 deadline from a consistent D calendar snapshot."""

from datetime import date, datetime
from zoneinfo import ZoneInfo

import httpx
from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, ValidationError

from app.deadlines import CalendarUnavailable, WorkingHoursDeadline, WorkingInterval

SHANGHAI = ZoneInfo("Asia/Shanghai")


class Interval(BaseModel):
    model_config = ConfigDict(extra="forbid")
    starts_at: AwareDatetime
    ends_at: AwareDatetime


class Snapshot(BaseModel):
    model_config = ConfigDict(extra="forbid")
    revision: str = Field(min_length=1, max_length=128)
    days: dict[date, list[Interval]] = Field(min_length=1, max_length=3660)

    def intervals_for(self, day: date):
        intervals = self.days.get(day)
        if intervals is None:
            return None
        return [WorkingInterval(interval.starts_at, interval.ends_at) for interval in intervals]


class DWorkingHoursDeadline:
    def __init__(self, client: httpx.Client, base_url: str, token: str):
        self.client = client
        self.url = f"{base_url.rstrip('/')}/api/v1/approval-calendar"
        self.token = token

    def deadline_for_stage(self, entered_at: datetime) -> datetime:
        try:
            response = self.client.get(self.url, headers={"X-Service-Token": self.token})
            response.raise_for_status()
            snapshot = Snapshot.model_validate_json(response.content)
        except (httpx.HTTPError, ValidationError) as error:
            raise CalendarUnavailable("D approval calendar is unavailable.") from error
        return WorkingHoursDeadline(24, snapshot, SHANGHAI).deadline_for_stage(entered_at)
