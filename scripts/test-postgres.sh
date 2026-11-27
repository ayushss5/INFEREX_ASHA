#!/usr/bin/env bash
# Runs the backend's PostgreSQL tests against a throwaway postgres:16-alpine container, then checks the Supabase
# security model: the migration applies cleanly (twice), RLS is on with no policies, and the anon/authenticated roles
# Supabase's APIs use cannot read anything. The container is removed afterwards, even on failure.
#
# Usage: scripts/test-postgres.sh [extra pytest args]
# Needs Docker and the backend venv (cd backend && uv venv .venv --python 3.12 && uv pip install -r requirements-dev.txt).
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
DOCKER="${DOCKER:-$(command -v docker || echo /Applications/Docker.app/Contents/Resources/bin/docker)}"
PATH="$(dirname "$DOCKER"):$PATH"  # Docker Desktop's credential helpers live next to its CLI
PYTEST="${PYTEST:-$ROOT/backend/.venv/bin/pytest}"
IMAGE="${POSTGRES_IMAGE:-postgres:16-alpine}"
NAME="bolo-asha-pgtest-$$"
DB=bolo
PASSWORD="pgtest-$(python3 -c "import secrets; print(secrets.token_hex(12))")"  # throwaway, never leaves this machine
PORT="$(python3 -c 'import socket; s = socket.socket(); s.bind(("127.0.0.1", 0)); print(s.getsockname()[1]); s.close()')"
LOG="$(mktemp -t bolo-pgtest.XXXXXX)"

cleanup() { "$DOCKER" rm -f "$NAME" >/dev/null 2>&1 || true; rm -f "$LOG"; }
trap cleanup EXIT

psql() { "$DOCKER" exec -i "$NAME" psql -X -q -v ON_ERROR_STOP=1 -U postgres -d "$DB" "$@"; }
fail() { echo "FAIL: $*" >&2; exit 1; }

echo "==> starting $IMAGE on 127.0.0.1:$PORT"
"$DOCKER" run -d --rm --name "$NAME" -e POSTGRES_PASSWORD="$PASSWORD" -e POSTGRES_DB="$DB" \
  -p "127.0.0.1:$PORT:5432" "$IMAGE" >/dev/null

# The image's init phase runs a socket-only server and then restarts, so wait for TCP inside the container.
for _ in $(seq 1 60); do
  if "$DOCKER" exec "$NAME" pg_isready -q -h 127.0.0.1 -U postgres -d "$DB" 2>/dev/null; then break; fi
  sleep 1
done
"$DOCKER" exec "$NAME" pg_isready -q -h 127.0.0.1 -U postgres -d "$DB" || fail "postgres did not become ready"
echo "==> ready"

echo "==> creating Supabase's API roles with Supabase's default grants (so the REVOKEs are really tested)"
psql <<'SQL'
CREATE ROLE anon NOLOGIN;
CREATE ROLE authenticated NOLOGIN;
GRANT USAGE ON SCHEMA public TO anon, authenticated;
ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT ALL ON TABLES TO anon, authenticated;
SQL

shopt -s nullglob
migrations=("$ROOT"/supabase/migrations/*.sql)
[ ${#migrations[@]} -gt 0 ] || fail "no migrations in supabase/migrations"
for pass in 1 2; do  # the second pass proves the migration is idempotent
  for m in "${migrations[@]}"; do
    echo "==> applying $(basename "$m") (pass $pass)"
    psql -1 -f - <"$m"
  done
done

echo "==> pytest backend/tests/test_postgres.py"
(cd "$ROOT/backend" && TEST_DATABASE_URL="postgresql://postgres:$PASSWORD@127.0.0.1:$PORT/$DB" \
  "$PYTEST" -p no:cacheprovider -rs tests/test_postgres.py "$@") | tee "$LOG"
if grep -qE "[0-9]+ skipped" "$LOG"; then fail "Postgres tests were skipped"; fi

echo "==> RLS check (pg_class.relrowsecurity)"
rls="$(psql -tA -F ' ' -c "SELECT relname, relrowsecurity FROM pg_class
  WHERE relnamespace = 'public'::regnamespace AND relname IN ('workers', 'visits', 'visit_entries') ORDER BY relname")"
echo "$rls"
[ "$(grep -c ' t$' <<<"$rls")" -eq 3 ] || fail "row level security is not enabled on all three tables"

policies="$(psql -tA -c "SELECT count(*) FROM pg_policies WHERE schemaname = 'public'")"
echo "policies on public tables: $policies"
[ "$policies" -eq 0 ] || fail "expected no RLS policies"

echo "==> API roles cannot read or write"
for role in anon authenticated; do
  for table in visits visit_entries workers; do
    if out="$(psql -c "SET ROLE $role; SELECT count(*) FROM $table;" 2>&1)"; then
      fail "$role could SELECT from $table: $out"
    fi
    grep -q "permission denied" <<<"$out" || fail "unexpected error for $role on $table: $out"
    echo "$role SELECT $table: denied ($(grep -o 'permission denied[^"]*' <<<"$out" | head -1))"
  done
  if out="$(psql -c "SET ROLE $role; INSERT INTO workers VALUES ('x', 'x', 'x', 'hi');" 2>&1)"; then
    fail "$role could INSERT into workers"
  fi
  echo "$role INSERT workers: denied"
done

echo "==> all Postgres checks passed"
