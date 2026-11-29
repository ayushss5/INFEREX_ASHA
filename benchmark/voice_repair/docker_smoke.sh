#!/usr/bin/env bash
# Clean-copy Docker check of the working tree: no .env, no credentials, no local models, the repository's own
# docker-compose.yml. Only the published host port is moved (127.0.0.1:18080) by an override file inside the temporary
# copy, because a local app may already use 8080. Removes its own containers, volume and image afterwards.
set -euo pipefail
REPO="$(cd "$(dirname "$0")/../.." && pwd)"
DOCKER="${DOCKER:-$(command -v docker || echo /Applications/Docker.app/Contents/Resources/bin/docker)}"
WORK="$(mktemp -d)"
PROJECT="bolovoice$RANDOM"
cleanup() {
  (cd "$WORK/candidate" 2>/dev/null && "$DOCKER" compose -p "$PROJECT" -f docker-compose.yml -f compose.smoke.yml down -v --remove-orphans >/dev/null 2>&1) || true
  "$DOCKER" image rm "$PROJECT-app" >/dev/null 2>&1 || true
  rm -rf "$WORK"
}
trap cleanup EXIT

mkdir -p "$WORK/candidate"
(cd "$REPO" && git ls-files -co --exclude-standard -z | tar --null -T - -cf -) | (cd "$WORK/candidate" && tar -xf -)
cd "$WORK/candidate"
test ! -e .env && echo "candidate: $(git -C "$REPO" ls-files -co --exclude-standard | wc -l | tr -d ' ') files, no .env"
cat > compose.smoke.yml <<'YAML'
services:
  app:
    ports: !override
      - "127.0.0.1:18080:8080"
YAML
env -i PATH="$PATH" HOME="$HOME" "$DOCKER" compose -p "$PROJECT" config >/dev/null && echo "compose config resolves without .env"
env -i PATH="$PATH" HOME="$HOME" "$DOCKER" compose -p "$PROJECT" -f docker-compose.yml -f compose.smoke.yml up --build -d --wait --wait-timeout 240
echo "container: $("$DOCKER" compose -p "$PROJECT" -f docker-compose.yml -f compose.smoke.yml ps --format '{{.Name}} {{.Status}}')"
curl -fsS http://127.0.0.1:18080/ | grep -q '<div id="root"' && echo "the app's page is served at /"
python3 "$REPO/benchmark/voice_repair/docker_smoke.py" http://127.0.0.1:18080
echo "restart count: $("$DOCKER" inspect -f '{{.RestartCount}}' "$("$DOCKER" compose -p "$PROJECT" -f docker-compose.yml -f compose.smoke.yml ps -q app)")"
