"""HTTP clients for the other modules. M3 never touches their databases (AGENTS.md)."""

from dataclasses import dataclass, field

import httpx


class Unauthenticated(Exception):
    """D rejected the session credential."""


class Forbidden(Exception):
    """D accepted the session but denied the request."""


class Unavailable(Exception):
    """The other module did not give a trustworthy answer (timeout, 5xx, bad body)."""


class AvailabilityRejected(Exception):
    def __init__(self, status, code, message=""):
        super().__init__(f"{status} {code} {message}")
        self.status, self.code, self.message = status, code, message


@dataclass
class Conflicts:
    bookings: list = field(default_factory=list)
    token: str = ""
    restrictions: list = field(default_factory=list)


class ConflictsChanged(Exception):
    def __init__(self, conflicts):
        super().__init__("conflicts changed since preview")
        self.conflicts = conflicts


def _json(response):
    try:
        return response.json()
    except ValueError as exc:
        raise Unavailable("Invalid JSON from upstream service") from exc


def _error_code(body):
    error = body.get("error") if isinstance(body, dict) else None
    return (error or {}).get("code", ""), (error or {}).get("message", "")


def _conflicts(body):
    """M1 returns the fresh list with the error. Accept details or top-level placement."""
    details = ((body.get("error") or {}).get("details")) or {}
    source = details if "bookings" in details or "conflict_token" in details else body
    bookings, restrictions = source.get("bookings", []), source.get("restrictions", [])
    if not isinstance(bookings, list) or not isinstance(restrictions, list):
        raise Unavailable("Unexpected M1 conflict response")
    if any(not isinstance(item, dict) for item in bookings + restrictions):
        raise Unavailable("Unexpected M1 conflict entries")
    return Conflicts(bookings, str(source.get("conflict_token", "")), restrictions)


class DirectoryClient:
    """Identity and room catalogue from D (public HTTP API only)."""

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
        return _json(response)

    def whoami(self, authorization):
        body = self._get("/api/v1/auth/me", authorization)
        if not isinstance(body, dict) or "id" not in body:
            raise Unavailable("Unexpected identity response from D")
        return {
            "id": body["id"],
            "identifier": body.get("identifier"),
            "roles": list(body.get("roles", [])),
            "permissions": list(body.get("permissions", [])),
            "password_change_required": bool(body.get("password_change_required", False)),
        }

    def room_exists(self, authorization, room_id):
        offset = 0
        while True:
            page = self._get("/api/v1/rooms", authorization, {"limit": 100, "offset": offset})
            if any(room["id"] == room_id for room in page["items"]):
                return True
            offset += len(page["items"])
            if not page["items"] or offset >= page["total"]:
                return False

    def resolve_technician(self, authorization, reference):
        body = self._get("/api/v1/repair-technicians", authorization, {"reference": reference})
        if not isinstance(body, dict) or not isinstance(body.get("items"), list):
            raise Unavailable("Unexpected technician directory response")
        items = body["items"]
        if not items:
            return None
        if len(items) != 1 or not isinstance(items[0].get("id"), str):
            raise Unavailable("Ambiguous technician directory response")
        return items[0]["id"]


class AvailabilityClient:
    """M1 restriction interface, following Notes/decisions/m1-availability-contract-proposal.md.

    That contract is a proposal, not an agreed or implemented API.
    """

    SOURCE = "M3_REPAIR"

    def __init__(self, base_url, http, service_token=""):
        self.base_url = base_url.rstrip("/")
        self.http = http
        self.service_token = service_token

    def _request(self, method, path, acting_user, **kwargs):
        headers = {"X-Acting-User": acting_user}
        if self.service_token:
            headers["Authorization"] = "Bearer " + self.service_token
        try:
            response = self.http.request(method, self.base_url + path, headers=headers, **kwargs)
        except httpx.HTTPError as exc:
            raise Unavailable("M1 is unreachable") from exc
        if response.status_code >= 500:
            raise Unavailable(f"M1 returned {response.status_code}")
        return response

    @staticmethod
    def _stamp(value):
        return value.isoformat()

    def preview(self, room_id, starts_at, acting_user):
        response = self._request(
            "GET",
            f"/api/v1/rooms/{room_id}/conflicts",
            acting_user,
            params={"starts_at": self._stamp(starts_at)},
        )
        if response.status_code != 200:
            code, message = _error_code(_json(response))
            raise AvailabilityRejected(response.status_code, code, message)
        body = _json(response)
        if (
            not isinstance(body, dict)
            or "restrictions" not in body
            or "bookings" not in body
            or not isinstance(body.get("conflict_token"), str)
            or not body["conflict_token"]
        ):
            raise Unavailable("Incomplete M1 conflict response")
        return _conflicts(body)

    def restrict(self, ticket_id, room_id, starts_at, *, occupants, token, reason, acting_user):
        """Create the room restriction. The caller's ticket ID is the idempotency key."""
        response = self._request(
            "PUT",
            f"/api/v1/restrictions/{self.SOURCE}/{ticket_id}",
            acting_user,
            json={
                "room_id": room_id,
                "starts_at": self._stamp(starts_at),
                "ends_at": None,
                "on_booking_conflict": "cancel",
                "checked_in_occupants": occupants,
                "conflict_token": token,
                "reason": reason,
            },
        )
        if response.status_code in (200, 201):
            body = _json(response)
            return list(body.get("cancelled_bookings", []))
        body = _json(response)
        code, message = _error_code(body)
        if response.status_code == 409 and code == "CONFLICTS_CHANGED":
            raise ConflictsChanged(_conflicts(body))
        raise AvailabilityRejected(response.status_code, code, message)

    def release(self, ticket_id, reason, acting_user):
        """Release only this ticket's restriction. Safe to repeat (204 every time)."""
        response = self._request(
            "DELETE",
            f"/api/v1/restrictions/{self.SOURCE}/{ticket_id}",
            acting_user,
            params={"reason": reason},
        )
        if response.status_code != 204:
            code, message = _error_code(_json(response))
            raise AvailabilityRejected(response.status_code, code, message)

    def status(self, ticket_id, acting_user):
        response = self._request(
            "GET", f"/api/v1/restrictions/{self.SOURCE}/{ticket_id}", acting_user
        )
        if response.status_code == 404:
            return None
        if response.status_code != 200:
            code, message = _error_code(_json(response))
            raise AvailabilityRejected(response.status_code, code, message)
        return _json(response)


__all__ = [
    "AvailabilityClient",
    "AvailabilityRejected",
    "Conflicts",
    "ConflictsChanged",
    "DirectoryClient",
    "Forbidden",
    "Unauthenticated",
    "Unavailable",
]
