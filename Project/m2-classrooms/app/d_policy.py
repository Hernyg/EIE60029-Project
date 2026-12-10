"""M2 consumer of D's EIE-69 room policy and live approver authority."""

from typing import Literal
from urllib.parse import quote

import httpx
from pydantic import BaseModel, ConfigDict, ValidationError

from app.clients import ApprovalSnapshot
from app.errors import Problem


class AuthorityResponse(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")
    room_id: str
    stage: Literal[1, 2]
    allowed: Literal[True]


class DRoomPolicy:
    def __init__(self, client: httpx.Client, base_url: str, service_token: str):
        self.client = client
        self.base_url = base_url.rstrip("/") + "/api/v1/rooms/"
        self.service_token = service_token

    @staticmethod
    def unavailable():
        raise Problem(503, "ROOM_POLICY_UNAVAILABLE", "D could not verify the room policy.")

    def request(self, room_id, suffix, *, token=None, params=None):
        if not self.service_token:
            self.unavailable()
        headers = {"X-Service-Token": self.service_token}
        if token is not None:
            if not token:
                raise Problem(401, "UNAUTHENTICATED", "A current D session is required.")
            headers["Authorization"] = f"Bearer {token}"
        try:
            response = self.client.get(
                self.base_url + quote(room_id, safe="") + suffix,
                headers=headers,
                params=params,
            )
        except httpx.RequestError:
            self.unavailable()
        if response.status_code == 200:
            return response
        try:
            error_code = response.json()["error"]["code"]
        except (ValueError, KeyError, TypeError):
            self.unavailable()
        if response.status_code == 404 and error_code == "ROOM_APPROVAL_POLICY_NOT_FOUND":
            if token is None:
                raise Problem(422, "ROOM_UNAVAILABLE", "The room is unavailable for approval.")
            # A room may have become inactive while a request is pending. No
            # cancellation or override policy is agreed for that case.
            self.unavailable()
        if response.status_code == 401 and error_code == "UNAUTHENTICATED" and token is not None:
            raise Problem(401, "UNAUTHENTICATED", "A current D session is required.")
        if response.status_code == 403 and error_code == "PASSWORD_CHANGE_REQUIRED":
            raise Problem(403, "PASSWORD_CHANGE_REQUIRED", "Change the temporary password in D.")
        if response.status_code == 403 and error_code == "PERMISSION_DENIED" and token is not None:
            return None
        self.unavailable()

    def can_submit(self, actor, request):
        return "classroom.application.submit" in actor.permissions

    def can_withdraw(self, actor, application):
        return actor.id == application.applicant_id

    def approval_snapshot(self, room_id):
        response = self.request(room_id, "/approval-policy")
        try:
            snapshot = ApprovalSnapshot.model_validate_json(response.content)
        except ValidationError:
            self.unavailable()
        if snapshot.room_id != room_id:
            self.unavailable()
        return snapshot

    def can_decide(self, actor, token, room_id, stage):
        response = self.request(
            room_id, "/approval-authority", token=token, params={"stage": stage}
        )
        if response is None:
            return False
        try:
            authority = AuthorityResponse.model_validate_json(response.content)
        except ValidationError:
            self.unavailable()
        if authority.room_id != room_id or authority.stage != stage:
            self.unavailable()
        return True
