"""Pure booking rules (M1-R01, M1-R02, P-01, P-03). No database or network access.

Each check returns an error code string, or None when the request passes. Intervals are
half-open [starts_at, ends_at). Schedules are local wall-clock times in the room's time zone.
"""

from datetime import timedelta
from zoneinfo import ZoneInfo

WEEKDAYS = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]
START_MINUTES = (0, 15, 30, 45)


def duration_error(starts_at, ends_at, max_hours):
    """M1-R02: 1..max_hours whole hours."""
    length = ends_at - starts_at
    hours, remainder = divmod(length, timedelta(hours=1))
    if remainder or hours < 1 or hours > max_hours:
        return "INVALID_DURATION"
    return None


def start_error(starts_at, time_zone):
    """M1-R02: starts on a quarter hour (:00, :15, :30, :45) with no seconds."""
    local = starts_at.astimezone(ZoneInfo(time_zone))
    if local.minute not in START_MINUTES or local.second or local.microsecond:
        return "INVALID_START_TIME"
    return None


def window_error(starts_at, now, window_hours):
    """P-01: start is not in the past and at most window_hours after the request."""
    if starts_at < now or starts_at > now + timedelta(hours=window_hours):
        return "OUTSIDE_BOOKING_WINDOW"
    return None


def _minutes(value):
    hours, minutes = value.split(":")
    return int(hours) * 60 + int(minutes)


def opening_error(starts_at, ends_at, opening_hours, time_zone):
    """P-03: the whole booking fits in one opening interval of one local day."""
    zone = ZoneInfo(time_zone)
    start, end = starts_at.astimezone(zone), ends_at.astimezone(zone)
    if start.date() != end.date() and not (
        end.date() == start.date() + timedelta(days=1) and end.hour == 0 and end.minute == 0
    ):
        return "OUTSIDE_OPENING_HOURS"
    begin = start.hour * 60 + start.minute
    finish = begin + int((ends_at - starts_at).total_seconds() // 60)
    for interval in opening_hours.get(WEEKDAYS[start.weekday()], []):
        if _minutes(interval["opens"]) <= begin and finish <= _minutes(interval["closes"]):
            return None
    return "OUTSIDE_OPENING_HOURS"


def eligibility_error(user, room):
    """M1-R01 / P-10: department rooms admit only their department; unknown department fails."""
    if room.get("ownership") != "department":
        return None
    if not user.get("department_id"):
        return "DEPARTMENT_UNKNOWN"
    if user["department_id"] != room.get("department_id"):
        return "DEPARTMENT_NOT_ALLOWED"
    return None


def overlaps(a_start, a_end, b_start, b_end):
    """Half-open overlap. A None end means open-ended (until released)."""
    return (b_end is None or a_start < b_end) and (a_end is None or b_start < a_end)


# ---- M1-R12 allowance ----------------------------------------------------------------------


def round_up_to_minute(moment):
    whole = moment.replace(second=0, microsecond=0)
    return whole if whole == moment else whole + timedelta(minutes=1)


def charged_interval(booking, now, grace):
    """The part of a booking charged to the student's allowance (M1-R12 table), or None.

    `grace` is the no-show time (T+15). An `upcoming` booking past T+15 is a no-show even if
    the sweep has not recorded it yet, so only its first 15 minutes count.
    """
    starts, ends, status = booking["starts_at"], booking["ends_at"], booking["status"]
    if status == "upcoming":
        return (starts, starts + grace) if starts + grace <= now else (starts, ends)
    if status == "checked_in":
        return starts, ends
    if status in ("completed", "no_show"):
        # Early checkout and restriction endings are charged up to the next whole minute.
        return starts, min(round_up_to_minute(booking["ended_at"]), ends)
    if status == "cancelled" and booking["cancel_reason"] == "user":
        # Before the start nothing is charged; after it, the minutes used (no violation).
        cancelled = booking["cancelled_at"]
        return (starts, min(round_up_to_minute(cancelled), ends)) if cancelled > starts else None
    return None  # cancelled by a restriction (or, later, by D administration): free


def busiest_window(intervals, starts_at, ends_at, span):
    """The earliest window [x, x + span) touching [starts_at, ends_at) with the most charged
    time, as (x, minutes). `intervals` must include the requested booking.

    Charged time in a sliding window changes slope only where a window edge meets an interval
    edge, so the maximum is reached at one of those breakpoints (M1-R12 implementation note).
    """
    edges = {starts_at, ends_at}
    for begin, end in intervals:
        edges.update((begin, end))
    candidates = {edge - offset for edge in edges for offset in (timedelta(0), span)}
    best = None
    for x in sorted(c for c in candidates if starts_at - span <= c < ends_at):
        seconds = sum(
            max((min(end, x + span) - max(begin, x)).total_seconds(), 0) for begin, end in intervals
        )
        minutes = int(seconds // 60)
        if best is None or minutes > best[1]:
            best = (x, minutes)
    return best
