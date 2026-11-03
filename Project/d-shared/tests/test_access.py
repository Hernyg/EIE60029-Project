from fastapi.testclient import TestClient

from app.main import create_app


def test_room_catalogue_requires_authentication():
    with TestClient(create_app()) as client:
        response = client.get("/api/v1/rooms")
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "UNAUTHENTICATED"
