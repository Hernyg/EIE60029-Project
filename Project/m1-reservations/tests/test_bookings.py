"""Student booking flow through the public API (M1-R01..R03, P-01, P-09, A1, A6 partial)."""

from datetime import timedelta

from conftest import at, error_code, user
from sqlalchemy import text

ROOM = "room-demo-101"  # university-wide
SEAT, SEAT2, SEAT3 = "seat-demo-101-01", "seat-demo-101-02", "seat-demo-101-03"


def count(owner, where="TRUE"):
    with owner.connect() as conn:
        return conn.execute(text(f"SELECT count(*) FROM m1.bookings WHERE {where}")).scalar_one()


def test_example_bookings_succeed(api):
    first = api.book("student", SEAT, at(3, 14, 45), at(3, 15, 45), 201).json()
    assert first["status"] == "upcoming" and first["room_id"] == ROOM
    api.book("student", SEAT2, at(3, 10, 15), at(3, 12, 15), 201)


def test_invalid_times_create_nothing(api, owner, clock):
    clock.set(at(3, 8))
    cases = [
        (at(3, 10), at(3, 11, 30), "INVALID_DURATION"),
        (at(3, 10), at(3, 15), "INVALID_DURATION"),
        (at(3, 10, 10), at(3, 11, 10), "INVALID_START_TIME"),
        (at(3, 7, 45), at(3, 8, 45), "OUTSIDE_BOOKING_WINDOW"),
        (at(6, 8, 15), at(6, 9, 15), "OUTSIDE_BOOKING_WINDOW"),
        (at(3, 21), at(3, 23), "OUTSIDE_OPENING_HOURS"),
        (at(3, 7), at(3, 8), "OUTSIDE_BOOKING_WINDOW"),  # window is checked before hours
    ]
    for starts, ends, code in cases:
        response = api.book("student", SEAT, starts, ends, 422)
        assert error_code(response) == code, (starts, code)
    api.book("student", SEAT, at(6, 8), at(6, 9), 201)  # exactly 72 hours ahead
    assert count(owner) == 1


def test_department_rooms_admit_only_their_department(api):
    response = api.book("student", "seat-demo-301-01", at(3, 10), at(3, 11), 403)
    assert error_code(response) == "DEPARTMENT_NOT_ALLOWED"
    response = api.book("nodept", "seat-demo-201-01", at(3, 10), at(3, 11), 403)
    assert error_code(response) == "DEPARTMENT_UNKNOWN"
    api.book("student", "seat-demo-201-01", at(3, 10), at(3, 11), 201)
    api.book("nodept", "seat-demo-101-01", at(3, 10), at(3, 11), 201)  # university room


def test_a1_two_active_bookings_then_limit(api, owner):
    api.book("student", SEAT, at(3, 8), at(3, 12), 201)
    api.book("student", SEAT, at(3, 13), at(3, 17), 201)
    response = api.book("student", SEAT2, at(4, 9), at(4, 10), 409)
    assert error_code(response) == "ACTIVE_BOOKING_LIMIT"
    api.book("student2", SEAT2, at(4, 9), at(4, 10), 201)  # limits are per student
    assert count(owner, "user_id = 'user-student'") == 2


def test_own_overlap_on_another_seat_is_rejected(api):
    api.book("student", SEAT, at(3, 10), at(3, 12), 201)
    response = api.book("student", SEAT2, at(3, 11), at(3, 12), 409)
    assert error_code(response) == "BOOKING_OVERLAP"
    api.book("student", SEAT2, at(3, 12), at(3, 13), 201)  # half-open: back-to-back is fine


def test_taken_and_inactive_seats_are_unavailable(api):
    api.book("student", SEAT, at(3, 10), at(3, 12), 201)
    response = api.book("student2", SEAT, at(3, 11), at(3, 12), 409)
    assert error_code(response) == "SEAT_UNAVAILABLE"
    response = api.book("student2", "seat-demo-101-04", at(3, 10), at(3, 11), 409)
    assert error_code(response) == "SEAT_UNAVAILABLE"
    response = api.book("student2", "seat-demo-401-01", at(3, 10), at(3, 11), 409)
    assert error_code(response) == "ROOM_UNAVAILABLE"  # D lists room 401 as inactive
    response = api.book("student2", "seat-missing", at(3, 10), at(3, 11), 404)
    assert error_code(response) == "SEAT_NOT_FOUND"


def test_access_denials(api, client, d, owner):
    body = {"seat_id": SEAT, "starts_at": at(3, 10).isoformat(), "ends_at": at(3, 11).isoformat()}
    assert client.post("/api/v1/bookings", json=body).status_code == 401
    assert client.post("/api/v1/bookings", json=body, headers=user("nobody")).status_code == 401
    response = api.book("admin", SEAT, at(3, 10), at(3, 11), 403)
    assert error_code(response) == "PERMISSION_DENIED"
    d.down = True
    response = api.book("student", SEAT, at(3, 10), at(3, 11), 503)
    assert count(owner) == 0


