
from datetime import UTC, datetime

import pytest

from app.applications import (
    ApplicationForbidden,
    ApplicationRequest,
    ApplicationService,
)
from app.clients import ApprovalSnapshot


class FakeIdentity:
    """Simula um usuário sem permissão para solicitar salas."""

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

    def is_approver_authorized(self, actor_id, room_id, stage):
        return False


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


def test_application_rejects_end_time_before_start_time():
    repository = RecordingRepository()
    service = ApplicationService(
        repository=repository,
        identity=FakeTeacherIdentity(),
    )

    request = ApplicationRequest(
        room_id="room-demo-101",
        starts_at=datetime(2026, 12, 7, 16, 0, tzinfo=UTC),
        ends_at=datetime(2026, 12, 7, 14, 0, tzinfo=UTC),
        purpose="Academic meeting",
    )

    with pytest.raises(ValueError):
        service.submit(
            actor_id="user-teacher",
            request=request,
        )

    assert repository.saved == []



def test_application_rejects_empty_purpose():
    repository = RecordingRepository()
    service = ApplicationService(
        repository=repository,
        identity=FakeTeacherIdentity(),
    )

    request = ApplicationRequest(
        room_id="room-demo-101",
        starts_at=datetime(2026, 12, 7, 14, 0, tzinfo=UTC),
        ends_at=datetime(2026, 12, 7, 16, 0, tzinfo=UTC),
        purpose="   ",
    )

    with pytest.raises(ValueError):
        service.submit(
            actor_id="user-teacher",
            request=request,
        )

    assert repository.saved == []



def test_unauthorized_user_cannot_reject_application():
    repository = RecordingRepository()
    service = ApplicationService(
        repository=repository,
        identity=FakeTeacherIdentity(),
    )

    request = ApplicationRequest(
        room_id="room-demo-101",
        starts_at=datetime(2026, 12, 7, 14, 0, tzinfo=UTC),
        ends_at=datetime(2026, 12, 7, 16, 0, tzinfo=UTC),
        purpose="Academic meeting",
    )

    application = service.submit(
        actor_id="user-teacher",
        request=request,
    )

    with pytest.raises(ApplicationForbidden):
        service.reject(
            actor_id="user-student",
            application=application,
            reason="Unauthorized decision",
        )

    assert application.status == "pending_level_1"
    assert repository.saved == [application]


def test_room_admin_can_reject_pending_application():
    class FakeRoomAdminIdentity(FakeTeacherIdentity):
        def is_approver_authorized(self, actor_id, room_id, stage):
            return (
                actor_id == "user-room-admin"
                and room_id == "room-demo-101"
                and stage == 1
            )

    repository = RecordingRepository()
    service = ApplicationService(
        repository=repository,
        identity=FakeRoomAdminIdentity(),
    )

    request = ApplicationRequest(
        room_id="room-demo-101",
        starts_at=datetime(2026, 12, 7, 14, 0, tzinfo=UTC),
        ends_at=datetime(2026, 12, 7, 16, 0, tzinfo=UTC),
        purpose="Academic meeting",
    )

    application = service.submit(
        actor_id="user-teacher",
        request=request,
    )

    rejected = service.reject(
        actor_id="user-room-admin",
        application=application,
        reason="Room unavailable",
    )

    assert rejected.status == "rejected"
    assert rejected.rejection_reason == "Room unavailable"
    assert application.status == "pending_level_1"
    assert repository.saved[-1] == rejected


def test_room_admin_approval_moves_to_second_level():
    class FakeRoomAdminIdentity(FakeTeacherIdentity):
        def is_approver_authorized(self, actor_id, room_id, stage):
            return (
                actor_id == "user-room-admin"
                and room_id == "room-demo-101"
                and stage == 1
            )

    class FakeTwoLevelPolicy:
        def approval_levels(self, room_id):
            return 2

        def approval_snapshot(self, room_id):
            return ApprovalSnapshot(room_id=room_id, policy_revision=1, required_stages=[1, 2])

    repository = RecordingRepository()
    service = ApplicationService(
        repository=repository,
        identity=FakeRoomAdminIdentity(),
        approval_policy=FakeTwoLevelPolicy(),
    )

    request = ApplicationRequest(
        room_id="room-demo-101",
        starts_at=datetime(2026, 12, 7, 14, 0, tzinfo=UTC),
        ends_at=datetime(2026, 12, 7, 16, 0, tzinfo=UTC),
        purpose="Academic meeting",
    )

    application = service.submit(
        actor_id="user-teacher",
        request=request,
    )

    approved = service.approve(
        actor_id="user-room-admin",
        application=application,
    )

    assert application.status == "pending_level_1"
    assert approved.status == "pending_level_2"
    assert repository.saved[-1] == approved



