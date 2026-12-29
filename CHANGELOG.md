# Pravesh: changelog

Newest entries first. One entry per working session.
Format: `## YYYY-MM-DD · Account · branch` then what changed and which files.

---

## 2026-12-29 · Account B · main (Milestone 14)

Free hosting on Vercel + Render + Neon. D-084 records the planning chat's decision (it approves D-083 and supersedes D-066's single-server plan); builder choices in D-085. Nothing deployed and no accounts created. Payment, seat-hold and check-in rules unchanged. Six commits:
- **Part 1, API and worker as one service:** `EMBEDDED_WORKER` (off by default) starts the ARQ worker in the FastAPI lifespan, supervised with backoff (1 s doubling to 60 s), stopped cleanly on SIGTERM. Every cron runs at startup (session clean-up too). Redis calls time out after 1 s and rate limits fail open. Tests: crash and backoff, a clean stop, and a wake-up with overdue holds, a pending email, an expired session and an empty Redis (all recover; a race after it sells exactly the capacity).
- **Part 2, Neon:** `app/core/dburl.py` converts Neon's string for asyncpg (verified TLS, `channel_binding` dropped, `-pooler` handled) and never echoes it. Pool 5 + 5 with pre-ping and 240 s recycle; Alembic uses the same engine. Tests for conversion, refused strings, advisory locks, transactions and a killed connection.
- **Part 3, covers in the database:** `media_files` table and migration, `DatabaseStorage`, `GET/HEAD /media/{key}` with key checks, nosniff, ETag/304 and immutable caching. Tests for serving, replacing, deleting, path tricks and that event queries never read covers. Migration tested up and down.
- **Part 4, waking up:** `lib/wake.ts` and `WakeNotice`: the notice after 3 s, announced to screen readers, reduced motion respected; GET retries for up to 3 minutes; non-JSON success counts as unreachable; writes never retried. Tests with a stand-in API (slow, 502, HTML, then working) on event, ticket, checkout and scanner links, plus an e2e cold start.
- **Part 5, fits 512 MB / 0.1 CPU** (Docker limits, Postgres 19, 25 MB Redis without persistence): start in one process (`app/start.py`), bytecode compiled in the image, lazy dummy hash: start **151 s → ~52–63 s** (wake ~37–52 s). Cover processing keeps one full-size copy; pixel limits 25 MP JPEG, 12 MP PNG/WebP (was 50 MP; a 49.7 MP PNG was OOM-killed); at most 2 hashes and 1 cover at once. Memory **~110–117 MB at rest, 348 MB peak** in a full journey (sign-up, covers, checkout, tickets, check-in, dashboard), **296 MB** with 10 simultaneous logins; no OOM. Stop + wiped Redis + start: session, ticket, order, cover and dashboard all survive.
- **Part 6, guide and backups:** `docs/DEPLOY.md` rewritten as numbered beginner steps (Neon, Render Key Value, Vercel, Render web service, Razorpay webhook, Resend, smoke test, backups, limits with links to the official docs, troubleshooting, a short own-server section; Oracle steps removed). `deploy/neon-backup.sh`: pg_dump via postgres:19-alpine, verified TLS, the string never printed or on a command line, checked, 14 kept outside the repo; tested (rotation, pooled/wrong/missing strings, inside-repo refusal, an unverified TLS server refused) and a restore into an empty Postgres 19 matched row counts and cover bytes. `/api/live` health check for Render. `.env.production.example` and `vercel.json` (Render placeholder) updated; compose forces `EMBEDDED_WORKER=false`.
- Checks: backend 453 passed, ruff, format, mypy; frontend eslint, tsc, prettier, 190 passed; `make e2e` 8 passed; migration up, down and up again on a scratch database.
- Files: `backend/app/core/{config,embedded_worker,dburl,db,redis,ratelimit,storage}.py`, `backend/app/{main,worker,start}.py`, `backend/app/api/{health,media}.py`, `backend/app/modules/events/{images,service}.py`, `backend/app/modules/identity/security.py`, `backend/start.sh`, `backend/Dockerfile`, `backend/migrations/env.py` and a new migration, `alembic.ini`, backend tests (`test_embedded_worker`, `test_database_url`, `test_media_storage`, `test_fit_limits`, `test_events`, `test_health`, `conftest`), `frontend/src/lib/{api,wake,queryClient}.ts` (+ tests), `frontend/src/components/feedback/WakeNotice.tsx`, `frontend/src/routes.tsx`, `frontend/src/test/setup.ts`, `frontend/vercel.json`, `e2e/tests/wake.spec.ts`, `deploy/neon-backup.sh`, `docker-compose.prod.yml`, `.env.production.example`, `DESIGN.md`, `README.md`, `docs/{DEPLOY,DECISIONS,ARCHITECTURE,PROGRESS}.md`, `CHANGELOG.md`.

## 2026-12-23 · Account B · main (Milestone 13)

