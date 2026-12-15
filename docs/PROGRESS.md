# Pravesh: progress

Last updated: 2026-12-16

## Current phase

**Milestone 2 (auth and roles): done.** Next: Milestone 3 (events and ticket tiers, organiser side).

## Done

- Requirements and scope agreed (`docs/PROJECT.md`).
- Stack and architecture chosen (D-002, D-003). Checkout and hold design agreed (D-014, D-015, D-016).
- Visual direction agreed (D-013). Working on `main` (D-012). Two-machine setup (D-017).
- Milestone 1: monorepo skeleton (backend, frontend, docker-compose, Makefile, CI, README). `/api/health` checks Postgres and Redis, and the frontend health page shows the result.
- Dev ports are configurable through `.env`: frontend 5180 (`FRONTEND_PORT`), API 8000 (`API_PORT`).
- `DESIGN.md` design system written (D-018). `frontend/src/index.css` tokens match it.
- Milestone 2: accounts with email and password, server-side sessions in an httpOnly cookie, buyer/organiser/admin roles, optional Google sign-in, Origin-check CSRF protection, a login rate limit, and the login, register and account pages (D-019 to D-025).

## Next steps (in order)

1. Milestone 3: events and ticket tiers (organiser side): `events` module schema (money in paise, D-019), organiser CRUD behind `require_role(ORGANISER, ADMIN)`, publishing.
2. Milestone 4: public event pages (the DESIGN.md hero, date stub, ticket stubs).

## Milestones (draft, to be rewritten for B1)

1. Setup (WSL2, Docker Compose, FastAPI + React skeletons, linting, Git repo): **done 2026-12-15**
2. Auth + roles: **done 2026-12-16**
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
- Not yet checked on macOS: run the README quickstart on the Mac once (now including `make migrate` and `make test`, which creates `pravesh_test`).
- Google sign-in credentials not created yet: follow README "Set up Google sign-in", then put `GOOGLE_CLIENT_ID` and `GOOGLE_CLIENT_SECRET` in `.env` on each machine. Only the mocked flow is tested so far; try a real Google login once.
- D-025 builder choices for the planning chat to review (especially refusing an unverified Google email that matches an existing account).
- Deployment note for Milestone 10: behind the Vercel proxy, run uvicorn with `--proxy-headers --forwarded-allow-ips=...` so rate limits see the real client IP, and set `APP_ENV=production` (Secure cookie).
- DESIGN.md assumptions to confirm with the planning chat: desktop buyer layout (1120px container, checkout as a sticky side panel at ≥1024px), dashboard sidebar 240px, scanner result timing (valid auto-dismisses after 3s).
- Existing local `.env` files need the new lines from `.env.example`: ports (`FRONTEND_PORT`, `API_PORT`, `CORS_ORIGINS=http://localhost:5180`) and auth (`FRONTEND_URL`, `SESSION_COOKIE_SECURE`, `GOOGLE_*`).

## Blockers

None.
