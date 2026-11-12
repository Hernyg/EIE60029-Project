-- Run as the local PostgreSQL admin while connected to the postgres database.
\getenv owner_password M3_OWNER_PASSWORD
\getenv app_password M3_APP_PASSWORD
SELECT pg_advisory_lock(5432, 3);

SELECT 'CREATE ROLE m3_owner'
WHERE NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'm3_owner')
\gexec
SELECT 'CREATE ROLE m3_app'
WHERE NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'm3_app')
\gexec
ALTER ROLE m3_owner LOGIN PASSWORD :'owner_password';
ALTER ROLE m3_app LOGIN PASSWORD :'app_password';

SELECT 'CREATE DATABASE campus_m3 OWNER m3_owner'
WHERE NOT EXISTS (SELECT FROM pg_database WHERE datname = 'campus_m3')
\gexec

BEGIN;
GRANT CONNECT ON DATABASE campus TO d_owner, d_app;
REVOKE CONNECT ON DATABASE campus FROM PUBLIC;
GRANT CONNECT ON DATABASE campus_m3 TO m3_owner, m3_app;
REVOKE CONNECT ON DATABASE campus_m3 FROM PUBLIC;
COMMIT;
