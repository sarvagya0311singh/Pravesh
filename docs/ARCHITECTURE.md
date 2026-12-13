# Pravesh: architecture (current)

This file describes the architecture **as it is now**. The reasons behind it live in `docs/DECISIONS.md`.
Status: **planned** (no code yet). Last updated 2026-12-12.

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
| Database | PostgreSQL (source of truth; row locks prevent overselling) |
| Cache / holds / queue | Redis |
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
        └──────── Redis (holds, queue) ◄───┘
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

- **Checkout:** create a hold for about 10 minutes, then a Razorpay order, then the buyer pays in Razorpay Checkout.
- **Payment confirmation:** Razorpay webhook, then verify the signature, then confirm the order exactly once (idempotent), then queue ticket creation and the email.
- **Hold expiry:** expired holds stop counting automatically (expiry time checked in queries and/or a Redis TTL). The worker cleans them up.
- **Check-in:** scan the QR, verify the signature, then a single locked update marks the ticket as used, so a duplicate scan is rejected.

## To be designed next

Database schema, folder structure, API outline, detailed checkout and hold design.
