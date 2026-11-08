#!/bin/sh
set -eu
psql --username postgres --dbname campus --set=ON_ERROR_STOP=1 \
  --set=owner_password="$D_OWNER_PASSWORD" --set=app_password="$D_APP_PASSWORD" <<'SQL'
CREATE ROLE d_owner LOGIN PASSWORD :'owner_password';
CREATE ROLE d_app LOGIN PASSWORD :'app_password';
ALTER DATABASE campus OWNER TO d_owner;
REVOKE CREATE ON SCHEMA public FROM PUBLIC;
SQL
