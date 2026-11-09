"""EIE-66: temporary seat catalogue, bookings, restrictions and notification outbox.

Revision ID: m1_0001
Revises:

m1.seats is a stopgap: D owns seat master data (AGENTS.md) but has no seat API yet. Replace it
with D lookups once D publishes seats, through a new migration.
"""

from alembic import op

revision = "m1_0001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade():
    # btree_gist lets one exclusion constraint combine seat equality with time-range overlap.
    op.execute("CREATE EXTENSION IF NOT EXISTS btree_gist")
    op.execute("""
        CREATE TABLE m1.seats (
          id text PRIMARY KEY,
          room_id text NOT NULL,
          number text NOT NULL,
          outlet_type text NOT NULL CHECK (outlet_type IN ('none', 'fixed', 'power_track')),
          active boolean NOT NULL DEFAULT true,
          UNIQUE (room_id, number)
        )
    """)
    op.execute("CREATE SEQUENCE m1.booking_seq START 1")
    op.execute("""
        CREATE TABLE m1.bookings (
          id text PRIMARY KEY,
          user_id text NOT NULL,
          holder_role text NOT NULL CHECK (holder_role IN ('student', 'teacher')),
          seat_id text NOT NULL REFERENCES m1.seats (id),
          room_id text NOT NULL,
          starts_at timestamptz NOT NULL,
          ends_at timestamptz NOT NULL,
          status text NOT NULL
            CHECK (status IN ('upcoming', 'checked_in', 'completed', 'cancelled')),
          created_at timestamptz NOT NULL,
          ended_at timestamptz,
          cancelled_at timestamptz,
          cancel_reason text CHECK (cancel_reason IN ('user', 'restriction')),
          cancelled_by_source_module text,
          cancelled_by_source_record_id text,
          idempotency_key text,
          request_hash text,
          CHECK (ends_at > starts_at),
          CHECK (status <> 'cancelled' OR (cancelled_at IS NOT NULL AND cancel_reason IS NOT NULL)),
          CHECK (cancel_reason <> 'restriction' OR cancelled_by_source_record_id IS NOT NULL),
          CHECK (idempotency_key IS NULL OR request_hash IS NOT NULL),
          UNIQUE (user_id, idempotency_key),
          -- Last line of defence against double-booking a seat, whatever the application does.
          CONSTRAINT bookings_no_seat_overlap EXCLUDE USING gist (
            seat_id WITH =, tstzrange(starts_at, ends_at) WITH &&
          ) WHERE (status IN ('upcoming', 'checked_in'))
        )
    """)
    op.execute("CREATE INDEX bookings_user_idx ON m1.bookings (user_id, starts_at)")
    op.execute("CREATE INDEX bookings_room_idx ON m1.bookings (room_id, starts_at)")
    op.execute("""
        CREATE TABLE m1.restrictions (
          source_module text NOT NULL CHECK (source_module IN ('M2_APPROVAL', 'M3_REPAIR')),
          source_record_id text NOT NULL,
          room_id text,
          starts_at timestamptz,
          ends_at timestamptz,
          on_booking_conflict text CHECK (on_booking_conflict IN ('reject', 'cancel', 'keep')),
          checked_in_occupants text CHECK (checked_in_occupants IN ('end', 'remain')),
          reason text,
          request jsonb,
          cancelled_bookings jsonb NOT NULL DEFAULT '[]',
          status text NOT NULL CHECK (status IN ('active', 'released')),
          created_at timestamptz,
          created_by text,
          released_at timestamptz,
          released_by text,
          release_reason text,
          PRIMARY KEY (source_module, source_record_id),
          CHECK (ends_at IS NULL OR ends_at > starts_at),
          -- A released row without a room is a tombstone: release arrived before any create.
          CHECK (status <> 'active' OR (room_id IS NOT NULL AND starts_at IS NOT NULL)),
          CHECK (status <> 'released' OR released_at IS NOT NULL)
        )
    """)
    op.execute(
        "CREATE INDEX restrictions_room_idx ON m1.restrictions (room_id) WHERE status = 'active'"
    )
    op.execute("""
        CREATE TABLE m1.notification_outbox (
          id bigserial PRIMARY KEY,
          created_at timestamptz NOT NULL,
          booking_id text NOT NULL REFERENCES m1.bookings (id),
          recipient_user_id text NOT NULL,
          kind text NOT NULL,
          payload jsonb NOT NULL DEFAULT '{}',
          delivered_at timestamptz,
          UNIQUE (booking_id, kind)
        )
    """)
    op.execute("GRANT USAGE ON SCHEMA m1 TO m1_app")
    op.execute("GRANT SELECT ON m1.seats TO m1_app")
    op.execute("GRANT SELECT, INSERT, UPDATE ON m1.bookings, m1.restrictions TO m1_app")
    op.execute("GRANT SELECT, INSERT, UPDATE ON m1.notification_outbox TO m1_app")
    op.execute("GRANT USAGE ON ALL SEQUENCES IN SCHEMA m1 TO m1_app")


def downgrade():
    op.execute("DROP TABLE m1.notification_outbox")
    op.execute("DROP TABLE m1.restrictions")
    op.execute("DROP TABLE m1.bookings")
    op.execute("DROP SEQUENCE m1.booking_seq")
    op.execute("DROP TABLE m1.seats")
