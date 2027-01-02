"""Revisioned working intervals supplied by the campus calendar operator."""

from datetime import date, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, ValidationError, model_validator

SHANGHAI = ZoneInfo("Asia/Shanghai")


class WorkingInterval(BaseModel):
    model_config = ConfigDict(extra="forbid")
    starts_at: AwareDatetime
    ends_at: AwareDatetime


class WorkingCalendar(BaseModel):
    model_config = ConfigDict(extra="forbid")
    revision: str = Field(min_length=1, max_length=128)
    days: dict[date, list[WorkingInterval]] = Field(min_length=1, max_length=3660)

    @model_validator(mode="after")
    def validate_days(self):
        for day, intervals in self.days.items():
            previous_end = None
            for interval in sorted(intervals, key=lambda item: item.starts_at):
                start = interval.starts_at.astimezone(SHANGHAI)
                end = interval.ends_at.astimezone(SHANGHAI)
                end_on_following_midnight = end.date() == day + timedelta(days=1) and not any(
                    (end.hour, end.minute, end.second, end.microsecond)
                )
                if (
                    start.date() != day
                    or (end.date() != day and not end_on_following_midnight)
                    or end <= start
                    or (previous_end is not None and start < previous_end)
                ):
                    raise ValueError("Invalid calendar interval")
                previous_end = end
        return self


def read_calendar(path: Path | None) -> WorkingCalendar | None:
    if path is None:
        return None
    try:
        return WorkingCalendar.model_validate_json(path.read_bytes())
    except (OSError, ValidationError):
        return None
