
from datetime import UTC, datetime

import pytest

from app.applications import (
    ApplicationForbidden,
    ApplicationRequest,
    ApplicationService,
)


class FakeIdentity:
    """Simula uma resposta negativa do serviço de permissões D."""

    def is_teacher_authorized(self, actor_id, room_id):
        return False


class RecordingRepository:
    """Registra tentativas de salvar aplicações durante o teste."""

    def __init__(self):
        self.saved = []

    def save(self, application):
        self.saved.append(application)


def test_student_cannot_submit_classroom_application():
    repository = RecordingRepository()
    service = ApplicationService(
        repository=repository,
        identity=FakeIdentity(),
    )

    request = ApplicationRequest(
        room_id="room-demo-101",
        starts_at=datetime(2026, 12, 5, 14, 0, tzinfo=UTC),
        ends_at=datetime(2026, 12, 5, 16, 0, tzinfo=UTC),
        purpose="Study group meeting",
    )

    with pytest.raises(ApplicationForbidden):
        service.submit(actor_id="user-student", request=request)

    assert repository.saved == []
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