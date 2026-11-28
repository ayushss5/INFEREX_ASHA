#!/usr/bin/env bash
# Start the AI4Bharat Indic-TTS text-to-speech service (tts/) natively on this machine.
#
#   scripts/run-tts.sh            # serves http://127.0.0.1:8766 ; backend: TTS_URL=http://localhost:8766
#                                 # (from Docker: TTS_URL=http://host.docker.internal:8766)
#
# The voices are public GitHub release assets (https://github.com/AI4Bharat/Indic-TTS/releases/tag/v1-checkpoints-release,
# MIT licence, not gated), so no token is needed. HF_TOKEN is still read from .env exactly as scripts/run-asr.sh
# does (that one key only, never printed) so both sidecars see the same environment; it is not required.
# The first start downloads about 1.5 GB per language (hi, bn, en: about 4.6 GB) and keeps ~0.56 GB per language
# in TTS_HOME (~/.cache/bolo-asha/tts).
# Options: TTS_PORT (8766), TTS_HOST (127.0.0.1: not exposed to the network), TTS_VENV (tts/.venv),
#          TTS_DEVICE (auto|mps|cpu), TTS_LANGUAGES (hi,bn,en), TTS_VOICE (female|male), TTS_HOME.
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
PORT="${TTS_PORT:-8766}"
HOST="${TTS_HOST:-127.0.0.1}"
VENV="${TTS_VENV:-$ROOT/tts/.venv}"

# Read HF_TOKEN from .env if it is not already set. Only that one key is read; nothing is echoed.
if [ -z "${HF_TOKEN:-}" ] && [ -f "$ROOT/.env" ]; then
  HF_TOKEN="$(grep -E '^[[:space:]]*HF_TOKEN[[:space:]]*=' "$ROOT/.env" | tail -n 1 | cut -d= -f2- \
             | sed -e 's/^[[:space:]]*//' -e 's/[[:space:]]*$//' -e "s/^[\"']//" -e "s/[\"']$//")" || true
fi
if [ -n "${HF_TOKEN:-}" ]; then
  export HF_TOKEN
fi

if [ ! -x "$VENV/bin/python" ]; then
  echo "run-tts: creating the speech service environment in $VENV (first run only)"
  if command -v uv >/dev/null 2>&1; then
    uv venv "$VENV" --python 3.12
    uv pip install --python "$VENV/bin/python" -r "$ROOT/tts/requirements.txt"
  else
    python3.12 -m venv "$VENV"
    "$VENV/bin/pip" install -r "$ROOT/tts/requirements.txt"
  fi
fi

cd "$ROOT"
echo "run-tts: starting on http://$HOST:$PORT (voices load in the background; watch GET /health)"
exec "$VENV/bin/python" -m uvicorn tts.server:app --host "$HOST" --port "$PORT"