def test_room_admin_cannot_approve_second_level():
    class FakeRoomAdminIdentity(FakeTeacherIdentity):
        def is_approver_authorized(self, actor_id, room_id, stage):
            return (
                actor_id == "user-room-admin"
                and room_id == "room-demo-101"
                and stage == 1
            )

    class FakeTwoLevelPolicy:
        def approval_levels(self, room_id):
            return 2

        def approval_snapshot(self, room_id):
            return ApprovalSnapshot(room_id=room_id, policy_revision=1, required_stages=[1, 2])

    repository = RecordingRepository()
    service = ApplicationService(
        repository=repository,
        identity=FakeRoomAdminIdentity(),
        approval_policy=FakeTwoLevelPolicy(),
    )

    request = ApplicationRequest(
        room_id="room-demo-101",
        starts_at=datetime(2026, 12, 7, 14, 0, tzinfo=UTC),
        ends_at=datetime(2026, 12, 7, 16, 0, tzinfo=UTC),
        purpose="Academic meeting",
    )

    application = service.submit(
        actor_id="user-teacher",
        request=request,
    )

    pending_level_2 = service.approve(
        actor_id="user-room-admin",
        application=application,
    )

    with pytest.raises(ApplicationForbidden):
        service.approve(
            actor_id="user-room-admin",
            application=pending_level_2,
        )

    assert pending_level_2.status == "pending_level_2"
    assert repository.saved[-1] == pending_level_2


def test_campus_admin_can_reject_second_level_application():
    class FakeApprovers(FakeTeacherIdentity):
        def is_approver_authorized(self, actor_id, room_id, stage):
            return (
                room_id == "room-demo-101"
                and (
                    (actor_id == "user-room-admin" and stage == 1)
                    or (actor_id == "user-campus-admin" and stage == 2)
                )
            )

    class FakeTwoLevelPolicy:
        def approval_levels(self, room_id):
            return 2

        def approval_snapshot(self, room_id):
            return ApprovalSnapshot(room_id=room_id, policy_revision=1, required_stages=[1, 2])

    repository = RecordingRepository()
    service = ApplicationService(
        repository=repository,
        identity=FakeApprovers(),
        approval_policy=FakeTwoLevelPolicy(),
    )

    request = ApplicationRequest(
        room_id="room-demo-101",
        starts_at=datetime(2026, 12, 7, 14, 0, tzinfo=UTC),
        ends_at=datetime(2026, 12, 7, 16, 0, tzinfo=UTC),
        purpose="Academic meeting",
    )

    submitted = service.submit(
        actor_id="user-teacher",
        request=request,
    )

    pending_level_2 = service.approve(
        actor_id="user-room-admin",
        application=submitted,
    )

    rejected = service.reject(
        actor_id="user-campus-admin",
        application=pending_level_2,
        reason="Campus scheduling conflict",
    )

    assert rejected.status == "rejected"
    assert rejected.rejection_reason == "Campus scheduling conflict"
    assert pending_level_2.status == "pending_level_2"
    assert repository.saved[-1] == rejected


def test_each_application_has_unique_id():
    repository = RecordingRepository()
    service = ApplicationService(
        repository=repository,
        identity=FakeTeacherIdentity(),
    )

    request = ApplicationRequest(
        room_id="room-demo-101",
        starts_at=datetime(2026, 12, 7, 14, 0, tzinfo=UTC),
        ends_at=datetime(2026, 12, 7, 16, 0, tzinfo=UTC),
        purpose="Academic meeting",
    )

    first = service.submit(
        actor_id="user-teacher",
        request=request,
    )

    second = service.submit(
        actor_id="user-teacher",
        request=request,
    )

    assert first.application_id
    assert second.application_id
    assert first.application_id != second.application_id
    assert repository.saved == [first, second]


