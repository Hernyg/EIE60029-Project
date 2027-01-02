from dataclasses import fields
from datetime import datetime

from sqlalchemy import (
    ARRAY,
    BigInteger,
    CheckConstraint,
    Column,
    DateTime,
    ForeignKey,
    Index,
    MetaData,
    SmallInteger,
    String,
    Table,
    Text,
    insert,
    select,
    update,
)
from sqlalchemy.dialects.postgresql import JSONB

from app.applications import ClassroomApplication
from app.deadlines import DEVELOPMENT_STAGE_DEADLINE, DeadlineCalculator
from app.errors import Problem

metadata = MetaData(schema="m2")
timestamp = DateTime(timezone=True)
PENDING = ("pending_level_1", "pending_level_2")

applications = Table(
    "applications",
    metadata,
    Column("application_id", String(32), primary_key=True),
    Column("version", BigInteger, nullable=False, server_default="1"),
    Column("required_stages", ARRAY(SmallInteger), nullable=True),
    Column("policy_revision", BigInteger, nullable=True),
    Column("applicant_id", String(64), nullable=False),
    Column("room_id", String(64), nullable=False),
    Column("starts_at", timestamp, nullable=False),
    Column("ends_at", timestamp, nullable=False),
    Column("purpose", Text, nullable=False),
    Column("status", String(24), nullable=False),
    Column("rejection_reason", Text),
    Column("created_at", timestamp, nullable=False),
    Column("updated_at", timestamp, nullable=False),
    Column("stage_deadline", timestamp),
    Column("approval_attempt_id", String(32), unique=True),
    Column("attempt_actor_id", String(64)),
    Column("pending_action", String(16)),
    Column("action_actor_id", String(64)),
    Column("action_reason", Text),
    CheckConstraint("ends_at > starts_at", name="valid_period"),
    CheckConstraint("length(btrim(purpose)) > 0", name="nonblank_purpose"),
    CheckConstraint(
        "required_stages IS NULL OR required_stages = ARRAY[1]::smallint[] "
        "OR required_stages = ARRAY[1,2]::smallint[]",
        name="valid_required_stages",
    ),
    CheckConstraint(
        "policy_revision IS NULL OR policy_revision > 0", name="positive_policy_revision"
    ),
    CheckConstraint(
        "status IN ('pending_level_1', 'pending_level_2', "
        "'approved', 'rejected', 'withdrawn', 'expired', 'repair_cancelled')",
        name="valid_status",
    ),
    CheckConstraint(
        "(status IN ('pending_level_1', 'pending_level_2')) = (stage_deadline IS NOT NULL)",
        name="pending_deadline",
    ),
    CheckConstraint("(status = 'rejected') = (rejection_reason IS NOT NULL)", name="rejection"),
    CheckConstraint(
        "(approval_attempt_id IS NULL) = (attempt_actor_id IS NULL)", name="attempt_actor"
    ),
    CheckConstraint("status <> 'approved' OR approval_attempt_id IS NOT NULL", name="approval"),
    CheckConstraint(
        "pending_action IS NULL OR (pending_action IN "
        "('expired', 'rejected', 'withdrawn', 'repair_cancelled') "
        "AND approval_attempt_id IS NOT NULL AND action_actor_id IS NOT NULL)",
        name="valid_pending_action",
    ),
    Index("applications_by_applicant", "applicant_id", "created_at", "application_id"),
    Index("applications_by_room_stage", "room_id", "status", "created_at", "application_id"),
    Index("applications_by_deadline", "stage_deadline"),
)

events = Table(
    "application_events",
    metadata,
    Column("id", BigInteger, primary_key=True, autoincrement=True),
    Column(
        "application_id", String(32), ForeignKey("m2.applications.application_id"), nullable=False
    ),
    Column("at", timestamp, nullable=False),
    Column("actor_id", String(64), nullable=False),
    Column("application_version", BigInteger),
    Column("action", String(32), nullable=False),
    Column("previous_status", String(24)),
    Column("status", String(24), nullable=False),
    Column("approval_attempt_id", String(32)),
    Column("reason", Text),
    Column("field_changes", JSONB),
    Index("events_by_application", "application_id", "id"),
)


