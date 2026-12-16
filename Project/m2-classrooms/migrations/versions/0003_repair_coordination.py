"""Durable repair cancellation operations and terminal application state."""

import sqlalchemy as sa
from alembic import op

revision = "0003_repair_coordination"
down_revision = "0002_application_versions"
branch_labels = None
depends_on = None


def upgrade():
    op.drop_constraint("valid_status", "applications", schema="m2", type_="check")
    op.create_check_constraint(
        "valid_status",
        "applications",
        "status IN ('pending_level_1', 'pending_level_2', 'approved', 'rejected', "
        "'withdrawn', 'expired', 'repair_cancelled')",
        schema="m2",
    )
    op.drop_constraint("valid_pending_action", "applications", schema="m2", type_="check")
    op.create_check_constraint(
        "valid_pending_action",
        "applications",
        "pending_action IS NULL OR (pending_action IN "
        "('expired', 'rejected', 'withdrawn', 'repair_cancelled') "
        "AND approval_attempt_id IS NOT NULL AND action_actor_id IS NOT NULL)",
        schema="m2",
    )
    op.create_table(
        "repair_cancellations",
        sa.Column("operation_id", sa.String(64), primary_key=True),
        sa.Column("payload_hash", sa.String(64), nullable=False),
        sa.Column("ticket_id", sa.String(64), nullable=False),
        sa.Column("room_id", sa.String(64), nullable=False),
        sa.Column("starts_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("ends_at", sa.DateTime(timezone=True)),
        sa.Column("m3_restriction_id", sa.String(64), nullable=False),
        sa.Column("reason", sa.Text(), nullable=False),
        sa.Column("actor_id", sa.String(64), nullable=False),
        sa.Column("status", sa.String(16), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("confirmed_at", sa.DateTime(timezone=True)),
        sa.CheckConstraint("status IN ('pending', 'confirmed')", name="valid_repair_status"),
        schema="m2",
    )
    op.create_table(
        "repair_cancellation_items",
        sa.Column(
            "operation_id",
            sa.String(64),
            sa.ForeignKey("m2.repair_cancellations.operation_id"),
            primary_key=True,
        ),
        sa.Column(
            "application_id",
            sa.String(32),
            sa.ForeignKey("m2.applications.application_id"),
            primary_key=True,
        ),
        sa.Column("expected_version", sa.BigInteger(), nullable=False),
        sa.Column("approval_attempt_id", sa.String(32), nullable=False),
        sa.Column("status", sa.String(16), nullable=False),
        sa.CheckConstraint("status IN ('pending', 'confirmed')", name="valid_item_status"),
        schema="m2",
    )


def downgrade():
    op.drop_table("repair_cancellation_items", schema="m2")
    op.drop_table("repair_cancellations", schema="m2")
    op.drop_constraint("valid_pending_action", "applications", schema="m2", type_="check")
    op.create_check_constraint(
        "valid_pending_action",
        "applications",
        "pending_action IS NULL OR (pending_action IN ('expired', 'rejected', 'withdrawn') "
        "AND approval_attempt_id IS NOT NULL AND action_actor_id IS NOT NULL)",
        schema="m2",
    )
    op.drop_constraint("valid_status", "applications", schema="m2", type_="check")
    op.create_check_constraint(
        "valid_status",
        "applications",
        "status IN ('pending_level_1', 'pending_level_2', 'approved', 'rejected', "
        "'withdrawn', 'expired')",
        schema="m2",
    )
