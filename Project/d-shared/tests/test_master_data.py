from conftest import M1_SERVICE_TOKEN, M2_SERVICE_TOKEN, M3_SERVICE_TOKEN, bearer
from sqlalchemy import text

SEAT = "/api/v1/seats/seat-demo-101-01"
ROOMS = "/api/v1/admin/rooms"
ROLES = "/api/v1/admin/roles"
ROOM_DATA = {
    "building": "Library",
    "number": "220",
    "name": "Reading Room",
    "ownership": "university",
    "department_id": None,
    "opening_hours": {"monday": [{"opens": "08:00", "closes": "22:00"}]},
    "booking_modes": ["seat"],
}


def permit(owner, *permissions):
    with owner.begin() as connection:
        connection.execute(
            text("INSERT INTO d.role_permissions VALUES ('administrator', :permission)"),
            [{"permission": permission} for permission in permissions],
        )


def test_master_seat_data_is_authorized_and_reports_status_without_availability(client):
    assert client.get(SEAT).status_code == 401
    assert client.get(SEAT, headers=bearer(client, "DEMO-DENIED-001")).status_code == 403
    student = bearer(client)
    assert client.get(SEAT, headers=student).json() == {
        "id": "seat-demo-101-01",
        "room_id": "room-demo-101",
        "number": "01",
        "outlet_type": "fixed",
        "active": True,
        "room_active": True,
    }
    endpoint = "/api/v1/internal/seats/seat-demo-101-04"
    assert client.get(endpoint, headers={"X-Service-Token": M2_SERVICE_TOKEN}).status_code == 403
    internal = client.get(endpoint, headers={"X-Service-Token": M3_SERVICE_TOKEN})
    assert internal.status_code == 200 and internal.json()["active"] is False


def test_catalogue_registration_keeps_unreconciled_rooms_and_seats_inactive(client, owner):
    admin = bearer(client, "DEMO-ADMIN-001")
    assert client.post(ROOMS, json=ROOM_DATA, headers=admin).status_code == 403
    permit(owner, "catalogue.manage")
    bad = {**ROOM_DATA, "opening_hours": {"monday": [{"opens": "22:00", "closes": "08:00"}]}}
    assert client.post(ROOMS, json=bad, headers=admin).status_code == 422
    unknown = {**ROOM_DATA, "ownership": "department", "department_id": "missing"}
    assert client.post(ROOMS, json=unknown, headers=admin).status_code == 404
    new_room = client.post(ROOMS, json=ROOM_DATA, headers=admin)
    assert new_room.status_code == 201
    room = new_room.json()
    assert room["active"] is False
    assert client.post(ROOMS, json=ROOM_DATA, headers=admin).status_code == 409
    seats = ROOMS + "/" + room["id"] + "/seats"
    created = client.post(
        seats, json={"number": "A01", "outlet_type": "power_track"}, headers=admin
    )
    assert created.status_code == 201 and created.json()["active"] is False
    change = {"name": "New name", "number": "221", "building": "Other building"}
    renamed = client.patch(ROOMS + "/" + room["id"], json=change, headers=admin)
    assert renamed.status_code == 200 and renamed.json()["id"] == room["id"]
    assert renamed.json()["number"] == "221"
    assert (
        client.patch(ROOMS + "/" + room["id"], json={"active": True}, headers=admin).status_code
        == 422
    )
    assert client.get("/api/v1/rooms", headers=admin).json()["total"] == 3
    with owner.connect() as connection:
        actions = connection.execute(
            text("SELECT action FROM d.audit_events WHERE outcome='success'")
        ).scalars()
        assert {
            "catalogue.room.register",
            "catalogue.seat.register",
            "catalogue.room.rename",
        } <= set(actions)


