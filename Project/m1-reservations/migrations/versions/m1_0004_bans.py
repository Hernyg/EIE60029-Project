"""EIE-73: escalating booking bans from no-show violation marks (M1-R11).

Revision ID: m1_0004
Revises: m1_0003

Each ban names the mark that triggered it (unique), so a retried or restarted sweep can neither
add a second ban nor restart one. `violations.ban_checked` records that a mark's threshold check
has run; marks recorded before this migration are checked by the next sweep.
"""

from alembic import op

revision = "m1_0004"
down_revision = "m1_0003"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("ALTER TABLE m1.violations ADD COLUMN ban_checked boolean NOT NULL DEFAULT false")
    op.execute("""
        CREATE TABLE m1.bans (
          id bigserial PRIMARY KEY,
          user_id text NOT NULL,
          level integer NOT NULL CHECK (level >= 1),
          marks_in_window integer NOT NULL CHECK (marks_in_window >= 1),
          starts_at timestamptz NOT NULL,
          ends_at timestamptz NOT NULL,
          trigger_violation_id bigint NOT NULL UNIQUE REFERENCES m1.violations (id),
          created_at timestamptz NOT NULL,
          CHECK (ends_at > starts_at)
        )
    """)
    op.execute("CREATE INDEX bans_user_idx ON m1.bans (user_id, ends_at)")
    op.execute("GRANT SELECT, INSERT ON m1.bans TO m1_app")
    op.execute("GRANT UPDATE (ban_checked) ON m1.violations TO m1_app")
    op.execute("GRANT USAGE ON ALL SEQUENCES IN SCHEMA m1 TO m1_app")


def downgrade():
    op.execute("DROP TABLE m1.bans")
    op.execute("ALTER TABLE m1.violations DROP COLUMN ban_checked")
