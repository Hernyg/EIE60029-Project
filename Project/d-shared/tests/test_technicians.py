from conftest import bearer
from sqlalchemy import text


def test_directory_is_dispatch_only_and_matches_login_or_internal_id(client, owner):
    path = "/api/v1/repair-technicians"
    assert client.get(path).status_code == 401
    for identifier in ["DEMO-STUDENT-001", "DEMO-TECHNICIAN-001"]:
        assert client.get(path, headers=bearer(client, identifier)).status_code == 403
    headers = bearer(client, "DEMO-DISPATCHER-001")
    expected = [{"id": "user-technician", "identifier": "DEMO-TECHNICIAN-001"}]
    assert client.get(path, headers=headers).json()["items"] == expected
    for reference in ["user-technician", "DEMO-TECHNICIAN-001"]:
        assert (
            client.get(path, headers=headers, params={"reference": reference}).json()["items"]
            == expected
        )
    assert (
        client.get(path, headers=headers, params={"reference": "user-student"}).json()["items"]
        == []
    )
    with owner.begin() as conn:
        conn.execute(text("UPDATE d.users SET active=false WHERE id='user-technician'"))
    assert client.get(path, headers=headers).json()["items"] == []
