"""Seat search and booking for students and teachers (M1-R01, M1-R02, M1-R03 partial, P-09).

Check order follows M1-R12 in Notes/requirements/m1-seat-booking.md; checks not yet implemented
(bans, rolling 480-minute allowance) are listed in the module README as unfinished work.
"""

import hashlib
import json
import math
from datetime import UTC, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from app import rules
from app.clients import Forbidden, Unauthenticated, Unavailable
from app.errors import Error
from app.store import (
    LIVE,
    LOCK_ROOM,
    LOCK_USER,
    lock,
    overlapping_restrictions,
    settle_no_shows,
)

MAX_SEARCH_SPAN = timedelta(hours=24)


class Bookings:
    def __init__(self, engine, settings, clock, directory, bans):
        self.engine, self.settings, self.clock = engine, settings, clock
        self.directory, self.bans = directory, bans

    def grace(self):
        """No check-in by starts_at + grace makes a booking a no-show (M1-R07)."""
        return timedelta(minutes=self.settings.no_show_after_minutes)

    # ---- identity ------------------------------------------------------------------------
    def authenticate(self, authorization):
        if not authorization:
            raise Error(401, "UNAUTHENTICATED", "A valid session is required.")
        try:
            user = self.directory.whoami(authorization)
        except Unauthenticated:
            raise Error(401, "UNAUTHENTICATED", "A valid session is required.") from None
        except (Unavailable, Forbidden):
            raise Error(503, "IDENTITY_UNAVAILABLE", "Identity service unavailable.") from None
        if user["password_change_required"]:
            raise Error(403, "PASSWORD_CHANGE_REQUIRED", "Change your password before continuing.")
        user["authorization"] = authorization
        return user

    def rooms(self, user):
        try:
            return self.directory.rooms(user["authorization"])
        except Unauthenticated:
            raise Error(401, "UNAUTHENTICATED", "A valid session is required.") from None
        except Forbidden:
            raise Error(403, "PERMISSION_DENIED", "You cannot view the room catalogue.") from None
        except Unavailable:
            raise Error(503, "ROOM_CATALOGUE_UNAVAILABLE", "Room catalogue unavailable.") from None

    @staticmethod
    def holder_role(user):
        if "teacher" in user["roles"]:
            return "teacher"
        if "student" in user["roles"]:
            return "student"
        raise Error(403, "PERMISSION_DENIED", "Only students and teachers book seats.")

    # ---- search (M1-R01, contract section 2.5) --------------------------------------------
    def availability(self, user, room_id, starts_at, ends_at, outlet_type):
        if ends_at <= starts_at or ends_at - starts_at > MAX_SEARCH_SPAN:
            raise Error(422, "VALIDATION_ERROR", "Search a period of up to 24 hours.")
        rooms = self.rooms(user)
        if room_id is not None and room_id not in rooms:
            raise Error(404, "ROOM_NOT_FOUND", "Room not found.")
        wanted = [room_id] if room_id else sorted(rooms)
        seats = self.catalogue_seats(wanted, outlet_type)
        now = self.clock()
        with self.engine.connect() as conn:
            taken = set(
                conn.execute(
                    text(f"""SELECT seat_id FROM m1.bookings
                      WHERE room_id = ANY(:rooms) AND {LIVE} AND ends_at > :now
                        AND starts_at < :ends AND ends_at > :starts"""),
                    {
                        "rooms": wanted,
                        "now": now,
                        "grace": self.grace(),
                        "starts": starts_at,
                        "ends": ends_at,
                    },
                ).scalars()
            )
            blocked = {
                room: [
                    {"source": r["source_module"], "record_id": r["source_record_id"]}
                    for r in overlapping_restrictions(conn, room, starts_at, ends_at)
                ]
                for room in {seat["room_id"] for seat in seats}
            }
        # EIE-85: search agrees with create, so a start create would refuse is never offered.
        window = rules.window_error(starts_at, now, self.settings.booking_window_hours)
        result = []
        for seat in seats:
            room = rooms[seat["room_id"]]
            reasons = list(blocked[seat["room_id"]])
            if window:
                reasons.append({"source": window})
            if not seat["room_active"] or rules.opening_error(
                starts_at, ends_at, room["opening_hours"], self.settings.time_zone
            ):
                reasons.append({"source": "ROOM_CLOSED"})
            eligibility = rules.eligibility_error(user, room)
            if eligibility:
                reasons.append({"source": eligibility})
            if not seat["active"]:
                reasons.append({"source": "SEAT_INACTIVE"})
            if seat["id"] in taken:
                reasons.append({"source": "M1_BOOKING"})  # other users' booking IDs stay private
            result.append({**seat, "reservable": not reasons, "reasons": reasons})
        return {"starts_at": starts_at, "ends_at": ends_at, "seats": result}

    def seats(self, user, room_id):
        rooms = self.rooms(user)
        if room_id not in rooms:
            raise Error(404, "ROOM_NOT_FOUND", "Room not found.")
        return self.catalogue_seats([room_id])

    def catalogue_seats(self, room_ids, outlet_type=None):
        with self.engine.connect() as conn:
            registered = {
                tuple(row)
                for row in conn.execute(
                    text("SELECT id, room_id FROM m1.seats WHERE room_id = ANY(:rooms)"),
                    {"rooms": room_ids},
                )
            }
        if not registered:
            return []
        try:
            seats = [
                seat
                for room_id in sorted({room for _, room in registered})
                for seat in self.directory.room_seats(room_id)
                if (seat["id"], room_id) in registered
                and (outlet_type is None or seat["outlet_type"] == outlet_type)
            ]
        except (Forbidden, Unauthenticated, Unavailable):
            raise Error(503, "SEAT_CATALOGUE_UNAVAILABLE", "Seat catalogue unavailable.") from None
        return sorted(seats, key=lambda seat: (seat["room_id"], seat["number"]))

    def current_seat(self, user, seat_id, room_id):
        try:
            seat = self.directory.seat_reference(user["authorization"], seat_id)
        except Unauthenticated:
            raise Error(401, "UNAUTHENTICATED", "A valid session is required.") from None
        except Forbidden:
            raise Error(403, "PERMISSION_DENIED", "You cannot view the seat catalogue.") from None
        except Unavailable:
            raise Error(503, "SEAT_CATALOGUE_UNAVAILABLE", "Seat catalogue unavailable.") from None
        if seat is None or seat["room_id"] != room_id:
            raise Error(404, "SEAT_NOT_FOUND", "Seat not found.")
        if not seat["room_active"]:
            raise Error(409, "ROOM_UNAVAILABLE", "This room is not open for booking.")
        return seat

    # ---- create (M1-R02, M1-R03, M1-R12 check order) --------------------------------------
    @staticmethod
    def request_hash(payload):
        material = {
            "seat_id": payload.seat_id,
            "starts_at": payload.starts_at.astimezone(UTC).isoformat(),
            "ends_at": payload.ends_at.astimezone(UTC).isoformat(),
        }
        return hashlib.sha256(json.dumps(material, sort_keys=True).encode()).hexdigest()

    def replay(self, conn, user, key, digest):
        """Idempotency-Key: same key + body returns the original booking; else 409."""
        row = (
            conn.execute(
                text("SELECT * FROM m1.bookings WHERE user_id = :user AND idempotency_key = :key"),
                {"user": user["id"], "key": key},
            )
            .mappings()
            .one_or_none()
        )
        if row is None:
            return None
        if row["request_hash"] != digest:
            raise Error(
                409, "IDEMPOTENCY_MISMATCH", "This Idempotency-Key was used for another request."
            )
        return dict(row)

    def create(self, user, payload, idempotency_key=None):
        """Returns (status_code, booking): 201 when created, 200 for an idempotent replay."""
        role = self.holder_role(user)
        digest = self.request_hash(payload)
        if idempotency_key:
            with self.engine.connect() as conn:
                original = self.replay(conn, user, idempotency_key, digest)
            if original is not None:
                return 200, original
        # M1-R12 check order: a ban is reported before any other rule (EIE-73, M1-R11).
        with self.engine.connect() as conn:
            self.bans.refuse_if_banned(conn, user, self.clock())
        starts_at, ends_at = payload.starts_at, payload.ends_at
        with self.engine.connect() as conn:
            seat = (
                conn.execute(
                    text("SELECT id, room_id FROM m1.seats WHERE id = :id"), {"id": payload.seat_id}
                )
                .mappings()
                .one_or_none()
            )
        if seat is None:
            raise Error(404, "SEAT_NOT_FOUND", "Seat not found.")
        room = self.rooms(user).get(seat["room_id"])
        if room is None:
            raise Error(409, "ROOM_UNAVAILABLE", "This room is not open for booking.")
        now = self.clock()
        tz = self.settings.time_zone
        for code in (
            rules.duration_error(starts_at, ends_at, self.settings.max_duration_hours),
            rules.start_error(starts_at, tz),
            rules.window_error(starts_at, now, self.settings.booking_window_hours),
            rules.opening_error(starts_at, ends_at, room["opening_hours"], tz),
        ):
            if code:
                raise Error(422, code, "The requested time is not bookable.")
        eligibility = rules.eligibility_error(user, room)
        if eligibility:
            raise Error(403, eligibility, "You are not eligible to book in this room.")
        try:
            with self.engine.begin() as conn:
                lock(conn, LOCK_USER, user["id"])
                if idempotency_key:
                    original = self.replay(conn, user, idempotency_key, digest)
                    if original is not None:
                        return 200, original
                # A sweep can commit a new ban while we wait for LOCK_USER.
                # Read the clock again after locking, preserving idempotent replays.
                self.bans.refuse_if_banned(conn, user, self.clock())
                self.check_user_limits(conn, user, starts_at, ends_at, now)
                lock(conn, LOCK_ROOM, seat["room_id"])
                current = self.current_seat(user, seat["id"], seat["room_id"])
                # A seat freed by a no-show at T+15 is bookable before the sweep runs; record
                # the no-show first so the seat-overlap constraint sees the booking as ended.
                settle_no_shows(conn, seat["room_id"], now, self.grace())
                self.check_seat(conn, current, starts_at, ends_at, now)
                number = conn.execute(text("SELECT nextval('m1.booking_seq')")).scalar_one()
                booking_id = f"bk-{number:04d}"
                conn.execute(
                    text("""INSERT INTO m1.bookings
                      (id, user_id, holder_role, seat_id, room_id, starts_at, ends_at, status,
                       created_at, idempotency_key, request_hash)
                      VALUES (:id, :user, :role, :seat, :room, :starts, :ends, 'upcoming', :now,
                              :key, :hash)"""),
                    {
                        "id": booking_id,
                        "user": user["id"],
                        "role": role,
                        "seat": seat["id"],
                        "room": seat["room_id"],
                        "starts": starts_at,
                        "ends": ends_at,
                        "now": now,
                        "key": idempotency_key,
                        "hash": digest if idempotency_key else None,
                    },
                )
                return 201, self.fetch(conn, booking_id)
        except IntegrityError as exc:
            if "bookings_no_seat_overlap" in str(exc.orig):
                raise Error(409, "SEAT_UNAVAILABLE", "The seat is already booked.") from None
            raise

    def check_user_limits(self, conn, user, starts_at, ends_at, now):
        own = (
            conn.execute(
                text(f"""SELECT id, starts_at, ends_at FROM m1.bookings
              WHERE user_id = :user AND {LIVE} AND ends_at > :now"""),
                {"user": user["id"], "now": now, "grace": self.grace()},
            )
            .mappings()
            .all()
        )
        clash = [
            b["id"] for b in own if rules.overlaps(starts_at, ends_at, b["starts_at"], b["ends_at"])
        ]
        if clash:
            raise Error(
                409,
                "BOOKING_OVERLAP",
                "You already hold a booking in this period.",
                {"booking_ids": clash},
            )
        # Teacher exemptions (M1-R04 / P-05) are unresolved, so the limit applies to everyone.
        if len(own) >= self.settings.max_active_bookings:
            raise Error(
                409,
                "ACTIVE_BOOKING_LIMIT",
                "You already hold the maximum number of bookings.",
                {"limit": self.settings.max_active_bookings, "active": len(own)},
            )
        self.check_allowance(conn, user, starts_at, ends_at, now)

    def check_allowance(self, conn, user, starts_at, ends_at, now):
        """M1-R12: every 24-hour window holds at most allowance_minutes of charged time,
        counting this booking. Runs under the per-user lock, so simultaneous requests from one
        student are checked one after another. Applies to everyone while P-05 is open."""
        span = timedelta(hours=self.settings.allowance_window_hours)
        rows = (
            conn.execute(
                text("""SELECT status, starts_at, ends_at, ended_at, cancelled_at, cancel_reason
                  FROM m1.bookings
                  WHERE user_id = :user AND starts_at < :until AND ends_at > :since"""),
                {"user": user["id"], "since": starts_at - span, "until": ends_at + span},
            )
            .mappings()
            .all()
        )
        charged = [rules.charged_interval(row, now, self.grace()) for row in rows]
        intervals = [interval for interval in charged if interval] + [(starts_at, ends_at)]
        window, minutes = rules.busiest_window(intervals, starts_at, ends_at, span)
        limit = self.settings.allowance_minutes
        if minutes > limit:
            local = ZoneInfo(self.settings.time_zone)
            raise Error(
                409,
                "ALLOWANCE_EXCEEDED",
                f"This booking would take you over {limit} minutes in 24 hours.",
                {
                    "window_starts_at": window.astimezone(local).isoformat(),
                    "minutes_in_window": minutes,
                    "limit_minutes": limit,
                },
            )

    def allowance(self, user):
        """EIE-76 (P-13): the student's charged time in the last 24 hours, from now on, and in
        the busiest 24-hour window that is not yet over, by the same charging rules as
        check_allowance. For display only."""
        now = self.clock()
        span = timedelta(hours=self.settings.allowance_window_hours)
        with self.engine.connect() as conn:
            rows = (
                conn.execute(
                    text("""SELECT status, starts_at, ends_at, ended_at, cancelled_at, cancel_reason
                      FROM m1.bookings WHERE user_id = :user AND ends_at > :since"""),
                    {"user": user["id"], "since": now - span},
                )
                .mappings()
                .all()
            )
        used = upcoming = timedelta()
        intervals = []
        for row in rows:
            charged = rules.charged_interval(row, now, self.grace())
            if charged:
                intervals.append(charged)
                starts, ends = charged
                used += max(min(ends, now) - max(starts, now - span), timedelta())
                upcoming += max(ends - max(starts, now), timedelta())
        # The limit holds per rolling window, so the figure to compare with it is the busiest
        # window a new booking could join, not used + upcoming (EIE-76 review).
        busiest = 0
        if intervals:
            last = max(ends for _, ends in intervals)
            busiest = rules.busiest_window(intervals, now, max(last, now + span), span)[1]
        return {
            "used_minutes": math.ceil(used.total_seconds() / 60),
            "upcoming_minutes": math.ceil(upcoming.total_seconds() / 60),
            "busiest_minutes": busiest,
            "limit_minutes": self.settings.allowance_minutes,
            "window_hours": self.settings.allowance_window_hours,
        }

    def check_seat(self, conn, seat, starts_at, ends_at, now):
        restrictions = overlapping_restrictions(conn, seat["room_id"], starts_at, ends_at)
        if restrictions:
            raise Error(
                409,
                "SEAT_RESTRICTED",
                "The room is unavailable for that period.",
                {
                    "reasons": [
                        {"source": r["source_module"], "record_id": r["source_record_id"]}
                        for r in restrictions
                    ]
                },
            )
        if not seat["active"]:
            raise Error(409, "SEAT_UNAVAILABLE", "This seat is not in service.")
        taken = conn.execute(
            text(f"""SELECT 1 FROM m1.bookings
              WHERE seat_id = :seat AND {LIVE} AND ends_at > :now
                AND starts_at < :ends AND ends_at > :starts LIMIT 1"""),
            {
                "seat": seat["id"],
                "now": now,
                "grace": self.grace(),
                "starts": starts_at,
                "ends": ends_at,
            },
        ).first()
        if taken:
            raise Error(409, "SEAT_UNAVAILABLE", "The seat is already booked.")

    # ---- reads and cancellation (M1-R08 partial, P-09) ------------------------------------
    @staticmethod
    def fetch(conn, booking_id):
        return dict(
            conn.execute(text("SELECT * FROM m1.bookings WHERE id = :id"), {"id": booking_id})
            .mappings()
            .one()
        )

    def own(self, conn, user, booking_id, lock_row=False):
        row = (
            conn.execute(
                text(
                    "SELECT * FROM m1.bookings WHERE id = :id AND user_id = :user"
                    + (" FOR UPDATE" if lock_row else "")
                ),
                {"id": booking_id, "user": user["id"]},
            )
            .mappings()
            .one_or_none()
        )
        if row is None:  # other users' bookings are indistinguishable from missing ones
            raise Error(404, "BOOKING_NOT_FOUND", "Booking not found.")
        return dict(row)

    def get(self, user, booking_id):
        with self.engine.connect() as conn:
            return self.own(conn, user, booking_id)

    def list(self, user, status, limit, offset):
        params = {"user": user["id"], "status": status, "limit": limit, "offset": offset}
        where = "user_id = :user AND (CAST(:status AS text) IS NULL OR status = :status)"
        with self.engine.connect() as conn:
            total = conn.execute(
                text(f"SELECT count(*) FROM m1.bookings WHERE {where}"), params
            ).scalar_one()
            rows = conn.execute(
                text(f"""SELECT * FROM m1.bookings WHERE {where}
                  ORDER BY starts_at DESC, id DESC LIMIT :limit OFFSET :offset"""),
                params,
            ).mappings()
            return [dict(row) for row in rows], total

    def cancel(self, user, booking_id):
        now = self.clock()
        with self.engine.begin() as conn:
            booking = self.own(conn, user, booking_id, lock_row=True)
            if booking["status"] == "cancelled":
                return booking  # repeated cancel is a no-op
            if booking["status"] != "upcoming":
                raise Error(
                    409, "INVALID_STATE", f"A {booking['status']} booking cannot be cancelled."
                )
            if now >= booking["starts_at"] + timedelta(minutes=self.settings.cancel_grace_minutes):
                raise Error(409, "CANCEL_WINDOW_CLOSED", "This booking can no longer be cancelled.")
            conn.execute(
                text("""UPDATE m1.bookings SET status = 'cancelled', cancelled_at = :now,
                  cancel_reason = 'user' WHERE id = :id"""),
                {"now": now, "id": booking_id},
            )
            return self.fetch(conn, booking_id)
