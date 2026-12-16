"""SH-06: SMTP delivery status without changing the accepted receipt."""

from alembic import op

revision = "0007"
down_revision = "0006"


def upgrade():
    op.execute("""
        ALTER TABLE d.notification_events
          ADD COLUMN valid_until timestamptz,
          ADD COLUMN delivered_at timestamptz,
          ADD COLUMN delivery_suppressed_at timestamptz,
          ADD COLUMN next_delivery_attempt_at timestamptz,
          ADD COLUMN last_delivery_error text;
        GRANT UPDATE (delivered_at, delivery_suppressed_at, next_delivery_attempt_at,
                      last_delivery_error) ON d.notification_events TO d_app;
    """)


def downgrade():
    op.execute("""
        ALTER TABLE d.notification_events
          DROP COLUMN last_delivery_error,
          DROP COLUMN next_delivery_attempt_at,
          DROP COLUMN delivery_suppressed_at,
          DROP COLUMN delivered_at,
          DROP COLUMN valid_until;
    """)
