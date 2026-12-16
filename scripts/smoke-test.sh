#!/usr/bin/env bash
#----------------------------------------------------------------
#      ------ PowerBeacon Docker Image Smoke Test -------
#
# Builds the all-in-one image (or uses an existing one), starts
# it next to a throwaway PostgreSQL, and checks that it really
# works the way a user would run it.
#
# Usage:
#   scripts/smoke-test.sh                 # build ./Dockerfile, then test
#   IMAGE=kotsiossp97/powerbeacon:1.0.8 scripts/smoke-test.sh   # test an existing image
#   EXPECT_SOURCE_VERSION=1 IMAGE=... scripts/smoke-test.sh      # also require version == backend/pyproject.toml
#
# Exits non-zero (and prints container logs) on any failure.
#----------------------------------------------------------------

set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
RUN_ID="pb-smoke-$$"
NETWORK="${RUN_ID}-net"
DB_NAME="${RUN_ID}-db"
APP_NAME="${RUN_ID}-app"
HOST_PORT="${HOST_PORT:-18099}"
STARTUP_TIMEOUT="${STARTUP_TIMEOUT:-120}"
BASE_URL="http://localhost:${HOST_PORT}"

if [[ -z "${IMAGE:-}" ]]; then
  IMAGE="powerbeacon:smoke-test"
  BUILD_IMAGE=1
else
  BUILD_IMAGE=0
fi

failures=0
pass() { echo "  ✅ $*"; }
fail() { echo "  ❌ $*"; failures=$((failures + 1)); }

cleanup() {
  docker rm -f "$APP_NAME" "$DB_NAME" >/dev/null 2>&1 || true
  docker network rm "$NETWORK" >/dev/null 2>&1 || true
}
trap cleanup EXIT

dump_logs() {
  echo
  echo "---------------- app container logs ----------------"
  docker logs "$APP_NAME" 2>&1 | tail -n 80 || true
  echo "----------------------------------------------------"
}

if [[ "$BUILD_IMAGE" == 1 ]]; then
  echo "==> Building image $IMAGE"
  docker build -t "$IMAGE" "$ROOT_DIR"
fi

echo "==> Starting PostgreSQL and $IMAGE"
docker network create "$NETWORK" >/dev/null
docker run -d --name "$DB_NAME" --network "$NETWORK" \
  -e POSTGRES_USER=powerbeacon \
  -e POSTGRES_PASSWORD=smoke \
  -e POSTGRES_DB=powerbeacon \
  postgres:16-alpine >/dev/null

for _ in $(seq 1 30); do
  docker exec "$DB_NAME" pg_isready -U powerbeacon >/dev/null 2>&1 && break
  sleep 1
done

docker run -d --name "$APP_NAME" --network "$NETWORK" -p "${HOST_PORT}:80" \
  -e DB_URL="postgresql+psycopg2://powerbeacon:smoke@${DB_NAME}:5432/powerbeacon" \
  -e JWT_SECRET=smoke-test-secret \
  "$IMAGE" >/dev/null

echo "==> Waiting up to ${STARTUP_TIMEOUT}s for /health"
healthy=0
for _ in $(seq 1 "$STARTUP_TIMEOUT"); do
  if [[ "$(docker inspect -f '{{.State.Running}}' "$APP_NAME" 2>/dev/null)" != "true" ]]; then
    echo "  ❌ container exited during startup"
    dump_logs
    exit 1
  fi
  if curl -fsS "$BASE_URL/health" >/dev/null 2>&1; then
    healthy=1
    break
  fi
  sleep 1
done
if [[ "$healthy" != 1 ]]; then
  echo "  ❌ /health did not respond within ${STARTUP_TIMEOUT}s"
  dump_logs
  exit 1
fi

echo "==> Running checks"

# 1. Backend reachable through nginx
pass "GET /health -> 200"

# 2. Database connection + migrations (this endpoint queries the users table)
code=$(curl -s -o /dev/null -w '%{http_code}' "$BASE_URL/api/setup/status")
[[ "$code" == 200 ]] && pass "GET /api/setup/status -> 200 (DB + migrations OK)" \
  || fail "GET /api/setup/status -> $code"

# 3. Frontend bundle served
if curl -fsS "$BASE_URL/" | grep -qi '<div id="root"\|<!doctype html'; then
  pass "GET / serves the frontend"
else
  fail "GET / does not serve the frontend"
fi

# 4. Agent install script served
code=$(curl -s -o /dev/null -w '%{http_code}' "$BASE_URL/install-agent.sh")
[[ "$code" == 200 ]] && pass "GET /install-agent.sh -> 200" || fail "GET /install-agent.sh -> $code"

# 5. Reported version matches the source, and is not the "unknown" fallback
expected_version=$(grep -m1 -E '^version *=' "$ROOT_DIR/backend/pyproject.toml" | cut -d'"' -f2)
actual_version=$(docker exec "$APP_NAME" sh -c \
  'cd /app && .venv/bin/python -c "from powerbeacon.core import settings; print(settings.app_version)"' \
  2>/dev/null | tail -n1 || true)
# Compare against the source when we built the image, or when told to (CI).
if [[ ( "$BUILD_IMAGE" == 1 || "${EXPECT_SOURCE_VERSION:-0}" == 1 ) \
      && "$actual_version" != "$expected_version" ]]; then
  fail "app version is '$actual_version', expected '$expected_version' (from backend/pyproject.toml)"
elif [[ -z "$actual_version" || "$actual_version" == "unknown" ]]; then
  fail "app version could not be determined ('$actual_version')"
else
  pass "app version is $actual_version"
fi

# 6. No tracebacks in the logs
if docker logs "$APP_NAME" 2>&1 | grep -q 'Traceback'; then
  fail "a Python traceback appeared in the container logs"
else
  pass "no tracebacks in container logs"
fi

echo
if [[ "$failures" -gt 0 ]]; then
  echo "Smoke test FAILED ($failures check(s))"
  dump_logs
  exit 1
fi
echo "Smoke test passed for $IMAGE"
