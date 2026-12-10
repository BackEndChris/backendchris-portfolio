#!/bin/sh
# Run once by the Postgres image when the data volume is empty. The app gets its own role that owns the
# database (it runs migrations) but is not a superuser.
set -eu
psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" \
  -v app_password="$APP_DB_PASSWORD" -v db="$POSTGRES_DB" <<'SQL'
CREATE ROLE portfolio_app LOGIN PASSWORD :'app_password';
ALTER DATABASE :"db" OWNER TO portfolio_app;
ALTER SCHEMA public OWNER TO portfolio_app;
SQL
