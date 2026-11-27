#!/usr/bin/env bash
# Serves the production build + API for Playwright: fresh SQLite file, demo seed, no keys.
set -euo pipefail
cd "$(dirname "$0")"
npm run build >/dev/null
DB="${TMPDIR:-/tmp}/bolo-e2e.db"
rm -f "$DB"
cd ../backend
STATIC_DIR=../frontend/dist DATABASE_URL="sqlite:///$DB" DEMO_SEED=true EXTRACTION_PROVIDER=rules \
  exec .venv/bin/uvicorn app.main:create_app --factory --port "${PORT:-8092}"
