# Pravesh: architecture (current)

This file describes the architecture **as it is now**. The reasons behind it live in `docs/DECISIONS.md`.
Status: **Milestone 6** (accounts and roles; organiser events, tiers, promo codes and covers; public catalogue, event page and demo seed; checkout with seat holds; Razorpay payments in test mode). Last updated 2026-12-16.

## Tech stack

| Layer | Choice |
|---|---|
| Frontend | React + Vite + TypeScript, Tailwind CSS + shadcn/ui, TanStack Query |
| Scanner | PWA inside the React app, with a camera QR-scanner library |
| Backend API | Python, FastAPI |
| Database access | SQLAlchemy 2.0 + Alembic migrations |
| Validation | Pydantic (backend), TypeScript types generated from the OpenAPI spec (frontend) |
| Auth | Server-side sessions in Postgres, httpOnly cookie (D-020), argon2id passwords (pwdlib), Google OpenID Connect (Authlib + joserfc), roles buyer/organiser/admin (D-021) |
| Background jobs | ARQ worker (Redis-based) |
| Database | PostgreSQL (source of truth for inventory, holds and orders; row locks prevent overselling) |
| Queue / rate limiting | Redis (ARQ job queue, rate limiting; later a "fast gate" counter in front of checkout, D-014) |
| Payments | Razorpay Orders API + Standard Checkout + webhooks + Refunds API, test mode only, called with async httpx (D-045) |
| Email | Resend + Jinja2 templates |
| QR tokens | PyJWT-signed payloads |
| Testing | pytest (backend), Vitest (frontend), Playwright (end-to-end), k6 (load) |
| CI | GitHub Actions |
| Local dev | Docker Compose (Postgres, Redis); code lives inside WSL2, not OneDrive |
| Deployment | Vercel (frontend), Oracle Cloud free tier or a small VPS (API + worker in Docker), Neon (Postgres), Upstash (Redis) |

## Shape of the system

```
React app (buyer pages, organiser dashboard, scanner PWA)
        │  REST / JSON
        ▼
FastAPI API (modular monolith) ───► ARQ worker (same codebase)
        │                                  │
        ├──────── PostgreSQL ◄─────────────┤
        │         (inventory, holds, orders)
        └──────── Redis ◄──────────────────┘
                  (job queue, rate limits)
External: Razorpay (payments, webhooks, refunds), Resend (email)
```

## Backend modules (modular monolith)

One FastAPI app split into modules. Modules call each other only through public service functions, never through each other's tables, so any module could become its own service later.

| Module | Owns |
|---|---|
| `identity` | Users, sessions, roles, Google sign-in, staff invites |
| `events` | Events, ticket tiers, promo codes, publishing |
| `booking` | Holds (= pending orders), orders, promo usage, and the settlement functions payments uses (seat reservation and order changes share one transaction) |
| `payments` | Razorpay orders, payments, the webhook, verification, reconciliation and refunds (D-041 to D-046) |
| `tickets` | Ticket issuing, signed QR codes, check-in |
| `notify` | Emails (sent from the worker) |

## Identity module (Milestone 2)

Everything lives in `backend/app/modules/identity/` (`models`, `schemas`, `service`, `router`, `dependencies`, `google`, `security`, `cli`, `jobs`). Other modules use only its public dependencies: `CurrentUser` / `current_user` (401), `OptionalUser` / `optional_user` (the user or None; for public pages that show a little more to some people) and `require_role(...)` (403), imported from `app.modules.identity`.

Tables (D-019 conventions: UUIDv7 keys, timestamptz in UTC):
- `users`: email (unique, lower-case, CHECK), `password_hash` (null for Google-only users), name, role (`buyer`/`organiser`/`admin`, varchar + CHECK), `organiser_name`, `email_verified_at`, `is_active`, timestamps.
- `oauth_accounts`: user_id (FK, cascade), provider, `provider_account_id`; unique (provider, provider_account_id).
- `sessions`: user_id (FK, cascade), `token_hash` (SHA-256, unique), `expires_at` (14 days), `last_seen_at`, `user_agent`, `ip`.

Endpoints: `POST /api/auth/register`, `POST /api/auth/login`, `POST /api/auth/logout`, `GET /api/auth/me`, `GET /api/auth/providers`, `GET /api/auth/google/login`, `GET /api/auth/google/callback`, `POST /api/me/organiser`.

