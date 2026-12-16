"""Persist a confirmed technician's classroom cancellation command before sending it."""

from alembic import op

revision = "m3_0002"
down_revision = "m3_0001"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("ALTER TABLE m3.tickets ADD COLUMN classroom_cancellation jsonb")


def downgrade():
    op.execute("ALTER TABLE m3.tickets DROP COLUMN classroom_cancellation")
