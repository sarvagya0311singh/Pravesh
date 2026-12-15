# Pravesh: architecture (current)

This file describes the architecture **as it is now**. The reasons behind it live in `docs/DECISIONS.md`.
Status: **Milestone 2** (accounts, sessions, roles, Google sign-in). Last updated 2026-12-16.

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
| Payments | Razorpay Orders API + Checkout + webhooks + refunds, test mode only |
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
| `booking` | Holds, orders, payments, Razorpay webhooks, refunds (kept together so seat reservation and order creation share one transaction) |
| `tickets` | Ticket issuing, signed QR codes, check-in |
| `notify` | Emails (sent from the worker) |

## Identity module (Milestone 2)

Everything lives in `backend/app/modules/identity/` (`models`, `schemas`, `service`, `router`, `dependencies`, `google`, `security`, `cli`, `jobs`). Other modules use only its public dependencies: `CurrentUser` / `current_user` (401) and `require_role(...)` (403), imported from `app.modules.identity`.

Tables (D-019 conventions: UUIDv7 keys, timestamptz in UTC):
- `users`: email (unique, lower-case, CHECK), `password_hash` (null for Google-only users), name, role (`buyer`/`organiser`/`admin`, varchar + CHECK), `organiser_name`, `email_verified_at`, `is_active`, timestamps.
- `oauth_accounts`: user_id (FK, cascade), provider, `provider_account_id`; unique (provider, provider_account_id).
- `sessions`: user_id (FK, cascade), `token_hash` (SHA-256, unique), `expires_at` (14 days), `last_seen_at`, `user_agent`, `ip`.

Endpoints: `POST /api/auth/register`, `POST /api/auth/login`, `POST /api/auth/logout`, `GET /api/auth/me`, `GET /api/auth/providers`, `GET /api/auth/google/login`, `GET /api/auth/google/callback`, `POST /api/me/organiser`.

- **Login flow:** check the Redis failure counter for (email, IP) (5 per 15 minutes, D-022), then verify the argon2id hash (always run, even for unknown emails, so timing reveals nothing). On success insert a `sessions` row with the token's hash and set the `pravesh_session` cookie (httpOnly, SameSite=Lax, Secure outside development). Each request: hash the cookie, look up an unexpired session of an active user, and touch `last_seen_at` at most hourly. Logout deletes the row. An ARQ cron job deletes expired sessions daily (03:00 UTC).
- **CSRF:** `OriginCheckMiddleware` (`app/core/origin_check.py`) rejects any non-GET/HEAD/OPTIONS request whose `Origin` is missing or not in `CORS_ORIGINS`. Server-to-server endpoints (the Razorpay webhook) will be exempted by path.
- **Google flow (D-023):** `/google/login` stores {nonce, PKCE verifier} in Redis under a random state (10 minutes) and sets the same state in a short cookie, then redirects to Google. `/google/callback` requires query state = cookie state and deletes it from Redis (single use), exchanges the code with the verifier, verifies the ID token (signature from Google's JWKS, issuer, audience, expiry, nonce), then finds the linked user, links an existing user only if the email is verified, or creates a new one. Success sets the session cookie and redirects to `FRONTEND_URL/account`; failure redirects to `/login?error=google&reason=...`.
- **Admins:** only via `make create-admin EMAIL=...` (creates, or promotes an existing user).
- **Frontend:** `useAuth()` reads `GET /api/auth/me` through TanStack Query (null when 401); `RequireAuth` and `RequireRole` route wrappers redirect to `/login` (remembering where to return) or show a "this page is for organisers" message. Pages: `/`, `/login`, `/register`, `/account`, `/organiser` (placeholder), `/health`.

## Key flows

- **Checkout (D-014, D-016):**
  1. The frontend sends checkout with an **idempotency key**, so a double click or retry never creates two orders.
  2. The server calculates the price itself (tier price, quantity, promo code); prices sent by the frontend are ignored.
  3. One short Postgres transaction: lock the ticket tier row, check availability (sold + active, unexpired holds), check the limits (max 4 tickets per order, one active hold per buyer per event), then insert the hold (with `expires_at`, about 10 minutes) and the order (`pending_payment`). No network calls inside this transaction.
  4. **After** the transaction commits, create the Razorpay order and return it to the frontend.
  5. The buyer pays in Razorpay Checkout. The frontend then **polls the order status**; it never marks the order paid itself.
- **Payment confirmation (D-005):** Razorpay webhook, then verify the signature, then confirm the order exactly once (idempotent: the same event twice changes nothing), convert the hold, then queue ticket creation and the email.
- **Late payments (D-015):** if the payment arrives after the hold expired, honour it when seats are still free; otherwise refund automatically and email the buyer.
- **Hold expiry:** expired holds stop counting automatically (every availability query checks `expires_at`). The worker marks them `expired` later as cleanup.
- **States:**
  - Order: `pending_payment`, `paid`, `expired`, `cancelled`, `refunded`.
  - Hold: `active`, `converted`, `expired`, `released`.
- **Later fast gate (Milestone 10):** an atomic per-tier counter in Redis rejects sold-out requests before they reach Postgres. Postgres stays the source of truth; before/after measured with k6.
- **Check-in:** scan the QR, verify the signature, then a single locked update marks the ticket as used, so a duplicate scan is rejected.

## Repository layout

```
backend/            uv project (Python 3.14)
  app/main.py       FastAPI app factory, CORS, lifespan (closes DB pool and Redis)
  app/core/         config.py (pydantic-settings, reads repo-root .env), db.py (async engine, Base with naming convention),
                    redis.py, ratelimit.py (Redis fixed window), origin_check.py (CSRF middleware)
  app/api/health.py GET /api/health: SELECT 1 + Redis PING, 503 if either fails
  app/modules/      identity (Milestone 2); events, booking, tickets, notify (empty packages for now)
  app/worker.py     ARQ WorkerSettings (noop example job, daily expired-session cleanup cron)
  migrations/       Alembic (async), URL taken from settings
  tests/            pytest + pytest-asyncio + httpx against real Postgres/Redis, using a separate `<db>_test`
                    database and Redis DB 15 (conftest.py creates and migrates it)
frontend/           React 19 + Vite 8 + TypeScript 6, Tailwind 4, shadcn/ui, TanStack Query, React Router 8
  src/index.css     D-013 theme tokens (CSS variables mapped to Tailwind and shadcn)
  vite.config.ts    dev server on FRONTEND_PORT, proxy /api -> localhost:API_PORT (both read from the repo-root .env), Vitest config
docker-compose.yml  Postgres 19 + Redis 8 only; the apps run natively
```

Local ports (defaults, all set in `.env`): API 8000 (`API_PORT`), web 5180 (`FRONTEND_PORT`), Postgres 5432, Redis 6379 (all bound to localhost).

## To be designed next

Events and ticket tiers schema (Milestone 3), detailed checkout and hold design.
