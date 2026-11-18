from datetime import timedelta

import pytest
from conftest import api_login, bearer
from sqlalchemy import text


def test_valid_login_reads_identity_but_does_not_store_raw_token(client, owner):
    response = api_login(client)
    assert response.status_code == 200
    token = response.json()["access_token"]
    me = client.get("/api/v1/auth/me", headers={"Authorization": "Bearer " + token})
    assert me.status_code == 200
    assert me.json()["identifier"] == "DEMO-STUDENT-001"
    assert "catalogue.room.read" in me.json()["permissions"]
    with owner.connect() as connection:
        stored = connection.execute(text("SELECT token_hash FROM d.sessions")).scalar_one()
    assert stored != token


@pytest.mark.parametrize(
    "identifier,password",
    [
        ("DEMO-STUDENT-001", "wrong"),
        ("NOT-A-USER", "wrong"),
        ("DEMO-DISABLED-001", "Synthetic-test-password-123!"),
    ],
)
def test_invalid_login_is_generic_and_creates_no_session(client, owner, identifier, password):
    response = api_login(client, identifier, password)
    assert response.status_code == 401
    assert response.json() == {
        "error": {"code": "INVALID_CREDENTIALS", "message": "Invalid identifier or password."}
    }
    with owner.connect() as connection:
        assert connection.execute(text("SELECT count(*) FROM d.sessions")).scalar_one() == 0


def test_session_expiry_boundary(client, clock):
    headers = bearer(client)
    clock.now += timedelta(days=7) - timedelta(seconds=1)
    assert client.get("/api/v1/rooms", headers=headers).status_code == 200
    clock.now += timedelta(seconds=1)
    assert client.get("/api/v1/rooms", headers=headers).status_code == 401


def test_logout_revokes_session(client):
    headers = bearer(client)
    assert client.post("/api/v1/auth/logout", headers=headers).status_code == 204
    assert client.get("/api/v1/rooms", headers=headers).status_code == 401


def test_disabling_account_cannot_be_undone_by_reenabling_session(client, owner):
    headers = bearer(client)
    with owner.begin() as connection:
        connection.execute(text("UPDATE d.users SET active=false WHERE id='user-student'"))
    assert client.get("/api/v1/auth/me", headers=headers).status_code == 401
    with owner.begin() as connection:
        connection.execute(text("UPDATE d.users SET active=true WHERE id='user-student'"))
    assert client.get("/api/v1/auth/me", headers=headers).status_code == 401


def test_permission_removal_takes_effect_on_existing_session(client, owner):
    headers = bearer(client)
    assert client.get("/api/v1/rooms", headers=headers).status_code == 200
    with owner.begin() as connection:
        connection.execute(text("DELETE FROM d.role_permissions WHERE role_id='student'"))
    assert client.get("/api/v1/rooms", headers=headers).status_code == 403


def test_login_throttle_resets_using_clock(client, clock):
    for _ in range(5):
        assert api_login(client, password="wrong").status_code == 401
    response = api_login(client)
    assert response.status_code == 429
    assert int(response.headers["Retry-After"]) > 0
    clock.now += timedelta(seconds=60)
    assert api_login(client).status_code == 200


def test_cookie_login_and_logout_require_csrf(client):
    payload = {"identifier": "DEMO-STUDENT-001", "password": "Synthetic-test-password-123!"}
    headers = {"Origin": "http://testserver"}
    assert client.post("/api/v1/auth/login", json=payload, headers=headers).status_code == 403
    csrf = client.get("/api/v1/auth/csrf").json()["csrf_token"]
    headers["X-CSRF-Token"] = csrf
    response = client.post("/api/v1/auth/login", json=payload, headers=headers)
    assert response.status_code == 200
    assert "access_token" not in response.json()
    assert "httponly" in response.headers["set-cookie"].lower()
    assert client.get("/api/v1/rooms").status_code == 200
    assert client.post("/api/v1/auth/logout").status_code == 403
    assert client.post("/api/v1/auth/logout", headers=headers).status_code == 204
    assert client.get("/api/v1/rooms").status_code == 401


def test_cross_origin_login_cannot_force_a_session(client):
    response = client.post(
        "/api/v1/auth/login",
        headers={"Origin": "https://evil.example"},
        json={"identifier": "DEMO-STUDENT-001", "password": "x"},
    )
    assert response.status_code == 403
    assert not client.cookies.get("campus_session")


