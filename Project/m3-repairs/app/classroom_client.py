"""M3 transport for the EIE-48 draft M2 repair coordination contract."""

from typing import Literal
from urllib.parse import quote

import httpx
from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, ValidationError

from app.clients import Unavailable

PREFIX = "/api/v1/repair-coordination"
PAGE_SIZE = 100


class ClassroomRejected(Exception):
    def __init__(self, status, code):
        super().__init__(f"M2 rejected request ({status}, {code})")
        self.status, self.code = status, code


class ApprovalAttempt(BaseModel):
    model_config = ConfigDict(extra="forbid")

    application_id: str = Field(min_length=1, max_length=32)
    approval_attempt_id: str = Field(min_length=1, max_length=32)
    version: int = Field(ge=1, strict=True)


class Conflict(ApprovalAttempt):
    status: str = Field(min_length=1)
    starts_at: AwareDatetime
    ends_at: AwareDatetime


class ClassroomSnapshot(BaseModel):
    conflict_token: str = Field(min_length=1)
    items: list[Conflict]


class ConflictPage(ClassroomSnapshot):
    room_id: str
    starts_at: AwareDatetime
    ends_at: AwareDatetime | None
    total: int = Field(ge=0, strict=True)
    limit: int = Field(ge=1, le=100, strict=True)
    offset: int = Field(ge=0, strict=True)


class CancellationItem(BaseModel):
    application_id: str = Field(min_length=1)
    approval_attempt_id: str = Field(min_length=1)
    status: Literal["pending", "confirmed"]


class CancellationRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    ticket_id: str = Field(min_length=1, max_length=64)
    room_id: str = Field(min_length=1, max_length=64)
    starts_at: AwareDatetime
    ends_at: AwareDatetime | None = None
    m3_restriction_id: str = Field(min_length=1, max_length=64)
    applications: list[ApprovalAttempt]
    conflict_token: str = Field(min_length=1)
    reason: str = Field(min_length=1)


class CancellationResult(BaseModel):
    operation_id: str
    status: Literal["pending", "confirmed"]
    room_id: str
    ticket_id: str
    m3_restriction_id: str
    starts_at: AwareDatetime
    ends_at: AwareDatetime | None
    created_at: AwareDatetime
    confirmed_at: AwareDatetime | None
    items: list[CancellationItem]


class ClassroomClient:
    """Call M2 over HTTP. M3 must verify assignment before delegating a session."""

    def __init__(self, base_url, http, service_token):
        self.base_url = base_url.rstrip("/")
        self.http = http
        self.service_token = service_token

    def _request(self, method, path, model, *, authorization=None, **kwargs):
        if not self.base_url or not self.service_token:
            raise Unavailable("M2 coordination is not configured")
        headers = {"X-Service-Token": self.service_token}
        if authorization is not None:
            if not authorization.startswith("Bearer ") or not authorization[7:].strip():
                raise ClassroomRejected(401, "UNAUTHENTICATED")
            headers["Authorization"] = authorization
        try:
            response = self.http.request(
                method,
                self.base_url + PREFIX + path,
                headers=headers,
                follow_redirects=False,
                **kwargs,
            )
        except httpx.HTTPError:
            raise Unavailable("M2 is unreachable") from None
        if response.status_code >= 500 or 300 <= response.status_code < 400:
            raise Unavailable(f"M2 returned {response.status_code}")
        try:
            body = response.json()
            if response.status_code in (401, 403, 404, 409, 422):
                code = body["error"]["code"]
                if not isinstance(code, str) or not code:
                    raise ValueError
                raise ClassroomRejected(response.status_code, code)
            if response.status_code == 200:
                return model.model_validate(body)
        except (ValidationError, ValueError, KeyError, TypeError):
            raise Unavailable("Invalid M2 response") from None
        raise Unavailable(f"Unexpected M2 response ({response.status_code})")

    def preview(self, ticket_id, room_id, starts_at, authorization, *, ends_at=None):
        if not authorization:
            raise ClassroomRejected(401, "UNAUTHENTICATED")
        params = {
            "ticket_id": ticket_id,
            "room_id": room_id,
            "starts_at": starts_at.isoformat(),
            "limit": PAGE_SIZE,
            "offset": 0,
        }
        if ends_at is not None:
            params["ends_at"] = ends_at.isoformat()
        first = None
        items = []
        seen = set()
        while True:
            page = self._request(
                "GET",
                "/conflicts",
                ConflictPage,
                authorization=authorization,
                params=params,
            )
            if first is None:
                first = page
            if (
                (page.room_id, page.starts_at, page.ends_at) != (room_id, starts_at, ends_at)
                or page.offset != len(items)
                or page.limit != PAGE_SIZE
                or page.total != first.total
                or page.conflict_token != first.conflict_token
                or len(page.items) > min(PAGE_SIZE, page.total - len(items))
            ):
                raise Unavailable("Inconsistent M2 conflict pages")
            for item in page.items:
                if item.application_id in seen or item.ends_at <= item.starts_at:
                    raise Unavailable("Invalid M2 conflict entry")
                seen.add(item.application_id)
            items.extend(page.items)
            if len(items) == page.total:
                return ClassroomSnapshot(conflict_token=first.conflict_token, items=items)
            if not page.items or len(items) > 100_000:
                raise Unavailable("Incomplete M2 conflict snapshot")
            params.update(offset=len(items), expected_conflict_token=first.conflict_token)

    def cancel(self, operation_id, payload, authorization):
        if not authorization:
            raise ClassroomRejected(401, "UNAUTHENTICATED")
        request = CancellationRequest.model_validate(payload)
        result = self._operation(
            "POST",
            operation_id,
            authorization=authorization,
            json=request.model_dump(mode="json"),
        )
        return self._matching_result(result, request)

    @staticmethod
    def _matching_result(result, request):
        scope = ("ticket_id", "room_id", "m3_restriction_id", "starts_at", "ends_at")
        if any(getattr(result, field) != getattr(request, field) for field in scope) or {
            (item.application_id, item.approval_attempt_id) for item in result.items
        } != {(item.application_id, item.approval_attempt_id) for item in request.applications}:
            raise Unavailable("M2 returned a result for the wrong repair scope")
        return result

    def status(self, operation_id, payload=None):
        result = self._operation("GET", operation_id)
        if payload is not None:
            return self._matching_result(result, CancellationRequest.model_validate(payload))
        return result

    def _operation(self, method, operation_id, **kwargs):
        if not operation_id or len(operation_id) > 64 or operation_id in (".", ".."):
            raise ValueError("Invalid repair cancellation operation ID")
        result = self._request(
            method,
            f"/cancellations/{quote(operation_id, safe='')}",
            CancellationResult,
            **kwargs,
        )
        if (
            result.operation_id != operation_id
            or result.m3_restriction_id != result.ticket_id
            or (result.ends_at is not None and result.ends_at <= result.starts_at)
            or (result.status == "confirmed") != (result.confirmed_at is not None)
            or (result.status == "confirmed" and any(i.status != "confirmed" for i in result.items))
            or len({i.application_id for i in result.items}) != len(result.items)
        ):
            raise Unavailable("Inconsistent M2 cancellation result")
        return result
