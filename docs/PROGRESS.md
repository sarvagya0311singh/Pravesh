# Pravesh: progress

Last updated: 2026-12-15

## Current phase

**Milestone 1 (project setup): done. `DESIGN.md`: done.** Next: database schema, then Milestone 2 (auth).

## Done

- Requirements and scope agreed (`docs/PROJECT.md`).
- Stack and architecture chosen (D-002, D-003). Checkout and hold design agreed (D-014, D-015, D-016).
- Visual direction agreed (D-013). Working on `main` (D-012). Two-machine setup (D-017).
- Milestone 1: monorepo skeleton (backend, frontend, docker-compose, Makefile, CI, README). `/api/health` checks Postgres and Redis, and the frontend health page shows the result.
- Dev ports are configurable through `.env`: frontend 5180 (`FRONTEND_PORT`), API 8000 (`API_PORT`).
- `DESIGN.md` design system written (D-018). `frontend/src/index.css` tokens match it.

## Next steps (in order)

1. Database schema (tables and relationships), starting with what auth needs.
2. Milestone 2: auth + roles (identity module, first Alembic migration).

## Milestones (draft, to be rewritten for B1)

1. Setup (WSL2, Docker Compose, FastAPI + React skeletons, linting, Git repo): **done 2026-12-15**
2. Auth + roles
3. Events + ticket tiers (organiser side)
4. Public event pages
5. Checkout + inventory holds
6. Razorpay payment + webhook + order confirmation
7. QR tickets + email
8. Check-in scanner PWA
9. Organiser dashboard + refunds + CSV export
10. Tests, k6 load test, CI, deployment, README

## Open questions

- How many hours per week can the user give the project? (Needed to date the milestones.)
- What should the two Claude accounts be called in the changelog? (Currently "Account A" and "Account B".)
- TypeScript is pinned to 6.0 because typescript-eslint doesn't support TS 7 yet. Upgrade when it does.
- Not yet checked on macOS: run the README quickstart on the Mac once.
- DESIGN.md assumptions to confirm with the planning chat: desktop buyer layout (1120px container, checkout as a sticky side panel at ≥1024px), dashboard sidebar 240px, scanner result timing (valid auto-dismisses after 3s).
- Existing local `.env` files need the new port lines (`FRONTEND_PORT`, `API_PORT`, `CORS_ORIGINS=http://localhost:5180`); compare with `.env.example`.

## Blockers

None.
