-- Run as the local PostgreSQL admin while connected to the postgres database.
-- Mirrors m1-reservations/scripts/provision.sql: M2 gets its own database and credentials.
-- m2_owner runs migrations; m2_app gets only the table rights the service uses.
\getenv owner_password M2_OWNER_PASSWORD
\getenv app_password M2_APP_PASSWORD
SELECT coalesce(:'owner_password', '') = '' OR coalesce(:'app_password', '') = '' AS missing \gset
\if :missing
  -- Fails under ON_ERROR_STOP, so migrate-m2 and m2 do not start.
  DO $$ BEGIN RAISE EXCEPTION 'M2 credentials are missing: run python d-shared/scripts/init_local.py, then start again.'; END $$;
\endif
SELECT pg_advisory_lock(5432, 2);

SELECT 'CREATE ROLE m2_owner'
WHERE NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'm2_owner')
\gexec
SELECT 'CREATE ROLE m2_app'
WHERE NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'm2_app')
\gexec
ALTER ROLE m2_owner LOGIN PASSWORD :'owner_password';
ALTER ROLE m2_app LOGIN PASSWORD :'app_password';

SELECT 'CREATE DATABASE campus_m2 OWNER m2_owner'
WHERE NOT EXISTS (SELECT FROM pg_database WHERE datname = 'campus_m2')
\gexec

BEGIN;
GRANT CONNECT ON DATABASE campus_m2 TO m2_owner, m2_app;
REVOKE CONNECT ON DATABASE campus_m2 FROM PUBLIC;
COMMIT;

\connect campus_m2
BEGIN;
CREATE SCHEMA IF NOT EXISTS m2 AUTHORIZATION m2_owner;
GRANT USAGE ON SCHEMA m2 TO m2_app;
-- Tables created later by m2_owner migrations, and any that already exist on a rerun.
ALTER DEFAULT PRIVILEGES FOR ROLE m2_owner IN SCHEMA m2
  GRANT SELECT, INSERT, UPDATE ON TABLES TO m2_app;
ALTER DEFAULT PRIVILEGES FOR ROLE m2_owner IN SCHEMA m2
  GRANT USAGE, SELECT ON SEQUENCES TO m2_app;
GRANT SELECT, INSERT, UPDATE ON ALL TABLES IN SCHEMA m2 TO m2_app;
GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA m2 TO m2_app;
COMMIT;
