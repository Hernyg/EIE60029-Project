from datetime import datetime
from typing import Literal

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field

Status = Literal["submitted", "assigned", "in_repair", "pending_acceptance", "closed", "cancelled"]


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class ReportRequest(Strict):
    room_id: str = Field(min_length=1, max_length=64)
    seat_id: str | None = Field(default=None, max_length=64)
    description: str = Field(min_length=1, max_length=2000)
    category: str | None = Field(default=None, max_length=64)
    severity: Literal["normal", "safety_hazard"] = "normal"
    requester_id: str | None = Field(default=None, max_length=64)  # dispatcher/admin on behalf


class DispatchRequest(Strict):
    technician_id: str = Field(min_length=1, max_length=64)


class StartRequest(Strict):
    expected_completion: AwareDatetime
    occupant_decision: Literal["leave", "remain"] = "leave"
    confirm_cancellations: bool = False
    conflict_token: str | None = Field(default=None, max_length=256)
    confirm_classroom_cancellations: bool = False
    classroom_conflict_token: str | None = Field(default=None, max_length=256)


class CompleteRequest(Strict):
    note: str = Field(min_length=1, max_length=2000)


class RejectRequest(Strict):
    reason: str = Field(min_length=1, max_length=2000)


class CancelRequest(Strict):
    reason: str | None = Field(default=None, max_length=2000)


class RatingRequest(Strict):
    rating: int = Field(ge=1, le=5)
    comment: str | None = Field(default=None, max_length=2000)


class FollowupRequest(Strict):
    description: str = Field(min_length=1, max_length=2000)


class Ticket(BaseModel):
    id: str
    requester_id: str
    room_id: str
    seat_id: str | None
    description: str
    category: str | None
    severity: Literal["normal", "safety_hazard"]
    status: Status
    technician_id: str | None
    created_at: datetime
    assigned_at: datetime | None
    started_at: datetime | None
    expected_completion: datetime | None
    completed_at: datetime | None
    completion_note: str | None
    acceptance_deadline: datetime | None
    closed_at: datetime | None
    closure_reason: Literal["accepted", "auto_accepted"] | None
    cancel_reason: str | None
    cancelled_by: str | None
    reopen_count: int
    escalation_level: int
    occupant_decision: Literal["leave", "remain"] | None
    cancelled_bookings: list
    cancellations_confirmed_by: str | None
    linked_ticket_id: str | None
    rating: int | None
    rating_comment: str | None
    rated_at: datetime | None


class TicketList(BaseModel):
    items: list[Ticket]
    total: int = Field(ge=0)
    limit: int = Field(ge=1, le=100)
    offset: int = Field(ge=0)


class TicketEvent(BaseModel):
    id: int
    occurred_at: datetime
    actor_id: str | None
    transition: str
    from_status: str | None
    to_status: str | None
    outcome: Literal["allowed", "denied", "failed"]
    detail: dict


class ErrorDetail(BaseModel):
    code: str
    message: str
    details: dict | None = None


class ErrorResult(BaseModel):
    error: ErrorDetail


ERROR_RESPONSES = {
    code: {"model": ErrorResult} for code in [400, 401, 403, 404, 409, 422, 502, 503]
}
