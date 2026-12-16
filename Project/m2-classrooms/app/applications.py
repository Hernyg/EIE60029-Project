from dataclasses import dataclass, field, replace
from datetime import datetime
from uuid import uuid4


class ApplicationForbidden(Exception):
    """Raised when a user is not authorized to request a classroom."""


@dataclass(frozen=True)
class ApplicationRequest:
    room_id: str
    starts_at: datetime
    ends_at: datetime
    purpose: str


@dataclass(frozen=True)
class ClassroomApplication:
    applicant_id: str
    room_id: str
    starts_at: datetime
    ends_at: datetime
    purpose: str
    status: str = "pending_level_1"
    rejection_reason: str | None = None
    required_stages: list[int] | None = None
    policy_revision: int | None = None
    application_id: str = field(default_factory=lambda: uuid4().hex)


class ApplicationService:
    def __init__(
        self,
        repository,
        identity,
        approval_policy=None,
        m1_gateway=None,
    ):
        self.repository = repository
        self.identity = identity
        self.approval_policy = approval_policy
        self.m1_gateway = m1_gateway

    def submit(self, actor_id: str, request: ApplicationRequest):
        if not self.identity.is_teacher_authorized(actor_id, request.room_id):
            raise ApplicationForbidden("User is not authorized to submit classroom applications.")

        if request.ends_at <= request.starts_at:
            raise ValueError("Application end time must be after start time.")

        if not request.purpose.strip():
            raise ValueError("Application purpose must not be empty.")

        required_stages = None
        policy_revision = None
        if self.approval_policy is not None:
            snapshot = self.approval_policy.approval_snapshot(request.room_id)
            if (
                snapshot.room_id != request.room_id
                or snapshot.required_stages not in ([1], [1, 2])
                or type(snapshot.policy_revision) is not int
                or snapshot.policy_revision < 1
            ):
                raise ValueError("Invalid approval policy.")
            required_stages = list(snapshot.required_stages)
            policy_revision = snapshot.policy_revision

        application = ClassroomApplication(
            applicant_id=actor_id,
            room_id=request.room_id,
            starts_at=request.starts_at,
            ends_at=request.ends_at,
            purpose=request.purpose,
            required_stages=required_stages,
            policy_revision=policy_revision,
        )

        self.repository.save(application)
        return application

    def reject(self, actor_id: str, application: ClassroomApplication, reason: str):
        rejected = self.rejection(actor_id, application, reason)
        self.repository.save(rejected)
        return rejected

    def rejection(self, actor_id: str, application: ClassroomApplication, reason: str):
        if application.status == "pending_level_1":
            stage = 1
        elif application.status == "pending_level_2":
            stage = 2
        else:
            raise ValueError("Application is not awaiting an approval decision.")

        if not self.identity.is_approver_authorized(actor_id, application.room_id, stage=stage):
            raise ApplicationForbidden("User is not authorized to reject classroom applications.")

        return replace(
            application,
            status="rejected",
            rejection_reason=reason,
        )

    def approve(self, actor_id: str, application: ClassroomApplication):
        final = self.is_final_approval(actor_id, application)
        return self.apply_approval(actor_id, application, final=final)

    def is_final_approval(self, actor_id: str, application: ClassroomApplication):
        if application.status == "pending_level_1":
            stage = 1
        elif application.status == "pending_level_2":
            stage = 2
        else:
            raise ValueError("Application is not awaiting approval.")

        if not self.identity.is_approver_authorized(actor_id, application.room_id, stage=stage):
            raise ApplicationForbidden("User is not authorized to approve classroom applications.")

        if self.approval_policy is None:
            raise ValueError("Approval policy is required.")

        levels = self.approval_policy.approval_levels(application.room_id)

        if levels not in (1, 2):
            raise ValueError("Invalid approval policy.")

        if stage == 2 and levels != 2:
            raise ValueError("Room does not require level 2 approval.")

        return stage == 2 or levels == 1

    def apply_approval(self, actor_id: str, application: ClassroomApplication, *, final: bool):
        if final:
            if self.m1_gateway is None:
                raise ValueError("M1 gateway is required for final approval.")

            result = self.m1_gateway.create_restriction(
                application=application,
                actor_id=actor_id,
            )

            if not isinstance(result, dict) or result.get("status_code") not in (200, 201):
                raise ValueError("M1 restriction was not confirmed.")

            approved = replace(
                application,
                status="approved",
            )

            self.repository.save(approved)
            return approved

        approved = replace(
            application,
            status="pending_level_2",
        )

        self.repository.save(approved)
        return approved
