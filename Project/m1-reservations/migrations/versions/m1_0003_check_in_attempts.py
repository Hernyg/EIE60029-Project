"""EIE-72 review: count wrong check-in codes per booking (M1-R05, P-07).

Revision ID: m1_0003
Revises: m1_0002

A new migration rather than an edit of m1_0002, which reviewers have already applied. After
settings.check_in_max_failures wrong codes, check-in is refused for that booking, so the
six-digit room code cannot be guessed by script during the 25-minute window.
"""

from alembic import op

revision = "m1_0003"
down_revision = "m1_0002"
branch_labels = None
depends_on = None


def upgrade():
    op.execute(
        "ALTER TABLE m1.bookings ADD COLUMN check_in_failures integer NOT NULL DEFAULT 0"
        " CONSTRAINT bookings_check_in_failures_check CHECK (check_in_failures >= 0)"
    )


def downgrade():
    op.execute("ALTER TABLE m1.bookings DROP COLUMN check_in_failures")