- **Login flow:** check the Redis failure counter for (email, IP) (5 per 15 minutes, D-022), then verify the argon2id hash (always run, even for unknown emails, so timing reveals nothing). On success insert a `sessions` row with the token's hash and set the `pravesh_session` cookie (httpOnly, SameSite=Lax, Secure outside development). Each request: hash the cookie, look up an unexpired session of an active user, and touch `last_seen_at` at most hourly. Logout deletes the row. An ARQ cron job deletes expired sessions daily (03:00 UTC).
- **CSRF:** `OriginCheckMiddleware` (`app/core/origin_check.py`) rejects any non-GET/HEAD/OPTIONS request whose `Origin` is missing or not in `CORS_ORIGINS`. The Razorpay webhook (`/api/payments/webhook`) is exempt by path; it is checked by its signature.
- **Google flow (D-023):** `/google/login` stores {nonce, PKCE verifier} in Redis under a random state (10 minutes) and sets the same state in a short cookie, then redirects to Google. `/google/callback` requires query state = cookie state and deletes it from Redis (single use), exchanges the code with the verifier, verifies the ID token (signature from Google's JWKS, issuer, audience, expiry, nonce), then finds the linked user, links an existing user only if the email is verified, or creates a new one. Success sets the session cookie and redirects to `FRONTEND_URL/account`; failure redirects to `/login?error=google&reason=...`.
- **Admins:** only via `make create-admin EMAIL=...` (creates, or promotes an existing user).
- **Frontend:** `useAuth()` reads `GET /api/auth/me` through TanStack Query (null when 401); `RequireAuth` and `RequireRole` route wrappers redirect to `/login` (remembering where to return) or show a "this page is for organisers" message. Pages: `/login`, `/register`, `/account`, `/health` (the buyer and organiser pages are listed under the events module).

## Events module (Milestone 3)

Everything lives in `backend/app/modules/events/` (`models`, `schemas`, `service`, `router`, `public`, `public_router`, `images`, `timeutil`). It uses only identity's public dependencies (`require_role(ORGANISER, ADMIN)`, `OptionalUser`, the `User` type) and never queries identity's tables.

Tables (D-026, D-027; money in paise, times in UTC):
- `events`: organiser_id (FK users, RESTRICT), slug (unique), title, description, category (varchar + CHECK), venue_name, venue_address, city, timezone, starts_at, ends_at (CHECK ends > starts), capacity (CHECK 1–100,000), cover_image_key, status (draft/published/cancelled + CHECK), published_at, cancelled_at, timestamps. Indexes on organiser_id, status, starts_at.
- `ticket_tiers`: event_id (FK, cascade, indexed), name, description, price_paise (CHECK ≥ 100), quantity (CHECK ≥ 1), sale_starts_at / sale_ends_at (CHECK order), sort_order, **reserved_count** and **sold_count** (D-035; CHECK 0 ≤ sold ≤ reserved ≤ quantity), timestamps.
- `promo_codes`: event_id (FK, cascade), code (CHECK `^[A-Z0-9-]{3,20}$`), kind + value (CHECK percent 1–100 or flat ≥ 100 paise), max_uses, valid_from / valid_until, is_active, **used_count** (D-037; CHECK 0 ≤ used ≤ max_uses), timestamps; unique (event_id, code).

Organiser API, all under `/api/organiser/events` and returning the full event after every change: list (`?all=true` for admins), create draft, get, `PATCH`, delete draft, `/publish`, `/cancel`, `/cover` (`POST` multipart, `DELETE`), `/tiers` (`POST`, `PATCH /{id}`, `DELETE /{id}`, `PUT /order`), `/promo-codes` (`POST`, `PATCH /{id}`, `POST /{id}/deactivate`).

- **Ownership (D-028):** `service.get_event` returns 404 for anyone else's event (organisers can't probe IDs); admins read everything and get 403 on writes to others' events. Writes lock the event row (`SELECT … FOR UPDATE`), so two tier edits at once can't push the total past capacity.
- **Times (D-026):** requests carry `*_local` wall-clock times in the event's time zone; `timeutil.to_utc` stores UTC. Responses return the UTC instant, the local time and the zone.
- **Rules:** the sum of tier quantities ≤ capacity, a tier's sale window ends by the event start, and the publish checklist (venue, city, future start, ≥ 1 tier). The slug follows the title while it's a draft and is fixed once published.
- **Cover images (D-028b):** `images.process_cover` lets Pillow detect the real format (JPEG/PNG/WebP only), refuses decompression bombs, applies EXIF rotation, re-encodes to WebP (max 1600px wide) from pixels only (no metadata), and the key is `covers/<event id>/<random>.webp`. Files are saved via the `Storage` interface (`app/core/storage.py`): `LocalStorage` writes under `media/` and the API serves `/media` (proxied by Vite in development). A cloud storage class comes at deployment.
- **Inventory guardrails (D-038):** a tier's quantity can't go below its `reserved_count` (422 on `quantity`), a tier with reserved seats can't be deleted (409), and a promo's `max_uses` can't go below its `used_count`. Cancelling an event releases its pending holds in the same transaction (through the cancel hook below). The organiser API shows `reserved_count`, `sold_count` and `used_count`.
- **Public inventory functions (for booking):** `events/inventory.py` is the only way another module touches tiers and promo codes. Everything runs in the caller's transaction:
  - `checkout_event`: the event and its tiers as checkout sees them.
  - `lock_for_booking`: share-locks the event row.
  - `reserve_seats` and `reserve_promo_use`: each is one conditional `UPDATE … RETURNING` and returns nothing when there isn't enough.
  - `release_seats` and `release_promo_uses`: always applied in id order.
  - `remaining_seats`, `find_promo` and `event_briefs`.
  - `events/hooks.py` holds the cancel hook: booking registers `release_event_holds`, and `cancel_event` runs it before committing. That way events never imports booking.
