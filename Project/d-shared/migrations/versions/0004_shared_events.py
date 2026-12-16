"""SH-06: durable structured audit and notification intake."""

from alembic import op

revision = "0004"
down_revision = "0003"


def upgrade():
    op.execute("""
        ALTER TABLE d.audit_events
          ADD COLUMN source text NOT NULL DEFAULT 'd',
          ADD COLUMN event_id text,
          ADD CONSTRAINT audit_event_source CHECK (
            (source = 'd' AND event_id IS NULL)
            OR (source IN ('m1', 'm2', 'm3') AND event_id IS NOT NULL)
          ),
          ADD CONSTRAINT audit_event_identity UNIQUE (source, event_id);
        GRANT SELECT ON d.audit_events TO d_app;

        CREATE TABLE d.notification_events (
          source text NOT NULL CHECK (source IN ('m1', 'm2', 'm3')),
          event_id text NOT NULL,
          recipient_id text NOT NULL REFERENCES d.users(id),
          template text NOT NULL,
          subject_id text NOT NULL,
          state text NOT NULL CHECK (state IN ('queued', 'captured')),
          accepted_at timestamptz NOT NULL,
          PRIMARY KEY (source, event_id)
        );
        GRANT SELECT, INSERT ON d.notification_events TO d_app;
        INSERT INTO d.permissions VALUES ('audit.events.read');
    """)


def downgrade():
    op.execute("""
        DELETE FROM d.permissions WHERE id='audit.events.read';
        DROP TABLE d.notification_events;
        REVOKE SELECT ON d.audit_events FROM d_app;
        ALTER TABLE d.audit_events DROP COLUMN source, DROP COLUMN event_id;
    """)
