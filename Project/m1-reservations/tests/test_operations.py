"""D authorization, room and date scope, and privacy for the M1-R09 operations view."""

from conftest import at, error_code, user
from fakes import USERS

OPERATIONS = "/api/v1/operations/rooms"
ROOM = "room-demo-101"
SEAT = "seat-demo-101-01"


def reservations(client, caller="operations", room=ROOM, start=10, end=13, **extra):
    return client.get(
        f"{OPERATIONS}/{room}/reservations",
        headers=user(caller),
        params={"starts_at": at(3, start).isoformat(), "ends_at": at(3, end).isoformat()} | extra,
    )


def test_operations_requires_the_current_permission(client, d):
    for caller in ("student", "admin"):
        denied = reservations(client, caller=caller)
        assert denied.status_code == 403 and error_code(denied) == "PERMISSION_DENIED"
    assert reservations(client, room="room-demo-unknown").status_code == 404
    invalid = reservations(client, start=13, end=10)
    assert invalid.status_code == 422 and error_code(invalid) == "VALIDATION_ERROR"
    d.down = True
    assert reservations(client).status_code == 503


def test_operations_lists_only_room_and_slot_reservations_without_user_data(api, client):
    api.book("student", SEAT, at(3, 9), at(3, 10), 201)
    api.book("student", SEAT, at(3, 10), at(3, 11), 201)
    api.book("student2", "seat-demo-101-02", at(3, 11), at(3, 13), 201)
    api.book("teacher", "seat-demo-201-01", at(3, 10), at(3, 11), 201)

    first = reservations(client, limit=1)
    assert first.status_code == 200, first.text
    page = first.json()
    assert page["total"] == 2
    (reservation,) = page["items"]
    assert reservation["seat_id"] == SEAT and reservation["status"] == "upcoming"
    assert set(reservation) == {"seat_id", "starts_at", "ends_at", "status"}
    second = reservations(client, limit=1, offset=1)
    assert second.json()["items"][0]["seat_id"] == "seat-demo-101-02"


def test_malformed_permission_claim_cannot_authorize_operations(client, monkeypatch):
    monkeypatch.setitem(USERS["operations"], "permissions", {"reservations.operations.read": False})
    response = reservations(client)
    assert response.status_code == 503 and error_code(response) == "IDENTITY_UNAVAILABLE"
