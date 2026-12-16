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
    "operations": {
        "id": "user-operations",
        "roles": ["operations"],
        "permissions": ["reservations.operations.read"],
        "department_id": None,
    },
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
        self.seat_catalogue_down = False
        self.seats = {
            f"seat-demo-{number}-{index:02d}": {
                "id": f"seat-demo-{number}-{index:02d}",
                "room_id": f"room-demo-{number}",
                "number": f"{number}-{index:02d}",
                "outlet_type": outlet,
                "active": not (number == "101" and index == 4),
                "room_active": number != "401",
            }
            for number in ("101", "201", "301", "401")
            for index, outlet in enumerate(("fixed", "none", "power_track", "none"), start=1)
        }

    def handle(self, request):
        self.calls.append((request.method, request.url.path))
        if self.down:
            raise httpx.ConnectError("D down")
        if request.url.path.startswith("/api/v1/internal/rooms/"):
            if request.headers.get("X-Service-Token") != "test-m1-d-token":
                return error(401, "UNAUTHENTICATED")
            if self.seat_catalogue_down:
                return error(503, "TEMPORARILY_UNAVAILABLE")
            room = request.url.path.split("/")[-2]
            params = parse_qs(request.url.query.decode())
            limit, offset = int(params["limit"][0]), int(params["offset"][0])
            seats = [value for value in self.seats.values() if value["room_id"] == room]
            return httpx.Response(200, json={"items": seats[offset : offset + limit]})

        key = request.headers.get("authorization", "").removeprefix("Bearer tok-")
        user = USERS.get(key)
        if user is None:
            return error(401, "UNAUTHENTICATED")
        if request.url.path == "/api/v1/auth/me":
            return httpx.Response(200, json={**user, "password_change_required": False})
        if request.url.path.startswith("/api/v1/seats/"):
            if self.seat_catalogue_down:
                return error(503, "TEMPORARILY_UNAVAILABLE")
            seat = self.seats.get(request.url.path.split("/")[-1])
            return httpx.Response(200, json=seat) if seat else error(404, "SEAT_NOT_FOUND")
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
