"""HTTP client for D. M1 never reads another module's database (AGENTS.md)."""

from urllib.parse import quote

import httpx
from pydantic import ValidationError

from app.schemas import CatalogueSeat


class Unauthenticated(Exception):
    """D rejected the session credential."""


class Forbidden(Exception):
    """D accepted the session but denied the request."""


class Unavailable(Exception):
    """D did not give a trustworthy answer (timeout, 5xx, malformed body)."""


class DirectoryClient:
    """Identity and room catalogue from D's public API (Project/contracts/d-api.md)."""

    def __init__(self, base_url, http, service_token=""):
        self.base_url = base_url.rstrip("/")
        self.http = http
        self.service_token = service_token

    def _get(self, path, headers, params=None, *, allow_missing=False):
        try:
            response = self.http.get(self.base_url + path, headers=headers, params=params)
        except httpx.HTTPError as exc:
            raise Unavailable("D is unreachable") from exc
        if response.status_code == 401:
            raise Unauthenticated()
        if response.status_code == 403:
            raise Forbidden()
        if response.status_code == 404 and allow_missing:
            return None
        if response.status_code != 200:
            raise Unavailable(f"D returned {response.status_code}")
        try:
            return response.json()
        except ValueError as exc:
            raise Unavailable("Invalid JSON from D") from exc

    def whoami(self, authorization):
        body = self._get("/api/v1/auth/me", {"Authorization": authorization})
        if not isinstance(body, dict) or "id" not in body:
            raise Unavailable("Unexpected identity response from D")
        permissions = body.get("permissions", [])
        if not isinstance(permissions, list) or not all(
            isinstance(permission, str) for permission in permissions
        ):
            raise Unavailable("Unexpected permissions response from D")
        return {
            "id": body["id"],
            "roles": list(body.get("roles", [])),
            "permissions": permissions,
            "department_id": body.get("department_id"),
            "password_change_required": bool(body.get("password_change_required")),
        }

    def rooms(self, authorization):
        """All active rooms visible to this user, keyed by ID. D omits inactive rooms."""
        rooms, offset = {}, 0
        while True:
            page = self._get(
                "/api/v1/rooms", {"Authorization": authorization}, {"limit": 100, "offset": offset}
            )
            try:
                items, total = page["items"], page["total"]
            except (KeyError, TypeError) as exc:
                raise Unavailable("Unexpected room list from D") from exc
            for room in items:
                rooms[room["id"]] = room
            offset += len(items)
            if not items or offset >= total:
                return rooms

    def seat_reference(self, authorization, seat_id):
        body = self._get(
            f"/api/v1/seats/{quote(seat_id, safe='')}",
            {"Authorization": authorization},
            allow_missing=True,
        )
        if body is None:
            return None
        result = self._parse_seat(body)
        if result["id"] != seat_id:
            raise Unavailable("Seat reference does not match the request")
        return result

    def room_seats(self, room_id):
        if not self.service_token:
            raise Unavailable("Seat catalogue service credential not configured")
        path = f"/api/v1/internal/rooms/{quote(room_id, safe='')}/seats"
        limit = 100
        result = []
        while True:
            page = self._get(
                path,
                {"X-Service-Token": self.service_token},
                {"limit": limit, "offset": len(result)},
            )
            if not isinstance(page, dict) or not isinstance(page.get("items"), list):
                raise Unavailable("Invalid seat catalogue page")
            seats = [self._parse_seat(item) for item in page["items"]]
            if any(seat["room_id"] != room_id for seat in seats):
                raise Unavailable("Seat returned for the wrong room")
            result.extend(seats)
            if len(seats) < limit:
                return result
            if len(result) > 100_000:
                raise Unavailable("Seat catalogue has too many results")

    @staticmethod
    def _parse_seat(record):
        try:
            return CatalogueSeat.model_validate(record).model_dump()
        except ValidationError as exc:
            raise Unavailable("Invalid seat catalogue record") from exc
