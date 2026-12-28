#!/bin/sh
# Start command for Render's free web service (Milestone 14, D-084, D-085):
#   sh /app/start.sh
# 1. Apply database migrations. If they fail, stop here: the app never starts against a
#    schema it doesn't expect, and Render keeps the previous deploy running.
# 2. Start ONE uvicorn worker on $PORT (Render sets it; 10000 by default). With
#    EMBEDDED_WORKER=true the ARQ worker runs inside it, so there must be exactly one process.
# Render's free plan has no pre-deploy command, so migrations run here on every start; when
# nothing changed, `alembic upgrade head` only reads the version table.
set -eu

if ! alembic upgrade head; then
    echo "start.sh: database migration failed; not starting the app" >&2
    exit 1
fi

# Render's proxy is the only thing that can reach $PORT, so its forwarded headers are
# trusted (the real client address is used for rate limits). uvicorn handles SIGTERM:
# running requests and the embedded worker get up to 20 of Render's 30 seconds to finish.
exec uvicorn app.main:app \
    --host 0.0.0.0 \
    --port "${PORT:-10000}" \
    --workers 1 \
    --proxy-headers \
    --forwarded-allow-ips='*' \
    --timeout-graceful-shutdown 20 \
    --no-server-header