def to_application(row):
    return ClassroomApplication(
        **{field.name: row[field.name] for field in fields(ClassroomApplication)}
    )


class Repository:
    def __init__(
        self,
        connection,
        now,
        actor_id,
        row=None,
        *,
        deadline_calculator: DeadlineCalculator = DEVELOPMENT_STAGE_DEADLINE,
    ):
        self.connection, self.now, self.actor_id, self.row = connection, now, actor_id, row
        self.deadline_calculator = deadline_calculator

    def stage_deadline(self):
        try:
            deadline = self.deadline_calculator.deadline_for_stage(self.now)
        except Exception as error:
            # A provider failure must never advance a stage or persist a guessed deadline.
            raise Problem(
                503, "DEADLINE_UNAVAILABLE", "Approval deadline is unavailable."
            ) from error
        if (
            not isinstance(deadline, datetime)
            or deadline.utcoffset() is None
            or deadline <= self.now
        ):
            raise Problem(503, "DEADLINE_UNAVAILABLE", "Approval deadline is unavailable.")
        return deadline

    def save(self, application):
        if self.row is None:
            self.row = (
                self.connection.execute(
                    insert(applications)
                    .values(
                        **vars(application),
                        created_at=self.now,
                        updated_at=self.now,
                        stage_deadline=self.stage_deadline(),
                    )
                    .returning(applications)
                )
                .mappings()
                .one()
            )
            self.audit("submitted")
            return

        previous = self.row["status"]
        deadline = self.stage_deadline() if application.status in PENDING else None
        self.change(
            status=application.status,
            rejection_reason=application.rejection_reason,
            stage_deadline=deadline,
            pending_action=None,
            action_actor_id=None,
            action_reason=None,
        )
        action = (
            "approved_level_1" if application.status == "pending_level_2" else application.status
        )
        self.audit(action, previous, application.rejection_reason)

    def change(self, **values):
        self.row = (
            self.connection.execute(
                update(applications)
                .where(applications.c.application_id == self.row["application_id"])
                .values(updated_at=self.now, version=applications.c.version + 1, **values)
                .returning(applications)
            )
            .mappings()
            .one()
        )

    def audit(self, action, previous=None, reason=None, *, field_changes=None):
        self.connection.execute(
            insert(events).values(
                application_id=self.row["application_id"],
                application_version=self.row["version"],
                at=self.now,
                actor_id=self.actor_id,
                action=action,
                previous_status=previous,
                status=self.row["status"],
                approval_attempt_id=self.row["approval_attempt_id"],
                reason=reason,
                field_changes=field_changes,
            )
        )


def fetch(connection, application_id, *, lock=False):
    query = select(applications).where(applications.c.application_id == application_id)
    return connection.execute(query.with_for_update() if lock else query).mappings().one_or_none()


repair_cancellations = Table(
    "repair_cancellations",
    metadata,
    Column("operation_id", String(64), primary_key=True),
    Column("payload_hash", String(64), nullable=False),
    Column("ticket_id", String(64), nullable=False),
    Column("room_id", String(64), nullable=False),
    Column("starts_at", timestamp, nullable=False),
    Column("ends_at", timestamp),
    Column("m3_restriction_id", String(64), nullable=False),
    Column("reason", Text, nullable=False),
    Column("actor_id", String(64), nullable=False),
    Column("status", String(16), nullable=False),
    Column("created_at", timestamp, nullable=False),
    Column("confirmed_at", timestamp),
    CheckConstraint("status IN ('pending', 'confirmed')", name="valid_repair_status"),
)

repair_cancellation_items = Table(
    "repair_cancellation_items",
    metadata,
    Column(
        "operation_id",
        String(64),
        ForeignKey("m2.repair_cancellations.operation_id"),
        primary_key=True,
    ),
    Column(
        "application_id",
        String(32),
        ForeignKey("m2.applications.application_id"),
        primary_key=True,
    ),
    Column("expected_version", BigInteger, nullable=False),
    Column("approval_attempt_id", String(32), nullable=False),
    Column("status", String(16), nullable=False),
    CheckConstraint("status IN ('pending', 'confirmed')", name="valid_item_status"),
)
