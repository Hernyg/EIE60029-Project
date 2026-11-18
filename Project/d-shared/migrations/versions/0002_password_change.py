"""EIE-68: permit the application to replace temporary passwords."""

from alembic import op

revision = "0002"
down_revision = "0001"


def upgrade():
    op.execute("GRANT UPDATE (password_hash, password_change_required) ON d.users TO d_app")


def downgrade():
    op.execute("REVOKE UPDATE (password_hash, password_change_required) ON d.users FROM d_app")
