-- Run as the local PostgreSQL admin while connected to the postgres database.
-- Mirrors m3-repairs/scripts/provision.sql: M1 gets its own database and credentials.
\getenv owner_password M1_OWNER_PASSWORD
\getenv app_password M1_APP_PASSWORD
SELECT pg_advisory_lock(5432, 1);

SELECT 'CREATE ROLE m1_owner'
WHERE NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'm1_owner')
\gexec
SELECT 'CREATE ROLE m1_app'
WHERE NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'm1_app')
\gexec
ALTER ROLE m1_owner LOGIN PASSWORD :'owner_password';
ALTER ROLE m1_app LOGIN PASSWORD :'app_password';

SELECT 'CREATE DATABASE campus_m1 OWNER m1_owner'
WHERE NOT EXISTS (SELECT FROM pg_database WHERE datname = 'campus_m1')
\gexec

BEGIN;
GRANT CONNECT ON DATABASE campus_m1 TO m1_owner, m1_app;
REVOKE CONNECT ON DATABASE campus_m1 FROM PUBLIC;
COMMIT;
