from datetime import datetime
from typing import Literal

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, StrictBool

BookingStatus = Literal["upcoming", "checked_in", "completed", "cancelled", "no_show"]
OutletType = Literal["none", "fixed", "power_track"]


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class RebookingRequest(Strict):
    starts_at: AwareDatetime
    ends_at: AwareDatetime


class BookingRequest(RebookingRequest):
    seat_id: str = Field(min_length=1, max_length=64)


class CheckInRequest(Strict):
    code: str = Field(min_length=1, max_length=16)


class RoomCode(BaseModel):
    room_id: str
    date: str
    code: str


class Ban(BaseModel):
    starts_at: datetime
    ends_at: datetime
    level: int
    marks_in_window: int


class Allowance(BaseModel):
    used_minutes: int
    upcoming_minutes: int
    busiest_minutes: int
    limit_minutes: int
    window_hours: int


class Standing(BaseModel):
    violations_in_window: int
    ban: Ban | None
    allowance: Allowance


class Booking(BaseModel):
    id: str
    seat_id: str
    room_id: str
    starts_at: datetime
    ends_at: datetime
    status: BookingStatus
    created_at: datetime
    checked_in_at: datetime | None = None
    ended_at: datetime | None
    cancelled_at: datetime | None
    cancel_reason: Literal["user", "restriction"] | None
    cancelled_by_source_module: str | None
    cancelled_by_source_record_id: str | None


class BookingList(BaseModel):
    items: list[Booking]
    total: int = Field(ge=0)
    limit: int = Field(ge=1, le=100)
    offset: int = Field(ge=0)


class OperationsReservation(BaseModel):
    seat_id: str
    starts_at: datetime
    ends_at: datetime
    status: str


class OperationsReservations(BaseModel):
    items: list[OperationsReservation]
    total: int
    limit: int
    offset: int


class Seat(BaseModel):
    id: str
    room_id: str
    number: str
    outlet_type: OutletType
    active: bool


class CatalogueSeat(Seat):
    active: StrictBool
    room_active: StrictBool


class SeatAvailability(Seat):
    reservable: bool
    reasons: list[dict]


class Availability(BaseModel):
    starts_at: datetime
    ends_at: datetime
    seats: list[SeatAvailability]


class RestrictionRequest(Strict):
    room_id: str = Field(min_length=1, max_length=64)
    starts_at: AwareDatetime
    ends_at: AwareDatetime | None = None
    on_booking_conflict: Literal["reject", "cancel", "keep"] = "reject"
    checked_in_occupants: Literal["end", "remain"] = "remain"
    conflict_token: str | None = Field(default=None, max_length=256)
    reason: str | None = Field(default=None, max_length=500)


class ErrorDetail(BaseModel):
    code: str
    message: str
    details: dict | None = None


class ErrorResult(BaseModel):
    error: ErrorDetail


ERROR_RESPONSES = {code: {"model": ErrorResult} for code in [400, 401, 403, 404, 409, 422, 503]}