- **Errors:** services raise `NotFoundError` / `ForbiddenError` / `ConflictError` / `RuleError` / `FieldError` (`app/core/errors.py`), mapped to 404/403/409/422 in one place.
- **Frontend:** `/organiser` (dense events table), `/organiser/events/new`, `/organiser/events/:id` (details form, cover upload, tiers with a live capacity check and reordering, promo codes, a publish checklist, and Publish / Cancel / Delete with confirmation), all behind `RequireRole(organiser, admin)`. Prices are typed in rupees and sent as paise (`lib/money.ts`).

### Public catalogue (Milestone 4, D-031)

No login needed; `public.py` holds the queries, `public_router.py` the endpoints under `/api/events`:
- `GET /api/events`: published events that haven't ended, soonest first. Filters: `city` (ignores case), `category`, `from`/`to` (the event's own local date), and `q` (title or venue, literal text). Keyset pagination on (starts_at, id), 20 per page, with `next_cursor`. Each card carries `price_from_paise` (the lowest price on sale now) and `sale_opens_at`.
- `GET /api/events/filters`: cities and categories with upcoming events (the filter chips).
- `GET /api/events/{slug}`: a published or cancelled event with its tiers in order. A draft is shown only to its owner or an admin (`is_preview`); anyone else gets 404.
- Each tier has a computed `sale_state`: `on_sale`, `not_started`, `ended` or `sold_out` (all seats held or sold). A sale with no end closes when the event starts; nothing is on sale for a cancelled event. Tiers also carry `remaining` (quantity − reserved_count) and `low_stock` (10 or fewer, or 10% or less, left: "Only N left"). `price_from_paise` skips sold-out tiers. The frontend treats unknown states as unavailable.
- Public responses never include promo codes, organiser details, tier quantities, capacity or the event id (`remaining` is shown by design, D-035). A test checks this.

**Demo data (D-032, D-033):** `make seed` runs `app/seed.py`, which creates or refreshes the demo organiser (`demo-organiser@example.com`, with a new password printed on each run) and seven `demo-…` events: five published, one draft and one cancelled. It refuses to run with `APP_ENV=production`.

### Buyer pages (Milestone 4)

- `/`: Discover. Search, filter chips (city, category, date presets) and poster cards with the date stub and "From ₹X". Filters live in the URL. Infinite query with "Show more events".
- `/e/:slug`: the event page (the DESIGN.md reference screen):
  - The marquee hero: bulbs that twinkle and stop for reduced motion, spotlights or a darkened cover, the curtain, back and share buttons.
  - The date stub, title and time, the venue linked to Google Maps, and the description.
  - Ticket stubs, plus the checkout bar on mobile or a sticky side panel at ≥1024px.
  - Selection is client-side (`lib/selection.ts`, at most 4 tickets, never more than `remaining`). "Book N tickets" goes to `/login` (returning with the selection in `?t=<tier>:<n>`) or to `/checkout`. Stubs show "Sold out" and "Only N left"; the CTA carries the 10-minute hold note.
  - Cancelled events, ended events and draft previews each show their own banner.
