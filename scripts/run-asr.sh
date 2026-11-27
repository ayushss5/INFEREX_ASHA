#!/usr/bin/env bash
# Start the AI4Bharat IndicConformer speech-recognition service (asr/) natively on this machine.
#
#   scripts/run-asr.sh            # serves http://127.0.0.1:8765 ; backend: ASR_URL=http://localhost:8765
#                                 # (from Docker: ASR_URL=http://host.docker.internal:8765)
#
# Needs HF_TOKEN (a Hugging Face read token, after accepting the model's terms at
# https://huggingface.co/ai4bharat/indic-conformer-600m-multilingual) in the environment or in the repo's .env.
# The token is never printed. The first start downloads the model (~2.4 GB) into the Hugging Face cache.
# Options: ASR_PORT (8765), ASR_HOST (127.0.0.1: not exposed to the network), ASR_VENV (asr/.venv).
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
PORT="${ASR_PORT:-8765}"
HOST="${ASR_HOST:-127.0.0.1}"
VENV="${ASR_VENV:-$ROOT/asr/.venv}"

# Read HF_TOKEN from .env if it is not already set. Only that one key is read; nothing is echoed.
if [ -z "${HF_TOKEN:-}" ] && [ -f "$ROOT/.env" ]; then
  HF_TOKEN="$(grep -E '^[[:space:]]*HF_TOKEN[[:space:]]*=' "$ROOT/.env" | tail -n 1 | cut -d= -f2- \
             | sed -e 's/^[[:space:]]*//' -e 's/[[:space:]]*$//' -e "s/^[\"']//" -e "s/[\"']$//")"
fi
if [ -z "${HF_TOKEN:-}" ]; then
  echo "run-asr: HF_TOKEN is not set (environment or $ROOT/.env)." >&2
  echo "         Accept the model terms on Hugging Face, create a read token, and add HF_TOKEN=... to .env." >&2
  exit 2
fi
export HF_TOKEN

if [ ! -x "$VENV/bin/python" ]; then
  echo "run-asr: creating the speech service environment in $VENV (first run only)"
  if command -v uv >/dev/null 2>&1; then
    uv venv "$VENV" --python 3.12
    uv pip install --python "$VENV/bin/python" -r "$ROOT/asr/requirements.txt"
  else
    python3.12 -m venv "$VENV"
    "$VENV/bin/pip" install -r "$ROOT/asr/requirements.txt"
  fi
fi

cd "$ROOT"
echo "run-asr: starting on http://$HOST:$PORT (model loads in the background; watch GET /health)"
exec "$VENV/bin/python" -m uvicorn asr.server:app --host "$HOST" --port "$PORT"
