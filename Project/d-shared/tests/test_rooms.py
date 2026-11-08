import pytest
from conftest import bearer


@pytest.mark.parametrize("identifier", ["DEMO-STUDENT-001", "DEMO-TEACHER-001", "DEMO-ADMIN-001"])
def test_permitted_roles_see_active_rooms_in_all_departments(client, identifier):
    response = client.get("/api/v1/rooms", headers=bearer(client, identifier))
    assert response.status_code == 200
    data = response.json()
    assert data["total"] == 3
    assert [room["id"] for room in data["items"]] == [
        "room-demo-101",
        "room-demo-201",
        "room-demo-301",
    ]
    assert {r["department_id"] for r in data["items"]} == {None, "department-a", "department-b"}
    assert all("reservable" not in room and "password" not in room for room in data["items"])


def test_authenticated_user_without_permission_is_denied(client):
    response = client.get("/api/v1/rooms", headers=bearer(client, "DEMO-DENIED-001"))
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "PERMISSION_DENIED"


def test_pagination_is_stable_and_empty_page_is_valid(client):
    headers = bearer(client)
    first = client.get("/api/v1/rooms?limit=2", headers=headers).json()
    second = client.get("/api/v1/rooms?limit=2&offset=2", headers=headers).json()
    assert len(first["items"]) == 2
    assert len(second["items"]) == 1
    assert {r["id"] for r in first["items"]}.isdisjoint(r["id"] for r in second["items"])
    assert client.get("/api/v1/rooms?offset=3", headers=headers).json()["items"] == []


@pytest.mark.parametrize("query", ["limit=0", "limit=101", "offset=-1"])
def test_invalid_pagination_is_rejected(client, query):
    assert client.get("/api/v1/rooms?" + query, headers=bearer(client)).status_code == 422


def test_sensitive_responses_cannot_be_cached(client):
    headers = bearer(client)
    for route in ["/api/v1/auth/me", "/api/v1/rooms"]:
        assert client.get(route, headers=headers).headers["Cache-Control"] == "no-store"
