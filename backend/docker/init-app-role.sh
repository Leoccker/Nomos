#!/bin/sh
set -eu

psql -v ON_ERROR_STOP=1 \
  --username "$POSTGRES_USER" \
  --dbname "$POSTGRES_DB" \
  -v app_password="$NOMOS_APP_PASSWORD" \
  -v worker_password="$NOMOS_WORKER_PASSWORD" \
  -v auth_password="$NOMOS_AUTH_PASSWORD" <<'SQL'
CREATE ROLE nomos_app LOGIN PASSWORD :'app_password' NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION;
CREATE ROLE nomos_worker LOGIN PASSWORD :'worker_password' NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION;
CREATE ROLE nomos_auth LOGIN PASSWORD :'auth_password' NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION;
GRANT CONNECT ON DATABASE nomos TO nomos_app;
GRANT CONNECT ON DATABASE nomos TO nomos_worker, nomos_auth;
GRANT USAGE ON SCHEMA public TO nomos_app;
GRANT USAGE ON SCHEMA public TO nomos_worker, nomos_auth;
SQL