- `/checkout` (login required, Milestone 5). It has two views:
  - **Selection** (`?event=&t=`): the server quote, a promo field (it calls the quote endpoint), and "Reserve tickets", which sends a stored Idempotency-Key (`lib/checkout.ts`; kept per selection in sessionStorage until a hold succeeds). Sold-out and limit errors appear next to the right tier.
  - **Hold** (`?order=<id>`): a countdown worked out by the server's clock (`server_now` gives the device offset). It shows mm:ss and turns orange in the last 2 minutes. Below it: the locked totals, "Pay ₹X" and "Cancel and release seats". At 00:00 the page asks the server again until the order says expired, then offers "Try again".
  - **Pay** (Milestone 6): `POST /api/orders/{id}/pay`, then `checkout.js` is loaded once (`lib/razorpay.ts`) and Checkout opens with the server's options (Marquee Gold theme, timeout = hold seconds left). On success the page sends Checkout's three fields to `/api/payments/verify` and asks for the order every 2 seconds (up to 60 seconds, then "Still confirming" with "Check again"). Closing Checkout or a failed payment keeps the hold and lets the buyer pay again. If the hold ends during payment, the page explains that money taken is confirmed or refunded automatically. Missing server keys show "Payments aren't set up yet".
  - **Paid:** the "You're in!" confirmation (the one celebratory entrance, DESIGN.md Motion), the order summary and "Your tickets will appear here soon". `refund_pending` and `refunded` orders explain the refund.
- `/account` lists "Your orders" (newest first); paid and refunded orders link to their order page.
- A `*` route shows a not-found page. Every page sets `document.title`. Social preview tags need server rendering, so they come later.

## Booking module (Milestone 5)

Everything lives in `backend/app/modules/booking/` (`models`, `schemas`, `service`, `router`, `jobs`). It reads events only through `app.modules.events.inventory` and users only through `CurrentUser`.

Tables (D-036):
- `orders`: user_id (FK users, RESTRICT), event_id (FK events, RESTRICT), status (`pending_payment`/`paid`/`expired`/`cancelled`/`refunded`, varchar + CHECK), hold_expires_at, subtotal/discount/total_paise (CHECK total = subtotal − discount), promo_code_id (FK, SET NULL), promo_code (a copy for display), currency, idempotency_key, request_hash, razorpay_order_id, paid_at, cancelled_at, and timestamps. Indexes and keys:
  - a **partial unique index on (user_id, event_id) WHERE status = 'pending_payment'**, which gives one active hold per buyer per event;
  - **unique (user_id, idempotency_key)**;
  - a partial index on hold_expires_at for pending orders.
- `order_items`: order_id (FK, cascade), tier_id (FK, SET NULL), quantity (CHECK 1–4), and copies of unit_price_paise and tier_name taken at hold time.

Endpoints (login required; the Origin check covers the POSTs):
- `POST /api/checkout/quote`: the price with or without a promo code; nothing is reserved.
- `POST /api/checkout/holds`: needs an `Idempotency-Key` header. Answers 201 for a new hold. The same key with the same body answers 200 with the same order; the same key with a different body answers 409.
- `GET /api/orders/{id}`: the buyer's own orders only (others get 404). An expired hold is released when read.
- `POST /api/orders/{id}/cancel`: releases the seats; safe to repeat.
- `GET /api/me/orders`: newest first.

Errors: sold out is 409 with `detail[].loc = ["body","items",<tier id>]` ("Only 1 left for General." or "General is sold out."). Limits and promo problems are 422 on `items` or `promo_code`. A second hold is 409 with `order_id`.

Settings: `HOLD_MINUTES` (default 10).

Statuses: `pending_payment` (the hold), `paid`, `expired`, `cancelled`, `refund_pending` (a late payment whose seats were gone; D-044), `refunded`.