def test_conflicting_cookie_and_bearer_are_rejected(client):
    headers = bearer(client)
    client.cookies.set("campus_session", "a-different-session")
    assert client.get("/api/v1/rooms", headers=headers).status_code == 400


def test_temporary_password_account_cannot_list_rooms(client, owner):
    with owner.begin() as connection:
        connection.execute(
            text("""UPDATE d.users SET password_change_required=true
                                   WHERE id='user-student'""")
        )
    headers = bearer(client)
    assert client.get("/api/v1/auth/me", headers=headers).json()["password_change_required"]
    assert client.get("/api/v1/rooms", headers=headers).status_code == 403


def test_ta_retains_multiple_roles(client):
    headers = bearer(client, "DEMO-TA-001")
    assert client.get("/api/v1/auth/me", headers=headers).json()["roles"] == ["student", "teacher"]


def test_matching_but_forged_csrf_cookie_and_header_are_rejected(client):
    client.cookies.set("campus_csrf", "nonce.invalid-signature")
    response = client.post(
        "/api/v1/auth/login",
        headers={"Origin": "http://testserver", "X-CSRF-Token": "nonce.invalid-signature"},
        json={"identifier": "DEMO-STUDENT-001", "password": "Synthetic-test-password-123!"},
    )
    assert response.status_code == 403
    assert not client.cookies.get("campus_session")


def test_invalid_authorization_does_not_fall_back_to_cookie(client):
    client.cookies.set("campus_session", "not-a-session")
    assert client.get("/api/v1/rooms", headers={"Authorization": "Basic x"}).status_code == 401


@pytest.mark.parametrize(
    "role,permissions,room_status",
    [("dispatcher", ["catalogue.room.read"], 200), ("technician", [], 403)],
)
def test_m3_demo_accounts_expose_their_roles_and_room_access(
    client, role, permissions, room_status
):
    identifier = f"DEMO-{role.upper()}-001"
    headers = bearer(client, identifier)
    identity = client.get("/api/v1/auth/me", headers=headers)
    assert identity.status_code == 200
    assert identity.json()["id"] == f"user-{role}"
    assert identity.json()["roles"] == [role]
    assert identity.json()["permissions"] == permissions
    assert client.get("/api/v1/rooms", headers=headers).status_code == room_status


def test_temporary_password_change_revokes_all_sessions(client, owner):
    with owner.begin() as connection:
        connection.execute(
            text("UPDATE d.users SET password_change_required=true WHERE id='user-student'")
        )
    first, second = bearer(client), bearer(client)
    path = "/api/v1/auth/password"
    old = "Synthetic-test-password-123!"
    new = "Synthetic-replacement-456!"
    payload = {"current_password": old, "new_password": new}
    assert client.get("/api/v1/rooms", headers=first).status_code == 403
    assert (
        client.post(path, headers=first, json={**payload, "current_password": "wrong"}).status_code
        == 403
    )
    assert (
        client.post(path, headers=first, json={**payload, "new_password": old}).status_code == 422
    )
    assert (
        client.post(
            path, headers={**first, "Origin": "http://testserver"}, json=payload
        ).status_code
        == 403
    )
    assert client.get("/api/v1/rooms", headers=second).status_code == 403
    assert client.post(path, headers=first, json=payload).status_code == 204
    for headers in (first, second):
        assert client.get("/api/v1/auth/me", headers=headers).status_code == 401
    assert api_login(client).status_code == 401
    login = api_login(client, password=new)
    assert login.status_code == 200
    headers = {"Authorization": "Bearer " + login.json()["access_token"]}
    assert client.get("/api/v1/rooms", headers=headers).status_code == 200
    assert client.post(path, headers=headers, json=payload).status_code == 403


def test_password_change_throttles_repeated_current_password_failures(client, owner, clock):
    with owner.begin() as connection:
        connection.execute(
            text("UPDATE d.users SET password_change_required=true WHERE id='user-student'")
        )
    headers = bearer(client)
    path = "/api/v1/auth/password"
    payload = {"current_password": "wrong", "new_password": "Synthetic-replacement-456!"}
    for _ in range(5):
        assert client.post(path, headers=headers, json=payload).status_code == 403
    payload["current_password"] = "Synthetic-test-password-123!"
    response = client.post(path, headers=headers, json=payload)
    assert response.status_code == 429
    assert int(response.headers["Retry-After"]) > 0
    clock.now += timedelta(seconds=60)
    assert client.post(path, headers=headers, json=payload).status_code == 204
