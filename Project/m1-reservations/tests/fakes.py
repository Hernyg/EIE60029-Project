"""Stand-in for D at the HTTP transport only.

The real DirectoryClient runs unchanged, so paths, headers and response parsing are exercised.
Responses follow D's committed contract (Project/contracts/d-api.md). This does not prove that
the real D works with M1; that needs the live Compose checks.
"""

from urllib.parse import parse_qs

import httpx

HOURS = {
    day: [{"opens": "08:00", "closes": "22:00"}]
    for day in ["monday", "tuesday", "wednesday", "thursday", "friday"]
}
HOURS.update({"saturday": [], "sunday": []})

USERS = {
    "student": {"id": "user-student", "roles": ["student"], "department_id": "department-a"},
    "student2": {"id": "user-student2", "roles": ["student"], "department_id": "department-a"},
    "student_b": {"id": "user-student-b", "roles": ["student"], "department_id": "department-b"},
    "nodept": {"id": "user-nodept", "roles": ["student"], "department_id": None},
    "teacher": {"id": "user-teacher", "roles": ["teacher"], "department_id": "department-a"},
    "admin": {"id": "user-admin", "roles": ["administrator"], "department_id": "department-a"},
    "denied": {"id": "user-denied", "roles": ["no-catalogue"], "department_id": "department-a"},
}


def room(number, department=None):
    return {
        "id": f"room-demo-{number}",
        "building": "Demo Building A",
        "number": number,
        "name": f"Study Room {number}",
        "ownership": "department" if department else "university",
        "department_id": department,
        "opening_hours": HOURS,
        "booking_modes": ["seat", "whole_room"],
        "active": True,
        "time_zone": "Asia/Shanghai",
    }


# room-demo-401 is inactive in D, so D does not list it.
ROOMS = [room("101"), room("201", "department-a"), room("301", "department-b")]


def error(status, code):
    return httpx.Response(status, json={"error": {"code": code, "message": code}})


class FakeD:
    def __init__(self):
        self.down = False
        self.calls = []

    def handle(self, request):
        self.calls.append((request.method, request.url.path))
        if self.down:
            raise httpx.ConnectError("D down")
        key = request.headers.get("authorization", "").removeprefix("Bearer tok-")
        user = USERS.get(key)
        if user is None:
            return error(401, "UNAUTHENTICATED")
        if request.url.path == "/api/v1/auth/me":
            return httpx.Response(200, json={**user, "password_change_required": False})
        if request.url.path == "/api/v1/rooms":
            if "no-catalogue" in user["roles"]:
                return error(403, "PERMISSION_DENIED")
            query = parse_qs(request.url.query.decode())
            limit, offset = int(query["limit"][0]), int(query["offset"][0])
            return httpx.Response(
                200,
                json={
                    "items": ROOMS[offset : offset + limit],
                    "total": len(ROOMS),
                    "limit": limit,
                    "offset": offset,
                },
            )
        return error(404, "NOT_FOUND")
