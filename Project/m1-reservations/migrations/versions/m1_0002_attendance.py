"""EIE-72: check-in time, no_show status and violation marks (M1-R05, M1-R07).

Revision ID: m1_0002
Revises: m1_0001

m1.violations records one mark per no-show booking. Escalating bans (M1-R11) will count these
marks in a later increment; nothing reads them for enforcement yet.
"""

from alembic import op

revision = "m1_0002"
down_revision = "m1_0001"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("ALTER TABLE m1.bookings ADD COLUMN checked_in_at timestamptz")
    op.execute("ALTER TABLE m1.bookings DROP CONSTRAINT bookings_status_check")
    op.execute("""
        ALTER TABLE m1.bookings ADD CONSTRAINT bookings_status_check
          CHECK (status IN ('upcoming', 'checked_in', 'completed', 'cancelled', 'no_show'))
    """)
    op.execute("""
        CREATE TABLE m1.violations (
          id bigserial PRIMARY KEY,
          user_id text NOT NULL,
          -- One mark per booking: a retried or restarted sweep cannot add a second one.
          booking_id text NOT NULL UNIQUE REFERENCES m1.bookings (id),
          kind text NOT NULL CHECK (kind IN ('no_show')),
          recorded_at timestamptz NOT NULL
        )
    """)
    op.execute("CREATE INDEX violations_user_idx ON m1.violations (user_id, recorded_at)")
    op.execute("GRANT SELECT, INSERT ON m1.violations TO m1_app")
    op.execute("GRANT USAGE ON ALL SEQUENCES IN SCHEMA m1 TO m1_app")


def downgrade():
    op.execute("DROP TABLE m1.violations")
    # Downgrading loses no-show history: the earlier schema has no way to represent it.
    op.execute("DELETE FROM m1.notification_outbox WHERE kind = 'booking_no_show'")
    op.execute("DELETE FROM m1.bookings WHERE status = 'no_show'")
    op.execute("ALTER TABLE m1.bookings DROP CONSTRAINT bookings_status_check")
    op.execute("""
        ALTER TABLE m1.bookings ADD CONSTRAINT bookings_status_check
          CHECK (status IN ('upcoming', 'checked_in', 'completed', 'cancelled'))
    """)
    op.execute("ALTER TABLE m1.bookings DROP COLUMN checked_in_at")