def test_final_approval_fails_when_m1_is_unavailable():
    class FakeRoomAdmin(FakeTeacherIdentity):
        def is_approver_authorized(self, actor_id, room_id, stage):
            return (
                actor_id == "user-room-admin"
                and room_id == "room-demo-101"
                and stage == 1
            )

    class FakeOneLevelPolicy:
        def approval_levels(self, room_id):
            return 1

        def approval_snapshot(self, room_id):
            return ApprovalSnapshot(room_id=room_id, policy_revision=1, required_stages=[1])

    class FailingM1Gateway:
        def __init__(self):
            self.calls = 0

        def create_restriction(self, **kwargs):
            self.calls += 1
            raise ConnectionError("M1 unavailable")

    repository = RecordingRepository()
    m1 = FailingM1Gateway()

    service = ApplicationService(
        repository=repository,
        identity=FakeRoomAdmin(),
        approval_policy=FakeOneLevelPolicy(),
        m1_gateway=m1,
    )

    request = ApplicationRequest(
        room_id="room-demo-101",
        starts_at=datetime(2026, 12, 7, 14, 0, tzinfo=UTC),
        ends_at=datetime(2026, 12, 7, 16, 0, tzinfo=UTC),
        purpose="Academic meeting",
    )

    application = service.submit(
        actor_id="user-teacher",
        request=request,
    )

    with pytest.raises(ConnectionError, match="M1 unavailable"):
        service.approve(
            actor_id="user-room-admin",
            application=application,
        )

    assert m1.calls == 1
    assert application.status == "pending_level_1"
    assert repository.saved == [application]


def test_one_level_final_approval_succeeds_after_m1_confirmation():
    class FakeRoomAdmin(FakeTeacherIdentity):
        def is_approver_authorized(self, actor_id, room_id, stage):
            return (
                actor_id == "user-room-admin"
                and room_id == "room-demo-101"
                and stage == 1
            )

    class FakeOneLevelPolicy:
        def approval_levels(self, room_id):
            return 1

        def approval_snapshot(self, room_id):
            return ApprovalSnapshot(room_id=room_id, policy_revision=1, required_stages=[1])

    class SuccessfulM1Gateway:
        def __init__(self):
            self.calls = []

        def create_restriction(self, **kwargs):
            self.calls.append(kwargs)
            return {"status_code": 201}

    repository = RecordingRepository()
    m1 = SuccessfulM1Gateway()

    service = ApplicationService(
        repository=repository,
        identity=FakeRoomAdmin(),
        approval_policy=FakeOneLevelPolicy(),
        m1_gateway=m1,
    )

    request = ApplicationRequest(
        room_id="room-demo-101",
        starts_at=datetime(2026, 12, 7, 14, 0, tzinfo=UTC),
        ends_at=datetime(2026, 12, 7, 16, 0, tzinfo=UTC),
        purpose="Academic meeting",
    )

    submitted = service.submit(
        actor_id="user-teacher",
        request=request,
    )

    approved = service.approve(
        actor_id="user-room-admin",
        application=submitted,
    )

    assert len(m1.calls) == 1
    assert approved.status == "approved"
    assert approved.application_id == submitted.application_id
    assert submitted.status == "pending_level_1"
    assert repository.saved[-1] == approved


def test_two_level_final_approval_succeeds_after_m1_confirmation():
    class FakeApprovers(FakeTeacherIdentity):
        def is_approver_authorized(self, actor_id, room_id, stage):
            return (
                room_id == "room-demo-101"
                and (
                    (actor_id == "user-room-admin" and stage == 1)
                    or (actor_id == "user-campus-admin" and stage == 2)
                )
            )

    class FakeTwoLevelPolicy:
        def approval_levels(self, room_id):
            return 2

        def approval_snapshot(self, room_id):
            return ApprovalSnapshot(room_id=room_id, policy_revision=1, required_stages=[1, 2])

    class SuccessfulM1Gateway:
        def __init__(self):
            self.calls = []

        def create_restriction(self, **kwargs):
            self.calls.append(kwargs)
            return {"status_code": 201}

    repository = RecordingRepository()
    m1 = SuccessfulM1Gateway()

    service = ApplicationService(
        repository=repository,
        identity=FakeApprovers(),
        approval_policy=FakeTwoLevelPolicy(),
        m1_gateway=m1,
    )

    request = ApplicationRequest(
        room_id="room-demo-101",
        starts_at=datetime(2026, 12, 7, 14, 0, tzinfo=UTC),
        ends_at=datetime(2026, 12, 7, 16, 0, tzinfo=UTC),
        purpose="Academic meeting",
    )

    submitted = service.submit(
        actor_id="user-teacher",
        request=request,
    )

    pending = service.approve(
        actor_id="user-room-admin",
        application=submitted,
    )

    assert pending.status == "pending_level_2"
    assert m1.calls == []

    approved = service.approve(
        actor_id="user-campus-admin",
        application=pending,
    )

    assert approved.status == "approved"
    assert approved.application_id == submitted.application_id
    assert len(m1.calls) == 1
    assert repository.saved[-1] == approved
