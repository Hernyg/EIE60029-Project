"""SH-03/04: seat catalogue, controlled registration and custom roles."""

from alembic import op

revision = "0005"
down_revision = "0004"


def upgrade():
    op.execute("""
        CREATE TABLE d.seats (
          id text PRIMARY KEY,
          room_id text NOT NULL REFERENCES d.rooms(id),
          number text NOT NULL,
          outlet_type text NOT NULL CHECK (outlet_type IN ('none', 'fixed', 'power_track')),
          active boolean NOT NULL DEFAULT false,
          UNIQUE (room_id, number)
        );
        ALTER TABLE d.roles ADD COLUMN custom boolean NOT NULL DEFAULT false;
        GRANT SELECT, INSERT (id, room_id, number, outlet_type),
          UPDATE (number, outlet_type) ON d.seats TO d_app;
        GRANT INSERT (id, building, number, name, ownership, department_id, opening_hours,
                      booking_modes, active),
          UPDATE (building, number, name, opening_hours) ON d.rooms TO d_app;
        GRANT INSERT (id, custom) ON d.roles TO d_app;
        GRANT INSERT, DELETE ON d.role_permissions, d.user_roles TO d_app;
        INSERT INTO d.permissions VALUES
          ('catalogue.manage'), ('rbac.roles.manage'), ('reservations.operations.read');
    """)


def downgrade():
    op.execute("""
        REVOKE INSERT, DELETE ON d.role_permissions, d.user_roles FROM d_app;
        REVOKE INSERT (id, custom) ON d.roles FROM d_app;
        REVOKE INSERT (id, building, number, name, ownership, department_id, opening_hours,
                      booking_modes, active),
          UPDATE (building, number, name, opening_hours) ON d.rooms FROM d_app;
        DELETE FROM d.roles WHERE custom;
        ALTER TABLE d.roles DROP COLUMN custom;
        DELETE FROM d.permissions
          WHERE id IN ('catalogue.manage', 'rbac.roles.manage', 'reservations.operations.read');
        DROP TABLE d.seats;
    """)