Small polish (D-082 records the planning chat's approval; builder choices in D-083). Frontend only; no backend, payment, hold or check-in logic changes. Four commits:
- **Server errors at once** (part 1): new `lib/queryClient.ts`, used by `main.tsx`. API errors aren't retried; an unreachable API is tried 3 times in all; mutations never retry. Tests: a 500 shows after one request, unreachable gives 3 calls, a mutation is sent once.
- **One error pattern** (part 2): new `components/feedback/LoadError.tsx` (message, "Try again" with a busy state, a quiet version for the dashboard and admin, `role="alert"`, focus kept after a retry). Used on Discover, event, checkout (selection and order), My tickets, ticket, orders list, organiser list and sales numbers, editor and staff, dashboard, attendees, the three admin sections, the scanner event list and the scanner. No "Try again" for 403/404; data stays on screen when a background refresh fails.
- **Lists on phones** (part 3): new `hooks/useMediaQuery.ts` and `components/organiser/RowCards.tsx`. Below 768px: organiser events, the dashboard's tiers and recent orders, attendees, the editor's tiers and promo codes, and admin users, events and "Needs attention" are stacked cards with every action at 44px. Tables unchanged from 768px. New e2e test at 360px with axe on the organiser list, dashboard, attendees, editor and admin.
- **Discover cards** (part 4): the "venue · city" line is at most two lines; the city always shows.
- Visual check: every changed screen at 360, 768 and 1280px in normal, empty, long-text and error states with a temporary sweep (not committed); nothing scrolls sideways at 360px. `make screenshots` rerun: only order references changed, so the images were not recommitted.
- Checks: frontend eslint, tsc, prettier, 178 passed; `make e2e` 6 passed; `make screenshots` 7 passed.
- Files: `frontend/src/lib/queryClient.ts` (+ test), `frontend/src/main.tsx`, `frontend/src/lib/errors.ts`, `frontend/src/components/feedback/LoadError.tsx` (+ test), `frontend/src/hooks/useMediaQuery.ts`, `frontend/src/components/organiser/RowCards.tsx`, `TiersSection.tsx`, `PromoSection.tsx`, `StaffSection.tsx`, `EventCard.tsx`, `OrdersList.tsx`, buyer, organiser, admin and scanner pages and their tests, `frontend/src/test/renderRoute.tsx`, `e2e/tests/journey.spec.ts`, `DESIGN.md`, `docs/DECISIONS.md`, `docs/ARCHITECTURE.md`, `docs/PROGRESS.md`, `CHANGELOG.md`.

## 2026-12-23 · Account B · main (D-081 fixes)

D-081 records the planning chat's approval of D-080, with two fixes.
- **`deploy/pull-backup.sh`:** checks the dump with a local `pg_restore` only if it is version 19 or newer; otherwise uses the `postgres:19-alpine` image through Docker; if neither is there, it stops before connecting and says what to do (Docker Desktop first, or the PostgreSQL 19 client from apt.postgresql.org). The summary line says which checker was used. Tested all three cases against a throwaway production stack through the ssh stand-in: a local pg_restore 19 (a stand-in that reports 19, because none is installed here) is used; a local 16 (Ubuntu 24.04's) is skipped in favour of Docker; 16 with Docker stopped, and no pg_restore and no Docker at all, both stop with the message. The stack was removed afterwards.
- **DEPLOY.md:** recommends Docker Desktop first, and says Ubuntu's own `postgresql-client` is too old.
- **`make screenshots`:** "tonight's" show stays days away and on sale until after the Discover shot. Then `screens_data.py tonight <id>` moves it to an evening slot for the ticket and scanner shots. The Discover test fails if any card says sales have closed or haven't opened. Rerun: Discover's first card shows "From ₹499"; the ticket shows 6:00 PM; the scanner says "Valid".
- Checks: backend 395 passed, ruff, format, mypy; frontend eslint, tsc, prettier, 166 passed; `make e2e` 5 passed; `make screenshots` 7 passed.
- Files: `deploy/pull-backup.sh`, `docs/DEPLOY.md`, `e2e/stack/screens_data.py`, `e2e/screens/screenshots.spec.ts`, `docs/images/*`, `frontend/public/og-image.png`, `docs/DECISIONS.md`, `docs/PROGRESS.md`, `docs/ARCHITECTURE.md`, `CHANGELOG.md`.

## 2026-12-22 · Account B · main (Milestone 12.1)

Last fixes before deployment (D-079 records the planning chat's approval of D-078; builder choices in D-080).
- **Demo notice on phones:** the mobile event page shows the "Demo site" strip above the hero. New e2e test at 390px: shown on Discover, event, checkout and My tickets; not on the ticket QR page or the scanner.
- **Invented venues:** every seed venue and street address replaced (cities kept; each name web-searched with its city); the same names in backend, frontend and e2e tests.
- **Migrations before start:** `docker-compose.prod.yml` has a one-shot `migrate` service; `api` and `worker` wait for it to finish successfully. DEPLOY.md "Start everything" and "Updating" lose the manual migration step. Tested on a throwaway production stack (`-p pravesh-m121test`, ports 18080/18443) with an empty database and `DEMO_MODE=true`: healthy API, 5 upcoming demo events, both covers served by Caddy; a second `up -d --build` added none. Everything it created was removed afterwards.
- **Off-server backups:** new `deploy/pull-backup.sh`. Tested against that stack through a stand-in for ssh: a backup, a restore into an empty database (same counts, revision and slugs) and media (same checksums), the documented restore steps, keeping 14, and five failure cases (bad folder, folder inside the repo, broken stream, truncated dump, stopped service). Server data was unchanged. Not tested: a real SSH connection, the Oracle server and Windows Task Scheduler.
- **DEPLOY.md for Oracle:** 1 OCPU and 4 GB and why (idle reclaim), step 11 (memory after a day), home region can't change, free servers may be out of stock, stay on the free plan; linked to Oracle's docs. Weekly off-server backups, and keeping `.env`/`TICKET_SIGNING_KEY` in a password manager.
- **Tidy up:** removed the finished link-button item from PROGRESS; screenshot data always shows an evening show; `make screenshots` rerun.
- Checks: backend 395 passed, ruff, format, mypy; frontend eslint, tsc, prettier, 166 passed; `make e2e` 5 passed; `make screenshots` 7 passed. No migrations. No payment, hold or check-in logic changed.
- Files: `docker-compose.prod.yml`, `deploy/pull-backup.sh` (new), `backend/app/seed.py`, backend tests (`test_booking`, `test_event_emails`, `test_events`, `test_notify`, `test_public_events`, `test_ticket_extras`, `test_tickets`), `frontend/src/components/demo/DemoNotices.tsx`, `frontend/src/pages/buyer/EventPage.tsx`, frontend tests (TierForm, Checkout, Discover, Event, Ticket, EventEditor, Scanner, StaffPages), `e2e/tests/journey.spec.ts`, `e2e/stack/screens_data.py`, `e2e/screens/screenshots.spec.ts` (formatting), `docs/images/*`, `frontend/public/og-image.png`, `docs/DEPLOY.md`, `docs/DECISIONS.md`, `docs/PROGRESS.md`, `docs/ARCHITECTURE.md`, `CHANGELOG.md`.

## 2026-12-22 · Account B · main (Milestone 12)

Milestone 12: demo mode and final polish (four commits).
- **Decisions:**
  - D-076: D-075 approved, with two fixes; the link-button fix approved.
  - D-077: the public site is a labelled demo.
  - D-078: the builder choices, for review.
- **Review fixes (commit 1):**
  - `events/service.py` sends no "event changed" email or preview for an event that had already ended (the edit still saves).
  - `EventEditorPage` saves nothing when the preview fails for any reason but a 422, and says so.
  - `buttonVariants` merges classes through `cn`, so link-buttons get 16px text.
  - New tests: `test_event_emails.py` and `EventEditorPage.test.tsx`.
- **Demo mode (commit 2):**
  - The `DEMO_MODE` setting, in both `.env` examples; `GET /api/site` (`app/api/site.py`).
  - `components/demo/DemoNotices.tsx` (the notice in `SiteHeader`, the payment hint, the email caveat) and `hooks/useSite.ts`.
  - `app/demo.py` and the `keep_demo_events` worker cron (daily and at startup). `identity.ensure_passwordless_organiser`.
  - 9 tests in `tests/test_demo.py`, plus 4 frontend tests. `findBy*` now waits up to 5 seconds, for lazily loaded pages.
- **Accessibility and layout (commit 3):**
  - `@axe-core/playwright` in `e2e/`; `tests/a11y.ts`; axe checks on 14 screens in the journey, plus a new admin step (`stack/cli.sh`, `stack/env.sh`, `tests/backend.ts`).
  - Fixes:
    - the sales chart's role;
    - table scroll boxes made `relative`, so they no longer widen phone screens;
    - `grid-cols-1` on single-column grids;
    - `overflow-wrap` on `body`;
    - the organiser header at 360px and the editor's action row;
    - 44px hit areas for small buttons and links, and 44px dashboard inputs on phones.
  - Larger ideas are listed in PROGRESS.
- **Presentation (commit 4):**
  - `make screenshots` (`playwright.screens.config.ts`, `screens/screenshots.spec.ts`, `stack/screens_data.py`, `stack/compress.py`) writes `docs/images/*.webp` and `frontend/public/og-image.png`.
  - The README has a screenshot table.
  - `index.html` has a meta description and Open Graph tags; `%SITE_URL%` is filled in by `vite.config.ts`. DEPLOY.md says when to set `SITE_URL`.
- **Checks:**
  - 395 backend and 166 frontend tests pass, and `make e2e` passes (4 of 4, with axe).
  - There were no migrations this milestone.

## 2026-12-22 · Account B · main

Milestone 11: finishing touches before deployment (four feature commits plus one CI fix).
- **Decisions:**
  - D-074: finish local development before deploying; the hosting choice is reopened and must cost ₹0 permanently.
  - D-075: the builder choices, for the planning chat to review.
- **Event emails (commit 1):**
  - `events/service.py` detects real changes to the start, end, time zone, venue, address or city of a published event.
  - A new change hook (`events/hooks.py`) lets tickets queue one `event_changed` email per valid ticket holder in the same transaction (ref_id `uuid5(change id, user id)`). `send_soon` runs after the commit.
  - `POST /api/organiser/events/{id}/change-preview` and the editor's confirm dialog ("42 ticket holders will be emailed about this change.").
  - `tickets/reminders.py` and an ARQ cron every 10 minutes queue an `event_reminder` once per buyer and start time.
  - New HTML and text templates, and a migration for the kind CHECK. 24 tests in `tests/test_event_emails.py`.
- **Account settings (commit 2):**
  - `PATCH /api/me` (name; organiser name for organisers and admins; extra fields refused).
  - `POST /api/me/password`: current password checked, sign-up rules, 5 attempts per 15 minutes per user, other sessions logged out, unused reset links retired.
  - The account page has "Your details" and "Password" ("Set a password" for Google-only accounts). 11 backend and 5 frontend tests.
- **Tickets and navigation (commit 3):**
  - `POST /api/me/orders/{id}/email-tickets`: a new `ticket_resend` kind with a fresh ref_id, valid tickets only, 3 per order per hour, owner only. A migration adds the kind.
  - `GET /api/me/tickets/{id}/calendar.ics` (`tickets/calendar.py`): RFC 5545 escaping and folding, UTC times, a stable per-event UID.
  - The ticket page and the confirmation have the new buttons; the account page has a "Check-in" card with "Scan tickets".
- **CI fix:** pip-audit skips CVE-2026-137940 (Pillow `ImageMath`). It has no fixed release and doesn't apply to Pravesh.
- **Robustness (commit 4):**
  - `ErrorScreen`, `RouteError` (the router's errorElement for every page) and `AppErrorBoundary`.
  - The organiser, admin and scanner pages are lazy-loaded, with a quiet `PageLoading` state.
  - Main JS bundle: 637.49 kB → 511.49 kB (190.74 → 158.78 kB gzip).
  - Checked in a real browser that the installed scanner opens offline and that a failed page download shows the error screen.
- **Checks:**
  - 385 backend tests and 160 frontend tests pass, and `make e2e` passes (3 of 3).
  - The three new migrations were run up and down.
- **Files:**
  - backend: `events/{hooks,inventory,router,schemas,service}.py`; `tickets/{service,router,schemas,reminders,calendar,jobs}.py`; `identity/{schemas,service,router}.py`; `notify/{models,render}.py` and the new templates; `worker.py`; two migrations; tests.
  - frontend: `lib/{events,auth,tickets,loadErrors}.ts`; `hooks/useAuth.ts`; `components/{organiser/ChangeNoticeDialog,account/*,tickets/EmailTicketsButton,layout/{ErrorScreen,RouteError,AppErrorBoundary,PageLoading}}.tsx`; the pages; `routes.tsx`; `main.tsx`; tests.
  - other: `.github/workflows/ci.yml`; `DESIGN.md`; docs.

## 2026-12-21 · Account B · main

Windows-only development for now (docs only).
- **Decisions:** recorded D-073. Development continues on Windows (WSL2 Ubuntu, using Orca). The Mac setup is paused, not dropped: D-017's cross-platform rules still apply. Refines D-017.
- **Progress:**
  - moved "run the quickstart on the Mac" from "Before deploying" to "Later";
  - noted that the pre-deploy checks are complete.
- Files: `docs/DECISIONS.md`, `docs/PROGRESS.md`, `CHANGELOG.md`.

## 2026-12-20 · Account B · main

Recorded the user's pre-deploy checks (docs only).
- **Progress:** two "Before deploying" items are now done (2026-12-20, by the user on Windows):
  - a real Razorpay test-mode card payment: confirmed, ticket issued, ticket email in `outbox/`;
  - the check-in scanner with manual code entry: "Valid", then "Already used".

  "Run the quickstart on the Mac" stays open.
- Files: `docs/PROGRESS.md`, `CHANGELOG.md`.

## 2026-12-20 · Account B · main

Housekeeping: the D-071 review and a tidier progress file (docs only).
- **Decisions:** recorded D-072 (the planning chat approves D-071 as written and accepts the X-Forwarded-For trade-off for now). D-071 is now Accepted.
- **Progress:**
  - removed the review items that are now decided (D-064, D-071) and the duplicate `.env` line;
  - turned the open items into one checklist: "Before deploying (recommended)", "Deployment (10b, with the user)" and "Later";
  - kept the two real open questions, and moved the development tips into a short "Development notes" section.
- Files: `docs/DECISIONS.md`, `docs/PROGRESS.md`, `CHANGELOG.md`.

## 2026-12-17 · Account B · main

Milestone 10a: the Redis fast gate, hardening, the load test, end-to-end tests, production setup and the portfolio README (four commits).
- **Decisions:** recorded D-065 (D-064 approved; the last admin can't be suspended), D-066 (one server with Docker Compose plus Vercel, superseding D-007's Neon/Upstash part), D-067 (fast gate), D-068 (load test), D-069 (e2e), D-070 (hardening), and D-071 (builder choices, for review).
- **Backend (commit 1):**
  - `booking/gate.py`: per-tier Redis counters, an atomic Lua take over all tiers, give-back on any failure and on every seat release (through the new `events/hooks.py` seat-release hook), a resync cron (worker, every 30 seconds), and a fall-back to Postgres when Redis is down, slow or the gate is off (`REDIS_GATE_ENABLED`).
  - Hardening:
    - the last active admin can't be suspended (decided under row locks);
    - a per-email login limit (20 an hour, from any IP);
    - public health shows only the status in production;
    - `APP_ENV` is development, test or production, and production refuses development defaults;
    - the cookie is forced Secure in production.
  - `APP_ENV=test`: `payments/fake_razorpay.py` (a fake Razorpay transport and `/api/test/razorpay/checkout`), never mounted elsewhere.
  - Tests: 40 new (340 in total), including:
    - 50 buyers for 10 seats with the gate off and on;
    - Redis down or slow;
    - drift fixed by resync;
    - every release giving seats back;
    - production refusals;
    - the test-only route being 404 and absent in other environments;
    - a full fake payment;
    - concurrent last-admin suspends.
- **Load test and e2e (commit 2):**
  - `make loadtest` (`loadtest/run.sh`, `loadtest/hold.js`, `backend/app/loadtest.py`): 500 buyers for 100 seats, gate off and on, results in `loadtest/results/`.
    - Both pass: 100 holds, 400 sold out, 0 errors, 100 paid, 100 tickets.
    - Gate off: p95 5104 ms, 92 req/s, 500 requests reached Postgres.
    - Gate on: p95 3714 ms, 123 req/s, 100 reached Postgres.
  - `make e2e` (`e2e/`): Playwright with an APP_ENV=test API and the built frontend. The organiser publishes; the buyer books, pays (Checkout double plus a signed webhook) and sees the QR; the scanner says Valid, then Already used.
  - `backend/app/devdb.py` (reset a `_loadtest` or `_e2e` database) and `backend/Dockerfile` (multi-stage, slim, non-root, healthcheck), which the load test uses.
  - CI: an e2e job with service containers, pip-audit, npm audit (high); `.github/dependabot.yml`.
- **Deployment (commit 3):** `docker-compose.prod.yml`, `deploy/Caddyfile`, `deploy/backup.sh`, `frontend/vercel.json`, `.env.production.example`. Tested locally as a whole stack:
  - healthy containers and migrations;
  - public health shows only the status through Caddy;
  - the security headers are set;
  - covers are served from the volume;
  - backup and restore work.
- **Docs (commit 4):** README rewritten as the portfolio front page (features, Mermaid architecture, design decisions in plain words, the load-test table, stack, local running); new `docs/DEPLOY.md` (beginner guide); ARCHITECTURE (gate, production, environments, layout), PROGRESS.
- **Files:** `backend/app/modules/booking/{gate,service,jobs}.py`, `events/{hooks,inventory}.py`, `identity/{admin,router}.py`, `payments/{fake_razorpay,razorpay}.py`, `api/health.py`, `core/config.py`, `main.py`, `worker.py`, `devdb.py`, `loadtest.py`, `Dockerfile`, tests (`test_gate`, `test_config`, `test_test_mode`, plus admin, health, identity, tickets), `frontend/src/lib/api.ts`, `HealthPage.test.tsx`, `frontend/vercel.json`, `e2e/`, `loadtest/`, `deploy/`, `docker-compose.prod.yml`, `.env.production.example`, `.env.example`, `.github/`, `Makefile`, `.gitignore`, `README.md`, `docs/{DEPLOY,ARCHITECTURE,DECISIONS,PROGRESS}.md`.

## 2026-12-16 · Account B · main (8)

Milestone 9: organiser dashboard, refunds, CSV export and admin (two commits: backend, then web).
- **Decisions:** recorded D-058 (D-057 approved), D-059 (the dashboard), D-060 (attendees and CSV), D-061 (organiser refunds), D-062 (cancelling refunds everyone) and D-063 (minimal admin) from the planning chat. D-064 records the builder's choices (for review). Razorpay's refund docs were checked: the idempotency header, the refund states, the `refund.processed` and `refund.failed` webhooks, and that a finished refund can't be re-run with the same key.
- **Backend:**
  - New `dashboard` module:
    - `/api/organiser/overview`;
    - `/events/{id}/dashboard` and `/attendees`;
    - `/exports/attendees.csv` and `/orders.csv` (streamed in batches of 500, with a BOM, the event's time zone and rupees; formula cells escaped; 10 an hour; logged in the new `export_logs` table).
  - New `admin` module: `/api/admin/users` (search, suspend and reactivate), `/events` and `/attention`.
  - Read-only `reports.py` files in booking, events, payments and notify, plus `tickets/attendees.py` and `identity/admin.py` (search with escaped LIKE; suspend deletes sessions, and you can't suspend yourself).
  - `payments/refunds.py`:
    - `refund_order` in one transaction: lock; paid only; `refund_pending`; void the tickets (`organiser_refund`); seats back before the start; promo back only if counted; notice queued;
    - `retry_refund`;
    - the event-cancel hooks: every paid order refunded, then one job per payment after the commit.
  - Payments service:
    - `refund.processed` and `refund.failed` webhooks (stale refund ids ignored; idempotent);
    - the new `refund_failed` state (the order stays `refund_pending`, and the tickets stay void);
    - a new idempotency key per retry (`-r<n>`);
    - the refund job also handles a refund that answers `failed`;
    - reconcile skips failed refunds.
  - Booking: `promo_use_counted` (set when a hold takes a promo use, cleared on release, set from the retake for late payments), plus `start_refund`, `lock_paid_orders` and `reopen_refund` in settlement.
  - Events: `inventory.unsell_seats`, and `hooks.after_event_cancelled` (post-commit hooks; cancel runs them).
  - Notify: refund wording for `organiser_refund` (with the organiser's reason) and `event_cancelled_refund`.
  - Migration `b13ae5753804`:
    - the new columns and `export_logs`;
    - `refund_failed` in the payment CHECK;
    - the promo flag backfill (per promo, never more marked orders than `used_count`).

    It round-trips, and `alembic check` is clean.
  - Tests: 53 new (300 in total), written before the code:
    - **a double-clicked refund refunds once**;
    - only paid orders;
    - tickets voided at once;
    - seats back before the start, not after;
    - the promo use back only when it was counted;
    - the notice with the reason;
    - the job sends the idempotency header; `refund.processed` is recorded once, and also settles the order when it arrives before the job finishes;
    - a failed refund never revalidates tickets, and a late `payment.captured` doesn't reopen it;
    - retry with a new key; a failure for an older refund is ignored;
    - cancel refunds everyone exactly once;
    - who may refund;
    - dashboard numbers against a mixed scenario (tiers, money, statuses), and sales per day bucketed in the event's time zone;
    - the overview;
    - attendee search, filters and pages;
    - CSV BOM, time zone, rupees, formula escaping, the log and the rate limit;
    - admin search, suspend (sessions gone), no self-suspend, events, needs attention.
    - Deliberately breaking 17 safeguards: every one makes a test fail. The one that first survived (payments held for review counted in gross) now has a test.
- **Web:**
  - `/organiser/events/:id/dashboard`:
    - the failed-refund warning with "Retry refund";
    - Tickets and Money figures (₹ with Indian grouping), the Tiers table;
    - the Sales over time bar chart (Chart Gold, a tooltip on hover or focus, "Show as table");
    - Orders by status and refund progress;
    - Recent orders with the Refund dialog;
    - live Check-in every 10 seconds.
  - `/organiser/events/:id/attendees`: search, tier and status filters, pages of 50, Attendees CSV and Orders CSV links, and Refund per row.
  - The Refund dialog: a required reason (counter out of 200), the consequences (tickets voided; seats back on sale or not, after the start; email; 5 to 7 days), and a "Refund ₹N" button disabled until there is a reason.
  - `/admin`: Needs attention, Users (suspend behind a confirm, reactivate; your own row says "You"), All events. An Admin link in the header for admins; non-admins see "This page is for admins".
  - Events list: sold / capacity, net revenue, a Dashboard link, and the upcoming-totals strip.
  - Event editor: a Dashboard button, and the cancel confirmation now says everyone who paid gets a full refund.
  - Buyer ticket view and scanner wording for `organiser_refund`.
  - Tests: 10 new (137 in total):
    - the dialog needs a reason and shows the right consequences before and after the start;
    - the failed-refund warning and retry;
    - the CSV export links;
    - ₹ formatting on the dashboard and the overview;
    - check-in refreshes every 10 seconds;
    - attendee search goes to the server;
    - admin suspend and the non-admin message.
    - Breaking each of 7 web safeguards makes a test fail.
  - Checked in a real browser on a throwaway event in the dev app:
    - the overview, dashboard, chart tooltip, refund dialog and refund;
    - the failed-refund warning and retry;
    - attendees with search, and a CSV download (BOM present);
    - the cancel confirmation;
    - the admin page.

    Fixed what that showed: column spacing, the single-day chart label, row padding, and a short order ref column in the CSVs.
- **Docs:** DECISIONS (D-058 to D-064), ARCHITECTURE (Milestone 9: modules, endpoints, refund flow), DESIGN.md (Chart Gold, dashboard sections, refund dialog, attendees, admin), README (refund webhooks, section 10), PROGRESS.
- **No new `.env` lines.**
- Files: `backend/app/modules/{dashboard,admin}/`, `backend/app/modules/payments/{refunds,reports,service,razorpay,models,__init__}.py`, `backend/app/modules/booking/{reports,settlement,service,models}.py`, `backend/app/modules/events/{reports,hooks,inventory,router,service}.py`, `backend/app/modules/tickets/{attendees,models}.py`, `backend/app/modules/identity/{admin,contacts,__init__}.py`, `backend/app/modules/notify/{reports,render}.py` and refund templates, `backend/app/main.py`, `backend/migrations/`, `backend/tests/test_{refunds,dashboard,admin}.py`, `backend/tests/conftest.py`; `frontend/src/lib/{dashboard,admin,checkin,tickets}.ts`, `frontend/src/components/dashboard/`, `frontend/src/pages/organiser/{EventDashboardPage,AttendeesPage,EventsListPage,EventEditorPage}.tsx`, `frontend/src/pages/admin/`, `frontend/src/components/{auth/guards,organiser/OrganiserLayout}.tsx`, `frontend/src/routes.tsx`, `frontend/src/index.css`, tests; docs.

---

## 2026-12-16 · Account B · main (7)

Milestone 8: check-in scanner PWA (two commits: backend, then web).
- **Decisions:** recorded D-053 (D-052 approved; each development machine has its own signing key), D-054 (check-in staff), D-055 (check-in rules) and D-056 (the scanner PWA) from the planning chat. D-057 records the builder's choices (for review).
- **Backend:**
  - Events module:
    - `event_staff` and `staff_invites` tables. `events/staff.py`: invite (a 7-day link, only its hash stored; re-inviting replaces it; refuses the organiser, existing staff and cancelled events), accept (one conditional update; the logged-in email must match), remove, and cancel invite.
    - Public `scan_access` and `scannable_events` for the tickets module.
    - `events/staff_router.py`: `/api/organiser/events/{id}/staff` (list, `POST /invites` with 20 an hour, `DELETE`s) and `POST /api/staff/accept`.
    - `event_when` moved to `events/timeutil.py`.
  - Tickets module:
    - `tickets/checkin.py` and `tickets/checkin_router.py`: `POST /api/checkin/{event}/scan` (token or code; one conditional `UPDATE … WHERE status='valid'`; results valid, already used, void, wrong event or invalid; 20 per 10 seconds per user; 12 hours before to 6 hours after).
    - `POST …/tickets/{id}/undo` (organisers and admins), `GET …/stats`, `GET /api/checkin/events`, `GET /api/checkin/{event}`.
    - The `ticket_checkins` scan log.
  - Notify: the `staff_invite` kind (its link is wiped once sent), and `notifications.to_email` (user_id now nullable, with a CHECK) for people without an account. New templates `staff_invite.html` and `.txt`.
  - Identity: `names_for` and `emails_for` (display names and emails by id, for other modules).
  - Migration `4d0ea43d9dc4`: the three tables, `to_email`, and the CHECK constraints. It round-trips, and `alembic check` is clean.
  - Tests: 27 new (247 in total), written before the code:
    - **10 requests scanning one ticket at once: exactly 1 valid and 9 already used (3 rounds)**;
    - every result;
    - a tampered token, an unknown code and a genuine signature for no ticket;
    - the time window both ways;
    - a cancelled event;
    - the rate limit;
    - who may scan (organiser, admin, staff yes; other organisers and buyers 404; anonymous 401);
    - staff can't reach the organiser API;
    - the scan list;
    - undo (organiser and admin yes, staff 403, logged);
    - stats (void excluded, per tier, last 10);
    - the invite email queued once, sent to the address and its link wiped;
    - re-invite;
    - same email required;
    - expired, reused and cancelled invites;
    - **an invite accepted in another tab while this one waits can't be used twice**;
    - removal blocks scanning;
    - who manages staff;
    - refusals;
    - the invite rate limit.
    - Deliberately breaking any of 15 safeguards (the status condition, the staff check, the undo role, the window, cancelled events, the email match, the accept race, re-invite, both rate limits, the void-only tier, the first name) makes a test fail.
- **Web:**
  - `/scan`: the events I may scan, with "Check-in open" or when it opens.
  - `/scan/:eventId`, the full-bleed scanner:
    - the top bar with "312 / 450 checked in" (refreshed after each scan and every 15 seconds);
    - the rear camera with a viewfinder, read by the native BarcodeDetector or the `barcode-detector` ponyfill (lazy, with its .wasm self-hosted);
    - torch where supported;
    - "Type code" with XXXX-XXXX formatting;
    - "Last scans".
  - Result screens: green Valid (first name and tier, clears itself after 3 seconds), red Already used (time, by whom, Undo for organisers) or Not a valid ticket (why), and a neutral "Couldn't check" for network, window and rate-limit errors.
  - Different vibration patterns for valid and not valid.
  - The same QR is ignored for 3 seconds after a result.
  - The offline banner blocks sending.
  - `/staff/accept`: joins the door team, or offers to log out when the wrong account is logged in.
  - Event editor: a "Check-in staff" panel (invite, list, remove, pending invites with expiry, cancel) and an "Open scanner" button.
  - PWA: `vite-plugin-pwa` (manifest "Pravesh Scanner", `start_url` `/scan`, a dark theme, new icons in `public/`), a service worker precaching the app shell and the .wasm and keeping the public keys. Vite accepts `*.trycloudflare.com` hosts, and there is a new `make frontend-preview`.
  - Tests: 32 new (127 in total):
    - result states (valid clears after 3 seconds, red stays until tapped, each red reason);
    - the repeat-scan cooldown;
    - code formatting;
    - the offline banner sends nothing;
    - a lost connection is never shown as a result;
    - organiser undo;
    - closed window;
    - no access;
    - the staff invite form;
    - the scan list;
    - the accept page.
    - Breaking each scanner safeguard makes a test fail.
  - Checked in a real browser (headless Chromium with a fake camera fed the ticket's QR), on a throwaway event in the dev app:
    - the invite link and accept;
    - a camera scan read as Valid ("Asha · Front row") in about 0.35 seconds and cleared itself;
    - the same QR came back as Already used "by Ravi Kumar" after the cooldown and stayed red;
    - manual code entry;
    - the counter at 2 / 2;
    - last scans;
    - the offline banner;
    - the staff panel at 1280px.
    - `vite preview` serves the manifest, the service worker and the proxied API.
    - The throwaway users, event and orders were deleted afterwards.
- **Docs:**
  - README: "Check-in scanner": staff invites, scanning, trying it on a phone through a cloudflared tunnel (with the temporary `CORS_ORIGINS` and `FRONTEND_URL`), installing to the home screen, and the status line.
  - DESIGN.md: the scanner (bar, controls, manual code, last scans, offline, closed, the neutral "Couldn't check", cooldown, vibration, icon) and the staff panel.
  - ARCHITECTURE: check-in staff, check-in, the scanner PWA, and what's next.
  - PROGRESS.
- **Files:**
  - backend:
    - `backend/app/modules/events/{models,staff,staff_router,timeutil}.py`
    - `backend/app/modules/tickets/{models,checkin,checkin_router,service}.py`
    - `backend/app/modules/notify/{models,service,render}.py`, `backend/app/modules/notify/templates/staff_invite.*`
    - `backend/app/modules/identity/{contacts,__init__}.py`
    - `backend/app/main.py`
    - `backend/migrations/versions/4d0ea43d9dc4_*.py`
    - `backend/tests/{conftest,test_checkin,test_notify}.py`
  - frontend:
    - `frontend/src/lib/{checkin,checkin.test,qrDetector}.ts`
    - `frontend/src/hooks/{useQrCamera,useOnline}.ts`
    - `frontend/src/components/scanner/*`, `frontend/src/components/organiser/StaffSection.tsx`
    - `frontend/src/pages/scanner/*`, `frontend/src/pages/organiser/EventEditorPage.tsx`
    - `frontend/src/routes.tsx`
    - `frontend/vite.config.ts`, `frontend/index.html`, `frontend/public/{pwa-*,apple-touch-icon}.png`
    - `frontend/package*.json`
  - root: `Makefile`, `README.md`, `DESIGN.md`, `docs/*`.

## 2026-12-16 · Account B · main (6)

Milestone 7: QR tickets and email (two commits: backend, then web).
- **Decisions:** recorded D-047 (D-046 approved; removed from open questions) and D-048 to D-051 from the planning chat (tickets, the QR token, the email outbox, the emails). D-052 records the builder's choices (for review). D-049 replaces the original "PyJWT" QR line in ARCHITECTURE.
- **Backend:**
  - New `tickets` module (`models`, `codes`, `signing`, `service`, `schemas`, `router`, `cli`):
    - One ticket per seat, issued inside `apply_payment`'s transaction (unique (order_item_id, seat_number), `ON CONFLICT DO NOTHING`).
    - 8-character Crockford codes from `secrets`.
    - Voided by the event-cancel hook and when the refund job refunds an order.
    - Ed25519 QR tokens `PV1.…` (version, key id, ticket id, event id, signature).
    - Endpoints: `GET /api/me/tickets`, `GET /api/me/tickets/{id}`, `GET /api/tickets/public-keys`.
    - `make ticket-key`. In development the key is generated into `.ticket-signing-key` (git-ignored).
  - New `notify` module (`models`, `senders`, `render`, `service`, `jobs`, `templates/`):
    - The `notifications` outbox (unique (kind, ref_id)), written in the business transaction and handed to an ARQ job after the commit.
    - The `send_pending_notifications` cron every 30 seconds (`SKIP LOCKED`, with the lock held during the send), retrying after 30 seconds, 2, 10 and 30 minutes, then failed.
    - `ResendSender`: a User-Agent, `Idempotency-Key: notification-<id>`, and inline QR attachments with `content_id`.
    - `OutboxFileSender`: `.html` and `.txt` files in `outbox/`.
    - Jinja2 templates (autoescape) in DESIGN.md's look: ticket confirmation with segno QR PNGs, refund notice, verify email, password reset.
  - Identity:
    - The `auth_tokens` table (only SHA-256 hashes).
    - Sign-up queues the verify email.
    - `POST /api/auth/verify-email`, `/verify-email/resend` (3 an hour), `/password-reset` (the same answer always; 10 an hour per IP, 3 an hour per email), `/password-reset/confirm` (single use, 1 hour; logs out other sessions).
    - `contact_for` for notify.
  - Payments: issues the tickets and queues the confirmation when an order becomes paid. Queues a refund notice (seats gone, event cancelled, or extra payment) when a refund is decided. The refund job voids a refunded order's tickets. The Milestone 6 TODO is gone.
  - `core/queue.py` (shared ARQ pool). `events.inventory.event_details`. New settings: `TICKET_SIGNING_KEY`, `TICKET_KEY_ID`, `TICKET_KEY_FILE`, `RESEND_API_KEY`, `EMAIL_FROM`, `EMAIL_OUTBOX_DIR`. New dependencies: `cryptography`, `jinja2`, `segno`.
  - Migration `21abf22fc1e2`: tickets, notifications and auth_tokens, plus a **backfill of tickets for already-paid orders** (no emails). Tested: a paid order got one ticket per seat and an expired one got none. It round-trips, and `alembic check` is clean.
  - Tests: 74 new (220 in total), written before the code:
    - Tickets (37):
      - one valid ticket per seat with unique codes;
      - **webhook, verify, cron and a second webhook at once: the tickets and the confirmation email once**;
      - late payments;
      - refunds and cancellation void (and a rolled-back cancel doesn't);
      - the token round trip;
      - tampered, wrong-key, wrong-event, forged and garbage tokens fail;
      - no personal data in the token;
      - the development key file, and the production error;
      - own-only API, grouping and order, void tickets have no QR;
      - public keys verify a token.
    - Notify (25):
      - queued once;
      - a rollback queues nothing;
      - **the job and the cron together send once (5 rounds)**;
      - backoff, then failed after 5 attempts;
      - permanent errors;
      - links wiped;
      - rendering (codes, `cid:` QR PNGs, time in the event's zone, escaping, ₹ grouping);
      - the outbox file;
      - the Resend request and its retry rules (mocked with respx).
    - Auth emails (12):
      - a verify link works once and expires after 24 hours;
      - resend limits;
      - reset gives the same answer for unknown emails;
      - single use, a 1-hour expiry;
      - logs out every session (keeping the requester's own);
      - retires older links;
      - the password is checked;
      - per-email and per-IP limits.
    - Deliberately breaking any of 19 safeguards makes a test fail, among them:
      - skip-locked;
      - the pending check;
      - backoff;
      - link wiping;
      - dedupe;
      - the cancel hook;
      - the seat dedupe;
      - signature, event and owner checks;
      - single use;
      - expiry;
      - purpose;
      - logout;
      - the email rate limit;
      - the late-payment issue;
      - refund voiding.
  - Checked by hand:
    - A real hold in the dev app was paid through `apply_payment` (Razorpay faked), and its emails went to `outbox/`.
    - The ticket page's QR, read from a screenshot by OpenCV, verified against `/api/tickets/public-keys`. The email's QR PNGs decode too.
- **Web:**
  - `/tickets` (My tickets): event stubs with the date stub, a perforation and ticket rows; upcoming first, then past.
  - `/tickets/:id`: the event, a large QR drawn as SVG with `uqr` on a white panel (new DESIGN.md tokens QR Ink and QR Paper), the code, the status as an icon and a word, void reasons and no QR for void tickets, and the brightness tip.
  - "My tickets" in the header and on the account page.
  - The confirmation screen's "View your tickets" button.
  - "Forgot password?" on `/login`, plus `/forgot-password` (always the same message), `/reset-password` and `/verify-email` (posts the token once).
  - The "Verify your email" notice with "Send a new link" on `/account`.
  - Tests: 15 new (95 in total): the ticket QR and code, a void ticket, not found, the tickets list order and links, the empty state, forgot password giving the same message for any email, the rate limit, reset success and an expired link, verify success and a used link, the account notice and resend.
  - Checked in a browser at 390px and 1280px: the confirmation, My tickets, the ticket, the account notice, the verify link from the outbox, log in, and forgot password. The two throwaway buyers were deleted afterwards (seat counts restored and checked consistent).
- **Docs:** README "Tickets and emails" (the outbox, Resend setup and its limits without a domain, `make ticket-key`) and an updated status line; `.env.example` (four new settings); DESIGN.md (the QR ticket component and the QR tokens); ARCHITECTURE (tickets and notify modules, auth links, flows, layout); PROGRESS.
- **Files:** `backend/app/modules/{tickets,notify}/*`, `backend/app/modules/identity/{models,service,router,schemas,contacts,__init__}.py`, `backend/app/modules/payments/service.py`, `backend/app/modules/events/inventory.py`, `backend/app/core/{config,queue}.py`, `backend/app/{main,worker}.py`, `backend/migrations/{env.py,versions/21abf22fc1e2_*.py}`, `backend/tests/{conftest,test_payments,test_tickets,test_notify,test_auth_emails}.py`, `backend/pyproject.toml`, `backend/uv.lock`, `frontend/src/{routes.tsx,index.css}`, `frontend/src/lib/{tickets,auth}.ts`, `frontend/src/components/tickets/*`, `frontend/src/components/auth/VerifyEmailNotice.tsx`, `frontend/src/components/buyer/SiteHeader.tsx`, `frontend/src/pages/{ForgotPasswordPage,ResetPasswordPage,VerifyEmailPage,AccountPage,LoginPage}.tsx`, `frontend/src/pages/buyer/{MyTicketsPage,TicketPage,CheckoutPage}.tsx`, tests, `frontend/package*.json`, `Makefile`, `.gitignore`, `.env.example`, `README.md`, `DESIGN.md`, `docs/*`.

## 2026-12-16 · Account B · main (5)

Milestone 6: Razorpay payment, webhook and order confirmation, in test mode only (two commits: backend, then web).
- **Decisions:** recorded D-040 (D-039 approved) and D-041 to D-045 from the planning chat: how an order becomes paid, the payments data, creating the Razorpay order, late and invalid payments, and the test-mode guard. D-046 records the builder's choices (for review). D-004 and D-005 gained "refined by" notes.
- **Backend:**
  - New `payments` module: `models` (payments, webhook_events), `razorpay` (the only Razorpay client: async httpx, Basic auth, 10-second timeout, the HMAC checks), `service`, `router`, `jobs`.
  - Endpoints:
    - `POST /api/orders/{id}/pay`: Checkout options. The Razorpay order is created once and reused. Expired holds and the last 30 seconds are refused.
    - `POST /api/payments/verify`: checks the Checkout signature, then fetches the payment from Razorpay.
    - `POST /api/payments/webhook`: signed, deduplicated by event id, with no session and exempt from the Origin check.
  - `apply_payment`, one exactly-once decision for every path:
    - it share-locks the event, then locks the order;
    - payment status only moves forward;
    - a wrong amount or currency is never confirmed and gets a `review_note`;
    - a pending hold becomes paid (`sold_count += q`);
    - a late payment takes its seats again (all tiers or none) or becomes `refund_pending` with a queued refund job;
    - a second payment for a paid order is refunded.
  - Booking: `settlement.py` (the public functions payments uses), the `refund_pending` status, and a partial unique index on `razorpay_order_id`. Events: `inventory.sell_seats` and `retake_promo_use`.
  - Worker: `reconcile_payments` every 2 minutes (pending orders older than 2 minutes, and orders that ended in the last hour; it also re-queues lost refunds) and `refund_payment` (`X-Refund-Idempotency`).
  - Settings: `RAZORPAY_KEY_ID`, `RAZORPAY_KEY_SECRET` and `RAZORPAY_WEBHOOK_SECRET`. A non-test key stops the app from starting; missing keys give 503 with `code: payments_not_configured`. New error types: `BadRequestError` (400), `UpstreamError` (502), `UnavailableError` (503).
  - Migration `5721c336583b`: the payments and webhook_events tables, the index, and the orders status CHECK. It round-trips, and `alembic check` is clean.
  - Tests: 36 new (146 in total), written before the code, with Razorpay mocked by respx (new dev dependency) and webhooks signed with the test secret. They cover:
    - a valid webhook pays the order;
    - a missing, wrong, non-hex or changed-body signature gives 400 and changes nothing;
    - the same event id is processed once;
    - `payment.captured` and `order.paid` together confirm once;
    - failed payments are recorded, and a failed payment can later be captured;
    - unknown orders are ignored;
    - verify: paid, a bad signature, processing, another order's payment, and someone else's order;
    - amount and currency mismatches;
    - **webhook, verify, cron and a second webhook at once, five times over: exactly one confirmation and `sold_count` raised once, with no refunds;**
    - late payments: free seats are retaken, the promo is kept, all tiers or none, sold out leads to a refund, a cancelled event leads to a refund, a lost refund job is retried, and a second payment is refunded;
    - pay: one Razorpay order that is reused, the 30-second and expiry refusals, only your own hold, and Razorpay being down;
    - the reconcile cron and its job;
    - the startup guard, and the missing-keys message.

    Breaking on purpose any of 10 safeguards makes a test fail:
    - the already-confirmed check;
    - the order lock;
    - the webhook signature;
    - the amount check;
    - event-id dedupe;
    - captured-only;
    - verify's order match;
    - the savepoint;
    - the 30-second rule;
    - the forward-only status.

    The payment tests passed 6 runs in a row.
- **Web:**
  - "Pay ₹X" now calls `/pay`, loads `checkout.js` once (`lib/razorpay.ts`), and opens Checkout with the server's options (Marquee Gold theme, timeout = seconds left on the hold). On success it sends the three Checkout fields to verify, then asks for the order every 2 seconds (up to a minute, then "Still confirming" with "Check again"). Cancel is hidden while confirming.
  - Closing Checkout or a failed payment keeps the hold with a short note. If the hold ends during payment, the page explains that money taken is confirmed or refunded automatically. Missing keys show "Payments aren't set up yet".
  - The "You're in!" confirmation: a Signal Green check, focus on the heading, the order summary, "Your tickets will appear here soon", and one entrance animation (instant with reduced motion; documented in DESIGN.md Motion, tokens in `index.css`).
  - Refund-pending and refunded states. The orders list shows "Refund on its way" and "Refunded", and paid orders link to their order page.
  - Tests: 6 new (80 in total):
    - the Checkout options and the verify body, polling until paid, and that the browser only ever POSTs pay and verify;
    - dismiss keeps the hold;
    - a failed payment;
    - payments not set up;
    - the confirmation and refund screens;
    - the orders list states;
    - `checkout.js` loaded once.
  - Checked in a browser at 390px and 1280px with the real API: a real hold, and the real "not set up" answer. Then, with Razorpay faked in the browser, the confirming, confirmed and refund screens. The throwaway buyers were deleted afterwards (their holds were released first; tier counts checked consistent).
- **Docs:** README "Razorpay test mode" (keys, auto-capture, test card and UPI, optional cloudflared webhook), `.env.example` (the three Razorpay settings, empty), ARCHITECTURE (payments module, flows), PROGRESS.
- **Files:** `backend/app/modules/payments/*`, `backend/app/modules/booking/{settlement,models,service}.py`, `backend/app/modules/events/inventory.py`, `backend/app/core/{config,errors}.py`, `backend/app/{main,worker}.py`, `backend/migrations/env.py`, `backend/migrations/versions/5721c336583b_*.py`, `backend/tests/{conftest,test_payments}.py`, `backend/pyproject.toml`, `backend/uv.lock`, `frontend/src/lib/{checkout,razorpay}.ts`, `frontend/src/pages/buyer/CheckoutPage.tsx`, `frontend/src/components/buyer/OrdersList.tsx`, `frontend/src/index.css`, tests, `DESIGN.md`, `docs/*`, `README.md`, `.env.example`.

## 2026-12-16 · Account B · main (4)

Milestone 5: checkout and inventory holds, the no-overselling guarantee (two commits: backend, then web).
- **Decisions:** recorded D-034 (D-033 approved) and D-035 to D-038 (inventory counters, orders as holds, pricing and promo usage, organiser guardrails) from the planning chat, plus D-039 for the builder's choices (for review).
- **Backend:**
  - New `booking` module: `models` (orders, order_items), `schemas`, `service`, `router`, `jobs`.
    - A pending order is the hold. Holds are idempotent per (user, `Idempotency-Key`) with a request hash.
    - One active hold per buyer per event, enforced by a partial unique index.
    - Prices are worked out by the server and copied onto the order. Percent discounts round down; the floor is ₹1 per ticket.
    - Endpoints: `POST /api/checkout/quote`, `POST /api/checkout/holds`, `GET /api/orders/{id}`, `POST /api/orders/{id}/cancel`, `GET /api/me/orders`.
  - Events:
    - `reserved_count`/`sold_count` on tiers and `used_count` on promo codes, with CHECKs (the database refuses `reserved_count > quantity`).
    - `inventory.py`: conditional-update functions that booking uses inside its transaction.
    - `hooks.py`: cancelling an event releases its holds in the same transaction.
    - Public tiers gain `remaining`, `low_stock` and the `sold_out` state, and `price_from` skips sold-out tiers.
    - Guardrails: a tier's quantity can't go below what is reserved, a tier with reservations can't be deleted, and a promo's max uses can't go below its uses.
  - Releasing holds: an ARQ cron every 30 seconds, inline before reserving, on reading orders, and on cancel. Each uses `FOR UPDATE` (`SKIP LOCKED` for batches) and a status re-check, so a hold is released exactly once.
  - `errors.py`: `FieldsError` (several field messages, e.g. per tier) and `extra` response fields. Setting `HOLD_MINUTES` (default 10).
  - Migration `724c7bd98e29`: the counters (existing rows backfilled with 0) and their CHECKs, plus the orders and order_items tables. It round-trips, and `alembic check` is clean.
  - Tests: 29 new (110 in total), written before the code:
    - 50 buyers racing for 10 seats: exactly 10 holds, 40 sold out, counter 10;
    - mixed 1–4 quantities across two tiers;
    - concurrent holds by one buyer;
    - idempotency, including two requests with the same key at once;
    - cron release, three releases at once (each counted once) and inline release;
    - 12 buyers for a 3-use code: exactly 3 get it;
    - promo rules, rounding and the ₹1 floor;
    - sale windows, published only and the 4-ticket limit;
    - guardrails, event cancel and the full HTTP flow.

    The booking tests passed 8 runs in a row. Breaking on purpose the availability check, the rounding, the ₹1 floor or the cancel hook makes tests fail.
- **Web:**
  - `/checkout` is now real: the server quote, a promo field, and "Reserve tickets" with a stored Idempotency-Key that a retry reuses. Sold-out and limit messages appear next to the right tier, and an existing hold is linked.
  - The hold view (`?order=`) has:
    - a countdown worked out by the server's clock (mm:ss, orange in the last 2 minutes, announced to screen readers once a minute);
    - the locked totals;
    - "Pay ₹X" (it explains that payment is next);
    - "Cancel and release seats";
    - when time runs out, "Your hold expired, so your seats were released" with "Try again".
  - Event page: "Sold out" and "Only N left" from the API, and the "We hold your seats for 10 minutes while you pay" note under the CTA. `/account`: "Your orders".
  - Tests: 13 new (74 in total): countdown formatting and server clock, the urgent colour, expiry (it keeps asking until the server says expired), the promo discount from the quote, the sold-out message next to the tier, the idempotency key reused on retry, and the orders list.
  - Checked in a browser on mobile and desktop, with the real API: bad promo, reserve, second hold blocked, cancel, a hold that really expired (the database showed `expired`), and the orders list. The throwaway buyer was deleted afterwards.
- **Files:** `backend/app/modules/booking/*`, `backend/app/modules/events/{inventory,hooks,models,public,public_router,router,schemas,service}.py`, `backend/app/core/{config,errors}.py`, `backend/app/{main,worker}.py`, `backend/migrations/env.py`, `backend/migrations/versions/724c7bd98e29_*.py`, `backend/tests/{conftest,test_booking}.py`, `frontend/src/lib/{api,catalogue,checkout}.ts`, `frontend/src/hooks/useCountdown.ts`, `frontend/src/components/buyer/{Notice,OrdersList,TicketStub}.tsx`, `frontend/src/pages/buyer/{CheckoutPage,EventPage}.tsx`, `frontend/src/pages/AccountPage.tsx`, tests, `docs/*`, `README.md`, `.env.example`.

## 2026-12-16 · Account B · main (3)

Milestone 4: public event pages (two commits: backend, then web).
- **Decisions:** recorded D-030 (D-025, D-029 and the DESIGN.md layout assumptions approved), D-031 (public catalogue and event page) and D-032 (demo data) from the planning chat, plus D-033 for the builder's choices. One of those choices: the demo login is `demo-organiser@example.com`, because the register and login email check refuses `.local` addresses.
- **Backend:**
  - Public API in `app/modules/events/public.py` and `public_router.py`:
    - `GET /api/events`: published events that haven't ended, soonest first. Filters: city (ignores case), category, from/to (the event's local date) and `q` (title or venue, literal text). Keyset cursor pages of 20.
    - `GET /api/events/filters`: cities and categories for the chips.
    - `GET /api/events/{slug}`: published and cancelled events. A draft is visible only to its owner or an admin, as a preview; anyone else gets 404.
    - Each tier has a computed `sale_state`. Cards carry the lowest price on sale.
    - No promo codes, organiser details, quantities or event ids in public responses.
  - Migration `3d404b91d070`: a (status, starts_at) index replacing the status index. It round-trips, and `alembic check` is clean.
  - Identity: new public dependency `OptionalUser` (for the draft preview), and `service.upsert_organiser` (used only by the seed).
  - `make seed` (`app/seed.py`), development only:
    - creates or refreshes the demo organiser (prints a fresh password each run) and 7 demo events: 5 published in different cities and categories, one draft and one cancelled;
    - one tier has a future sale start, and two events get drawn covers;
    - it is idempotent (stable tier ids, dates move forward) and refuses when `APP_ENV=production`.
  - Tests: 18 new (81 in total). They cover:
    - the listing rules (drafts, cancelled and ended events excluded; events under way included; soonest first);
    - each filter and search (including `%` and `_` treated as literal text);
    - the local-date edge (00:30 IST counts on its own day);
    - stable pagination with 10 events at the same start time and an event added between page loads; a bad cursor gives 422;
    - filter options; prices from on-sale tiers only;
    - the draft returning 404 for anon, buyer and other organisers, and visible to its owner and admins;
    - cancelled and ended event pages;
    - the local times on the event page;
    - no leaks (promo code, email, ids, the word "organiser") across all three endpoints;
    - sale-state edges to the second;
    - the seed being idempotent, only the latest password working, and the seed refusing in production.
  - The shared logged-in client fixture moved from `test_events.py` to `conftest.py`.
  - Mutation check: I made drafts visible, kept ended events in the listing, moved the sale-end edge, and priced from tiers not on sale, one at a time. A test failed each time.
- **Web (`frontend/`):**
  - `/` Discover: search (300ms debounce), city, category and date-preset chips (filters live in the URL), and poster cards (cover or a small static marquee, date stub, Playfair title, local time, venue and city, "From ₹X"). Static loading placeholders, empty and error states, and "Show more events". The old placeholder home is gone; the header now holds Log in, or Account (plus Organiser for organisers).
  - `/e/:slug`: the event page.
    - The marquee hero has twinkling bulbs in two groups (steady with reduced motion), flat spotlights or a darkened cover, the curtain with its gold stage edge, 44px back and share buttons, and the category chip. Share uses the Web Share API, otherwise copies the link and shows "Link copied".
    - Below it: the date stub, title, local time with "Until", the venue linked to Google Maps, and the description.
    - Ticket stubs have notches, a perforation, Add / stepper, and "On sale <date>" or "Sales ended" states. The 4-ticket limit applies across tiers, with a note when reached.
    - The checkout bar names the count and total. At ≥1024px it becomes a sticky side panel.
    - Cancelled, ended and draft-preview banners.
  - `/checkout`: a placeholder (login required) showing the selection and total, with "Checkout opens in the next update".
  - A not-found page for unknown events and paths. `document.title` on every new page.
  - A "Preview" link in the organiser editor.
  - New `press` utility (0.97 scale / 160ms). `lib/catalogue.ts`, `lib/selection.ts` (selection carried in `?t=<tier>:<n>` and checked when read), `lib/dateRanges.ts`, and new date helpers.
  - Tests: 20 new (61 in total). They cover:
    - the selection rules and a tampered URL;
    - the date presets and date formats;
    - the event page: the CTA label and total, the limit of 4 across tiers with its note, not-on-sale tiers showing their state, the cancelled and ended banners with no booking controls;
    - logged-out Book going to login with the return path, and the selection kept on return; logged-in Book reaching the checkout placeholder; the 404 page;
    - Discover cards and the city filter; the empty state.
  - Mutation check: I raised the limit to 5, let tiers not on sale be added, and dropped the cross-tier count, one at a time. Tests failed each time.
- **Verified:** `make lint` and `make test` pass. `make seed` ran twice on the dev database (7 created, then 7 refreshed). A real browser run at 390×844 and 1440×900 checked:
  - Discover and the event pages, with and without a cover, plus the cancelled event;
  - logged out, Book 2 → login → back on the event with 2 × Couch still selected → checkout placeholder;
  - the draft preview as its owner; the 404 page.
  
  Screenshots were reviewed. They led to fixes for the stepper touching the notch, the time line wrapping, and the demo covers drawing a second curtain. Afterwards I removed my first demo data (the `@pravesh.local` organiser and its events and covers) and re-seeded under the new email.
- Files: `docs/DECISIONS.md`, `docs/ARCHITECTURE.md`, `docs/PROGRESS.md`, `CHANGELOG.md`, `README.md`, `Makefile`, `backend/app/modules/events/{public,public_router,models,schemas}.py`, `backend/app/modules/identity/{__init__,dependencies,service}.py`, `backend/app/seed.py`, `backend/app/main.py`, `backend/migrations/versions/3d404b91d070_public_listing_index.py`, `backend/tests/{conftest,test_events,test_public_events}.py`, `frontend/**`.

## 2026-12-16 · Account B · main (2)

Milestone 3: events and ticket tiers, organiser side (two commits: backend, then web).
- **Decisions:** recorded D-026 to D-028b from the planning chat (events and tiers model, promo codes, publishing and editing rules, cover images), plus D-029 for the builder's choices: what a draft needs, admins read-only on others' events, time-zone changes keep wall-clock times, rules for published and cancelled events, price caps, promo endpoints, domain errors, and cover limits.
- **Backend (`app/modules/events/`):**
  - Models and one hand-reviewed migration for `events`, `ticket_tiers` and `promo_codes`: uuidv7 keys, CHECK constraints for enums, money, capacity and time order; indexes on organiser_id, status, starts_at and event_id; unique (event_id, code).
  - Service layer with ownership. Others' events are 404; admins read all and get 403 on writes. Writes lock the event row.
  - Validation:
    - Events: end after start; capacity 1 to 1,00,000.
    - Tiers: price at least ₹1, quantities within capacity, sale window ending by the event start.
    - Promo codes: percent 1 to 100 or flat at least ₹1; codes upper-cased and unique per event.
  - Publish checklist and slug rules (the slug follows the title while it's a draft, fixed once published). Cancel and delete rules. Tier reordering.
  - Local-time input converted to UTC (`timeutil.py`). Responses return the UTC time, the local time and the time zone.
  - Cover upload (`images.py`): Pillow detects the real type, refuses decompression bombs, applies EXIF rotation, then re-encodes to WebP (max 1600px wide) with no metadata, under a server-made name.
  - New `app/core/storage.py`: the `Storage` interface and `LocalStorage` (writing under `media/`), with `/media` served by the API in development. New `app/core/errors.py`: domain errors mapped to HTTP responses.
  - `identity` change: it now exports the `User` type (for annotations only).
  - New dependencies: `pillow`, `python-multipart`, `tzdata`.
  - Tests: 31 new (63 in total). They cover:
    - ownership (another organiser 404 on read and write, a buyer 403, an admin reads and lists all, admin writes 403);
    - list counts;
    - end after start, field limits, sale window vs event start (and moving the start), tier quantities vs capacity (exactly full is OK, one more is not; capacity can't drop below the tiers), price ≥ ₹1;
    - promo value ranges, code upper-casing and uniqueness per event, promo update and deactivate;
    - publish without tiers, and with a past start and no venue; publish success with the slug fixed;
    - delete of a published event refused, draft deleted; cancel rules; the last tier of a published event; reordering;
    - 8:00 PM Asia/Kolkata stored as 14:30 UTC, and a time-zone change keeping the wall-clock time;
    - a real JPEG with GPS EXIF stored as a 1600px WebP with no metadata, served at /media; a PHP file renamed .jpg and a GIF rejected; over 5 MB → 413; replacing or removing a cover deletes the old file.
  - Mutation check: I broke ownership, the capacity check, both publish rules and the image-type check one at a time, and a test failed each time.
  - Tests write covers to a temporary folder (`MEDIA_ROOT`), never the real `media/`.
- **Web (`frontend/`):**
  - `/organiser`: a dense events table (date in the event's local time with the zone named, status chip, tiers, tickets/capacity) and "Create event".
  - `/organiser/events/new`: the details form.
  - `/organiser/events/:id`: the details form, cover upload with preview and client-side type/size checks, tiers (add/edit/delete/reorder, a live capacity check that disables "Add tier", prices typed in rupees and sent as paise with a ₹ preview), promo codes (add, activate/deactivate), a "Before you publish" checklist, and Publish / Cancel / Delete with confirmation dialogs. Cancelled events are read-only.
  - Buyers on organiser pages see a "Become an organiser" button that links to the form on `/account`.
  - New `lib/money.ts` (integer-only rupees↔paise, Indian grouping) and `lib/datetime.ts` (local time with the zone, e.g. "Mon, 20 Dec 2027 · 8:00 PM IST", built from `formatToParts`).
  - `apiFetch` now also sends `FormData`.
  - Button: `destructive` is now the DESIGN.md red outline; `icon` is 44px. Dashboard form controls (`components/form/Field.tsx`) are 40px with a 10px radius.
  - Vite proxies `/media`.
  - Tests: 28 new (41 in total). They cover rupees→paise (including 19.99 → 1999 exactly), ₹ formatting, the capacity check, the tier form (live capacity error disables submit, price sent as paise, below-₹1 and non-number prices refused), the events list, date formatting, and the organiser route (buyer prompt, logged-out redirect, organiser view).
- **Verified:** `make lint` and `make test` pass. A real browser run on the dev servers at 1440×900 created an event, added two tiers (the capacity error appeared at 150 of 100 left), uploaded a cover, added a promo code and published. Screenshots were reviewed, and the test accounts, events and cover files were deleted afterwards.
- Files: `docs/DECISIONS.md`, `docs/ARCHITECTURE.md`, `docs/PROGRESS.md`, `CHANGELOG.md`, `README.md`, `.env.example`, `.gitignore`, `backend/**` (events module, core storage/errors, migration, tests, pyproject, uv.lock, identity `__init__`), `frontend/**`.

## 2026-12-16 · Account B · main

Milestone 2: auth and roles (two commits: backend, then web).
- **Decisions:** recorded D-019 to D-024 from the planning chat (DB conventions, sessions not JWTs, roles, auth security, Google sign-in, email features deferred), plus D-025 for the builder's implementation choices (role as varchar + CHECK, non-hierarchical roles, Authlib core + joserfc, refusing an unverified Google email that collides with an existing account, separate test database, Makefile reading only ports from `.env`).
- **Backend (`app/modules/identity/`):**
  - Models for `users`, `oauth_accounts` and `sessions`, with the first Alembic migration (autogenerated, then tidied by hand). A metadata naming convention gives predictable constraint names.
  - Service layer: register, authenticate (always runs argon2, even for unknown emails, so timing reveals nothing), sessions (only the SHA-256 hash stored, 14 days, `last_seen_at` touched at most hourly), become organiser, create or promote admin, and Google find/link/create.
  - Router: `POST /api/auth/register`, `login`, `logout`; `GET /api/auth/me`, `providers`, `google/login`, `google/callback`; `POST /api/me/organiser`.
  - Public dependencies `CurrentUser` / `current_user` (401) and `require_role(...)` (403).
  - Google OIDC (`google.py`): state, nonce and PKCE stored in Redis for 10 minutes (single use), with the state also bound to the browser by a cookie. The ID token is verified with joserfc (signature, issuer, audience, expiry, nonce).
  - `app/core/origin_check.py`: ASGI middleware that rejects non-GET requests with a missing or foreign `Origin` (403).
  - `app/core/ratelimit.py`: Redis fixed window. Login allows 5 failures per (email, IP) per 15 minutes, then 429 with Retry-After. Registration allows 10 per IP per hour.
  - CLI `make create-admin EMAIL=... [ADMIN_NAME=...]` and a daily ARQ cron that deletes expired sessions.
  - New dependencies: `pwdlib[argon2]`, `authlib` (with `joserfc`), `email-validator`. `httpx` moved from dev to runtime.
  - Tests: 29 new (32 in total). They cover hashing; register → me → logout → me is 401 (and replaying the cookie fails); generic wrong-password error; duplicate email; password length; expired, inactive and made-up sessions; hourly `last_seen_at`; session cleanup; the role guard (403, then 200 after switching); becoming an organiser; creating admins; the rate limit on the 6th failure and the reset after a success; the register limit; foreign and missing Origin; Google bad state (forged, login CSRF, missing cookie, replay); Google create and link (verified only, recognised by account id); and real ID-token verification against a test RSA key (bad nonce, audience, issuer and expiry are all rejected).
  - Tests now use a separate `<db>_test` database (created and migrated automatically by `tests/conftest.py`) and Redis DB 15.
  - Mutation check: I broke the rate limit, the nonce check, the state-cookie comparison and the Origin middleware one at a time, and a test failed each time.
- **Web (`frontend/`):**
  - `useAuth` (TanStack Query on `/api/auth/me`, null on 401) and `RequireAuth` / `RequireRole` route wrappers.
  - Pages: `/login`, `/register`, `/account` (details, "Become an organiser", log out), `/organiser` (placeholder behind the role guard) and `/` (placeholder home); `/health` is kept.
  - Inline field errors and generic auth errors. The "Continue with Google" button appears only when `/api/auth/providers` says Google is enabled, and Google failures are explained on `/login`.
  - Button aligned with DESIGN.md: default 44px, lg 48px, secondary is a gold-text outline. A border-colour conflict that hid the secondary outline is fixed.
  - DESIGN.md now also allows Playfair for the wordmark and the single page title on the auth screens.
  - 11 new Vitest tests: login validation and error display, rate-limit message, successful login, Google button visibility, Google error message, the protected-route redirect to /login, and the role guard.
- **Tooling:** the Makefile reads only `FRONTEND_PORT` and `API_PORT` from `.env`. Before, `-include .env` silently overrode variables set in the shell.
- **Verified:** `make lint` and `make test` pass. A real-stack check through the Vite proxy works: register sets the httpOnly cookie, `/me` works, a foreign Origin gets 403, and after logout `/me` returns 401. Pages were screenshotted at 390×844 and 1280×800. The smoke-test accounts were deleted from the dev database afterwards.
- Files: `docs/DECISIONS.md`, `docs/ARCHITECTURE.md`, `docs/PROGRESS.md`, `CHANGELOG.md`, `README.md`, `DESIGN.md`, `.env.example`, `Makefile`, `backend/**` (identity module, core, migration, tests, pyproject, uv.lock), `frontend/src/**`.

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
