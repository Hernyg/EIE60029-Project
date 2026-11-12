"""HTTP client for D. M1 never reads another module's database (AGENTS.md)."""

import httpx


class Unauthenticated(Exception):
    """D rejected the session credential."""


class Forbidden(Exception):
    """D accepted the session but denied the request."""


class Unavailable(Exception):
    """D did not give a trustworthy answer (timeout, 5xx, malformed body)."""


class DirectoryClient:
    """Identity and room catalogue from D's public API (Project/contracts/d-api.md)."""

    def __init__(self, base_url, http):
        self.base_url = base_url.rstrip("/")
        self.http = http

    def _get(self, path, authorization, params=None):
        try:
            response = self.http.get(
                self.base_url + path, headers={"Authorization": authorization}, params=params
            )
        except httpx.HTTPError as exc:
            raise Unavailable("D is unreachable") from exc
        if response.status_code == 401:
            raise Unauthenticated()
        if response.status_code == 403:
            raise Forbidden()
        if response.status_code != 200:
            raise Unavailable(f"D returned {response.status_code}")
        try:
            return response.json()
        except ValueError as exc:
            raise Unavailable("Invalid JSON from D") from exc

    def whoami(self, authorization):
        body = self._get("/api/v1/auth/me", authorization)
        if not isinstance(body, dict) or "id" not in body:
            raise Unavailable("Unexpected identity response from D")
        return {
            "id": body["id"],
            "roles": list(body.get("roles", [])),
            "department_id": body.get("department_id"),
            "password_change_required": bool(body.get("password_change_required")),
        }

    def rooms(self, authorization):
        """All active rooms visible to this user, keyed by ID. D omits inactive rooms."""
        rooms, offset = {}, 0
        while True:
            page = self._get("/api/v1/rooms", authorization, {"limit": 100, "offset": offset})
            try:
                items, total = page["items"], page["total"]
            except (KeyError, TypeError) as exc:
                raise Unavailable("Unexpected room list from D") from exc
            for room in items:
                rooms[room["id"]] = room
            offset += len(items)
            if not items or offset >= total:
                return rooms
