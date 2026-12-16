"""Check-in, checkout and no-show handling (EIE-72; M1-R05, M1-R06, M1-R07, P-06, P-07, P-08).

Check-in and the no-show sweep both move a booking out of `upcoming` with a conditional UPDATE,
so for any booking exactly one of them wins, whatever the timing or how often the sweep runs.
Times stored are UTC; the room code's day boundary is local (settings.time_zone).
"""

import hashlib
import hmac
import json
from datetime import timedelta
from zoneinfo import ZoneInfo

from sqlalchemy import text

from app.errors import Error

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
    def check_in(self, user, booking_id, code):
        now = self.clock()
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
            expected, _ = self.room_code(booking["room_id"], now)
            if not hmac.compare_digest(str(code), expected):
                raise Error(422, "INVALID_CHECK_IN_CODE", "That room code is not valid today.")
            conn.execute(
                text("""UPDATE m1.bookings SET status = 'checked_in', checked_in_at = :now
                  WHERE id = :id AND status = 'upcoming'"""),
                {"now": now, "id": booking_id},
            )
            return self.bookings.fetch(conn, booking_id)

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
        with self.engine.begin() as conn:
            no_shows = (
                conn.execute(
                    text("""UPDATE m1.bookings
                      SET status = 'no_show', ended_at = starts_at + :grace
                      WHERE status = 'upcoming' AND starts_at + :grace <= :now
                      RETURNING id, user_id, starts_at"""),
                    {"grace": grace, "now": now},
                )
                .mappings()
                .all()
            )
            for booking in no_shows:
                at = booking["starts_at"] + grace
                conn.execute(
                    text("""INSERT INTO m1.violations (user_id, booking_id, kind, recorded_at)
                      VALUES (:user, :booking, 'no_show', :at)
                      ON CONFLICT (booking_id) DO NOTHING"""),
                    {"user": booking["user_id"], "booking": booking["id"], "at": at},
                )
                conn.execute(
                    text("""INSERT INTO m1.notification_outbox
                      (created_at, booking_id, recipient_user_id, kind, payload)
                      VALUES (:now, :booking, :user, 'booking_no_show', CAST(:payload AS jsonb))
                      ON CONFLICT (booking_id, kind) DO NOTHING"""),
                    {
                        "now": now,
                        "booking": booking["id"],
                        "user": booking["user_id"],
                        "payload": json.dumps({"no_show_at": at.isoformat()}),
                    },
                )
            completed = conn.execute(
                text("""UPDATE m1.bookings SET status = 'completed', ended_at = ends_at
                  WHERE status = 'checked_in' AND ends_at <= :now"""),
                {"now": now},
            ).rowcount
        # Separate transactions per mark (EIE-73): see app/bans.py for why.
        bans = self.bans.check_pending_marks()
        return {"no_shows": len(no_shows), "completed": completed, "bans": bans}
