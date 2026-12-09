from typing import Literal

from pydantic import BaseModel, Field


class LoginResult(BaseModel):
    user_id: str
    expires_in: int
    password_change_required: bool
    access_token: str | None = None
    token_type: Literal["Bearer"] | None = None


class Identity(BaseModel):
    id: str
    identifier: str
    department_id: str | None
    roles: list[str]
    permissions: list[str]
    password_change_required: bool


class OpeningInterval(BaseModel):
    opens: str = Field(pattern=r"^([01][0-9]|2[0-3]):[0-5][0-9]$")
    closes: str = Field(pattern=r"^([01][0-9]|2[0-3]):[0-5][0-9]$")


class Room(BaseModel):
    id: str
    building: str
    number: str
    name: str
    ownership: Literal["university", "department"]
    department_id: str | None
    opening_hours: dict[str, list[OpeningInterval]]
    booking_modes: list[Literal["seat", "whole_room"]]
    active: bool
    time_zone: Literal["Asia/Shanghai"]


class RoomList(BaseModel):
    items: list[Room]
    total: int = Field(ge=0)
    limit: int = Field(ge=1, le=100)
    offset: int = Field(ge=0)


class RoomApprovalPolicy(BaseModel):
    room_id: str
    policy_revision: int = Field(ge=1)
    required_stages: list[Literal[1, 2]]


class RoomApprovalAuthority(BaseModel):
    room_id: str
    stage: Literal[1, 2]
    allowed: Literal[True]


class RepairTechnician(BaseModel):
    id: str
    identifier: str


class RepairTechnicianList(BaseModel):
    items: list[RepairTechnician]
    total: int
    limit: int
    offset: int


class ErrorDetail(BaseModel):
    code: str
    message: str


class ErrorResult(BaseModel):
    error: ErrorDetail


ERROR_RESPONSES = {code: {"model": ErrorResult} for code in [400, 401, 403, 422, 429, 503]}
