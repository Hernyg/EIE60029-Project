"""Escalating booking bans from no-show violations (EIE-73; M1-R11, P-13).

No-shows are produced the real way: book, do not check in, let the sweep run at T+15.
3 November 2026 is a Tuesday; the fake D rooms are open 08:00-22:00 on weekdays.
"""

from datetime import datetime, timedelta

from conftest import SHANGHAI, at, error_code, user
from sqlalchemy import text

SEAT = "seat-demo-101-01"


def instant(value):
    return datetime.fromisoformat(value)


def no_show(api, client, clock, starts, who="student"):
    """Book [starts, starts+1h), skip check-in and let the sweep record the no-show."""
    clock.set(starts - timedelta(minutes=105))
    booking = api.book(who, SEAT, starts, starts + timedelta(hours=1), 201).json()
    clock.set(starts + timedelta(minutes=15))
    response = client.post("/api/v1/maintenance/sweep", headers=user("admin"))
    assert response.status_code == 200, response.text
    return booking


def standing(client, who="student"):
    response = client.get("/api/v1/me/standing", headers=user(who))
    assert response.status_code == 200, response.text
    return response.json()


def try_booking(api, clock, who="student", hours_ahead=2):
    starts = (clock.now + timedelta(hours=hours_ahead)).astimezone(SHANGHAI)
    starts = starts.replace(minute=0, second=0, microsecond=0)
    return api.book(who, SEAT, starts, starts + timedelta(hours=1))


def bans(owner):
    with owner.connect() as conn:
        return [dict(r) for r in conn.execute(text("SELECT * FROM m1.bans ORDER BY id")).mappings()]


def test_two_marks_do_not_ban_and_the_third_bans_for_seven_days(api, client, clock, owner):
    no_show(api, client, clock, at(3, 9))
    no_show(api, client, clock, at(3, 11))
    assert standing(client)["violations_in_window"] == 2
    assert standing(client)["ban"] is None
    spare = try_booking(api, clock)
    assert spare.status_code == 201
    client.post(f"/api/v1/bookings/{spare.json()['id']}/cancel", headers=user("student"))

    no_show(api, client, clock, at(3, 15))
    now = standing(client)
    assert now["violations_in_window"] == 3
    assert instant(now["ban"]["ends_at"]) == at(3, 15, 15) + timedelta(days=7)
    refused = try_booking(api, clock)
    assert refused.status_code == 403 and error_code(refused) == "BOOKING_BANNED"
    assert instant(refused.json()["error"]["details"]["ends_at"]) == at(10, 15, 15)
    with owner.connect() as conn:
        kinds = conn.execute(
            text("SELECT kind FROM m1.notification_outbox WHERE kind = 'booking_ban'")
        ).scalars()
        assert list(kinds) == ["booking_ban"]


def test_ban_is_checked_before_any_other_booking_rule(api, client, clock):
    for hour in (9, 11, 13):
        no_show(api, client, clock, at(3, hour))
    # A 90-minute request would fail INVALID_DURATION; the ban is reported first (M1-R12).
    starts = at(4, 9)
    refused = api.book("student", SEAT, starts, starts + timedelta(minutes=90))
    assert refused.status_code == 403 and error_code(refused) == "BOOKING_BANNED"


def test_booking_becomes_possible_when_the_ban_ends(api, client, clock):
    for hour in (9, 11, 13):
        no_show(api, client, clock, at(3, hour))
    clock.set(at(10, 13, 14))
    assert error_code(try_booking(api, clock)) == "BOOKING_BANNED"
    clock.set(at(10, 13, 15))  # the ban is half-open: it ends exactly 7 days after the mark
    assert try_booking(api, clock).status_code == 201
    assert standing(client)["ban"] is None


def test_retried_sweeps_neither_duplicate_nor_restart_a_ban(api, client, clock, owner):
    for hour in (9, 11, 13):
        no_show(api, client, clock, at(3, hour))
    first = bans(owner)
    clock.advance(hours=2)
    for _ in range(3):
        assert client.post("/api/v1/maintenance/sweep", headers=user("admin")).status_code == 200
    assert bans(owner) == first and len(first) == 1


def test_marks_older_than_thirty_days_do_not_count(api, client, clock, owner):
    no_show(api, client, clock, at(3, 9))
    no_show(api, client, clock, at(3, 11))
    december = datetime(2026, 12, 4, 9, tzinfo=SHANGHAI)  # a Friday, 31 days later
    no_show(api, client, clock, december)
    assert standing(client)["violations_in_window"] == 1
    assert bans(owner) == []


def test_sixth_and_ninth_marks_escalate_to_fourteen_and_thirty_days(api, client, clock):
    for hour in (9, 11, 13):
        no_show(api, client, clock, at(3, hour))  # ban 1: until 10 Nov 13:15
    for hour in (15, 17, 19):
        no_show(api, client, clock, at(10, hour))  # 6 marks in window
    second = standing(client)["ban"]
    assert instant(second["ends_at"]) == at(10, 19, 15) + timedelta(days=14)
    assert second["level"] == 2
    for hour in (9, 11, 13):
        no_show(api, client, clock, at(25, hour))  # 9 marks since 3 Nov, all within 30 days
    third = standing(client)
    assert third["violations_in_window"] == 9
    assert instant(third["ban"]["ends_at"]) == at(25, 13, 15) + timedelta(days=30)
    assert third["ban"]["level"] == 3


def test_bookings_made_before_a_ban_are_kept(api, client, clock):
    clock.set(at(3, 7))
    held = api.book("student", SEAT, at(5, 9), at(5, 10), 201).json()
    for hour in (9, 11, 13):
        no_show(api, client, clock, at(3, hour))
    assert standing(client)["ban"] is not None
    listed = client.get(f"/api/v1/bookings/{held['id']}", headers=user("student")).json()
    assert listed["status"] == "upcoming"


def test_other_students_are_not_affected(api, client, clock):
    for hour in (9, 11, 13):
        no_show(api, client, clock, at(3, hour))
    other = standing(client, "student2")
    assert (other["violations_in_window"], other["ban"]) == (0, None)
    assert try_booking(api, clock, who="student2").status_code == 201


def test_standing_is_only_for_signed_in_users(client):
    assert client.get("/api/v1/me/standing").status_code == 401


def test_sweep_commits_ban_before_booking_takes_user_lock(
    api, client, clock, owner, app, monkeypatch
):
    from app import bookings

    for hour in (9, 11):
        no_show(api, client, clock, at(3, hour))
    clock.set(at(3, 12))
    api.book("student", SEAT, at(3, 13), at(3, 14), 201)
    clock.set(at(3, 13, 15))
    original_lock = bookings.lock

    def sweep_first(conn, kind, key):
        if kind == bookings.LOCK_USER:
            # Commit on the sweep's own connection after the early check.
            clock.advance(seconds=1)
            assert app.state.attendance.sweep()["bans"] == 1
        original_lock(conn, kind, key)

    monkeypatch.setattr(bookings, "lock", sweep_first)
    refused = try_booking(api, clock)
    assert refused.status_code == 403 and error_code(refused) == "BOOKING_BANNED"
    with owner.connect() as conn:
        assert conn.scalar(text("SELECT count(*) FROM m1.bookings")) == 3
