# Pravesh: progress

Last updated: 2026-12-17

## Current phase

**Milestone 10a (fast gate, hardening, load and end-to-end tests, production setup, README): done.** Next: Milestone 10b, deploying with the user (docs/DEPLOY.md).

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
- Milestone 4: public catalogue API (listing with filters, search and cursor pages; event page by slug with owner preview of drafts), the Discover page, the marquee event page with ticket stubs and the 4-ticket limit, login-and-return booking, a checkout placeholder, and `make seed` demo data (D-030 to D-033).

## Next steps (in order)

1. **Milestone 10b: deploy with the user**, following `docs/DEPLOY.md`. The user needs to create:
   - **a server:** an Oracle Cloud Always Free account (Ampere A1 VM, Ubuntu 24.04) or any small VPS with a public IPv4, with ports 80 and 443 open;
   - **Vercel:** an account (sign in with GitHub) and a project with root directory `frontend`, after putting the server's sslip.io hostname in `frontend/vercel.json`;
   - **a Razorpay test webhook:** test API keys, plus a webhook to `https://<server>/api/payments/webhook` with a secret and the events `payment.captured`, `order.paid`, `payment.failed`, `refund.processed` and `refund.failed`;
   - **Resend:** an account and an API key (without a domain it only delivers to the Resend account's own address).

   Then run the smoke-test checklist in DEPLOY.md, and put the live URL in the README.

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
10. Tests, k6 load test, CI, deployment, README: **10a done 2026-12-17**; 10b (going live) next

## Open questions

- How many hours per week can the user give the project? (Needed to date the milestones.)
- What should the two Claude accounts be called in the changelog? (Currently "Account A" and "Account B".)
- TypeScript is pinned to 6.0 because typescript-eslint doesn't support TS 7 yet. Upgrade when it does.
- Not yet checked on macOS: run the README quickstart on the Mac once (now including `make migrate` and `make test`, which creates `pravesh_test`).
- Google sign-in credentials not created yet: follow README "Set up Google sign-in", then put `GOOGLE_CLIENT_ID` and `GOOGLE_CLIENT_SECRET` in `.env` on each machine. Only the mocked flow is tested so far; try a real Google login once.
- Later improvement: social preview tags (Open Graph) for event pages need server rendering (D-031).
- Covers are stored on the server's `media` volume (D-066). Cloud storage (S3-compatible) is only needed if that ever isn't enough.
- For the planning chat to review: D-071 (Milestone 10a builder choices). Highlights:
  - Caddy trusts `X-Forwarded-For` from anywhere, because Vercel's addresses aren't published, so someone calling the server directly can fake their IP for the per-IP limits; the per-email limit still holds;
  - the cookie is Secure only in production (it was "outside development");
  - the load test runs the API in Docker, because Docker Desktop's port forwarding dropped connections;
  - pip-audit fails on any known vulnerability (no severity levels);
  - backups keep the newest 7 files.
- npm audit: the frontend has 4 moderate, build-time-only advisories (glob/minimatch through vite-plugin-pwa). CI fails only on high, so this passes; look again when vite-plugin-pwa updates (Dependabot will offer it).
- Existing local `.env` files: nothing new is required. `REDIS_GATE_ENABLED` defaults to true.
- Existing local `.env` files need the new lines from `.env.example`: ports (`FRONTEND_PORT`, `API_PORT`, `CORS_ORIGINS=http://localhost:5180`) auth (`FRONTEND_URL`, `SESSION_COOKIE_SECURE`, `GOOGLE_*`) storage (`STORAGE_BACKEND`) and, optionally, holds (`HOLD_MINUTES`, default 10), Razorpay test keys (`RAZORPAY_KEY_ID`, `RAZORPAY_KEY_SECRET`, `RAZORPAY_WEBHOOK_SECRET`), and Milestone 7's email and ticket settings (`RESEND_API_KEY`, `EMAIL_FROM`, `TICKET_SIGNING_KEY`, `TICKET_KEY_ID`; all optional in development).
- For the planning chat to review: D-064 (Milestone 9 builder choices):
  - the new `dashboard` and `admin` modules, reading through each module's `reports.py`;
  - a failed refund leaves the order `refund_pending`, and a retry uses a new idempotency key (`-r<n>`);
  - the money definitions (gross excludes payments held for review; net also subtracts refunds in progress);
  - capacity = the sum of tier quantities;
  - exports limited to 10 an hour;
  - Chart Gold `#BF9645`;
  - admins can suspend other admins.
- **Try the scanner on a real phone:** follow README "Check-in scanner", using a cloudflared quick tunnel. Temporarily add the tunnel's address to `CORS_ORIGINS` and `FRONTEND_URL`, and put them back afterwards. Only a fake camera in headless Chromium has been tested so far (it read a real ticket QR in about 0.35 seconds).
- **Resend key (optional):** without `RESEND_API_KEY`, emails are written to `outbox/` (open the `.html` files). To send real emails, follow README "Tickets and emails". Without a verified domain, Resend's test sender only delivers to your own Resend account's address.
- **Ticket signing key (D-053):** each development machine has its own ticket signing key (`.ticket-signing-key`), so tickets made on one machine don't verify on the other (scanning them gives "Not a valid ticket"). Production uses one key. To share a key between your machines, run `make ticket-key` and put `TICKET_SIGNING_KEY` and `TICKET_KEY_ID` in `.env` on both. Production uses its own key, made on the server (DEPLOY.md step 6).
- **Try one real test payment:** create Razorpay test keys (README "Razorpay test mode"), add `RAZORPAY_KEY_ID` and `RAZORPAY_KEY_SECRET` to `.env` on each machine, keep `make worker` running, and pay a hold with a test card or `success@razorpay`. Only mocked Razorpay calls are tested so far.
- Optional: a webhook through a tunnel (cloudflared) with `RAZORPAY_WEBHOOK_SECRET`. Not needed in development: the reconcile cron confirms payments within about 2 minutes, and verify usually does it at once.
- **Refund webhooks (optional, with a tunnel):** if you set up a Razorpay webhook, also tick `refund.processed` and `refund.failed`. Without them, a refund is marked done from the refund call's own answer. A refund that fails later then only shows up if Razorpay tells us, so subscribe in production (DEPLOY.md step 8).
- Run the worker (`make worker`) in development too: it keeps hold counts tidy, confirms payments whose webhook didn't arrive, sends refunds, and sends (or writes to `outbox/`) every email.

## Blockers

None.
