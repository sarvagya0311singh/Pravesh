# Pravesh

*Pravesh* means "entry". It is an event-ticketing platform: organisers create events and sell tickets,
buyers pay with Razorpay (test mode) and get a QR ticket by email, and staff scan the QR at the door.
The headline goal is **no overselling under load**, proven with a k6 load test.

Stack: React + Vite + TypeScript frontend, FastAPI (Python) modular-monolith backend, PostgreSQL, Redis, ARQ worker.
See [`docs/`](docs/) for scope, architecture and decisions.

> Status: Milestone 1 (project skeleton). There is a health page, but no features yet.

## Quickstart

Works on **Windows (WSL2 Ubuntu)** and **macOS** (Intel or Apple silicon).

### 1. Prerequisites (one-time)

| Tool | Windows (inside WSL2 Ubuntu) | macOS |
|---|---|---|
| Git, make | `sudo apt install git make` | `xcode-select --install` |
| Docker | Docker Desktop for Windows, with *Settings → Resources → WSL integration* turned on for your Ubuntu distro | Docker Desktop for Mac |
| uv (Python) | `curl -LsSf https://astral.sh/uv/install.sh \| sh` | same, or `brew install uv` |
| Node (via nvm) | [nvm](https://github.com/nvm-sh/nvm#installing-and-updating), then `nvm install` in the repo | same |

On Windows, keep the repo **inside the WSL filesystem** (for example `~/projects/pravesh`), not on `C:` or in OneDrive.
You don't need to install Python yourself: uv downloads the version pinned in `.python-version`.
`nvm install` reads the Node version from `.nvmrc`.

### 2. First run

```bash
git clone https://github.com/sarvagya0311singh/Pravesh.git pravesh
cd pravesh
cp .env.example .env      # local settings; .env is never committed
nvm use                   # Node version from .nvmrc
make install              # backend (uv sync) + frontend (npm ci)
make up                   # start Postgres + Redis in Docker, waits until healthy
make migrate              # apply database migrations
```

### 3. Run the app (one terminal each)

```bash
make backend    # API on http://localhost:8000  (docs: http://localhost:8000/docs)
make frontend   # web app on http://localhost:5180
make worker     # background job worker (optional for now)
```

Open http://localhost:5180. The page shows whether the API, database and Redis are up.
You can also check the API directly: `curl localhost:8000/api/health`.

### Changing ports

If another project already uses one of these ports, change it in your `.env`:

| Setting | Default | Used by |
|---|---|---|
| `FRONTEND_PORT` | 5180 | `make frontend` (Vite dev server) |
| `API_PORT` | 8000 | `make backend`, and the Vite `/api` proxy target |
| `POSTGRES_PORT` | 5432 | docker compose (then also update `DATABASE_URL`) |
| `REDIS_PORT` | 6379 | docker compose (then also update `REDIS_URL`) |

If you change `FRONTEND_PORT`, update `CORS_ORIGINS` to match. For a one-off run, put the value on the command line: `make frontend FRONTEND_PORT=5190`.

### 4. Tests and linters

```bash
make test       # pytest (needs `make up`) + vitest
make lint       # ruff, mypy, eslint, prettier, tsc
```

### Day to day

- `make down` stops Postgres and Redis. Your data is kept in Docker volumes.
- Switching machines: push before you leave and pull when you arrive. Then run `make install` and `make migrate` if dependencies or migrations changed.
- Run `make help` to see every command.

## Layout

```
backend/    FastAPI app (app/), Alembic migrations, pytest tests. Managed with uv.
frontend/   React + Vite + TypeScript, Tailwind CSS, shadcn/ui, TanStack Query.
docs/       Project overview, architecture, decisions, progress.
docker-compose.yml   Postgres + Redis for local development.
```
