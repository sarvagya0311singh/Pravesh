#!/usr/bin/env bash
# The load test (D-068): run with `make loadtest` from the repo root (needs `make up`).
#
# For the gate off, then on: empty the load-test database, create one event with 100 seats
# and 500 logged-in buyers, start the API with the gate switched off or on, fire 500 hold
# requests at once with k6 (official Docker image), pay every hold through the signed
# webhook, check the database, and save the numbers in loadtest/results/.
#
# The API under test is the production image (backend/Dockerfile) in a container on the
# same Docker network as the development Postgres and Redis, and k6 talks to it there:
# container to container, so Docker Desktop's port forwarding (which drops connections when
# 500 open at once) isn't part of what's measured.
#
# Everything runs against its own database (pravesh_loadtest) and Redis database 14, so
# development data is never touched. Works on Linux, WSL2 and macOS (Docker Desktop).
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
OUT="$ROOT/loadtest/out"
RESULTS="$ROOT/loadtest/results"
PORT="${LOADTEST_PORT:-8100}"   # published on 127.0.0.1 only, for the confirm step
WORKERS="${LOADTEST_WORKERS:-4}"
K6_IMAGE="grafana/k6:1.4.2"
API_IMAGE="pravesh-api:loadtest"
API_CONTAINER="pravesh-loadtest-api"

# Same Postgres and Redis as development (from .env), different database and Redis db.
dev_url="$(cd "$ROOT/backend" && uv run python -c 'from app.core.config import get_settings as s; print(s().database_url)')"
dev_redis="$(cd "$ROOT/backend" && uv run python -c 'from app.core.config import get_settings as s; print(s().redis_url)')"
export DATABASE_URL="${dev_url%/*}/pravesh_loadtest"
export REDIS_URL="${dev_redis%/*}/14"
export APP_ENV=development
export RAZORPAY_KEY_ID=rzp_test_LOADTEST
export RAZORPAY_KEY_SECRET=loadtest_key_secret
export RAZORPAY_WEBHOOK_SECRET=loadtest_webhook_secret
export RESEND_API_KEY=
export EMAIL_OUTBOX_DIR="$OUT/outbox"
export TICKET_SIGNING_KEY="2osYCqKTmVN7PHG_eytN83QxJyStX4wxMUFA60Scu-8="  # throwaway, load test only
export TICKET_KEY_ID=1

# The Docker network of the development Postgres (`make up`); the API and k6 join it.
pg_container="$(cd "$ROOT" && docker compose ps -q postgres)"
[[ -n "$pg_container" ]] || { echo "Postgres isn't running: run make up first."; exit 1; }
NETWORK="$(docker inspect -f '{{range $name, $_ := .NetworkSettings.Networks}}{{$name}}{{end}}' "$pg_container")"
# Inside that network the services are called postgres and redis.
db_path="${DATABASE_URL#*://}"
DOCKER_DATABASE_URL="postgresql+asyncpg://${db_path%%@*}@postgres:5432/pravesh_loadtest"
DOCKER_REDIS_URL="redis://redis:6379/14"

echo "Building the API image..."
docker build -q -t "$API_IMAGE" "$ROOT/backend" >/dev/null

mkdir -p "$OUT" "$RESULTS"
stop_api() { docker rm -f "$API_CONTAINER" >/dev/null 2>&1 || true; }
trap stop_api EXIT
stop_api

lt() { (cd "$ROOT/backend" && uv run python -m app.loadtest "$@"); }

for gate in ${LOADTEST_GATES:-off on}; do
  echo
  echo "=== Gate $gate ==="
  if [[ "$gate" == on ]]; then export REDIS_GATE_ENABLED=true; else export REDIS_GATE_ENABLED=false; fi
  lt prepare
  lt setup --out "$OUT"

  docker run -d --name "$API_CONTAINER" --network "$NETWORK" -p "127.0.0.1:$PORT:8000" \
    -e APP_ENV -e RAZORPAY_KEY_ID -e RAZORPAY_KEY_SECRET -e RAZORPAY_WEBHOOK_SECRET \
    -e TICKET_SIGNING_KEY -e TICKET_KEY_ID -e REDIS_GATE_ENABLED -e RESEND_API_KEY= \
    -e CORS_ORIGINS="$(cd "$ROOT/backend" && uv run python -c 'from app.core.config import get_settings as s; print(s().cors_origins)')" \
    -e DATABASE_URL="$DOCKER_DATABASE_URL" -e REDIS_URL="$DOCKER_REDIS_URL" \
    "$API_IMAGE" uvicorn app.main:app --host 0.0.0.0 --port 8000 --workers "$WORKERS" \
    --backlog 4096 --no-access-log --log-level warning >/dev/null
  for _ in $(seq 1 60); do
    curl -sf "http://127.0.0.1:$PORT/api/health" >/dev/null && break
    sleep 0.5
  done
  curl -sf "http://127.0.0.1:$PORT/api/health" >/dev/null || { docker logs "$API_CONTAINER"; echo "The API didn't start."; exit 1; }
  # Let every worker finish starting before the burst.
  sleep 3

  docker run --rm --user "$(id -u):$(id -g)" --network "$NETWORK" \
    -v "$ROOT/loadtest:/scripts:ro" -v "$OUT:/out" \
    -e BASE_URL="http://$API_CONTAINER:8000" -e GATE="$gate" \
    "$K6_IMAGE" run --quiet /scripts/hold.js

  inserted="$(lt reached)"
  lt confirm --out "$OUT" --base-url "http://127.0.0.1:$PORT"
  stop_api
  lt check --out "$OUT" --gate "$gate" --results "$RESULTS/gate-$gate.json" \
    --orders-inserted "$inserted" || failed=1
done

echo
(cd "$ROOT/backend" && uv run python -m app.loadtest summary "$RESULTS"/gate-*.json)
if [[ "${failed:-0}" == 1 ]]; then echo "The load test FAILED a check (see above)."; exit 1; fi
echo "Both runs passed. Results: loadtest/results/gate-off.json and gate-on.json"
