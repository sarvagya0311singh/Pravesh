# The environment of the end-to-end API, sourced by api.sh and cli.sh (run from backend/).
# The same Postgres and Redis as development (.env, or the CI service containers), with the
# database and Redis db swapped for throwaway ones.
base_db="${E2E_BASE_DATABASE_URL:-$(uv run python -c 'from app.core.config import get_settings as s; print(s().database_url)')}"
base_redis="${E2E_BASE_REDIS_URL:-$(uv run python -c 'from app.core.config import get_settings as s; print(s().redis_url)')}"
export DATABASE_URL="${base_db%/*}/pravesh_e2e"
export REDIS_URL="${base_redis%/*}/13"
export APP_ENV=test
export CORS_ORIGINS="http://localhost:${E2E_WEB_PORT}"
export FRONTEND_URL="http://localhost:${E2E_WEB_PORT}"
export RAZORPAY_KEY_ID=rzp_test_E2E
export RAZORPAY_KEY_SECRET=e2e_key_secret
export RAZORPAY_WEBHOOK_SECRET=e2e_webhook_secret
export GOOGLE_CLIENT_ID= GOOGLE_CLIENT_SECRET=
export RESEND_API_KEY=
export STORAGE_BACKEND=local
export MEDIA_ROOT="${TMPDIR:-/tmp}/pravesh-e2e-media"
export EMAIL_OUTBOX_DIR="${TMPDIR:-/tmp}/pravesh-e2e-outbox"
export TICKET_SIGNING_KEY="2osYCqKTmVN7PHG_eytN83QxJyStX4wxMUFA60Scu-8="  # throwaway, e2e only
export TICKET_KEY_ID=1

# The public site runs as a demo (D-077), so the e2e tests (and their axe checks) cover the
# demo notice and the test-payment hint. No worker runs here, so no sample events appear.
export DEMO_MODE=true
