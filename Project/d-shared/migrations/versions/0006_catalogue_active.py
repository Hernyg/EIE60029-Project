"""SH-04: permit soft activation and deactivation of catalogue records."""

from alembic import op

revision = "0006"
down_revision = "0005"


def upgrade():
    op.execute("GRANT UPDATE (active) ON d.rooms, d.seats TO d_app")


def downgrade():
    op.execute("REVOKE UPDATE (active) ON d.rooms, d.seats FROM d_app")
