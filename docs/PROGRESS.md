# Pravesh: progress

Last updated: 2026-12-16

## Current phase

**Milestone 6 (Razorpay payment, webhook and order confirmation, test mode): done.** Next: Milestone 7 (QR tickets and email).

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
- Milestone 4: public catalogue API (listing with filters, search and cursor pages; event page by slug with owner preview of drafts), the Discover page, the marquee event page with ticket stubs and the 4-ticket limit, login-and-return booking, a checkout placeholder, and `make seed` demo data (D-030 to D-033).

## Next steps (in order)

1. Milestone 7: QR tickets + email. Issue tickets when an order becomes paid (`apply_payment` → paid), signed QR codes, the order confirmation email and the refund email (TODO in `payments/service.refund`), plus email verification and password reset (D-024).
2. Milestone 8: check-in scanner PWA.

## Milestones (draft, to be rewritten for B1)

1. Setup (WSL2, Docker Compose, FastAPI + React skeletons, linting, Git repo): **done 2026-12-15**
2. Auth + roles: **done 2026-12-16**
3. Events + ticket tiers (organiser side): **done 2026-12-16**
4. Public event pages: **done 2026-12-16**
5. Checkout + inventory holds: **done 2026-12-16**
6. Razorpay payment + webhook + order confirmation: **done 2026-12-16**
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
- Later improvement: social preview tags (Open Graph) for event pages need server rendering (D-031).
- Cloud storage for covers (S3-compatible) is still to do, at deployment (Milestone 10).
- Deployment note for Milestone 10: behind the Vercel proxy, run uvicorn with `--proxy-headers --forwarded-allow-ips=...` so rate limits see the real client IP, and set `APP_ENV=production` (Secure cookie).
- Existing local `.env` files need the new lines from `.env.example`: ports (`FRONTEND_PORT`, `API_PORT`, `CORS_ORIGINS=http://localhost:5180`) auth (`FRONTEND_URL`, `SESSION_COOKIE_SECURE`, `GOOGLE_*`) storage (`STORAGE_BACKEND`) and, optionally, holds (`HOLD_MINUTES`, default 10) and Razorpay test keys (`RAZORPAY_KEY_ID`, `RAZORPAY_KEY_SECRET`, `RAZORPAY_WEBHOOK_SECRET`).
- For the planning chat to review: D-046 (Milestone 6 builder choices, including the payments module refining D-004).
- **Try one real test payment:** create Razorpay test keys (README "Razorpay test mode"), add `RAZORPAY_KEY_ID` and `RAZORPAY_KEY_SECRET` to `.env` on each machine, keep `make worker` running, and pay a hold with a test card or `success@razorpay`. Only mocked Razorpay calls are tested so far.
- Optional: a webhook through a tunnel (cloudflared) with `RAZORPAY_WEBHOOK_SECRET`. Not needed in development: the reconcile cron confirms payments within about 2 minutes, and verify usually does it at once.
- Later (Milestone 9): when refunding a paid order, keep D-046's edge in mind: a late payment's promo use isn't counted if the code was fully used by then.
- Run the worker (`make worker`) in development too: it keeps hold counts tidy, confirms payments whose webhook didn't arrive, and sends refunds.

## Blockers

None.
