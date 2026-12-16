"""Deadline calculators. An authoritative working calendar is not configured by default."""

from dataclasses import dataclass
from datetime import date, datetime, timedelta, tzinfo
from typing import Protocol, Sequence


class CalendarUnavailable(RuntimeError):
    """The approved calendar cannot provide a complete deadline calculation."""


class DeadlineCalculator(Protocol):
    def deadline_for_stage(self, entered_at: datetime) -> datetime: ...


@dataclass(frozen=True)
class ElapsedHoursDeadline:
    hours: int = 24

    def deadline_for_stage(self, entered_at: datetime) -> datetime:
        if self.hours <= 0 or entered_at.utcoffset() is None:
            raise ValueError("A positive duration and timezone-aware stage entry are required.")
        return entered_at + timedelta(hours=self.hours)


@dataclass(frozen=True)
class WorkingInterval:
    starts_at: datetime
    ends_at: datetime


class WorkingCalendar(Protocol):
    def intervals_for(self, day: date) -> Sequence[WorkingInterval] | None:
        """Return authoritative working intervals; [] means closed, None means unavailable."""


@dataclass(frozen=True)
class WorkingHoursDeadline:
    hours: int
    calendar: WorkingCalendar
    zone: tzinfo

    def deadline_for_stage(self, entered_at: datetime) -> datetime:
        if self.hours <= 0 or entered_at.utcoffset() is None:
            raise ValueError("A positive duration and timezone-aware stage entry are required.")
        remaining = timedelta(hours=self.hours)
        day = entered_at.astimezone(self.zone).date()
        for _ in range(3660):
            try:
                intervals = self.calendar.intervals_for(day)
            except Exception as error:
                raise CalendarUnavailable("Working calendar could not be checked.") from error
            if intervals is None:
                raise CalendarUnavailable("Working calendar has no data for this day.")
            previous_end = None
            for interval in sorted(intervals, key=lambda item: item.starts_at):
                start, end = interval.starts_at, interval.ends_at
                if (
                    start.utcoffset() is None
                    or end.utcoffset() is None
                    or start.astimezone(self.zone).date() != day
                    or end <= start
                    or (previous_end is not None and start < previous_end)
                ):
                    raise CalendarUnavailable("Working calendar returned an invalid interval.")
                previous_end = end
                cursor = max(start, entered_at)
                if cursor >= end:
                    continue
                available = end - cursor
                if available >= remaining:
                    return cursor + remaining
                remaining -= available
            day += timedelta(days=1)
        raise CalendarUnavailable("Working calendar did not cover the requested duration.")


# Development-only fallback; production working-hour deadlines need an approved D provider.
DEVELOPMENT_STAGE_DEADLINE: DeadlineCalculator = ElapsedHoursDeadline()
