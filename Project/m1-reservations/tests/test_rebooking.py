"""Rebooking a seat from private history (M1-R08)."""

from datetime import datetime

from conftest import at, error_code, user

SEAT = "seat-demo-101-01"


def rebook(client, booking_id, caller="student", start=10, key=None, **extra):
    headers = user(caller)
    if key:
        headers["Idempotency-Key"] = key
    return client.post(
        f"/api/v1/bookings/{booking_id}/rebook",
        headers=headers,
        json={"starts_at": at(4, start).isoformat(), "ends_at": at(4, start + 1).isoformat()}
        | extra,
    )


def test_rebook_uses_the_previous_seat_and_retries_return_one_booking(api, client, clock):
    original = api.book("student", SEAT, at(3, 10), at(3, 11), 201).json()
    clock.set(at(3, 12))

    created = rebook(client, original["id"], key="rebook-1")
    assert created.status_code == 201, created.text
    new = created.json()
    assert new["seat_id"] == original["seat_id"]
    assert new["id"] != original["id"]
    assert datetime.fromisoformat(new["starts_at"]) == at(4, 10)

    repeat = rebook(client, original["id"], key="rebook-1")
    assert repeat.status_code == 200 and repeat.json() == new
    conflict = rebook(client, original["id"], start=11, key="rebook-1")
    assert conflict.status_code == 409 and error_code(conflict) == "IDEMPOTENCY_MISMATCH"
    assert client.get("/api/v1/bookings", headers=user("student")).json()["total"] == 2


def test_rebook_does_not_expose_someone_elses_history(api, client):
    original = api.book("student", SEAT, at(3, 10), at(3, 11), 201).json()
    foreign = rebook(client, original["id"], caller="student2")
    missing = rebook(client, "unknown", caller="student2")
    assert foreign.status_code == missing.status_code == 404
    assert foreign.json() == missing.json()
    assert error_code(foreign) == "BOOKING_NOT_FOUND"
    assert client.get("/api/v1/bookings", headers=user("student2")).json()["total"] == 0


def test_rebook_cannot_override_the_seat_or_bypass_availability(api, client, clock):
    original = api.book("student", SEAT, at(3, 10), at(3, 11), 201).json()
    clock.set(at(3, 12))
    api.book("student2", SEAT, at(4, 10), at(4, 11), 201)

    occupied = rebook(client, original["id"])
    assert occupied.status_code == 409 and error_code(occupied) == "SEAT_UNAVAILABLE"
    override = rebook(client, original["id"], seat_id="seat-demo-101-02")
    assert override.status_code == 422 and error_code(override) == "VALIDATION_ERROR"
    assert client.get("/api/v1/bookings", headers=user("student")).json()["total"] == 1
