"""Store the revision alongside each verified approval-stage snapshot."""

import sqlalchemy as sa
from alembic import op

revision = "0005_policy_revision"
down_revision = "0004_required_stages_snapshot"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column(
        "applications", sa.Column("policy_revision", sa.BigInteger(), nullable=True), schema="m2"
    )
    op.create_check_constraint(
        "positive_policy_revision",
        "applications",
        "policy_revision IS NULL OR policy_revision > 0",
        schema="m2",
    )


def downgrade():
    op.drop_constraint("positive_policy_revision", "applications", schema="m2", type_="check")
    op.drop_column("applications", "policy_revision", schema="m2")
