"""Live D administration to M1 public reservation path using synthetic data only."""

import os
from datetime import timedelta

import httpx2 as httpx
from dotenv import dotenv_values
from test_d_m1 import CONFIG_PATH, next_open_hour

ROOM = "room-demo-101"
SEAT = "seat-demo-101-01"


def login(client, origin, identifier, password):
    csrf = client.get("/api/v1/auth/csrf").json()["csrf_token"]
    headers = {"Origin": origin, "X-CSRF-Token": csrf}
    response = client.post(
        "/api/v1/auth/login",
        headers=headers,
        json={"identifier": identifier, "password": password},
    )
    assert response.status_code == 200, response.text
    return headers


def test_d_deactivation_blocks_new_m1_bookings_while_preserving_existing_ones():
    config = dotenv_values(CONFIG_PATH)
    origin = os.getenv("TEST_D_ORIGIN") or f"http://127.0.0.1:{config.get('D_PORT') or 8000}"
    api = "/api/v1/reservations"
    seat_admin = f"/api/v1/admin/seats/{SEAT}/active"
    room_admin = f"/api/v1/admin/rooms/{ROOM}/active"
    password = config["D_SEED_PASSWORD"]
    starts = next_open_hour()
    first = {"starts_at": starts.isoformat(), "ends_at": (starts + timedelta(hours=1)).isoformat()}
    second = {"starts_at": first["ends_at"], "ends_at": (starts + timedelta(hours=2)).isoformat()}

    with httpx.Client(base_url=origin) as admin, httpx.Client(base_url=origin) as student:
        admin_headers = login(admin, origin, "DEMO-SYSTEM-ADMIN-001", password)
        student_headers = login(student, origin, "DEMO-STUDENT-001", password)
        booking = student.post(
            f"{api}/bookings", headers=student_headers, json={**first, "seat_id": SEAT}
        )
        assert booking.status_code == 201, booking.text
        booking_id = booking.json()["id"]
        new_ids = []
        try:
            deactivated = admin.put(seat_admin, headers=admin_headers, json={"active": False})
            assert deactivated.status_code == 200, deactivated.text
            listed = student.get(f"{api}/availability", params={**second, "room_id": ROOM})
            assert listed.status_code == 200, listed.text
            same = next(seat for seat in listed.json()["seats"] if seat["id"] == SEAT)
            assert not same["reservable"] and {"source": "SEAT_INACTIVE"} in same["reasons"]
            direct = student.post(
                f"{api}/bookings", headers=student_headers, json={**second, "seat_id": SEAT}
            )
            assert (
                direct.status_code == 409 and direct.json()["error"]["code"] == "SEAT_UNAVAILABLE"
            )
            rebook_path = f"{api}/bookings/{booking_id}/rebook"
            rebook = student.post(rebook_path, headers=student_headers, json=second)
            assert (
                rebook.status_code == 409 and rebook.json()["error"]["code"] == "SEAT_UNAVAILABLE"
            )
            history = student.get(f"{api}/bookings/{booking_id}")
            assert history.status_code == 200 and history.json()["status"] == "upcoming"

            reactivated = admin.put(seat_admin, headers=admin_headers, json={"active": True})
            assert reactivated.status_code == 200, reactivated.text
            deactivated = admin.put(room_admin, headers=admin_headers, json={"active": False})
            assert deactivated.status_code == 200, deactivated.text
            denied = student.post(rebook_path, headers=student_headers, json=second)
            assert (
                denied.status_code == 409 and denied.json()["error"]["code"] == "ROOM_UNAVAILABLE"
            )
            history = student.get(f"{api}/bookings/{booking_id}")
            assert history.status_code == 200 and history.json()["status"] == "upcoming"

            reactivated = admin.put(room_admin, headers=admin_headers, json={"active": True})
            assert reactivated.status_code == 200, reactivated.text
            rebooked = student.post(rebook_path, headers=student_headers, json=second)
            assert rebooked.status_code == 201 and rebooked.json()["seat_id"] == SEAT
            new_ids.append(rebooked.json()["id"])
        finally:
            for path in (room_admin, seat_admin):
                response = admin.put(path, headers=admin_headers, json={"active": True})
                assert response.status_code == 200, response.text
            for item in [booking_id, *new_ids]:
                cancelled = student.post(
                    f"{api}/bookings/{item}/cancel", headers=student_headers, json={}
                )
                assert cancelled.status_code == 200, cancelled.text
