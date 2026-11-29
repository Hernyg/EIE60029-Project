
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

        raise NotImplementedError(
            "Authorized classroom application submission is not implemented yet."
        )

class FakeTeacherIdentity:
    def is_teacher_authorized(self, actor_id, room_id):
        return actor_id == "user-teacher" and room_id == "room-demo-101"


def test_authorized_teacher_creates_pending_application():
    repository = RecordingRepository()
    service = ApplicationService(
        repository=repository,
        identity=FakeTeacherIdentity(),
    )

    request = ApplicationRequest(
        room_id="room-demo-101",
        starts_at=datetime(2026, 12, 5, 14, 0, tzinfo=UTC),
        ends_at=datetime(2026, 12, 5, 16, 0, tzinfo=UTC),
        purpose="Academic meeting",
    )

    application = service.submit(
        actor_id="user-teacher",
        request=request,
    )

    assert len(repository.saved) == 1
    assert repository.saved[0] == application
    assert application.status == "pending_level_1"
