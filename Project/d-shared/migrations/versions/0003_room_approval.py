"""EIE-69: store room approval stages and scoped approver assignments.

Rooms default to one approval stage. A per-room policy revision increases whenever the stage
count or campus changes, so M2 can record which policy it snapshotted at submission.
"""

from alembic import op

revision = "0003"
down_revision = "0002"


def upgrade():
    op.execute("""
        CREATE TABLE d.campuses (id text PRIMARY KEY, name text NOT NULL);
        ALTER TABLE d.rooms
          ADD COLUMN campus_id text REFERENCES d.campuses(id),
          ADD COLUMN approval_stage_count smallint NOT NULL DEFAULT 1,
          ADD COLUMN approval_policy_revision integer NOT NULL DEFAULT 1,
          ADD CONSTRAINT room_approval_stages CHECK (
            approval_stage_count IN (1, 2)
            AND (approval_stage_count <> 2 OR campus_id IS NOT NULL)
          ),
          ADD CONSTRAINT room_approval_revision CHECK (approval_policy_revision > 0);
        CREATE FUNCTION d.room_approval_revision() RETURNS trigger
          LANGUAGE plpgsql AS $$
          BEGIN
            IF (NEW.approval_stage_count, NEW.campus_id)
               IS DISTINCT FROM (OLD.approval_stage_count, OLD.campus_id) THEN
              NEW.approval_policy_revision := OLD.approval_policy_revision + 1;
            ELSE
              NEW.approval_policy_revision := OLD.approval_policy_revision;
            END IF;
            RETURN NEW;
          END $$;
        CREATE TRIGGER room_approval_revision BEFORE UPDATE ON d.rooms
          FOR EACH ROW EXECUTE FUNCTION d.room_approval_revision();
        CREATE TABLE d.room_approvers (
          room_id text REFERENCES d.rooms(id) ON DELETE CASCADE,
          user_id text REFERENCES d.users(id) ON DELETE CASCADE,
          PRIMARY KEY (room_id, user_id)
        );
        CREATE TABLE d.campus_approvers (
          campus_id text REFERENCES d.campuses(id) ON DELETE CASCADE,
          user_id text REFERENCES d.users(id) ON DELETE CASCADE,
          PRIMARY KEY (campus_id, user_id)
        );
        GRANT SELECT ON d.room_approvers, d.campus_approvers TO d_app;
        INSERT INTO d.permissions (id)
          VALUES ('classroom.application.submit'), ('classroom.approval.decide');
        INSERT INTO d.role_permissions (role_id, permission_id)
          SELECT id, 'classroom.application.submit' FROM d.roles WHERE id='teacher';
    """)


def downgrade():
    op.execute("""
        DELETE FROM d.role_permissions
          WHERE permission_id IN ('classroom.application.submit', 'classroom.approval.decide');
        DELETE FROM d.permissions
          WHERE id IN ('classroom.application.submit', 'classroom.approval.decide');
        DROP TABLE d.campus_approvers, d.room_approvers;
        DROP TRIGGER room_approval_revision ON d.rooms;
        DROP FUNCTION d.room_approval_revision();
        ALTER TABLE d.rooms DROP COLUMN approval_policy_revision,
          DROP COLUMN approval_stage_count, DROP COLUMN campus_id;
        DROP TABLE d.campuses;
    """)
