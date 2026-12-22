#!/usr/bin/env bash
# The API for the end-to-end tests: APP_ENV=test (fake Razorpay, the test-only checkout route),
# on its own database and Redis database, emptied before every run. Started by Playwright.
set -euo pipefail
cd "$(dirname "$0")/../../backend"

source ../e2e/stack/env.sh

uv run python -m app.devdb reset
exec uv run uvicorn app.main:app --host 127.0.0.1 --port "${E2E_API_PORT}" --log-level warning
