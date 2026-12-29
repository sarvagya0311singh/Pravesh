# Pravesh: progress

Last updated: 2026-12-29

## Current phase

**Milestone 14 (free hosting on Vercel + Render + Neon): done 2026-12-29.** D-084 (planning chat) picks free plans with no payment card; builder choices in D-085, waiting for the planning chat's review. The API and the ARQ worker run as one process, catch up after every wake-up, keep covers in Postgres, accept Neon's connection string with verified TLS, and were measured to fit 512 MB / 0.1 CPU (~110 MB at rest, ~350 MB peak, ~50 s start). The web app shows "Waking up the demo server" while the API wakes. DEPLOY.md is rewritten for the free setup, with Neon backups from WSL. Nothing is deployed yet. Next: Milestone 10b, deploying with the user and the planning chat. **Open question for the planning chat:** lighter argon2 settings for 0.1 CPU (D-085; logins take ~5 s each, up to ~40 s when 10 arrive at once).

Milestone 13 (small polish) was done 2026-12-23 (D-082, D-083).

## Done

- Requirements and scope agreed (`docs/PROJECT.md`).
- Stack and architecture chosen (D-002, D-003). Checkout and hold design agreed (D-014, D-015, D-016).
- Visual direction agreed (D-013). Working on `main` (D-012). Two-machine setup (D-017).
- Milestone 1: monorepo skeleton (backend, frontend, docker-compose, Makefile, CI, README). `/api/health` checks Postgres and Redis, and the frontend health page shows the result.
- Dev ports are configurable through `.env`: frontend 5180 (`FRONTEND_PORT`), API 8000 (`API_PORT`).
- `DESIGN.md` design system written (D-018). `frontend/src/index.css` tokens match it.
- Milestone 2: accounts with email and password, server-side sessions in an httpOnly cookie, buyer/organiser/admin roles, optional Google sign-in, Origin-check CSRF protection, a login rate limit, and the login, register and account pages (D-019 to D-025).
- Milestone 3: organisers create events (local time in the event's time zone), ticket tiers within capacity, promo codes and cover images (re-encoded WebP in `media/` locally), then publish or cancel, in a desktop organiser editor (D-026 to D-029).
- Milestone 5: no-overselling inventory. Tiers have reserved/sold counters changed only by conditional updates; a pending order is the seat hold (one per buyer per event, idempotent), released by a 30-second cron, inline before reserving, on read and on cancel. Server-side pricing with promo usage (₹1-per-ticket floor), organiser guardrails, and the checkout page with a server-timed countdown plus "Your orders" (D-034 to D-039). Concurrency tests: 50 buyers for 10 seats sell exactly 10; 12 buyers for a 3-use code get exactly 3.
- Milestone 6: Razorpay payments in test mode (D-040 to D-046):
  - "Pay" creates one Razorpay order per hold and opens Checkout.
  - An order is confirmed only from Razorpay's own word, by one exactly-once function reached from the signed webhook (deduplicated by event id), from the server-side verify after Checkout, and from a 2-minute reconcile cron.
  - Wrong amounts or currencies are held for review.
  - A late payment takes its seats again or is refunded automatically through a refund job.
  - The "You're in!" confirmation, and refund states in the order list.
  - Tests run with mocked Razorpay HTTP. Webhook, verify and cron confirming the same payment at once give exactly one confirmation.
- Milestone 7: QR tickets and email (D-047 to D-052):
  - Paying issues one ticket per seat in the same transaction (exactly once, even when the webhook, verify and the cron confirm together). Refunds and event cancellation void tickets.
  - Each ticket has an Ed25519-signed QR token (no personal data) and a short code (`XXXX-XXXX`). Public keys are at `/api/tickets/public-keys`; `make ticket-key` prints a key.
  - An email outbox (`notifications`) is written in the business transaction and sent by an ARQ job plus a 30-second cron, with retries. Emails go through Resend, or to `outbox/` files when there's no key.
  - Four emails: ticket confirmation (with QR images), refund notice, verify your email, and password reset.
  - Web: My tickets (`/tickets`), the ticket view with a large QR (`/tickets/:id`), "Forgot password?", the reset and verify pages, the verify notice on the account page, and the confirmation screen linking to the tickets.
- Milestone 8: check-in (D-053 to D-057):
  - Per-event check-in staff: the organiser invites by email from the event editor (a 7-day link). Accepting needs a login with that address. Staff can be removed, and invites cancelled.
  - The check-in API admits a ticket (QR token or typed code) with one conditional update, so 10 phones scanning one ticket at once admit it exactly once.
  - Results: valid (tier and first name), already used (when and by whom), void (why), wrong event, invalid.
  - A 12-hour-before to 6-hour-after scan window; cancelled events refused; 20 scans per 10 seconds per user. Organisers can undo; every scan is logged.
  - Door stats: checked in / total, per tier, the last 10 scans.
  - The scanner PWA (`/scan`): camera scanning (native BarcodeDetector, or the `barcode-detector` library), torch, manual code entry, full-screen results (green clears after 3 seconds, red waits for a tap), a 3-second repeat-scan cooldown, a live counter, an offline banner, and installable as "Pravesh Scanner".
- Milestone 9: organiser dashboard, refunds, CSV export and admin (D-058 to D-064):
  - **Event dashboard:**
    - sold, on hold and remaining per tier;
    - gross, refunded and net in ₹;
    - orders by status, and a tickets-per-day bar chart in the event's time zone (with a table view);
    - live check-in every 10 seconds;
    - recent orders.

    Every number is summed in SQL on the server. The events list shows sold / capacity and net per event, plus upcoming totals.
  - **Attendees:** one row per ticket, with search, tier and status filters, and pages.
  - **CSV exports** (attendees and orders): streamed, UTF-8 with a BOM, protected against formula injection, logged, and limited to 10 an hour.
  - **Organiser refunds:**
    - full refunds only, with a reason and a confirm step;
    - one transaction voids the tickets, returns the seats (before the start) and the promo use (only if it was counted), and queues the email;
    - the refund job moves the money;
    - `refund.processed` and `refund.failed` webhooks; a failed refund shows a warning with "Retry refund".
  - **Cancelling an event** refunds every paid order, with the "event cancelled" email.
  - **`/admin`:** user search with suspend and reactivate (logs them out everywhere), all events, and "needs attention" (payments held for review, failed refunds, failed emails).
- Milestone 10a: hardening, tests and production setup (D-065 to D-071):
  - **Redis fast gate** in front of seat reservation; Postgres still decides, and with Redis down requests go to Postgres.
  - **Hardening:**
    - the last admin can't be suspended;
    - a per-email login limit;
    - public health shows only the status in production;
    - production refuses development defaults;
    - Secure cookies in production.
  - **Load test** (`make loadtest`): 500 buyers for 100 seats, no overselling with the gate off or on. The gate cuts the requests reaching Postgres from 500 to 100 and p95 from 5.1 s to 3.7 s (README).
  - **End-to-end tests** (`make e2e`, also in CI): publish → buy → pay → QR → Valid → Already used.
  - **Production files:** Dockerfile, `docker-compose.prod.yml`, Caddy, nightly backups, `vercel.json`, `.env.production.example`. The whole stack was tested locally.
  - **CI:** pip-audit and npm audit; Dependabot.
  - **Docs:** the README is the portfolio front page, plus the `docs/DEPLOY.md` guide.
- Milestone 14: free hosting on Vercel + Render + Neon (D-084, D-085):
  - the ARQ worker inside the API process (`EMBEDDED_WORKER`), restarted with backoff; every cron runs at startup, so each wake-up catches up; rate limits keep working (open) while Redis is down;
  - Neon's connection string as copied, with verified TLS and a pool that survives Neon sleeping; direct address for the app and migrations;
  - covers stored in Postgres (`STORAGE_BACKEND=database`) and served from `/media` with long immutable caching;
  - "Waking up the demo server" with GET retries for up to 3 minutes;
  - fits 512 MB / 0.1 CPU: one-process start (~50 s), lighter cover processing, pixel limits 25 MP JPEG / 12 MP PNG and WebP, at most 2 password hashes and 1 cover at once; `/api/live` for Render's health check;
  - DEPLOY.md rewritten for the free setup; `deploy/neon-backup.sh` (restore tested).
- Milestone 13: small polish (D-082, D-083):
  - **Server errors at once:** one shared query rule; an API error is not retried, an unreachable API is tried 3 times in all (0.5s, then 1s). Mutations never retry.
  - **One error pattern:** `LoadError` ("couldn't load" + "Try again" with a busy state; a quieter outline version on the dashboard and admin) on every failed page or section load. No "Try again" for 403 or 404. A failed background refresh keeps the data on screen.
  - **Lists on phones:** below 768px, organiser events, the dashboard's tiers and recent orders, attendees, the editor's tiers and promo codes, and all admin lists are stacked cards; tables unchanged from 768px. New e2e check at 360px with axe.
  - **Discover cards:** the "venue · city" line is at most two lines and the city always shows.
- Milestone 12.1: last fixes before deployment (D-079, D-080):
  - the demo notice also shows on the mobile event page, above the hero; an e2e check at 390px covers Discover, event, checkout, My tickets (notice shown) and the ticket QR page and scanner (not shown);
  - every seed venue and street address is invented (cities stay real), and so are the ones in tests;
  - production runs migrations in a one-shot `migrate` service before the API and worker start; tested with the full production stack on an empty database (5 upcoming demo events with working covers; a second `up` adds no duplicates);
  - `deploy/pull-backup.sh` pulls a fresh database dump and the media volume to your own computer over SSH, checks them and keeps 14 copies; restoring into an empty database tested;
  - DEPLOY.md: 1 OCPU and 4 GB on Oracle (and why), a memory check after a day, the home region, out-of-stock servers, staying on the free plan, weekly off-server backups;
  - the screenshot data shows an evening show whatever time it runs.
  - D-081 fixes: `pull-backup.sh` checks dumps only with `pg_restore` 19 or newer (local if new enough, else Docker, else a clear message); `make screenshots` takes Discover while every event is on sale.
- Milestone 12: demo mode and final polish (D-076, D-077, D-078):
  - **Review fixes:**
    - no "event changed" email or preview for an event that had already ended;
    - the editor no longer saves when the change preview fails for a network or server reason;
    - link-buttons now have the same 16px text as buttons.
  - **Demo mode (`DEMO_MODE`):** a calm "Demo site" notice on buyer pages, a link to Razorpay's test card details at checkout, and a note that demo emails may not arrive. A daily worker job keeps 5 sample events upcoming. It only ever adds new editions, so an event with tickets is never changed.
  - **Accessibility and layout:**
    - axe-core checks 14 screens in the e2e tests, and fixed what it found (the sales chart);
    - a 360px and 1280px check with real, long, empty and error data fixed sideways scrolling on phones, long words and touch targets under 44px.
  - **Presentation:** `make screenshots` makes the README images from demo data; a site-wide share preview with a marquee-style image.
- Milestone 11: finishing touches before deployment (D-074, D-075):
  - **Event emails:**
    - Changing a published event's start, end, time zone or venue emails each valid ticket holder once, with the old and new values. The organiser first sees "N ticket holders will be emailed about this change."
    - A reminder goes out in the 24 hours before the start: once per buyer, and again after a reschedule. Buyers who bought in the last 24 hours before the start are skipped.
  - **Account settings:** edit the name and organiser name, and change the password (current password needed, rate limited, other devices logged out). Google-only accounts get "Set a password".
  - **Tickets:**
    - "Email my tickets again", at most 3 per order an hour;
    - "Add to calendar" (an .ics file);
    - "Scan tickets" on the account page for door staff and organisers.
  - **Robustness:**
    - a friendly error screen for crashes and failed page loads;
    - the organiser, admin and scanner pages are lazy-loaded: the main JS bundle went from 637 kB to 511 kB (191 to 159 kB gzipped);
    - the installed scanner still opens offline.
- Milestone 4: public catalogue API (listing with filters, search and cursor pages; event page by slug with owner preview of drafts), the Discover page, the marquee event page with ticket stubs and the 4-ticket limit, login-and-return booking, a checkout placeholder, and `make seed` demo data (D-030 to D-033).

## Next steps (checklist)

### Before deploying (recommended)

All pre-deploy checks are complete (2026-12-20).

- [x] **One real Razorpay test payment locally:** done 2026-12-20 by the user on Windows. A test-mode card payment was confirmed, the ticket was issued, and the ticket email was written to `outbox/`.
- [x] **Check-in scanner:** done 2026-12-20 by the user on Windows with manual code entry: "Valid", then "Already used". Camera scanning on a real phone (README "Check-in scanner", through a cloudflared tunnel) is still untried; only a fake camera in headless Chromium has been tested.

### Deployment (Milestone 10b, with the user and the planning chat; next)

Free plans, ₹0, no payment card (D-084). Everything is in `docs/DEPLOY.md`.

- [ ] Planning chat reviews D-085 (including the argon2 question).
- [ ] Step 1: make `TICKET_SIGNING_KEY` and the webhook secret **on your own computer**, save them and the Razorpay test keys in a password manager. Don't set a Razorpay IP whitelist.
- [ ] Steps 2–6: Neon (Postgres 19, Singapore, max 0.25 CU, direct string), Render Key Value (Singapore, Free, noeviction), Vercel, the Render web service (Docker, Singapore, Free, `sh /app/start.sh`, health check `/api/live`), then put the Render address in `frontend/vercel.json`. Check every plan says Free; add no card; no uptime monitors.
- [ ] Create the admin account from your computer (step 6).
- [ ] Steps 7–8: the Razorpay test webhook; Resend (optional).
- [ ] Step 9: the smoke test, including a wake-up after 20 quiet minutes.
- [ ] Check that `DEMO_MODE=true` created 5 upcoming sample events, and the share preview's `og:image` starts with `https://`.
- [ ] Run `deploy/neon-backup.sh` once, then weekly.
- [ ] Put the live URL in the README.
- **Only testable on the real platforms:** Render's real CPU speed and wake time against the Docker `--cpus 0.1` test; what Render and Vercel send while the service wakes (the app treats any non-JSON answer as "still waking"); Render's health checks; Vercel's CDN caching of covers; Neon's certificate with the app's strict TLS check (the image has the standard CA bundle); whether Neon's free plan allows a 0.25 CU maximum; Razorpay webhook retries to a sleeping service; `neon-backup.sh` against real Neon and Windows Task Scheduler.

### Later

- [ ] The "← All events" back link above the dashboard, attendees and editor headers is a 16px-tall text link, below the 44px target on phones (seen in the Milestone 13 check; not changed, because it isn't one of the lists).
- [ ] **Run the README quickstart on a Mac** once, including `make migrate` and `make test` (which creates `pravesh_test`). The Mac setup is paused (D-073).
- [ ] TypeScript 7: pinned to 6.0 until typescript-eslint supports 7.
- [ ] Open Graph preview tags for event pages (need server rendering, D-031).
- [ ] Google sign-in credentials: follow README "Set up Google sign-in", put `GOOGLE_CLIENT_ID` and `GOOGLE_CLIENT_SECRET` in `.env`, and try a real Google login (only the mocked flow is tested).
- [ ] Remove the pip-audit skip for CVE-2026-137940 (Pillow `ImageMath`; doesn't apply to Pravesh) once Pillow ships a fix (D-075).
- [ ] Look again at the 4 moderate npm advisories (build-time only, through vite-plugin-pwa) when Dependabot offers an update.
- [ ] Stretch goals from `docs/PROJECT.md`: offline scanning, seat maps, waitlist, Apple/Google Wallet passes, resale, AI-written descriptions. Cloud storage for covers only if Neon's 1 GB isn't enough (D-085).

## Milestones (draft, to be rewritten for B1)

1. Setup (WSL2, Docker Compose, FastAPI + React skeletons, linting, Git repo): **done 2026-12-15**
2. Auth + roles: **done 2026-12-16**
3. Events + ticket tiers (organiser side): **done 2026-12-16**
4. Public event pages: **done 2026-12-16**
5. Checkout + inventory holds: **done 2026-12-16**
6. Razorpay payment + webhook + order confirmation: **done 2026-12-16**
7. QR tickets + email: **done 2026-12-16**
8. Check-in scanner PWA: **done 2026-12-16**
9. Organiser dashboard + refunds + CSV export: **done 2026-12-16**
10. Tests, k6 load test, CI, deployment, README: **10a done 2026-12-17**; 10b (going live) next, after Milestone 12's review
11. Finishing touches before deployment (event emails, account settings, ticket extras, robustness): **done 2026-12-22**
12. Demo mode and final polish (review fixes, demo mode, accessibility and layout, screenshots and share preview): **done 2026-12-22**

## Open questions

- How many hours per week can the user give the project? (Needed to date the milestones.)
- What should the two Claude accounts be called in the changelog? (Currently "Account A" and "Account B".)

## Development notes

- Existing local `.env` files need the lines from `.env.example` (ports, auth, storage, holds, Razorpay test keys, email and ticket settings; most are optional in development). `REDIS_GATE_ENABLED` defaults to true.
- Run the worker (`make worker`) in development too: it keeps hold counts tidy, confirms payments whose webhook didn't arrive, sends refunds, sends event reminders, and sends (or writes to `outbox/`) every email.
- `make e2e` needs Chromium's system libraries. On a fresh WSL install, run `cd e2e && sudo npx playwright install-deps chromium` once.
- Without `RESEND_API_KEY`, emails are written to `outbox/` (open the `.html` files).
- Each development machine has its own ticket signing key (`.ticket-signing-key`, D-053), so tickets made on one machine show "Not a valid ticket" on the other. To share one, run `make ticket-key` and put `TICKET_SIGNING_KEY` and `TICKET_KEY_ID` in `.env` on both.
- A Razorpay webhook through a tunnel is optional in development: verify usually confirms at once and the reconcile cron within about 2 minutes. Without refund webhooks, a refund that fails later only shows up if Razorpay tells us, so subscribe to them in production.

## Blockers

None.
