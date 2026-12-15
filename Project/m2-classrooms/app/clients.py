from datetime import UTC, datetime, time
from typing import Literal, Protocol
from urllib.parse import quote
from zoneinfo import ZoneInfo

import httpx
from pydantic import (
    AwareDatetime,
    BaseModel,
    ConfigDict,
    Field,
    ValidationError,
    field_validator,
    model_validator,
)

from app.applications import ApplicationRequest, ClassroomApplication
from app.errors import Problem


class Actor(BaseModel):
    model_config = ConfigDict(strict=True)
    id: str = Field(min_length=1, max_length=64)
    roles: list[str]
    password_change_required: bool
    permissions: list[str] = Field(default_factory=list)


class ApprovalSnapshot(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")
    room_id: str
    policy_revision: int = Field(strict=True, ge=1)
    required_stages: list[Literal[1, 2]]

    @field_validator("required_stages", mode="before")
    @classmethod
    def exact_stage_types(cls, value):
        if not isinstance(value, list) or any(type(stage) is not int for stage in value):
            raise ValueError("Approval stages must be integers")
        return value

    @model_validator(mode="after")
    def ordered_stages(self):
        if self.required_stages not in ([1], [1, 2]):
            raise ValueError("Unsupported approval stages")
        return self


class RoomPolicy(Protocol):
    """D policy boundary: stages at submission, current authority at each decision."""

    def can_submit(self, actor: Actor, request: ApplicationRequest) -> bool: ...
    def can_decide(self, actor: Actor, token: str, room_id: str, stage: int) -> bool: ...
    def approval_snapshot(self, room_id: str) -> ApprovalSnapshot: ...
    def can_withdraw(self, actor: Actor, application: ClassroomApplication) -> bool: ...


class UnavailableRoomPolicy:
    def can_submit(self, actor, request):
        self.unavailable()

    def can_decide(self, actor, token, room_id, stage):
        self.unavailable()

    def approval_snapshot(self, room_id):
        self.unavailable()

    def can_withdraw(self, actor, application):
        self.unavailable()

    @staticmethod
    def unavailable():
        raise Problem(503, "ROOM_POLICY_UNAVAILABLE", "The room policy could not be verified.")


class OpeningInterval(BaseModel):
    model_config = ConfigDict(strict=True)
    opens: time
    closes: time


class Room(BaseModel):
    model_config = ConfigDict(strict=True)
    id: str
    active: bool
    booking_modes: list[str]
    time_zone: str
    opening_hours: dict[str, list[OpeningInterval]]


class RoomPage(BaseModel):
    items: list[Room] = Field(max_length=100)
    total: int = Field(ge=0, strict=True)


class DIdentity:
    def __init__(self, client, base_url):
        self.client, self.base_url = client, base_url.rstrip("/") + "/api/v1"

    def get(self, path, token, model, *, params=None):
        try:
            response = self.client.get(
                self.base_url + path, headers={"Authorization": f"Bearer {token}"}, params=params
            )
            if response.status_code == 401:
                raise Problem(401, "UNAUTHENTICATED", "A current D session is required.")
            if response.status_code == 403:
                raise Problem(403, "FORBIDDEN", "D denied access.")
            if response.status_code == 200:
                return model.model_validate_json(response.content)
        except (httpx.RequestError, ValidationError):
            pass
        raise Problem(503, "D_UNAVAILABLE", "D could not verify the request.")

    def actor(self, token):
        actor = self.get("/auth/me", token, Actor)
        if actor.password_change_required:
            raise Problem(403, "PASSWORD_CHANGE_REQUIRED", "Replace the temporary password in D.")
        return actor

    def check_room(self, token, application):
        offset = 0
        while offset <= 100_000:
            page = self.get("/rooms", token, RoomPage, params={"limit": 100, "offset": offset})
            for room in page.items:
                if room.id == application.room_id:
                    if not room.active or "whole_room" not in room.booking_modes:
                        break
                    if not self.is_open(room, application):
                        raise Problem(422, "OUTSIDE_OPENING_HOURS", "The room is closed then.")
                    return
            else:
                offset += len(page.items)
                if page.items and offset < page.total:
                    continue
                if not page.items and offset < page.total:
                    raise Problem(503, "D_UNAVAILABLE", "D returned an incomplete catalogue page.")
            break
        if offset > 100_000:
            raise Problem(503, "D_UNAVAILABLE", "The D catalogue could not be fully checked.")
        raise Problem(422, "ROOM_UNAVAILABLE", "The room is unavailable for whole-room booking.")

    @staticmethod
    def is_open(room, application):
        if room.time_zone != "Asia/Shanghai":
            raise Problem(503, "D_UNAVAILABLE", "D returned an unsupported room time zone.")
        zone = ZoneInfo(room.time_zone)
        start, end = application.starts_at.astimezone(zone), application.ends_at.astimezone(zone)
        weekdays = ("monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday")
        boundary = start
        # Advance only through touching intervals. A gap never permits a whole-room booking.
        while boundary < end:
            day = boundary.date()
            intervals = room.opening_hours.get(weekdays[day.weekday()], [])
            openings = []
            for interval in intervals:
                opens = datetime.combine(day, interval.opens, zone)
                closes = datetime.combine(day, interval.closes, zone)
                if opens <= boundary < closes:
                    openings.append(closes)
            if not openings:
                return False
            boundary = max(openings)
        return True


class Restriction(BaseModel):
    model_config = ConfigDict(strict=True)
    source_module: str
    source_record_id: str
    room_id: str
    starts_at: AwareDatetime
    ends_at: AwareDatetime
    on_booking_conflict: str
    checked_in_occupants: str
    reason: str | None
    status: str


class ReleasedRestriction(BaseModel):
    model_config = ConfigDict(strict=True)
    source_module: str
    source_record_id: str
    status: str
    release_reason: str | None


class ConflictingRestriction(BaseModel):
    model_config = ConfigDict(strict=True)
    source_module: str
    source_record_id: str = Field(min_length=1)
    starts_at: AwareDatetime
    ends_at: AwareDatetime | None


class ConflictPreview(BaseModel):
    model_config = ConfigDict(strict=True)
    room_id: str
    bookings: list[dict]
    restrictions: list[ConflictingRestriction]
    conflict_token: str


M1_CONFLICTS = {
    "ALREADY_RELEASED",
    "IDEMPOTENCY_MISMATCH",
    "BOOKING_CONFLICT",
    "CONFLICTS_CHANGED",
    "ROOM_UNDER_REPAIR",
    "ROOM_ALREADY_RESERVED",
}


class M1Gateway:
    def __init__(self, client, base_url, token, record_id=None):
        self.client, self.base_url = client, base_url.rstrip("/") + "/api/v1"
        self.token, self.record_id = token, record_id

    def request(self, method, path, *, actor_id=None, **kwargs):
        if not self.token:
            raise self.unavailable()
        headers = {"Authorization": f"Bearer {self.token}"}
        if actor_id is not None:
            headers["X-Acting-User"] = actor_id
        try:
            return self.client.request(method, self.base_url + path, headers=headers, **kwargs)
        except httpx.RequestError:
            raise self.unavailable() from None

    @staticmethod
    def unavailable():
        return Problem(503, "M1_UNAVAILABLE", "M1 could not confirm the availability operation.")

    @property
    def path(self):
        return f"/restrictions/M2_APPROVAL/{self.record_id}"

    def preview(self, room_id, starts_at, ends_at):
        params = {"starts_at": starts_at.astimezone(UTC).isoformat()}
        if ends_at is not None:
            params["ends_at"] = ends_at.astimezone(UTC).isoformat()
        response = self.request(
            "GET", f"/rooms/{quote(room_id, safe='')}/conflicts", params=params
        )
        if response.status_code != 200:
            raise self.unavailable()
        try:
            preview = ConflictPreview.model_validate_json(response.content)
        except ValidationError:
            raise self.unavailable() from None
        if preview.room_id != room_id or any(
            r.source_module not in ("M3_REPAIR", "M2_APPROVAL") for r in preview.restrictions
        ):
            raise self.unavailable()
        return preview

    def check_repairs(self, application):
        preview = self.preview(
            application.room_id, application.starts_at, application.ends_at
        )
        if any(r.source_module == "M3_REPAIR" for r in preview.restrictions):
            raise Problem(409, "ROOM_UNDER_REPAIR", "The room is under repair for that period.")

    @staticmethod
    def period(application):
        return {
            "starts_at": application.starts_at.astimezone(UTC).isoformat(),
            "ends_at": application.ends_at.astimezone(UTC).isoformat(),
        }

    def create_restriction(self, *, application, actor_id):
        body = {
            **self.period(application),
            "room_id": application.room_id,
            "on_booking_conflict": "reject",
            "checked_in_occupants": "remain",
        }
        try:
            response = self.request("PUT", self.path, actor_id=actor_id, json=body)
        except Problem:
            response = None
        if response is not None:
            if response.status_code in (200, 201) and self.matches(response, application):
                return {"status_code": response.status_code}
            if response.status_code == 409:
                try:
                    code = response.json()["error"]["code"]
                except (ValueError, KeyError, TypeError):
                    code = None
                if isinstance(code, str) and code in M1_CONFLICTS:
                    raise Problem(409, code, "M1 refused the room restriction.")
        # After an ambiguous write, only an exact active record confirms success.
        status = self.request("GET", self.path)
        if status.status_code == 200 and self.matches(status, application):
            return {"status_code": 200}
        raise self.unavailable()

    def matches(self, response, application):
        try:
            item = Restriction.model_validate_json(response.content)
        except ValidationError:
            return False
        return (
            item.status == "active"
            and item.source_module == "M2_APPROVAL"
            and item.source_record_id == self.record_id
            and item.room_id == application.room_id
            and item.starts_at == application.starts_at
            and item.ends_at == application.ends_at
            and item.on_booking_conflict == "reject"
            and item.checked_in_occupants == "remain"
            and item.reason is None
        )

    def release(self, *, actor_id, reason):
        try:
            response = self.request(
                "DELETE", self.path, actor_id=actor_id, params={"reason": reason}
            )
        except Problem as error:
            if error.code != "M1_UNAVAILABLE":
                raise
        else:
            if response.status_code == 204:
                return
            if response.status_code in (401, 403):
                raise self.unavailable()

        # A lost DELETE response is resolved only by M1's source-owned status API.
        # A missing record, malformed body, or a different release reason stays pending.
        status = self.request("GET", self.path)
        if status.status_code == 200:
            try:
                record = ReleasedRestriction.model_validate_json(status.content)
            except ValidationError:
                raise self.unavailable() from None
            if (
                record.source_module == "M2_APPROVAL"
                and record.source_record_id == self.record_id
                and record.status == "released"
                and record.release_reason == reason
            ):
                return
        raise self.unavailable()
