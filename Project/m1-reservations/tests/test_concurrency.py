"""Truly concurrent requests against real PostgreSQL (A5, C11).

Requests start together from separate threads and call the same service objects the HTTP routes
use. Each scenario repeats several times because a single race can pass by luck.
"""

import threading
import time

import pytest
from conftest import at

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