**Settlement functions (for payments, `booking/settlement.py`):** `lock_own_order`, `find_by_razorpay_order`, `lock_for_settlement` (event share lock, then the order row), `mark_paid` (reserved seats become sold), `retake_and_mark_paid` (late payment: all tiers or none, in a savepoint), `mark_refund_pending`, `mark_refunded` and `reconcile_candidates`. They run in the caller's transaction and keep the lock order.

## Payments module (Milestone 6)

Everything lives in `backend/app/modules/payments/` (`models`, `schemas`, `razorpay`, `service`, `router`, `jobs`). It uses booking only through `booking.settlement`, and events only through `events.inventory`.

Tables (D-042):
- `payments`: order_id (FK orders, RESTRICT), razorpay_payment_id (unique), razorpay_order_id, amount_paise, currency, status (`created`/`authorized`/`captured`/`failed`/`refunded`, varchar + CHECK), method, error_code, error_description, review_note (a wrong amount or currency), refund_requested_at, refund_id, refunded_at, timestamps.
- `webhook_events`: event_id (primary key, from `x-razorpay-event-id`), event_type, received_at, processed_at.
- `orders` gains a partial unique index on razorpay_order_id.

`razorpay.py` is the only code that talks to Razorpay: async httpx with Basic auth and a 10-second timeout. It has `create_order`, `fetch_payment`, `fetch_order_payments`, `refund_in_full` (with `X-Refund-Idempotency`) and the two HMAC-SHA256 checks (the webhook body, and Checkout's `order_id|payment_id`), compared in constant time. It never logs secrets. Tests replace Razorpay's HTTP API with respx.

Endpoints:
- `POST /api/orders/{id}/pay` (login): Checkout options. It creates the Razorpay order once (receipt = our order id) and reuses it after that. It returns 409 for expired holds or under 30 seconds left, and 502 if Razorpay fails.
- `POST /api/payments/verify` (login): checks the Checkout signature against our stored Razorpay order id, then fetches the payment from Razorpay. Answers `paid` or `processing`.
- `POST /api/payments/webhook` (no session, no Origin check): checks the signature on the raw bytes, dedupes on the event id inside the processing transaction, and answers 200 (also for duplicates and unknown orders).

Settings: `RAZORPAY_KEY_ID`, `RAZORPAY_KEY_SECRET` and `RAZORPAY_WEBHOOK_SECRET`. Any key that isn't `rzp_test_` stops the app from starting. Missing keys give 503 with `code: payments_not_configured`.

Worker: `reconcile_payments` runs every 2 minutes, and `refund_payment` is queued with job id `refund:<payment id>`.

## Key flows

- **Hold (D-014, D-016, D-035, D-036; `booking/service.create_hold`):**
  1. A repeat idempotency key returns its order (or 409 if the body differs). Then the request is checked: the event is published and hasn't started, each tier belongs to it and is on sale, at most 4 tickets, each tier once.
  2. Expired holds for this event are released in their own short committed transaction (`FOR UPDATE SKIP LOCKED`), so a late cron never makes seats look sold out.
  3. **One transaction**, with no network calls:
     - share-lock the event row;
     - insert the order (the database's unique indexes reject a second hold or a reused key);
     - for each tier in id order, `UPDATE ticket_tiers SET reserved_count = reserved_count + q WHERE id = … AND reserved_count + q <= quantity RETURNING name, price`. No row back means sold out, and everything rolls back;
     - take a promo use with the same kind of conditional update;
     - price the order from the values those updates returned;
     - commit.

     A row update waits for any other transaction updating that row and then re-checks the condition, so two buyers can never both take the last seat. The CHECK `reserved_count <= quantity` is a second guard.
  4. Pricing (D-037): subtotal = Σ quantity × price. A percent discount rounds down to whole paise. The total never goes below ₹1 per ticket. Prices sent by the frontend are ignored.
  5. **After** the commit, "Pay" creates the Razorpay order (D-043). The buyer pays in Razorpay Checkout and the frontend **polls the order status**; it never marks an order paid itself.
- **Payment confirmation (D-041; `payments/service.apply_payment`):** three server-verified ways in (the webhook, `verify` after Checkout, and the 2-minute reconcile cron) all call one function:
  1. Find our order by Razorpay order id.
  2. Share-lock the event, then lock the order row. Every confirmer of one order waits here, so each payment is decided exactly once.
  3. Record or update the payment row. Its status only moves forward; once captured it stays captured.
  4. Not captured: stop here (`payment.failed` is just recorded). Already seen as captured: nothing to do.
  5. Wrong amount or currency: record a `review_note`, log an error, and don't confirm.
  6. A pending hold becomes `paid`: `paid_at` is set, `sold_count += q` per tier (reserved already counts them), and the promo use is kept.
  7. An order that expired or was cancelled goes to the late-payment flow below. An order that is already paid means this is an extra payment: refund it.

  Refunds are queued **after** the commit. Ticket creation and email follow in Milestone 7.
- **Late payments (D-015, D-044):** if the event is still published, the seats are taken again with the same conditional updates as a hold, all tiers or none (savepoint), and the order becomes paid. Otherwise the order becomes `refund_pending`, and the `refund_payment` job refunds in full (Razorpay's idempotency header makes a retry safe) and marks the payment and the order `refunded`. The cron re-queues refunds whose job was lost. The refund email is a TODO for Milestone 7.
- **Releasing seats (D-035):** the counters change only through conditional updates, so an expired hold keeps its seats until it is released. Releases happen in four places:
  - the ARQ cron `release_expired_holds`, every 30 seconds;
  - inline before reserving (for that event);
  - when an order is read or listed;
  - on cancel, and when an event is cancelled.

  Every path locks pending orders `FOR UPDATE`, re-checks `status = 'pending_payment'`, adds up the seats per tier, applies the decrements in tier id order (and then the promo uses), and marks the orders `expired` or `cancelled`. A hold is therefore released exactly once, even when the cron and a checkout race.
- **States:** a pending order is the hold (D-036). Order: `pending_payment` (held), `paid`, `expired`, `cancelled`, `refund_pending`, `refunded`. Payment: `created`, `authorized`, `captured`, `failed`, `refunded`.
- **Later fast gate (Milestone 10):** an atomic per-tier counter in Redis rejects sold-out requests before they reach Postgres. Postgres stays the source of truth; before/after measured with k6.
- **Check-in:** scan the QR, verify the signature, then a single locked update marks the ticket as used, so a duplicate scan is rejected.

## Repository layout

```
backend/            uv project (Python 3.14)
  app/main.py       FastAPI app factory, CORS, lifespan (closes DB pool and Redis)
  app/core/         config.py (pydantic-settings, reads repo-root .env), db.py (async engine, Base with naming convention),
                    redis.py, ratelimit.py (Redis fixed window), origin_check.py (CSRF middleware),
                    errors.py (domain errors -> HTTP), storage.py (Storage interface, LocalStorage)
  app/api/health.py GET /api/health: SELECT 1 + Redis PING, 503 if either fails
  app/modules/      identity (Milestone 2), events (Milestones 3-4), booking (Milestone 5), payments (Milestone 6); tickets, notify (empty for now)
  app/seed.py       `make seed` demo data (development only; composes identity and events)
  app/worker.py     ARQ WorkerSettings (noop example job, daily expired-session cleanup, hold release every 30s,
                    payment reconcile every 2 minutes, refund jobs)
  migrations/       Alembic (async), URL taken from settings
  tests/            pytest + pytest-asyncio + httpx against real Postgres/Redis, using a separate `<db>_test`
                    database and Redis DB 15 (conftest.py creates and migrates it)
frontend/           React 19 + Vite 8 + TypeScript 6, Tailwind 4, shadcn/ui, TanStack Query, React Router 8
  src/index.css     D-013 theme tokens (CSS variables mapped to Tailwind and shadcn)
  vite.config.ts    dev server on FRONTEND_PORT, proxy /api -> localhost:API_PORT (both read from the repo-root .env), Vitest config
docker-compose.yml  Postgres 19 + Redis 8 only; the apps run natively
media/              uploaded files in development (git-ignored; LocalStorage, served at /media)
```

Local ports (defaults, all set in `.env`): API 8000 (`API_PORT`), web 5180 (`FRONTEND_PORT`), Postgres 5432, Redis 6379 (all bound to localhost).

## To be designed next

QR tickets and email (Milestone 7): issue tickets when an order becomes paid, signed QR codes, the confirmation and refund emails (the refund TODO in `payments/service.refund`), plus email verification and password reset (D-024).
