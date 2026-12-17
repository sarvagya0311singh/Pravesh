#!/usr/bin/env bash
# The frontend for the end-to-end tests: the production build, served by vite preview with
# /api and /media forwarded to the e2e API. Started by Playwright.
set -euo pipefail
cd "$(dirname "$0")/../../frontend"
npm run build >/dev/null
FRONTEND_PORT="${E2E_WEB_PORT}" API_PORT="${E2E_API_PORT}" exec npx vite preview --strictPort
