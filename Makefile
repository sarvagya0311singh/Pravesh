# Pravesh developer commands. Works on Linux (WSL2) and macOS.
# Run `make help` to list them.

# Read the repo-root .env (if present) so ports match the rest of the app.
# One-off override on the command line: `make frontend FRONTEND_PORT=5190`.
-include .env
FRONTEND_PORT ?= 5180
API_PORT ?= 8000

.PHONY: help up down migrate backend worker frontend install test test-backend test-frontend lint lint-backend lint-frontend

help:
	@echo "make up        Start Postgres and Redis (docker compose)"
	@echo "make down      Stop Postgres and Redis (data is kept)"
	@echo "make install   Install backend and frontend dependencies"
	@echo "make migrate   Apply database migrations"
	@echo "make backend   Run the API with auto-reload on http://localhost:$(API_PORT)"
	@echo "make worker    Run the ARQ background worker"
	@echo "make frontend  Run the Vite dev server on http://localhost:$(FRONTEND_PORT)"
	@echo "make test      Run backend and frontend tests"
	@echo "make lint      Run linters, formatters (check mode) and type checks"

up:
	docker compose up -d --wait --quiet-pull

down:
	docker compose down

install:
	cd backend && uv sync
	cd frontend && npm ci

migrate:
	cd backend && uv run alembic upgrade head

backend:
	cd backend && uv run uvicorn app.main:app --reload --port $(API_PORT)

worker:
	cd backend && uv run arq app.worker.WorkerSettings --watch app

frontend:
	cd frontend && FRONTEND_PORT=$(FRONTEND_PORT) API_PORT=$(API_PORT) npm run dev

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
