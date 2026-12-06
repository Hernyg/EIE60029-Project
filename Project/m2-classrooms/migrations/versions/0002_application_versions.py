"""Version application mutations and associate new audit events with their revision."""

import sqlalchemy as sa
from alembic import op

revision = "0002_application_versions"
down_revision = "0001_classroom_applications"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column(
        "applications",
        sa.Column("version", sa.BigInteger(), nullable=False, server_default="1"),
        schema="m2",
    )
    op.add_column(
        "application_events", sa.Column("application_version", sa.BigInteger()), schema="m2"
    )


def downgrade():
    op.drop_column("application_events", "application_version", schema="m2")
    op.drop_column("applications", "version", schema="m2")