def test_custom_roles_do_not_grant_permissions_the_administrator_lacks(client, owner):
    admin = bearer(client, "DEMO-ADMIN-001")
    payload = {"id": "catalogue-reader", "permissions": ["catalogue.room.read"]}
    assert client.post(ROLES, json=payload, headers=admin).status_code == 403
    permit(owner, "rbac.roles.manage")
    escalated = {"id": "catalogue-reader", "permissions": ["catalogue.manage"]}
    assert client.post(ROLES, json=escalated, headers=admin).status_code == 403
    created = client.post(ROLES, json=payload, headers=admin)
    assert created.status_code == 201 and created.json() == payload
    assert client.post(ROLES, json=payload, headers=admin).status_code == 409
    assert client.get(ROLES, headers=admin).json()["items"] == [payload]
    assert (
        client.put(
            ROLES + "/student/permissions", json={"permissions": []}, headers=admin
        ).status_code
        == 404
    )
    denied = bearer(client, "DEMO-DENIED-001")
    assert client.get("/api/v1/rooms", headers=denied).status_code == 403
    path = ROLES + "/catalogue-reader/members/user-denied"
    assert client.put(path, headers=admin).status_code == 204
    assert client.get("/api/v1/rooms", headers=denied).status_code == 200
    assert (
        client.put(
            ROLES + "/catalogue-reader/permissions", json={"permissions": []}, headers=admin
        ).status_code
        == 200
    )
    assert client.get("/api/v1/rooms", headers=denied).status_code == 403
    assert client.delete(path, headers=admin).status_code == 204


def test_admin_updates_inactive_room_hours_and_seat_indicators(client, owner):
    admin = bearer(client, "DEMO-ADMIN-001")
    permit(owner, "catalogue.manage")
    hours = {"monday": [{"opens": "07:30", "closes": "20:30"}]}
    active = ROOMS + "/room-demo-101/opening-hours"
    assert client.put(active, json={"opening_hours": hours}, headers=admin).status_code == 409
    inactive = ROOMS + "/room-demo-401/opening-hours"
    updated = client.put(inactive, json={"opening_hours": hours}, headers=admin)
    assert updated.status_code == 200 and updated.json()["opening_hours"] == hours
    inactive_seat = "/api/v1/admin/seats/seat-demo-101-04"
    changed = client.patch(
        inactive_seat, json={"number": "04A", "outlet_type": "fixed"}, headers=admin
    )
    assert changed.status_code == 200
    assert changed.json()["outlet_type"] == "fixed" and changed.json()["active"] is False


def test_local_system_administrator_fixture_can_use_configured_capabilities(client):
    administrator = bearer(client, "DEMO-SYSTEM-ADMIN-001")
    result = client.get("/api/v1/auth/me", headers=administrator).json()
    assert {"catalogue.manage", "rbac.roles.manage", "audit.events.read"} <= set(
        result["permissions"]
    )


def test_room_and_seat_status_preserve_references_and_independent_flags(client, owner):
    room_id = "room-demo-101"
    seat_id = "seat-demo-101-01"
    room_path = ROOMS + "/" + room_id + "/active"
    seat_path = "/api/v1/admin/seats/" + seat_id + "/active"
    internal_room = "/api/v1/internal/rooms/" + room_id
    internal_seat = "/api/v1/internal/seats/" + seat_id
    service = {"X-Service-Token": M1_SERVICE_TOKEN}
    admin = bearer(client, "DEMO-SYSTEM-ADMIN-001")
    student = bearer(client)
    assert client.put(room_path, headers=student, json={"active": False}).status_code == 403
    assert client.get(internal_room, headers=student).status_code == 401
    assert client.get(internal_room, headers=service).json()["active"] is True

    result = client.put(room_path, headers=admin, json={"active": False})
    assert result.status_code == 200 and result.json()["active"] is False
    assert client.put(room_path, headers=admin, json={"active": False}).status_code == 200
    assert client.get(internal_room, headers=service).json()["id"] == room_id
    by_seat = client.get(internal_seat, headers=service).json()
    assert by_seat["active"] is True and by_seat["room_active"] is False
    assert client.get("/api/v1/rooms", headers=student).json()["total"] == 2

    assert client.put(seat_path, headers=admin, json={"active": False}).status_code == 200
    assert client.put(room_path, headers=admin, json={"active": True}).status_code == 200
    by_seat = client.get(internal_seat, headers=service).json()
    assert by_seat["id"] == seat_id and by_seat["room_id"] == room_id
    assert by_seat["active"] is False and by_seat["room_active"] is True
    assert client.put(seat_path, headers=admin, json={"active": True}).json()["active"] is True
    with owner.connect() as connection:
        actions = connection.execute(
            text("""SELECT action FROM d.audit_events
                    WHERE action IN ('catalogue.room.deactivate', 'catalogue.seat.deactivate')""")
        ).scalars()
        assert sorted(actions) == ["catalogue.room.deactivate", "catalogue.seat.deactivate"]
