"""Store the approval stages verified when a teacher submits an application."""

import sqlalchemy as sa
from alembic import op

revision = "0004_required_stages_snapshot"
down_revision = "0003_repair_coordination"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column(
        "applications",
        sa.Column("required_stages", sa.ARRAY(sa.SmallInteger()), nullable=True),
        schema="m2",
    )
    op.create_check_constraint(
        "valid_required_stages",
        "applications",
        "required_stages IS NULL OR required_stages = ARRAY[1]::smallint[] "
        "OR required_stages = ARRAY[1,2]::smallint[]",
        schema="m2",
    )


def downgrade():
    op.drop_constraint("valid_required_stages", "applications", schema="m2", type_="check")
    op.drop_column("applications", "required_stages", schema="m2")
