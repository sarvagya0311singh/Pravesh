# Pravesh: architecture (current)

This file describes the architecture **as it is now**. The reasons behind it live in `docs/DECISIONS.md`.
Status: **planned** (no code yet). Last updated 2026-12-14.

## Tech stack

| Layer | Choice |
|---|---|
| Frontend | React + Vite + TypeScript, Tailwind CSS + shadcn/ui, TanStack Query |
| Scanner | PWA inside the React app, with a camera QR-scanner library |
| Backend API | Python, FastAPI |
| Database access | SQLAlchemy 2.0 + Alembic migrations |
| Validation | Pydantic (backend), TypeScript types generated from the OpenAPI spec (frontend) |
| Auth | Own JWT/session auth + Google OAuth (Authlib), role-based access |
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

## To be designed next

Database schema, folder structure, API outline, detailed checkout and hold design.
