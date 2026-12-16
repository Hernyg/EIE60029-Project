"""Create the M2 application and audit tables."""

import sqlalchemy as sa
from alembic import op

revision = "0001_classroom_applications"
down_revision = None
branch_labels = None
depends_on = None


def upgrade():
    timestamp = sa.DateTime(timezone=True)
    op.create_table(
        "applications",
        sa.Column("application_id", sa.String(32), primary_key=True),
        sa.Column("applicant_id", sa.String(64), nullable=False),
        sa.Column("room_id", sa.String(64), nullable=False),
        sa.Column("starts_at", timestamp, nullable=False),
        sa.Column("ends_at", timestamp, nullable=False),
        sa.Column("purpose", sa.Text, nullable=False),
        sa.Column("status", sa.String(24), nullable=False),
        sa.Column("rejection_reason", sa.Text),
        sa.Column("created_at", timestamp, nullable=False),
        sa.Column("updated_at", timestamp, nullable=False),
        sa.Column("stage_deadline", timestamp),
        sa.Column("approval_attempt_id", sa.String(32), unique=True),
        sa.Column("attempt_actor_id", sa.String(64)),
        sa.Column("pending_action", sa.String(16)),
        sa.Column("action_actor_id", sa.String(64)),
        sa.Column("action_reason", sa.Text),
        sa.CheckConstraint("ends_at > starts_at", name="valid_period"),
        sa.CheckConstraint("length(btrim(purpose)) > 0", name="nonblank_purpose"),
        sa.CheckConstraint(
            "status IN ('pending_level_1', 'pending_level_2', "
            "'approved', 'rejected', 'withdrawn', 'expired')",
            name="valid_status",
        ),
        sa.CheckConstraint(
            "(status IN ('pending_level_1', 'pending_level_2')) = (stage_deadline IS NOT NULL)",
            name="pending_deadline",
        ),
        sa.CheckConstraint(
            "(status = 'rejected') = (rejection_reason IS NOT NULL)", name="rejection"
        ),
        sa.CheckConstraint(
            "(approval_attempt_id IS NULL) = (attempt_actor_id IS NULL)", name="attempt_actor"
        ),
        sa.CheckConstraint(
            "status <> 'approved' OR approval_attempt_id IS NOT NULL", name="approval"
        ),
        sa.CheckConstraint(
            "pending_action IS NULL OR (pending_action IN ('expired', 'rejected', 'withdrawn') "
            "AND approval_attempt_id IS NOT NULL AND action_actor_id IS NOT NULL)",
            name="valid_pending_action",
        ),
        schema="m2",
    )
    op.create_index(
        "applications_by_applicant",
        "applications",
        ["applicant_id", "created_at", "application_id"],
        schema="m2",
    )
    op.create_index(
        "applications_by_room_stage",
        "applications",
        ["room_id", "status", "created_at", "application_id"],
        schema="m2",
    )
    op.create_index("applications_by_deadline", "applications", ["stage_deadline"], schema="m2")

    op.create_table(
        "application_events",
        sa.Column("id", sa.BigInteger, primary_key=True, autoincrement=True),
        sa.Column(
            "application_id",
            sa.String(32),
            sa.ForeignKey("m2.applications.application_id"),
            nullable=False,
        ),
        sa.Column("at", timestamp, nullable=False),
        sa.Column("actor_id", sa.String(64), nullable=False),
        sa.Column("action", sa.String(32), nullable=False),
        sa.Column("previous_status", sa.String(24)),
        sa.Column("status", sa.String(24), nullable=False),
        sa.Column("approval_attempt_id", sa.String(32)),
        sa.Column("reason", sa.Text),
        schema="m2",
    )
    op.create_index(
        "events_by_application", "application_events", ["application_id", "id"], schema="m2"
    )


def downgrade():
    op.drop_table("application_events", schema="m2")
    op.drop_table("applications", schema="m2")
