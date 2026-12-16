"""M1 honors D deactivation for new bookings and preserves existing reservations."""

from conftest import at, error_code, user
from test_rebooking import rebook

ROOM = "room-demo-101"
SEAT = "seat-demo-101-01"


def test_seat_deactivation_blocks_create_and_rebook_but_keeps_history(api, client, d):
    first = api.book("student", SEAT, at(3, 10), at(3, 11), 201, key="original")
    original_id = first.json()["id"]
    d.seats[SEAT]["active"] = False
    available = api.availability("student", ROOM, at(4, 10), at(4, 11))
    assert available[SEAT]["reasons"] == [{"source": "SEAT_INACTIVE"}]

    denied = api.book("student2", SEAT, at(4, 10), at(4, 11))
    assert denied.status_code == 409 and error_code(denied) == "SEAT_UNAVAILABLE"
    repeated = rebook(client, original_id)
    assert repeated.status_code == 409 and error_code(repeated) == "SEAT_UNAVAILABLE"
    assert (
        api.book("student", SEAT, at(3, 10), at(3, 11), 200, key="original").json()["id"]
        == original_id
    )

    history = client.get(f"/api/v1/bookings/{original_id}", headers=user("student"))
    assert history.status_code == 200 and history.json()["status"] == "upcoming"
    cancelled = client.post(f"/api/v1/bookings/{original_id}/cancel", headers=user("student"))
    assert cancelled.status_code == 200 and cancelled.json()["status"] == "cancelled"

    d.seats[SEAT]["active"] = True
    d.seats[SEAT]["outlet_type"] = "power_track"
    filtered = api.availability("student", ROOM, at(4, 10), at(4, 11), outlet_type="power_track")
    assert filtered[SEAT]["reservable"]
    assert rebook(client, original_id).status_code == 201


def test_latest_seat_reference_can_reject_after_old_room_snapshot(api, client, d):
    first = api.book("student", SEAT, at(3, 10), at(3, 11), 201).json()
    d.seats[SEAT]["room_active"] = False  # simulate a room change after the first catalogue lookup
    denied = api.book("student2", SEAT, at(4, 10), at(4, 11))
    assert denied.status_code == 409 and error_code(denied) == "ROOM_UNAVAILABLE"
    repeated = rebook(client, first["id"])
    assert repeated.status_code == 409 and error_code(repeated) == "ROOM_UNAVAILABLE"
    assert client.get(f"/api/v1/bookings/{first['id']}", headers=user("student")).status_code == 200


def test_booking_fails_closed_without_current_seat_reference(api, client, d):
    d.seat_catalogue_down = True
    denied = api.book("student", SEAT, at(3, 10), at(3, 11))
    assert denied.status_code == 503 and error_code(denied) == "SEAT_CATALOGUE_UNAVAILABLE"
    assert client.get("/api/v1/bookings", headers=user("student")).json()["total"] == 0
