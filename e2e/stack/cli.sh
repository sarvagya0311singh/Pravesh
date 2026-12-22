#!/usr/bin/env bash
# Run a backend command against the end-to-end database (the tests use it to make an admin).
#   ./stack/cli.sh python -m app.modules.identity.cli create-admin --email x@example.com
set -euo pipefail
cd "$(dirname "$0")/../../backend"
export E2E_WEB_PORT="${E2E_WEB_PORT:-5190}" E2E_API_PORT="${E2E_API_PORT:-8190}"
source ../e2e/stack/env.sh
exec uv run "$@"
