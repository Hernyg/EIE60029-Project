"""M3 repair tickets, event log and notification outbox.

Revision ID: m3_0001
Revises:
"""

from alembic import op

revision = "m3_0001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade():
    op.execute("CREATE SEQUENCE m3.ticket_seq START 1")
    op.execute("""
        CREATE TABLE m3.tickets (
          id text PRIMARY KEY,
          requester_id text NOT NULL,
          room_id text NOT NULL,
          seat_id text,
          description text NOT NULL CHECK (length(btrim(description)) > 0),
          category text,
          severity text NOT NULL DEFAULT 'normal'
            CHECK (severity IN ('normal', 'safety_hazard')),
          status text NOT NULL CHECK (status IN
            ('submitted', 'assigned', 'in_repair', 'pending_acceptance', 'closed', 'cancelled')),
          technician_id text,
          created_at timestamptz NOT NULL,
          assigned_at timestamptz,
          started_at timestamptz,
          expected_completion timestamptz,
          completed_at timestamptz,
          completion_note text,
          acceptance_deadline timestamptz,
          closed_at timestamptz,
          closure_reason text CHECK (closure_reason IN ('accepted', 'auto_accepted')),
          cancel_reason text,
          cancelled_by text,
          reopen_count integer NOT NULL DEFAULT 0 CHECK (reopen_count >= 0),
          escalation_level integer NOT NULL DEFAULT 0 CHECK (escalation_level BETWEEN 0 AND 2),
          overrun_notified_at timestamptz,
          occupant_decision text CHECK (occupant_decision IN ('leave', 'remain')),
          cancelled_bookings jsonb NOT NULL DEFAULT '[]',
          cancellations_confirmed_by text,
          linked_ticket_id text REFERENCES m3.tickets (id),
          rating smallint CHECK (rating BETWEEN 1 AND 5),
          rating_comment text,
          rated_at timestamptz,
          CHECK (status <> 'assigned' OR technician_id IS NOT NULL),
          CHECK (status <> 'closed' OR closure_reason IS NOT NULL),
          CHECK (status <> 'pending_acceptance' OR acceptance_deadline IS NOT NULL),
          CHECK (status <> 'cancelled' OR cancel_reason IS NOT NULL)
        )
    """)
    op.execute("CREATE INDEX tickets_status_idx ON m3.tickets (status)")
    op.execute("CREATE INDEX tickets_requester_idx ON m3.tickets (requester_id)")
    op.execute("""
        CREATE TABLE m3.ticket_events (
          id bigserial PRIMARY KEY,
          ticket_id text REFERENCES m3.tickets (id),
          occurred_at timestamptz NOT NULL,
          actor_id text,
          transition text NOT NULL,
          from_status text,
          to_status text,
          outcome text NOT NULL CHECK (outcome IN ('allowed', 'denied', 'failed')),
          detail jsonb NOT NULL DEFAULT '{}'
        )
    """)
    op.execute("CREATE INDEX ticket_events_ticket_idx ON m3.ticket_events (ticket_id, id)")
    op.execute("""
        CREATE TABLE m3.notification_outbox (
          id bigserial PRIMARY KEY,
          created_at timestamptz NOT NULL,
          ticket_id text NOT NULL REFERENCES m3.tickets (id),
          kind text NOT NULL,
          recipient_user_id text,
          recipient_role text,
          payload jsonb NOT NULL DEFAULT '{}',
          delivered_at timestamptz,
          CHECK (recipient_user_id IS NOT NULL OR recipient_role IS NOT NULL)
        )
    """)
    op.execute("GRANT USAGE ON SCHEMA m3 TO m3_app")
    op.execute("GRANT SELECT, INSERT, UPDATE ON m3.tickets TO m3_app")
    op.execute("GRANT SELECT, INSERT ON m3.ticket_events TO m3_app")
    op.execute("GRANT SELECT, INSERT, UPDATE ON m3.notification_outbox TO m3_app")
    op.execute("GRANT USAGE ON ALL SEQUENCES IN SCHEMA m3 TO m3_app")


def downgrade():
    op.execute("DROP TABLE m3.notification_outbox")
    op.execute("DROP TABLE m3.ticket_events")
    op.execute("DROP TABLE m3.tickets")
    op.execute("DROP SEQUENCE m3.ticket_seq")
