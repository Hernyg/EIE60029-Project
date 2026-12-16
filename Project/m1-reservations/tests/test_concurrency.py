"""Truly concurrent requests against real PostgreSQL (A5, C11).

Requests start together from separate threads and call the same service objects the HTTP routes
use. Each scenario repeats several times because a single race can pass by luck.
"""

import threading
import time

import pytest
from conftest import at
from sqlalchemy import text

from app.errors import Error
from app.schemas import BookingRequest, RestrictionRequest

ROUNDS = 5


def race(*calls):
    """Run calls at the same moment; return each result or Error."""
    barrier = threading.Barrier(len(calls))
    results = [None] * len(calls)

    def run(index, call):
        barrier.wait()
        try:
            results[index] = call()
        except Error as exc:
            results[index] = exc

    threads = [threading.Thread(target=run, args=(i, c)) for i, c in enumerate(calls)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=30)
    return results


def who(bookings, key):
    return bookings.authenticate("Bearer tok-" + key)


def codes(results):
    return sorted(r.code if isinstance(r, Error) else str(r[0]) for r in results)


def request(seat, starts, ends):
    return BookingRequest(seat_id=seat, starts_at=starts, ends_at=ends)


@pytest.mark.parametrize("round_", range(ROUNDS))
def test_a5_two_students_one_seat(app, owner, round_):
    bookings = app.state.bookings
    s, t = who(bookings, "student"), who(bookings, "student2")
    slot = request("seat-demo-101-01", at(3, 14), at(3, 15))
    results = race(lambda: bookings.create(s, slot), lambda: bookings.create(t, slot))
    assert codes(results) == ["201", "SEAT_UNAVAILABLE"]


@pytest.mark.parametrize("round_", range(ROUNDS))
def test_a5_one_student_cannot_exceed_active_limit(app, owner, round_):
    bookings = app.state.bookings
    s = who(bookings, "student")
    bookings.create(s, request("seat-demo-101-01", at(3, 8), at(3, 9)))
    # Widen the gap between the limit check and the insert. The real check still runs; without
    # this pause the race window is too narrow to expose a missing per-user lock reliably.
    check = bookings.check_user_limits

    def slow_check(*args):
        check(*args)
        time.sleep(0.2)

    bookings.check_user_limits = slow_check
    # Eight simultaneous non-overlapping requests compete for the one remaining active slot.
    slots = [request("seat-demo-101-02", at(3, 10 + i), at(3, 11 + i)) for i in range(8)]
    results = race(*[lambda slot=slot: bookings.create(s, slot) for slot in slots])
    assert codes(results) == ["201"] + ["ACTIVE_BOOKING_LIMIT"] * 7


@pytest.mark.parametrize("round_", range(ROUNDS))
def test_c11_booking_and_approval_never_both_succeed(app, owner, round_):
    bookings, restrictions = app.state.bookings, app.state.restrictions
    s = who(bookings, "student")
    approval = RestrictionRequest(
        room_id="room-demo-101",
        starts_at=at(3, 18),
        ends_at=at(3, 20),
        on_booking_conflict="reject",
    )
    results = race(
        lambda: bookings.create(s, request("seat-demo-101-01", at(3, 18), at(3, 19))),
        lambda: restrictions.create("M2_APPROVAL", "app-0099", approval, "user-approver"),
    )
    assert codes(results) in (["201", "BOOKING_CONFLICT"], ["201", "SEAT_RESTRICTED"])


# ---- a restriction against a simultaneous check-in or no-show (PR 19 review, item 2) -------


def waiting_on_a_lock(owner):
    with owner.connect() as conn:
        return conn.execute(text("SELECT count(*) FROM pg_locks WHERE NOT granted")).scalar_one()


def while_held(owner, change, params, call):
    """Hold an uncommitted change to a booking, run `call` until it waits for that change's
    row lock, then commit the change. Returns the call's result or Error."""
    outcome = []

    def run():
        try:
            outcome.append(call())
        except Error as exc:
            outcome.append(exc)

    with owner.connect() as conn:
        transaction = conn.begin()
        conn.execute(text(change), params)
        thread = threading.Thread(target=run)
        thread.start()
        deadline = time.monotonic() + 10
        while not waiting_on_a_lock(owner) and thread.is_alive():
            assert time.monotonic() < deadline, "the restriction never waited for the booking"
            time.sleep(0.02)
        transaction.commit()
    thread.join(timeout=30)
    return outcome[0]


def stored(owner, booking_id):
    with owner.connect() as conn:
        row = conn.execute(
            text("SELECT status FROM m1.bookings WHERE id = :id"), {"id": booking_id}
        ).one()
        cancelled = conn.execute(
            text("""SELECT count(*) FROM m1.notification_outbox
              WHERE booking_id = :id AND kind = 'booking_cancelled_by_restriction'"""),
            {"id": booking_id},
        ).scalar_one()
    return row.status, cancelled


def cancelling_approval(restrictions, record):
    token = restrictions.preview("room-demo-101", at(3, 10), at(3, 12))["conflict_token"]
    approval = RestrictionRequest(
        room_id="room-demo-101",
        starts_at=at(3, 10),
        ends_at=at(3, 12),
        on_booking_conflict="cancel",
        checked_in_occupants="remain",
        conflict_token=token,
    )
    return lambda: restrictions.create("M2_APPROVAL", record, approval, "user-approver")


def kept_or_refused(result):
    """The restriction either saw the new state or refused because the conflicts changed."""
    if isinstance(result, Error):
        return result.code == "CONFLICTS_CHANGED"
    status, body = result
    return status == 201 and body["cancelled_bookings"] == []


def test_a_restriction_never_overwrites_a_simultaneous_check_in(app, owner, clock):
    bookings, restrictions = app.state.bookings, app.state.restrictions
    _, booking = bookings.create(
        who(bookings, "student"), request("seat-demo-101-01", at(3, 9), at(3, 11))
    )
    clock.set(at(3, 9, 5))
    approve = cancelling_approval(restrictions, "app-0100")
    result = while_held(
        owner,
        """UPDATE m1.bookings SET status = 'checked_in', checked_in_at = :now
          WHERE id = :id AND status = 'upcoming'""",
        {"now": at(3, 9, 5), "id": booking["id"]},
        approve,
    )
    assert kept_or_refused(result), result
    assert stored(owner, booking["id"]) == ("checked_in", 0)


def test_a_restriction_never_overwrites_a_simultaneous_no_show(app, owner, clock):
    bookings, restrictions = app.state.bookings, app.state.restrictions
    _, booking = bookings.create(
        who(bookings, "student"), request("seat-demo-101-01", at(3, 9), at(3, 11))
    )
    clock.set(at(3, 9, 10))
    approve = cancelling_approval(restrictions, "app-0101")  # previewed before T+15
    clock.set(at(3, 9, 16))
    result = while_held(
        owner,
        """UPDATE m1.bookings SET status = 'no_show', ended_at = :ended
          WHERE id = :id AND status = 'upcoming'""",
        {"ended": at(3, 9, 15), "id": booking["id"]},
        approve,
    )
    assert kept_or_refused(result), result
    assert stored(owner, booking["id"]) == ("no_show", 0)
