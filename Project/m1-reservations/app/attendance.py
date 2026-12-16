"""Check-in, checkout and no-show handling (EIE-72; M1-R05, M1-R06, M1-R07, P-06, P-07, P-08).

Check-in and the no-show sweep both move a booking out of `upcoming` with a conditional UPDATE,
so for any booking exactly one of them wins, whatever the timing or how often the sweep runs.
Times stored are UTC; the room code's day boundary is local (settings.time_zone).
"""

import hashlib
import hmac
from datetime import timedelta
from zoneinfo import ZoneInfo

from sqlalchemy import text

from app.errors import Error
from app.store import LOCK_ROOM, lock, settle_no_shows

CODE_DIGITS = 6


def round_up_to_minute(moment):
    whole = moment.replace(second=0, microsecond=0)
    return whole if whole == moment else whole + timedelta(minutes=1)


class Attendance:
    def __init__(self, engine, settings, clock, bookings, bans):
        self.engine, self.settings, self.clock = engine, settings, clock
        self.bookings, self.bans = bookings, bans

    # ---- room code (M1-R05, P-07) ---------------------------------------------------------
    def room_code(self, room_id, moment):
        """Six digits per room per local day, derived from the secret; rotates at 00:00."""
        if not self.settings.check_in_secret:
            raise Error(503, "CHECK_IN_UNAVAILABLE", "Check-in is not configured.")
        day = moment.astimezone(ZoneInfo(self.settings.time_zone)).date().isoformat()
        digest = hmac.new(
            self.settings.check_in_secret.encode(), f"{room_id}|{day}".encode(), hashlib.sha256
        ).digest()
        number = int.from_bytes(digest[:8], "big") % 10**CODE_DIGITS
        return f"{number:0{CODE_DIGITS}d}", day

    def code_for_display(self, user, room_id):
        """For the room display: administrators only (the display owner is open under P-07)."""
        if "administrator" not in user["roles"]:
            raise Error(403, "PERMISSION_DENIED", "Only administrators can view room codes.")
        if not self.settings.check_in_secret:
            raise Error(503, "CHECK_IN_UNAVAILABLE", "Check-in is not configured.")
        if room_id not in self.bookings.rooms(user):
            raise Error(404, "ROOM_NOT_FOUND", "Room not found.")
        code, day = self.room_code(room_id, self.clock())
        return {"room_id": room_id, "date": day, "code": code}

    # ---- check-in -------------------------------------------------------------------------
    def code_matches(self, booking, code, now, opens):
        """The current day's code, or the one posted when the window opened: a window that
        crosses 00:00 local time accepts the code students read just before midnight."""
        valid = {self.room_code(booking["room_id"], moment)[0] for moment in (now, opens)}
        return any(hmac.compare_digest(str(code), expected) for expected in sorted(valid))

    def check_in(self, user, booking_id, code):
        now = self.clock()
        refused = None
        with self.engine.begin() as conn:
            booking = self.bookings.own(conn, user, booking_id, lock_row=True)
            if booking["status"] == "checked_in":
                return booking  # a retry returns the original attendance
            if booking["status"] != "upcoming":
                raise Error(
                    409, "INVALID_STATE", f"A {booking['status']} booking cannot be checked in."
                )
            opens = booking["starts_at"] - timedelta(minutes=self.settings.check_in_opens_minutes)
            closes = booking["starts_at"] + timedelta(minutes=self.settings.no_show_after_minutes)
            if now < opens:
                raise Error(
                    409,
                    "CHECK_IN_NOT_OPEN",
                    "Check-in has not opened yet.",
                    {"opens_at": opens.isoformat()},
                )
            if now >= closes:
                raise Error(409, "CHECK_IN_CLOSED", "Check-in has closed for this booking.")
            limit = self.settings.check_in_max_failures
            if booking["check_in_failures"] >= limit:
                raise Error(
                    429,
                    "CHECK_IN_LOCKED",
                    "Too many wrong room codes. Ask staff in the room for help.",
                )
            if self.code_matches(booking, code, now, opens):
                conn.execute(
                    text("""UPDATE m1.bookings SET status = 'checked_in', checked_in_at = :now
                      WHERE id = :id AND status = 'upcoming'"""),
                    {"now": now, "id": booking_id},
                )
                return self.bookings.fetch(conn, booking_id)
            # The failure is committed, then reported: guessing by script runs out quickly.
            failures = conn.execute(
                text("""UPDATE m1.bookings SET check_in_failures = check_in_failures + 1
                  WHERE id = :id RETURNING check_in_failures"""),
                {"id": booking_id},
            ).scalar_one()
            refused = Error(
                422,
                "INVALID_CHECK_IN_CODE",
                "That room code is not valid today.",
                {"attempts_left": max(limit - failures, 0)},
            )
        raise refused

    # ---- checkout (M1-R06) ----------------------------------------------------------------
    def checkout(self, user, booking_id):
        now = self.clock()
        with self.engine.begin() as conn:
            booking = self.bookings.own(conn, user, booking_id, lock_row=True)
            if booking["status"] == "completed":
                return booking  # a repeated checkout changes nothing
            if booking["status"] == "upcoming":
                raise Error(409, "NOT_CHECKED_IN", "Check in before checking out, or cancel.")
            if booking["status"] != "checked_in":
                raise Error(
                    409, "INVALID_STATE", f"A {booking['status']} booking cannot be checked out."
                )
            # Elapsed time stays charged, rounded up to the minute (M1-R12 early checkout).
            ended = min(round_up_to_minute(now), booking["ends_at"])
            conn.execute(
                text("""UPDATE m1.bookings SET status = 'completed', ended_at = :ended
                  WHERE id = :id AND status = 'checked_in'"""),
                {"ended": ended, "id": booking_id},
            )
            return self.bookings.fetch(conn, booking_id)

    # ---- sweep (M1-R06, M1-R07, P-08) -----------------------------------------------------
    def sweep(self):
        """Idempotent and restart-safe: works from stored state, never from timers.

        A missed run is caught up later with the original T+15 as the no-show time.
        """
        now = self.clock()
        grace = timedelta(minutes=self.settings.no_show_after_minutes)
        with self.engine.connect() as conn:
            rooms = (
                conn.execute(
                    text("""SELECT DISTINCT room_id FROM m1.bookings
                      WHERE status = 'upcoming' AND starts_at + :grace <= :now
                      ORDER BY room_id"""),
                    {"grace": grace, "now": now},
                )
                .scalars()
                .all()
            )
        no_shows = 0
        for room_id in rooms:
            # One short transaction per room, under the same room lock that booking and
            # restrictions take, so none of them can act on a stale view of a missed booking.
            with self.engine.begin() as conn:
                lock(conn, LOCK_ROOM, room_id)
                no_shows += settle_no_shows(conn, room_id, now, grace)
        with self.engine.begin() as conn:
            completed = conn.execute(
                text("""UPDATE m1.bookings SET status = 'completed', ended_at = ends_at
                  WHERE status = 'checked_in' AND ends_at <= :now"""),
                {"now": now},
            ).rowcount
        # Separate transactions per mark (EIE-73): see app/bans.py for why.
        bans = self.bans.check_pending_marks()
        return {"no_shows": no_shows, "completed": completed, "bans": bans}
