"""Keep actual edited field values in application events without backfilling history."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "0006_edit_field_changes"
down_revision = "0005_policy_revision"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column(
        "application_events",
        sa.Column("field_changes", JSONB(), nullable=True),
        schema="m2",
    )


def downgrade():
    op.drop_column("application_events", "field_changes", schema="m2")
