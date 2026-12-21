#!/usr/bin/env bash
# Preview-pod PostgreSQL (supervisor program "postgres"). Not used on a self-hosted server, where Postgres is
# managed by the OS. The data lives on the persistent /app volume so it survives pod restarts.
set -euo pipefail
PGBIN=/usr/lib/postgresql/15/bin
DATA=/app/.pgdata
SOCK=/var/run/postgresql

# On a pod resume the postgres OS user/package can appear a little after supervisor starts us: wait for it.
for _ in $(seq 180); do id postgres >/dev/null 2>&1 && [ -x "$PGBIN/postgres" ] && break; sleep 1; done
mkdir -p "$DATA" "$SOCK"
chown postgres:postgres "$DATA" "$SOCK"
chmod 700 "$DATA"
if [ ! -s "$DATA/PG_VERSION" ]; then
  su postgres -c "$PGBIN/initdb -D $DATA -U postgres --auth-local=trust --auth-host=scram-sha-256 -E UTF8 --locale=C.UTF-8" >/dev/null
fi

su postgres -c "$PGBIN/postgres -D $DATA -k $SOCK -p 5432 -c listen_addresses=localhost" &
PID=$!
trap 'kill -INT $PID 2>/dev/null; wait $PID' INT TERM

for _ in $(seq 60); do su postgres -c "$PGBIN/pg_isready -q -h $SOCK -p 5432" && break; sleep 1; done
psql() { su postgres -c "/usr/bin/psql -h $SOCK -p 5432 -tAc \"$1\""; }
[ "$(psql "SELECT 1 FROM pg_roles WHERE rolname='wildhound'")" = "1" ] || psql "CREATE ROLE wildhound LOGIN CREATEDB PASSWORD 'wildhound'"
for db in wildhound wildhound_test wildhound_test_members; do
  [ "$(psql "SELECT 1 FROM pg_database WHERE datname='$db'")" = "1" ] || psql "CREATE DATABASE $db OWNER wildhound"
done
wait $PID
