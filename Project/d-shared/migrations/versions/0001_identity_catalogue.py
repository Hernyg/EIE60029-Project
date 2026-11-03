"""EIE-65: D identity, sessions and room catalogue."""

from alembic import op

revision = "0001"
down_revision = None


def upgrade():
    op.execute("""
    CREATE TABLE d.departments (id text PRIMARY KEY, name text NOT NULL);
    CREATE TABLE d.users (
      id text PRIMARY KEY, identifier text NOT NULL UNIQUE,
      password_hash text NOT NULL, active boolean NOT NULL DEFAULT true,
      password_change_required boolean NOT NULL DEFAULT false,
      department_id text REFERENCES d.departments(id)
    );
    CREATE TABLE d.roles (id text PRIMARY KEY);
    CREATE TABLE d.permissions (id text PRIMARY KEY);
    CREATE TABLE d.user_roles (
      user_id text REFERENCES d.users(id) ON DELETE CASCADE,
      role_id text REFERENCES d.roles(id) ON DELETE CASCADE,
      PRIMARY KEY (user_id, role_id)
    );
    CREATE TABLE d.role_permissions (
      role_id text REFERENCES d.roles(id) ON DELETE CASCADE,
      permission_id text REFERENCES d.permissions(id) ON DELETE CASCADE,
      PRIMARY KEY (role_id, permission_id)
    );
    CREATE TABLE d.sessions (
      token_hash char(64) PRIMARY KEY,
      user_id text NOT NULL REFERENCES d.users(id) ON DELETE CASCADE,
      created_at timestamptz NOT NULL, expires_at timestamptz NOT NULL,
      revoked_at timestamptz,
      CONSTRAINT session_interval CHECK (expires_at > created_at)
    );
    CREATE INDEX sessions_user ON d.sessions(user_id);
    CREATE INDEX sessions_expiry ON d.sessions(expires_at);
    CREATE TABLE d.login_buckets (
      key char(64) PRIMARY KEY, started_at timestamptz NOT NULL,
      attempts integer NOT NULL CHECK (attempts > 0)
    );
    CREATE TABLE d.audit_events (
      id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
      occurred_at timestamptz NOT NULL, user_id text REFERENCES d.users(id),
      action text NOT NULL, outcome text NOT NULL
    );
    CREATE TABLE d.rooms (
      id text PRIMARY KEY, building text NOT NULL, number text NOT NULL,
      name text NOT NULL, ownership text NOT NULL,
      department_id text REFERENCES d.departments(id),
      opening_hours jsonb NOT NULL, booking_modes jsonb NOT NULL,
      active boolean NOT NULL DEFAULT true,
      UNIQUE (building, number),
      CONSTRAINT room_ownership CHECK (
        (ownership = 'university' AND department_id IS NULL) OR
        (ownership = 'department' AND department_id IS NOT NULL)
      ),
      CHECK (jsonb_typeof(opening_hours) = 'object'),
      CHECK (jsonb_typeof(booking_modes) = 'array')
    );
    GRANT USAGE ON SCHEMA d TO d_app;
    GRANT SELECT ON d.users, d.departments, d.roles, d.permissions,
      d.user_roles, d.role_permissions, d.rooms TO d_app;
    GRANT SELECT, INSERT, UPDATE ON d.sessions, d.login_buckets TO d_app;
    GRANT INSERT ON d.audit_events TO d_app;
    GRANT USAGE ON SEQUENCE d.audit_events_id_seq TO d_app;
    """)


def downgrade():
    op.execute("""
    DROP TABLE d.rooms, d.audit_events, d.login_buckets, d.sessions,
      d.role_permissions, d.user_roles, d.permissions, d.roles, d.users, d.departments;
    """)
