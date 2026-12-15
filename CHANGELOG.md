# Pravesh: changelog

Newest entries first. One entry per working session.
Format: `## YYYY-MM-DD · Account · branch` then what changed and which files.

---

## 2026-12-15 · Account B · main (3)

DESIGN.md design system.
- New `DESIGN.md` at the repo root, in the impeccable DESIGN.md format (YAML token frontmatter + canonical sections). It covers: the direction ("The Cinema Lobby at Night", with the poster as the one loud element), colour tokens with contrast ratios, typography (Playfair for poster and event titles, Instrument Sans for UI, a full type scale), spacing, radii, borders, flat elevation (only the bulb and title glows), motion, signature components with measurements and states (event hero with marquee bulbs, date stub, ticket stub, checkout bar, buttons, chips, inputs), area guidance (buyer, organiser dashboard, scanner), content rules (₹ Indian grouping, IST, exact CTAs, errors) and do's and don'ts.
- `frontend/src/index.css`: red changed from `#e5604f` to `#f28b82`. New tokens for secondary text, gold text, text on gold, hero backdrop, curtain, ticket-stub states, sold-out text, checkout bar and disabled CTA, all exposed as Tailwind colours. `--primary-foreground` is now text-on-gold. The radii are now explicit (4/8/10/12/14/20px). Tailwind's `hover:` is redefined to apply only under `(hover: hover) and (pointer: fine)`. A `--pv-twinkle-duration` token, the `pv-twinkle` keyframes and an `animate-twinkle` utility were added, and the utility is turned off for reduced motion.
- D-018 recorded. The CLAUDE.md file map entry for DESIGN.md is updated.
- Verified: `make lint` and `make test` pass. The built CSS has the hover guard, and the twinkle keyframes are generated when the class is used.
- Files: `DESIGN.md`, `frontend/src/index.css`, `docs/DECISIONS.md`, `docs/PROGRESS.md`, `CHANGELOG.md`, `CLAUDE.md`.

## 2026-12-15 · Account B · main (2)

Configurable dev ports. Another app on this machine already uses 5173.
- `.env.example`: new `FRONTEND_PORT=5180` and `API_PORT=8000`. `CORS_ORIGINS` is now `http://localhost:5180`, and so is the backend default in `app/core/config.py`.
- `frontend/vite.config.ts`: loads the repo-root `.env` with `loadEnv`. Dev server port comes from `FRONTEND_PORT` (default 5180, `strictPort` kept). The `/api` proxy target uses `API_PORT` (default 8000). `VITE_API_PROXY_TARGET` is removed.
- `Makefile`: `-include .env` plus `?=` defaults (portable GNU make syntax that also works with macOS make 3.81). `make backend` runs uvicorn on `$(API_PORT)`. `make frontend` passes both ports to Vite. One-off override: `make frontend FRONTEND_PORT=5190`.
- README: new URL and a "Changing ports" section. ARCHITECTURE.md ports line updated.
- Verified: lint and tests pass. The health page and `/api/health` via the proxy on 5180 return 200. The override run (Vite on 5190, API on 8010) also returns 200.
- Files: `.env.example`, `Makefile`, `backend/app/core/config.py`, `frontend/vite.config.ts`, `README.md`, `docs/ARCHITECTURE.md`, `docs/PROGRESS.md`, `CHANGELOG.md`.

## 2026-12-15 · Account B · main

Milestone 1: project setup (two commits).
- **Commit 1 (docs):** recorded D-012 to D-017 (work on `main`, visual direction, holds in Postgres, late payments, purchase limits, two machines). Updated the CLAUDE.md branch rule and D-011 text for D-012. ARCHITECTURE.md now matches D-014 and includes the checkout flow and order/hold states.
- **Commit 2 (skeleton):**
  - Backend (`backend/`, uv, Python 3.14): FastAPI app, pydantic-settings config (reads the repo-root `.env`), async SQLAlchemy 2.1 + asyncpg, async Redis client, ARQ worker with a `noop` job, Alembic (async, no tables yet), empty module packages `identity`, `events`, `booking`, `tickets`, `notify`.
  - `GET /api/health` runs `SELECT 1` and Redis `PING` (2s timeout each). It returns 200 `{"status":"ok","db":"ok","redis":"ok"}`, or 503 naming the part that failed.
  - Tests: 3 pytest tests (real Postgres/Redis, plus DB-down and Redis-down cases). ruff + mypy (strict) are clean.
  - Frontend (`frontend/`): React 19, Vite 8, Tailwind 4, shadcn/ui (radix-nova), TanStack Query, React Router 8, ESLint + Prettier, Vitest (2 tests). The placeholder health page polls `/api/health` through the Vite proxy. D-013 colours, fonts (self-hosted via Fontsource) and motion tokens are in `src/index.css`. The shadcn button press is changed to scale 0.97 with the D-013 easing. A global `prefers-reduced-motion` rule is added.
  - `docker-compose.yml`: Postgres 19 and Redis 8 (alpine, multi-arch), with named volumes, healthchecks and ports bound to 127.0.0.1.
  - Makefile (`up`, `down`, `install`, `migrate`, `backend`, `worker`, `frontend`, `test`, `lint`), `.env.example`, `.gitignore`, `.gitattributes` (LF), `.nvmrc` (Node 26 LTS), `backend/.python-version`, both lockfiles.
  - CI (`.github/workflows/ci.yml`) has two jobs. Backend: uv sync, ruff, mypy, alembic, pytest, with Postgres/Redis service containers. Frontend: npm ci, eslint, prettier, tsc, vitest, build.
  - README with a quickstart for WSL2 and macOS.
- Version notes:
  - TypeScript is pinned to 6.0.x, not 7.0, because typescript-eslint does not support TS 7 yet. Move to 7 when it does.
  - redis-py is 5.x because arq requires `redis<6`.
- CI fix: `astral-sh/setup-uv` doesn't publish a moving `v10` tag, so it is pinned to `v10.4.2`.
- Verified locally: `make up`, `make migrate`, `make lint`, `make test` all pass. The health check is 200 directly and through the Vite proxy, 503 with Redis stopped, and 200 again after Redis restarts. The worker ran the `noop` job.
- Files: `CLAUDE.md`, `docs/DECISIONS.md`, `docs/ARCHITECTURE.md`, `docs/PROGRESS.md`, `CHANGELOG.md`, `README.md`, `Makefile`, `docker-compose.yml`, `.env.example`, `.gitignore`, `.gitattributes`, `.nvmrc`, `.github/workflows/ci.yml`, `backend/**`, `frontend/**`.

## 2026-12-13 · Account A · (no repo yet)

- Agreed the brain/builder workflow (D-011): Account A plans and reviews via GitHub, Account B builds with Claude Code. No extra task files.
- Files: `docs/DECISIONS.md`, `docs/PROGRESS.md`, `CHANGELOG.md`.

## 2026-12-12 · Account A · (no repo yet)

Planning session (in the claude.ai "project brain" chat).
- Renamed the project from EventPass to Pravesh.
- Compared three options (Next.js, React + FastAPI, full microservices) on time, complexity and cost; chose React + FastAPI as a modular monolith.
- Agreed the tech stack and a high-level architecture.
- Set up the shared design skills.
- Created the shared-memory files: `CLAUDE.md`, `CHANGELOG.md`, `docs/PROJECT.md`, `docs/ARCHITECTURE.md`, `docs/DECISIONS.md`, `docs/PROGRESS.md`.
- These files currently sit in the OneDrive Pravesh folder; they move into the Git repo in Milestone 1.
