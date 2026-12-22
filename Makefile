# Pravesh developer commands. Works on Linux (WSL2) and macOS.
# Run `make help` to list them.

# Read only the two ports from the repo-root .env (if present) so they match the rest of
# the app. Other settings are read by the apps themselves, so a variable set in the shell
# (e.g. `DATABASE_URL=... make migrate`) is never overridden by .env here.
# One-off override: `make frontend FRONTEND_PORT=5190` (or FRONTEND_PORT=5190 make frontend).
FRONTEND_PORT ?= $(or $(shell sed -n 's/^FRONTEND_PORT=//p' .env 2>/dev/null),5180)
API_PORT ?= $(or $(shell sed -n 's/^API_PORT=//p' .env 2>/dev/null),8000)

.PHONY: help up down migrate seed create-admin ticket-key backend worker frontend frontend-preview install test test-backend test-frontend lint lint-backend lint-frontend loadtest e2e screenshots

help:
	@echo "make up        Start Postgres and Redis (docker compose)"
	@echo "make down      Stop Postgres and Redis (data is kept)"
	@echo "make install   Install backend and frontend dependencies"
	@echo "make migrate   Apply database migrations"
	@echo "make seed      Add demo events and a demo organiser (development only; prints the password)"
	@echo "make create-admin EMAIL=you@example.com [ADMIN_NAME=\"Your Name\"]"
	@echo "               Create an admin, or promote an existing user to admin"
	@echo "make ticket-key Print a new QR ticket signing key for .env (TICKET_SIGNING_KEY, TICKET_KEY_ID)"
	@echo "make backend   Run the API with auto-reload on http://localhost:$(API_PORT)"
	@echo "make worker    Run the ARQ background worker"
	@echo "make frontend  Run the Vite dev server on http://localhost:$(FRONTEND_PORT)"
	@echo "make frontend-preview  Build, then serve the built app (installable scanner) on the same port"
	@echo "make test      Run backend and frontend tests"
	@echo "make lint      Run linters, formatters (check mode) and type checks"
	@echo "make loadtest  k6 load test: 500 buyers for 100 seats, gate off then on (needs make up)"
	@echo "make e2e       Playwright end-to-end tests against the built app, with accessibility checks (needs make up)"
	@echo "make screenshots  README images in docs/images/ and the share image, from demo data (needs make up)"

up:
	docker compose up -d --wait --quiet-pull

down:
	docker compose down

install:
	cd backend && uv sync
	cd frontend && npm ci

migrate:
	cd backend && uv run alembic upgrade head

seed:
	cd backend && uv run python -m app.seed

create-admin:
	@test -n "$(EMAIL)" || (echo 'Usage: make create-admin EMAIL=you@example.com [ADMIN_NAME="Your Name"]'; exit 1)
	cd backend && uv run python -m app.modules.identity.cli create-admin --email "$(EMAIL)" $(if $(ADMIN_NAME),--name "$(ADMIN_NAME)",)

ticket-key:
	@cd backend && uv run python -m app.modules.tickets.cli

backend:
	cd backend && uv run uvicorn app.main:app --reload --port $(API_PORT)

worker:
	cd backend && uv run arq app.worker.WorkerSettings --watch app

frontend:
	cd frontend && FRONTEND_PORT=$(FRONTEND_PORT) API_PORT=$(API_PORT) npm run dev

# The built app (with the installable scanner's manifest and service worker) on the same port.
frontend-preview:
	cd frontend && npm run build && FRONTEND_PORT=$(FRONTEND_PORT) API_PORT=$(API_PORT) npx vite preview

test: test-backend test-frontend

test-backend:
	cd backend && uv run pytest

test-frontend:
	cd frontend && npm test

lint: lint-backend lint-frontend

lint-backend:
	cd backend && uv run ruff check . && uv run ruff format --check . && uv run mypy app tests

lint-frontend:
	cd frontend && npm run lint && npm run format:check && npm run typecheck

# The k6 load test (D-068): its own database and Redis db, k6 from Docker. Results are saved in
# loadtest/results/ and a summary table is printed.
loadtest:
	./loadtest/run.sh

# End-to-end tests (D-069): Playwright starts its own API (APP_ENV=test, database pravesh_e2e,
# Redis db 13) and the built frontend, then drives Chromium through the main journey.
e2e:
	cd e2e && npm install --no-fund --no-audit && npx playwright install chromium && npx playwright test

# Portfolio images (Milestone 12): the e2e stack with demo data (e2e/stack/screens_data.py),
# saved as WebP in docs/images/ plus frontend/public/og-image.png. Safe to run again.
screenshots:
	cd e2e && npm install --no-fund --no-audit && npx playwright install chromium && npx playwright test -c playwright.screens.config.ts
