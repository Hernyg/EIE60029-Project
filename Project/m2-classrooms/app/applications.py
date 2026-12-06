
from dataclasses import dataclass
from datetime import datetime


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

class ApplicationService:
    def __init__(self, repository, identity):
        self.repository = repository
        self.identity = identity

    def submit(self, actor_id: str, request: ApplicationRequest):
        if not self.identity.is_teacher_authorized(
            actor_id, request.room_id
        ):
            raise ApplicationForbidden(
                "User is not authorized to submit classroom applications."
            )

        if request.ends_at <= request.starts_at:
            raise ValueError(
                "Application end time must be after start time."
            )

        if not request.purpose.strip():
            raise ValueError(
                "Application purpose must not be empty."
            )

        application = ClassroomApplication(
            applicant_id=actor_id,
            room_id=request.room_id,
            starts_at=request.starts_at,
            ends_at=request.ends_at,
            purpose=request.purpose,
        )

        self.repository.save(application)
        return application