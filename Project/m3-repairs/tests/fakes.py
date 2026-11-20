"""Stand-ins for D and M1 at the HTTP transport only.

The real DirectoryClient and AvailabilityClient run unchanged, so request paths, headers and
bodies are exercised. These fakes follow D's committed API and Javid's M1 *proposal*; they do not
prove that the real M1 works, which needs real-network tests once M1 exists.
"""

import json
from urllib.parse import parse_qs, urlparse

import httpx

USERS = {
    "student": {"id": "user-student", "identifier": "DEMO-STUDENT-001", "roles": ["student"]},
    "student2": {"id": "user-student2", "identifier": "DEMO-STUDENT-002", "roles": ["student"]},
    "teacher": {"id": "user-teacher", "identifier": "DEMO-TEACHER-001", "roles": ["teacher"]},
    "admin": {"id": "user-admin", "identifier": "DEMO-ADMIN-001", "roles": ["administrator"]},
    "dispatcher": {
        "id": "user-dispatcher",
        "identifier": "DEMO-DISPATCH-001",
        "roles": ["dispatcher"],
    },
    "tech": {"id": "user-technician", "identifier": "DEMO-TECH-001", "roles": ["technician"]},
    "tech2": {"id": "user-technician2", "identifier": "DEMO-TECH-002", "roles": ["technician"]},
    "denied": {"id": "user-denied", "identifier": "DEMO-DENIED-001", "roles": ["no-catalogue"]},
}
ROOMS = ["room-demo-101", "room-demo-201", "room-demo-301"]


def error(status, code, message="", details=None):
    body = {"error": {"code": code, "message": message}}
    if details is not None:
        body["error"]["details"] = details
    return httpx.Response(status, json=body)


class FakeD:
    def __init__(self):
        self.down = False
        self.calls = []

    def user(self, request):
        header = request.headers.get("authorization", "")
        key = header.removeprefix("Bearer tok-")
        return USERS.get(key)

    def handle(self, request):
        self.calls.append((request.method, request.url.path))
        if self.down:
            raise httpx.ConnectError("D down")
        user = self.user(request)
        if user is None:
            return error(401, "UNAUTHENTICATED")
        if request.url.path == "/api/v1/auth/me":
            return httpx.Response(
                200,
                json={
                    **user,
                    "department_id": None,
                    "permissions": [],
                    "password_change_required": user.get("password_change_required", False),
                },
            )
        if request.url.path == "/api/v1/repair-technicians":
            if not set(user["roles"]) & {"dispatcher", "administrator"}:
                return error(403, "PERMISSION_DENIED")
            query = parse_qs(request.url.query.decode())
            ref = query.get("reference", [None])[0]
            items = [
                {"id": u["id"], "identifier": u["identifier"]}
                for u in USERS.values()
                if "technician" in u["roles"] and (ref is None or ref in (u["id"], u["identifier"]))
            ]
            return httpx.Response(200, json={"items": items, "total": len(items)})
        if request.url.path == "/api/v1/rooms":
            if "no-catalogue" in user["roles"]:
                return error(403, "PERMISSION_DENIED")
            query = parse_qs(request.url.query.decode())
            limit, offset = int(query["limit"][0]), int(query["offset"][0])
            items = [{"id": room} for room in ROOMS[offset : offset + limit]]
            return httpx.Response(
                200, json={"items": items, "total": len(ROOMS), "limit": limit, "offset": offset}
            )
        return error(404, "NOT_FOUND")


class FakeM1:
    """Javid's availability proposal (sections 2.1-2.4), reduced to what M3 calls."""

    def __init__(self):
        self.bookings = []  # {"booking_id", "room_id", "seat_id", ...}
        self.classrooms = []
        self.classroom_after_put = None
        self.restrictions = {}  # ticket id -> {"body", "status", "cancelled_bookings"}
        self.tombstones = set()
        self.calls = []  # (method, path, headers, query, body)
        self.down = False
        self.lose_next_put_response = False
        self.fail_release = False

    def token(self, room_id):
        ids = sorted(b["booking_id"] for b in self.bookings if b["room_id"] == room_id)
        return "tok:" + ",".join(ids)

    def conflicts(self, room_id):
        return {
            "room_id": room_id,
            "bookings": [dict(b) for b in self.bookings if b["room_id"] == room_id],
            "restrictions": list(self.classrooms),
            "conflict_token": self.token(room_id),
        }

    def active(self, ticket_id):
        item = self.restrictions.get(ticket_id)
        return item is not None and item["status"] == "active"

    def handle(self, request):
        path = request.url.path
        query = {k: v[0] for k, v in parse_qs(request.url.query.decode()).items()}
        body = json.loads(request.content) if request.content else None
        self.calls.append((request.method, path, dict(request.headers), query, body))
        if self.down:
            raise httpx.ConnectTimeout("M1 down")
        parts = path.strip("/").split("/")
        if request.method == "GET" and parts[-1] == "conflicts":
            return httpx.Response(200, json=self.conflicts(parts[-2]))
        if parts[:3] == ["api", "v1", "restrictions"]:
            if parts[3] != "M3_REPAIR":
                return error(403, "SOURCE_NOT_PERMITTED")
            ticket_id = parts[4]
            if request.method == "PUT":
                return self.put(ticket_id, body)
            if request.method == "DELETE":
                return self.delete(ticket_id)
            if request.method == "GET":
                item = self.restrictions.get(ticket_id)
                if item is None:
                    return error(404, "RESTRICTION_NOT_FOUND")
                return httpx.Response(
                    200,
                    json={
                        "status": item["status"],
                        **item["body"],
                        "cancelled_bookings": item["cancelled_bookings"],
                    },
                )
        return error(404, "NOT_FOUND")

    def put(self, ticket_id, body):
        if ticket_id in self.tombstones:
            return error(409, "ALREADY_RELEASED")
        existing = self.restrictions.get(ticket_id)
        comparable = {k: v for k, v in body.items() if k != "conflict_token"}
        if existing is not None:
            if existing["comparable"] != comparable:
                return error(409, "IDEMPOTENCY_MISMATCH")
            return httpx.Response(200, json={"cancelled_bookings": existing["cancelled_bookings"]})
        room_id = body["room_id"]
        if body["conflict_token"] != self.token(room_id):
            return error(409, "CONFLICTS_CHANGED", details=self.conflicts(room_id))
        cancelled = [b for b in self.bookings if b["room_id"] == room_id]
        self.bookings = [b for b in self.bookings if b["room_id"] != room_id]
        self.restrictions[ticket_id] = {
            "body": body,
            "comparable": comparable,
            "status": "active",
            "cancelled_bookings": cancelled,
        }
        if self.classroom_after_put is not None:
            self.classrooms.append(self.classroom_after_put)
            self.classroom_after_put = None
        if self.lose_next_put_response:
            self.lose_next_put_response = False
            raise httpx.ReadTimeout("response lost after M1 committed")
        return httpx.Response(
            201, json={"cancelled_bookings": cancelled, "notifications": "queued"}
        )

    def delete(self, ticket_id):
        if self.fail_release:
            return error(503, "SERVICE_UNAVAILABLE")
        item = self.restrictions.get(ticket_id)
        if item is not None:
            item["status"] = "released"
        self.tombstones.add(ticket_id)
        return httpx.Response(204)


def router(d, m1):
    def route(request):
        host = urlparse(str(request.url)).hostname
        return d.handle(request) if host == "d.test" else m1.handle(request)

    return httpx.MockTransport(route)
