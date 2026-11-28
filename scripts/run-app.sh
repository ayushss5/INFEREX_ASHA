#!/usr/bin/env bash
# Launch the local worker and supervisor app after Ollama and the speech sidecars are running.
set -euo pipefail

root="$(cd "$(dirname "$0")/.." && pwd)"
port="${BOLO_PORT:-8080}"

npm --prefix "$root/frontend" run build
cd "$root/backend"

export STATIC_DIR="$root/frontend/dist"
export DATABASE_URL="${DATABASE_URL:-sqlite:///bolo-local.db}"
export ASR_URL="${ASR_URL:-http://127.0.0.1:8765}"
export TTS_URL="${TTS_URL:-http://127.0.0.1:8766}"
export OLLAMA_BASE_URL="${OLLAMA_BASE_URL:-${OLLAMA_URL:-http://127.0.0.1:11434}}"
export GEMMA_MODEL="${GEMMA_MODEL:-${OLLAMA_MODEL:-gemma4:latest}}"
export DEMO_SEED="${DEMO_SEED:-false}"

echo "Worker app: http://127.0.0.1:$port/"
echo "Check model and database readiness at http://127.0.0.1:$port/api/capabilities"
exec .venv/bin/python -m uvicorn app.main:create_app --factory --host 127.0.0.1 --port "$port"
