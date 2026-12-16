"""Escalating booking bans from no-show violation marks (EIE-73; M1-R11, P-13).

Ban decisions run after the no-show transaction has committed, one mark at a time under the
student's advisory lock (the same lock booking creation takes first). Each mark is checked once
(`violations.ban_checked`), and each ban names its triggering mark (unique), so retries and
restarts can neither duplicate nor restart a ban. The check works from stored state, so a crash
between recording a mark and checking it only delays the ban until the next sweep.
"""

import json
from datetime import timedelta

from sqlalchemy import text

from app.errors import Error
from app.store import LOCK_USER, lock


class Bans:
    def __init__(self, engine, settings, clock):
        self.engine, self.settings, self.clock = engine, settings, clock
        self.window = timedelta(days=settings.ban_window_days)
        self.steps = dict(sorted(settings.ban_days_by_marks.items()))

    def ban_days(self, marks):
        """Days of ban that reaching `marks` triggers, or None."""
        if marks in self.steps:
            return self.steps[marks]
        step, highest = min(self.steps), max(self.steps)
        if marks > highest and (marks - highest) % step == 0:
            return self.steps[highest]
        return None

    # ---- recording (called by the sweep) ----------------------------------------------------
    def check_pending_marks(self):
        with self.engine.connect() as conn:
            pending = (
                conn.execute(
                    text("""SELECT id, user_id FROM m1.violations WHERE NOT ban_checked
                      ORDER BY recorded_at, id""")
                )
                .mappings()
                .all()
            )
        created = 0
        for mark in pending:
            created += self.check_mark(mark["id"], mark["user_id"])
        return created

    def check_mark(self, violation_id, user_id):
        with self.engine.begin() as conn:
            lock(conn, LOCK_USER, user_id)
            mark = (
                conn.execute(
                    text("""SELECT * FROM m1.violations
                      WHERE id = :id AND NOT ban_checked FOR UPDATE"""),
                    {"id": violation_id},
                )
                .mappings()
                .one_or_none()
            )
            if mark is None:
                return 0  # another sweep already checked it
            at = mark["recorded_at"]
            marks = conn.execute(
                text("""SELECT count(*) FROM m1.violations WHERE user_id = :user
                  AND recorded_at > :since AND recorded_at <= :at"""),
                {"user": user_id, "since": at - self.window, "at": at},
            ).scalar_one()
            days = self.ban_days(marks)
            created = 0
            if days is not None:
                ends = at + timedelta(days=days)
                level = marks // min(self.steps)
                inserted = conn.execute(
                    text("""INSERT INTO m1.bans (user_id, level, marks_in_window, starts_at,
                        ends_at, trigger_violation_id, created_at)
                      VALUES (:user, :level, :marks, :at, :ends, :mark, :now)
                      ON CONFLICT (trigger_violation_id) DO NOTHING RETURNING id"""),
                    {
                        "user": user_id,
                        "level": level,
                        "marks": marks,
                        "at": at,
                        "ends": ends,
                        "mark": violation_id,
                        "now": self.clock(),
                    },
                ).first()
                if inserted:
                    created = 1
                    conn.execute(
                        text("""INSERT INTO m1.notification_outbox
                          (created_at, booking_id, recipient_user_id, kind, payload)
                          VALUES (:now, :booking, :user, 'booking_ban', CAST(:payload AS jsonb))
                          ON CONFLICT (booking_id, kind) DO NOTHING"""),
                        {
                            "now": self.clock(),
                            "booking": mark["booking_id"],
                            "user": user_id,
                            "payload": json.dumps(
                                {
                                    "reason": "no_shows",
                                    "marks_in_window": marks,
                                    "window_days": self.settings.ban_window_days,
                                    "ends_at": ends.isoformat(),
                                }
                            ),
                        },
                    )
            conn.execute(
                text("UPDATE m1.violations SET ban_checked = true WHERE id = :id"),
                {"id": violation_id},
            )
            return created

    # ---- enforcement and visibility ---------------------------------------------------------
    @staticmethod
    def active(conn, user_id, now):
        row = (
            conn.execute(
                text("""SELECT * FROM m1.bans WHERE user_id = :user
                  AND starts_at <= :now AND ends_at > :now
                  ORDER BY ends_at DESC LIMIT 1"""),
                {"user": user_id, "now": now},
            )
            .mappings()
            .one_or_none()
        )
        return dict(row) if row is not None else None

    def refuse_if_banned(self, conn, user, now):
        ban = self.active(conn, user["id"], now)
        if ban is not None:
            raise Error(
                403,
                "BOOKING_BANNED",
                "You cannot make new bookings until your ban ends.",
                {"ends_at": ban["ends_at"].isoformat(), "level": ban["level"]},
            )

    def standing(self, user):
        """P-13: a student sees their own marks in the window and any active ban."""
        now = self.clock()
        with self.engine.connect() as conn:
            marks = conn.execute(
                text("""SELECT count(*) FROM m1.violations WHERE user_id = :user
                  AND recorded_at > :since AND recorded_at <= :now"""),
                {"user": user["id"], "since": now - self.window, "now": now},
            ).scalar_one()
            ban = self.active(conn, user["id"], now)
        return {
            "violations_in_window": marks,
            "ban": None
            if ban is None
            else {
                "starts_at": ban["starts_at"],
                "ends_at": ban["ends_at"],
                "level": ban["level"],
                "marks_in_window": ban["marks_in_window"],
            },
        }