def test_idempotent_retry_returns_original(api, owner):
    first = api.book("student", SEAT, at(3, 10), at(3, 11), 201, key="k-1")
    again = api.book("student", SEAT, at(3, 10), at(3, 11), 200, key="k-1")
    assert again.json()["id"] == first.json()["id"]
    response = api.book("student", SEAT, at(3, 12), at(3, 13), 409, key="k-1")
    assert error_code(response) == "IDEMPOTENCY_MISMATCH"
    api.book("student2", SEAT2, at(3, 10), at(3, 11), 201, key="k-1")  # keys are per user
    assert count(owner, "user_id = 'user-student'") == 1


def test_a6_cancellation_window(api, client, clock):
    booking = api.book("student", SEAT, at(3, 14), at(3, 16), 201).json()["id"]
    late = api.book("student", SEAT2, at(3, 17), at(3, 18), 201).json()["id"]
    cancel = f"/api/v1/bookings/{booking}/cancel"

    clock.set(at(3, 14, 5))
    first = client.post(cancel, headers=user("student"))
    assert first.status_code == 200 and first.json()["status"] == "cancelled"
    assert first.json()["cancel_reason"] == "user"
    assert client.post(cancel, headers=user("student")).json() == first.json()  # no-op repeat

    clock.set(at(3, 17, 15))
    response = client.post(f"/api/v1/bookings/{late}/cancel", headers=user("student"))
    assert response.status_code == 409 and error_code(response) == "CANCEL_WINDOW_CLOSED"


def test_cancel_frees_an_active_slot(api, client):
    first = api.book("student", SEAT, at(3, 8), at(3, 12), 201).json()["id"]
    api.book("student", SEAT, at(3, 13), at(3, 17), 201)
    assert (
        client.post(f"/api/v1/bookings/{first}/cancel", headers=user("student")).status_code == 200
    )
    api.book("student", SEAT2, at(4, 9), at(4, 10), 201)


def test_finished_bookings_no_longer_count_as_active(api, clock):
    api.book("student", SEAT, at(3, 8), at(3, 12), 201)
    api.book("student", SEAT, at(3, 13), at(3, 17), 201)
    clock.set(at(3, 17))
    api.book("student", SEAT, at(4, 9), at(4, 10), 201)


def test_history_is_private(api, client):
    mine = api.book("student", SEAT, at(3, 10), at(3, 11), 201).json()["id"]
    theirs = api.book("student2", SEAT2, at(3, 10), at(3, 11), 201).json()["id"]
    listing = client.get("/api/v1/bookings", headers=user("student")).json()
    assert [b["id"] for b in listing["items"]] == [mine] and listing["total"] == 1
    assert client.get(f"/api/v1/bookings/{theirs}", headers=user("student")).status_code == 404
    response = client.post(f"/api/v1/bookings/{theirs}/cancel", headers=user("student"))
    assert response.status_code == 404


def test_availability_explains_each_unavailable_seat(api):
    api.book("student2", SEAT, at(3, 10), at(3, 12), 201)
    seats = api.availability("student", ROOM, at(3, 10), at(3, 11))
    assert seats[SEAT]["reasons"] == [{"source": "M1_BOOKING"}]
    assert seats["seat-demo-101-04"]["reasons"] == [{"source": "SEAT_INACTIVE"}]
    assert seats[SEAT2]["reservable"] and seats[SEAT3]["reservable"]

    closed = api.availability("student", ROOM, at(7, 10), at(7, 11))  # Saturday
    assert all({"source": "ROOM_CLOSED"} in s["reasons"] for s in closed.values())
    other = api.availability("student", "room-demo-301", at(3, 10), at(3, 11))
    assert all({"source": "DEPARTMENT_NOT_ALLOWED"} in s["reasons"] for s in other.values())


def test_availability_marks_starts_outside_the_booking_window(api, clock):
    """EIE-85: search agrees with create, so no Book button appears for a refused start."""
    clock.set(at(3, 8))
    window = {"source": "OUTSIDE_BOOKING_WINDOW"}
    at_cutoff = api.availability("student", ROOM, at(6, 8), at(6, 9))  # exactly 72 hours
    assert at_cutoff[SEAT]["reservable"] and window not in at_cutoff[SEAT]["reasons"]
    for starts in (at(6, 8, 15), at(3, 7, 45)):  # just past the cutoff, already started
        seats = api.availability("student", ROOM, starts, starts + timedelta(hours=1))
        assert all(window in s["reasons"] and not s["reservable"] for s in seats.values())


def test_outlet_filter(api):
    seats = api.availability("student", ROOM, at(3, 10), at(3, 11), outlet_type="power_track")
    assert list(seats) == ["seat-demo-101-03"]


def test_search_rejects_long_or_inverted_periods(client):
    params = {
        "starts_at": at(3, 10).isoformat(),
        "ends_at": (at(3, 10) + timedelta(hours=25)).isoformat(),
    }
    assert (
        client.get("/api/v1/availability", headers=user("student"), params=params).status_code
        == 422
    )
    params = {"starts_at": at(3, 11).isoformat(), "ends_at": at(3, 10).isoformat()}
    assert (
        client.get("/api/v1/availability", headers=user("student"), params=params).status_code
        == 422
    )
