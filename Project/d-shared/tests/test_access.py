def test_room_catalogue_requires_authentication(client):
    response = client.get("/api/v1/rooms")
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "UNAUTHENTICATED"
