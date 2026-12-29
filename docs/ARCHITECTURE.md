# Pravesh: architecture (current)

This file describes the architecture **as it is now**. The reasons behind it live in `docs/DECISIONS.md`.
Status: **Milestone 13** (server errors at once, one load-error pattern, organiser and admin lists as cards on phones; before that: demo mode, accessibility checks in the e2e tests, layout fixes, screenshots and the share preview; before that: event change and reminder emails, account settings, ticket resend and calendar files, error screens and lazy-loaded pages; before that: the Redis fast gate, hardening, load and end-to-end tests, production setup; before that: accounts and roles; organiser events, tiers, promo codes and covers; public catalogue, event page and demo seed; checkout with seat holds; Razorpay payments in test mode; QR tickets, the email outbox, email verification and password reset; check-in staff and the scanner PWA; the organiser dashboard, attendees and CSV export, organiser refunds, refunds on cancel, and a minimal admin). Last updated 2026-12-23.

## Tech stack

| Layer | Choice |
|---|---|
| Frontend | React + Vite + TypeScript, Tailwind CSS + shadcn/ui, TanStack Query |
| Scanner | PWA inside the React app (`vite-plugin-pwa`): the browser's BarcodeDetector, or the `barcode-detector` ponyfill (ZXing WebAssembly) where there is none (D-056, D-057) |
| Backend API | Python, FastAPI |
| Database access | SQLAlchemy 2.0 + Alembic migrations |
| Validation | Pydantic (backend), TypeScript types generated from the OpenAPI spec (frontend) |
| Auth | Server-side sessions in Postgres, httpOnly cookie (D-020), argon2id passwords (pwdlib), Google OpenID Connect (Authlib + joserfc), roles buyer/organiser/admin (D-021) |
| Background jobs | ARQ worker (Redis-based) |
| Database | PostgreSQL (source of truth for inventory, holds and orders; row locks prevent overselling) |
| Queue / rate limiting | Redis (ARQ job queue, rate limiting, and the fast gate counters in front of seat reservation, D-067) |
| Payments | Razorpay Orders API + Standard Checkout + webhooks + Refunds API, test mode only, called with async httpx (D-045) |
| Email | An outbox table sent by the ARQ worker through Resend (httpx), or written to `outbox/` files in development; Jinja2 templates; QR PNGs with segno (D-050) |
| QR tokens | Ed25519 signatures (`cryptography`), `PV1.` + base64url (D-049); drawn in the browser with `uqr` |
| Testing | pytest (backend), Vitest (frontend), Playwright end to end (`e2e/`, D-069), k6 load test (`loadtest/`, D-068) |
| CI | GitHub Actions: backend, frontend and end-to-end jobs, pip-audit and npm audit; Dependabot weekly (D-070) |
| Local dev | Docker Compose (Postgres, Redis); code lives inside WSL2, not OneDrive |
| Deployment | Free plans (D-084, D-085, `docs/DEPLOY.md`): frontend on Vercel Hobby with `/api` and `/media` rewrites; API with the ARQ worker inside it as one free Render web service (Docker, Singapore); Redis on Render Key Value free; Postgres 19 on Neon free (Singapore); covers in Postgres. The single-server Docker Compose stack (D-066) stays as the "own server" option |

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
                  (job queue, rate limits, fast gate)
External: Razorpay (payments, webhooks, refunds), Resend (email)
```

### Production: free plans (D-084, D-085)

```
Browser ──► Vercel (static build; /api/*, /media/* proxied, covers cached by Vercel's CDN)
              └──► Render web service "pravesh-api" (Docker, 512 MB, 0.1 CPU, Singapore; sleeps after 15 idle min)
                     python -m app.start: alembic upgrade head, then uvicorn (1 worker) on $PORT
                     └── ARQ worker inside the same process (EMBEDDED_WORKER=true)
                     ├──► Neon Postgres 19 (direct address, verified TLS; sleeps after 5 idle min)
                     └──► Render Key Value (Redis, 25 MB, no persistence, internal URL)
Razorpay webhooks ──► Render web service directly
```

- **One process does everything** (`app/core/embedded_worker.py`): the FastAPI lifespan starts
  an ARQ worker (max 4 jobs) and supervises it (restart after 1, 2, 4… s, max 60). Every cron runs
  at startup, so each wake-up catches up on holds, the gate, payments, emails, reminders, demo
  events and sessions. SIGTERM: stop taking jobs, 5 s for running ones, 20 s for uvicorn in all.
- **Start** (`backend/start.sh` → `app/start.py`): migrations and uvicorn in one Python process
  (one import of the app); a failed migration exits 1 and the app never starts. Startup is ~50 s
  at 0.1 CPU (bytecode precompiled in the image, the dummy password hash made lazily).
- **Database URL** (`app/core/dburl.py`): Neon's string as copied; `sslmode` → full certificate
  and hostname checks; `channel_binding` dropped; a `-pooler` host turns off prepared-statement
  caching. Pool 5 + 5, `pool_pre_ping`, `pool_recycle=240`. Alembic uses the same engine factory
  (with `NullPool`). The string never appears in errors or logs.
- **Covers in Postgres** (`STORAGE_BACKEND=database`, `DatabaseStorage`, table `media_files`),
  served by `app/api/media.py` for valid keys only, with `nosniff`, an ETag and a one-year
  immutable `Cache-Control`/`CDN-Cache-Control`, so Vercel keeps them. Event queries never read
  `media_files`.
- **Memory limits:** at most 2 password hashes and 1 cover processed at once; cover pixel limits
  25 MP (JPEG, decoded at reduced size) and 12 MP (PNG, WebP). Measured: ~110 MB at rest, ~350 MB
  peak.
- **Health:** Render checks `/api/live` (no database or Redis). Redis calls time out after 1 s; rate
  limits fail open while Redis is down; the seat gate falls back to Postgres.
- **Waking up** (frontend `lib/wake.ts`, `WakeNotice`): after 3 s waiting the app shows "Waking up
  the demo server"; GET requests retry an unreachable API (including a non-JSON success, such as a
  platform's HTML page) for up to 3 minutes. Writes are never retried.
- **Backups:** `deploy/neon-backup.sh` from the owner's computer: `pg_dump` with postgres:19-alpine
  (verified TLS, the string never on a command line), checked, 14 kept outside the repo.

### Own server (D-066, kept as an option)

```
Browser ──► Vercel (static build; /api/*, /media/* rewritten) ──► Caddy :443 on the server
                                                                    ├── /api/*   ──► api:8000 (uvicorn, 2 workers)
                                                                    └── /media/* ──► media volume (read-only)
Razorpay webhooks ──► Caddy ──► api
Docker Compose (docker-compose.prod.yml): migrate (one-shot), caddy, api, worker, postgres, redis, backup
Named volumes: pgdata, redisdata, media, backups, caddy_data, caddy_config. Only Caddy publishes ports.
```

- One image (`backend/Dockerfile`, multi-stage with uv, slim, non-root uid 10001, a healthcheck on
  `/api/health` from inside) runs the API and, with another command, the worker.
- `APP_ENV=production` is pinned in the compose file, with `EMBEDDED_WORKER=false` and local
  cover storage. Startup refuses development defaults (see
  "Environments" below).
- uvicorn runs with `--proxy-headers --forwarded-allow-ips=*`: port 8000 isn't published, so only
  Caddy can reach it. Caddy trusts `X-Forwarded-For` from any proxy because Vercel's addresses
  aren't fixed (D-071).
- Every `up` first runs the one-shot `migrate` service (`alembic upgrade head`, same image); `api`
  and `worker` depend on it with `service_completed_successfully`, so the worker's startup jobs
  (such as the demo events) never meet a database without tables (D-079).
- The `backup` service (`deploy/backup.sh`) runs `pg_dump -Fc` daily at `BACKUP_HOUR_UTC` (21) and
  keeps the newest `BACKUP_KEEP` (7) files in the `backups` volume.
- Off-server copies: `deploy/pull-backup.sh`, run from the owner's computer, streams `pg_dump`
  (from the postgres container) and a tar of the media volume (from the api container) over SSH
  into a dated local folder, checks both (pg_restore --list, tar -t, SHA256SUMS) and keeps 14.
  The dump check needs pg_restore 19+: a local one if new enough, else the postgres:19-alpine
  image through Docker (D-081).
  It writes nothing on the server (D-080).
- Security headers: HSTS and friends from Caddy on API responses (`deploy/Caddyfile`), and a CSP that
  allows Razorpay Checkout plus the same headers from Vercel (`frontend/vercel.json`).

### Environments (D-070, D-071)

`APP_ENV` is `development`, `test` or `production`:
- **development:** the defaults; a ticket key is generated into `.ticket-signing-key`.
- **test:** only on a database whose name ends in `_test` or `_e2e`. Mounts `/api/test/razorpay/checkout`
  and swaps Razorpay's HTTP for a fake transport (`payments/fake_razorpay.py`, state in Redis under
  `e2e:rzp:*`). Neither exists in any other environment.
- **production:** the session cookie is always Secure. Startup fails without `TICKET_SIGNING_KEY`;
  with a database password shorter than 16 characters, a known weak one, or one containing "change";
  without test Razorpay keys and a webhook secret of 16+ characters; or with a non-https
  `FRONTEND_URL`, `CORS_ORIGINS` or Google redirect. `/api/health` answers only `{"status": ...}`
  publicly; the db/redis detail is shown to loopback requests with no `X-Forwarded-For`, and to
  logged-in admins.

## Backend modules (modular monolith)

One FastAPI app split into modules. Modules call each other only through public service functions, never through each other's tables, so any module could become its own service later.

| Module | Owns |
|---|---|
| `identity` | Users, sessions, roles, Google sign-in, email verification and password reset links |
| `events` | Events, ticket tiers, promo codes, publishing; check-in staff and invites, and who may scan (D-054) |
| `booking` | Holds (= pending orders), orders, promo usage, and the settlement functions payments uses (seat reservation and order changes share one transaction) |
| `payments` | Razorpay orders, payments, the webhook, verification, reconciliation and refunds (D-041 to D-046) |
| `tickets` | Tickets (one per paid seat), signed QR tokens, voiding; check-in, undo, the scan log and door stats (D-048, D-049, D-055) |
| `notify` | The email outbox: queued in the business transaction, sent by the worker with retries (D-050, D-051) |
| `dashboard` | The organiser dashboard, overview, attendee list and CSV exports, and the `export_logs` table (D-059, D-060, D-064). Reads other modules only through their `reports.py` |
| `admin` | `/api/admin`: user search and suspend, all events, "needs attention" (D-063). No tables |

Read-only reporting goes through a public `reports.py` in each owning module (`booking`, `events`, `payments`, `notify`), plus `tickets/attendees.py` and `identity/admin.py`. These are SQL aggregates and pages; the browser never adds numbers up (D-059).

## Identity module (Milestone 2)

Everything lives in `backend/app/modules/identity/` (`models`, `schemas`, `service`, `router`, `dependencies`, `google`, `security`, `cli`, `jobs`). Other modules use only its public dependencies: `CurrentUser` / `current_user` (401), `OptionalUser` / `optional_user` (the user or None; for public pages that show a little more to some people) and `require_role(...)` (403), imported from `app.modules.identity`.

Tables (D-019 conventions: UUIDv7 keys, timestamptz in UTC):
- `users`: email (unique, lower-case, CHECK), `password_hash` (null for Google-only users), name, role (`buyer`/`organiser`/`admin`, varchar + CHECK), `organiser_name`, `email_verified_at`, `is_active`, timestamps.
- `oauth_accounts`: user_id (FK, cascade), provider, `provider_account_id`; unique (provider, provider_account_id).
- `sessions`: user_id (FK, cascade), `token_hash` (SHA-256, unique), `expires_at` (14 days), `last_seen_at`, `user_agent`, `ip`.
- `auth_tokens` (Milestone 7): user_id (FK, cascade), purpose (`verify_email`/`password_reset`), `token_hash` (SHA-256, unique), expires_at (24 hours / 1 hour), used_at, created_at.

Endpoints: `POST /api/auth/register`, `POST /api/auth/login`, `POST /api/auth/logout`, `GET /api/auth/me`, `GET /api/auth/providers`, `GET /api/auth/google/login`, `GET /api/auth/google/callback`, `POST /api/me/organiser`, (Milestone 11) `PATCH /api/me` (name, organiser name) and `POST /api/me/password`, and (Milestone 7) `POST /api/auth/verify-email`, `POST /api/auth/verify-email/resend`, `POST /api/auth/password-reset`, `POST /api/auth/password-reset/confirm`.

- **Verify and reset links (D-051, D-052):**
  - Sign-up with a password queues a `verify_email` notification in the same transaction. The link is `FRONTEND_URL/verify-email?token=…`, and the page POSTs the token.
  - A token is used by one conditional `UPDATE … WHERE used_at IS NULL AND expires_at > now() RETURNING`, so it works exactly once.
  - Resending: 3 an hour per user.
  - "Forgot password?" always answers 202 with the same message. Over 10 an hour per IP gives 429; over 3 an hour per email sends nothing, silently.
  - Reset sets the password, retires other reset links, deletes every session but the requester's own, and marks the email verified.
  - `contact_for(db, user_id)` (`identity/contacts.py`) gives notify the address to email.

- **Account settings (Milestone 11, D-075):**
  - `/account` edits the name, and the organiser name for organisers and admins. The email address can't be changed.
  - Changing the password needs the current one and uses the sign-up rules. It is limited to 5 attempts per 15 minutes per user, logs out every other session (keeping this one) and retires unused reset links.
  - Google-only accounts (no `password_hash`) see "Set a password", which sends the reset email.
- **Login flow:** check the Redis failure counters: (email, IP), 5 per 15 minutes (D-022), and the email from any IP, 20 an hour (D-070; a success resets only the first). Then verify the argon2id hash (always run, even for unknown emails, so timing reveals nothing). On success insert a `sessions` row with the token's hash and set the `pravesh_session` cookie (httpOnly, SameSite=Lax; Secure in production or with `SESSION_COOKIE_SECURE`). Each request: hash the cookie, look up an unexpired session of an active user, and touch `last_seen_at` at most hourly. Logout deletes the row. An ARQ cron job deletes expired sessions daily (03:00 UTC).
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

Organiser API, all under `/api/organiser/events` and returning the full event after every change: list (`?all=true` for admins), create draft, get, `PATCH`, `POST /change-preview` (Milestone 11), delete draft, `/publish`, `/cancel`, `/cover` (`POST` multipart, `DELETE`), `/tiers` (`POST`, `PATCH /{id}`, `DELETE /{id}`, `PUT /order`), `/promo-codes` (`POST`, `PATCH /{id}`, `POST /{id}/deactivate`).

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

### Check-in staff (Milestone 8, D-054, D-057)

`events/staff.py` and `events/staff_router.py`. Tables:
- `event_staff`: event_id (FK, cascade), user_id (FK users, cascade), added_by, created_at; unique (event_id, user_id).
- `staff_invites`: event_id (FK, cascade), email (lower case), token_hash (SHA-256, unique), invited_by, expires_at (7 days), accepted_at, created_at.

- **Organiser API:** `/api/organiser/events/{id}/staff`.
  - `GET`: staff with names and emails, from identity's `emails_for`, plus pending invites.
  - `POST /invites` `{email}`: replaces a pending invite to the same address. It queues a `staff_invite` email to that address and refuses the organiser, existing staff and cancelled events. Up to 20 an hour per organiser.
  - `DELETE /invites/{id}` and `DELETE /{user_id}`.
  - Only the event's organiser changes staff; admins can read the list.
- **Accept:** `POST /api/staff/accept` `{token}` (login). The token must be unused and not expired, and the account's email must equal the invited one (otherwise 403 with a masked hint). One conditional `UPDATE … WHERE accepted_at IS NULL AND expires_at > now`, then an insert into `event_staff` with `ON CONFLICT DO NOTHING`.
- **Public, for the tickets module:**
  - `scan_access(db, event_id, user_id=, is_admin=)` returns the event with the caller's role (`organiser` | `admin` | `staff`), or None.
  - `scannable_events(db, user_id=, ends_after=)` returns the published events the user organises or staffs.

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
- `/account` has "Your details" (name; organiser name for organisers and admins) and "Your orders" (newest first; paid and refunded orders link to their order page). It also has a "Check-in" card with "Scan tickets" for anyone who can scan an event, and "Password" (change it, or "Set a password" for Google-only accounts). While the email isn't verified, a "Verify your email" notice offers "Send a new link".
- `/tickets` (login): My tickets, one ticket-stub card per event (upcoming first, then "Past events"), with a row per ticket (tier, code, status).
- `/tickets/:id` (login): the ticket for the door: the event, a large QR drawn in the browser on a white panel, the short code, the status (void tickets show why and no QR), and a brightness tip. A valid ticket to an upcoming event also gets "Add to calendar" and "Email my tickets again"; the paid confirmation screen has "Email my tickets again" too.
- `/scan` (login): the events I may scan. `/scan/:eventId`: the full-screen scanner (see "Check-in" below). `/staff/accept?token=`: joins an event's door team.
- `/forgot-password`, `/reset-password?token=` and `/verify-email?token=`: the auth email pages. "Forgot password?" is linked from `/login`.
- The buyer header shows "My tickets" and "Account" when logged in. The confirmation screen links to `/tickets`.
- A `*` route shows a not-found page. Every page sets `document.title`. Social preview tags need server rendering, so they come later.
- **Share preview (Milestone 12):** `index.html` has a site-wide description and Open Graph tags; `%SITE_URL%` in the image URL is filled in at build time (`vite.config.ts`) from `SITE_URL` or Vercel's production URL. The image is `public/og-image.png`.
- **Layout rules (Milestone 12):** single-column grids use `grid-cols-1`, table scroll boxes are `relative overflow-x-auto`, `body` has `overflow-wrap: break-word`, and `Button size="sm"` has a 44px `::before` hit area.
- **Errors and loading (Milestone 11):**
  - Every route sits under one `errorElement` (`components/layout/RouteError.tsx`), and `main.tsx` wraps the app in `AppErrorBoundary`.
  - `main.tsx` builds its QueryClient with `createQueryClient()` (`lib/queryClient.ts`, D-083): queries retry only when the API can't be reached (twice, after 0.5s and 1s), never on an API error; mutations never retry.
  - A failed page or section load shows `components/feedback/LoadError.tsx` ("Try again" only when it can help, `canRetry` in `lib/errors.ts`). Pages check data before errors, so a failed background refresh keeps the data on screen.
  - Organiser and admin lists render either their table (768px and up) or `components/organiser/RowCards.tsx` cards, chosen by `useWideLayout()` in `hooks/useMediaQuery.ts`.
  - Both show `ErrorScreen`: "Something went wrong", or "This page didn't load" for a lazy file that failed to download, with "Reload" and "Go home". There is never a stack trace in production.
  - The organiser, admin and scanner pages are lazy chunks (`routes.tsx`, `lazyPage`), with a delayed, quiet "Loading…" state.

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

Settings: `HOLD_MINUTES` (default 10), `REDIS_GATE_ENABLED` (default true).

**The Redis fast gate (D-067, `booking/gate.py`).** One counter per tier, `gate:tier:<id>` = seats
still available, in front of `_reserve`:
- `take` runs one Lua script over all tiers of the request: if any counter is missing it changes
  nothing (SKIPPED); if any is short it changes nothing (SOLD_OUT, answered as the usual 409 without
  touching Postgres); otherwise it decrements them all (PASSED).
- Postgres still decides. If the reservation fails for any reason after PASSED, `finally` gives
  the seats back to the counters.
- Every seat release (hold expiry, cancel, refund before the start) calls the events seat-release
  hook (`events/hooks.py`), which INCRBYs existing counters (never creates one).
- Counters are created only by `resync` (worker cron at :05 and :35 each minute, and at start),
  from Postgres, for published events that haven't started, with a 120-second TTL. So a lost
  update heals within 30 seconds, and a counter that's too high only lets requests through to
  Postgres.
- Redis down, slow (0.5-second socket timeouts, 2 seconds overall) or the gate switched off: the
  request goes straight to Postgres. The gate check runs after the inline release of expired holds.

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

### Refunds (Milestone 9, D-061, D-062, D-064)

`payments/refunds.py`:
- `refund_order` (organiser or admin, with a reason of at most 200 characters), in one transaction:
  - lock the order and its payment;
  - only `paid` orders are accepted, so a second click gets 409;
  - `booking.settlement.start_refund` moves the order to `refund_pending`, returns the seats (`events.inventory.unsell_seats`) if the event hasn't started, and returns the promo use only if `promo_use_counted`;
  - the tickets are voided with `organiser_refund`;
  - the payment gets `refund_reason` and `refund_requested_at`;
  - the refund notice (with the organiser's reason) is queued.

  After the commit, the existing `refund_payment` job is queued.
- `retry_refund`: a `refund_failed` payment goes back to `captured`, with `refund_attempts + 1`, and is queued again. That attempt's idempotency key is `pravesh-refund-<payment id>-r<n>`.
- Event cancel hooks: `refund_event_orders` runs inside the cancel transaction (every paid order goes to `refund_pending`, with the "event cancelled" notice; no seats or promos come back). `queue_event_refunds` runs after the commit (`events.hooks.after_event_cancelled`) and queues one job per payment.

Payment states now include `refund_failed`. The webhook also handles `refund.processed` and `refund.failed`:
- they are checked against the payment's stored refund id;
- they are idempotent;
- a failure marks the payment `refund_failed` and leaves the order `refund_pending` and its tickets void.

`reconcile_payments` doesn't re-queue `refund_failed` payments. The dashboard shows them with a "Retry refund" button.

## Tickets module (Milestone 7)

Everything lives in `backend/app/modules/tickets/` (`models`, `codes`, `signing`, `service`, `schemas`, `router`, `cli`). It reads events only through `events.inventory` (`event_details`). It never reads booking's tables: payments passes it a `PaidOrder`.

Table (D-048, D-052): `tickets` has order_id, order_item_id, seat_number, event_id, tier_id (SET NULL), tier_name (a snapshot), user_id, code (8 Crockford base32 characters, unique, CHECK), status (`valid`/`used`/`void`), issued_at, checked_in_at, checked_in_by (Milestone 8), voided_at, void_reason, and timestamps. Unique (order_item_id, seat_number).

- **Issuing:** `issue_for_order` runs inside `apply_payment`'s transaction, right after the order becomes paid. It inserts one row per missing seat with `ON CONFLICT DO NOTHING`, then queues the `ticket_confirmation` email with the tokens and the order summary. A repeat confirmation adds nothing.
- **Voiding:** the events cancel hook voids an event's tickets (`event_cancelled`), and the refund job voids an order's tickets when the order becomes refunded (`refunded`). Both happen in the caller's transaction.
- **QR token (D-049):**
  - `signing.sign_token` produces `PV1.` + base64url(version 1 | key id | ticket id | event id | Ed25519 signature).
  - `read_token` checks the format, the key id, the signature and, optionally, the event.
  - The key comes from `TICKET_SIGNING_KEY` and `TICKET_KEY_ID`. In development, if the key is unset, one is generated into `.ticket-signing-key` (git-ignored). Outside development, a missing key is an error. `make ticket-key` prints a new one.
- **Endpoints:**
  - `GET /api/me/tickets`: grouped by event; upcoming first by start, then past, most recent first.
  - `GET /api/me/tickets/{id}`: own tickets only, with `qr` (null when void).
  - `GET /api/tickets/public-keys`: public, `{key_id, algorithm: Ed25519, public_key}`.
  - (Milestone 11) `POST /api/me/orders/{id}/email-tickets`: "Email my tickets again". The buyer's own order only; it sends the still-valid tickets as a new `ticket_resend` email, at most 3 per order per hour.
  - (Milestone 11) `GET /api/me/tickets/{id}/calendar.ics`: "Add to calendar" for a valid ticket to an event that hasn't ended (`tickets/calendar.py`). Times are in UTC, the UID is stable per event, text is escaped per RFC 5545 and long lines are folded.

## Notify module (Milestone 7)

Everything lives in `backend/app/modules/notify/` (`models`, `senders`, `render`, `service`, `jobs`, `templates/`).

Table (D-050, D-052, D-057): `notifications` has kind, user_id (FK, cascade; null for emails to a plain address), to_email (staff invites; CHECK one of the two is set), ref_id, payload (JSONB: the template's data), status (`pending`/`sent`/`failed`), attempts, last_error, next_attempt_at, sent_at, created_at. Unique (kind, ref_id). A partial index on next_attempt_at covers pending rows.

- **Queueing:** `notify.queue(db, kind, user_id=, ref_id=, payload=)` inside the business transaction (an insert with `ON CONFLICT DO NOTHING`). After the commit, `notify.send_soon(db)` queues the ARQ job `deliver_notification` (job id `notify:<id>`). Rows from a rolled-back transaction are never handed over.
- **Sending:**
  - `deliver` (the job) and `deliver_due` (a cron every 30 seconds) both lock a pending row with `FOR UPDATE SKIP LOCKED` and hold the lock while sending. The first one sends; the other skips it.
  - Failures retry after 30 seconds, 2 minutes, 10 minutes and 30 minutes, then the row is marked `failed`. Permanent errors fail at once.
  - Verify and reset links are wiped from the payload once sent or failed.
- **Senders:**
  - `ResendSender` posts to `https://api.resend.com/emails` with a Bearer key, a User-Agent, `Idempotency-Key: notification-<id>` and inline QR attachments (`content_id`).
  - `OutboxFileSender` writes `outbox/<time>-<kind>-<id>.html` (images inlined as data URLs) and a `.txt` copy. It is used when `RESEND_API_KEY` is empty.
- **Templates:** Jinja2 with autoescape on for HTML and StrictUndefined, plus a plain-text twin, for the ticket confirmation, refund notice, verify email, password reset, staff invite, event changed and event reminder. QR PNGs are made with segno; amounts use ₹ with Indian grouping.

### Event emails (Milestone 11, D-075)

- **Event changed:**
  - `events.service.update_event` compares what buyers see (the start and end in the event's own time zone, and the venue name, address and city) before and after a save of a **published** event that hadn't ended yet (D-076).
  - If anything changed, `hooks.run_change_hooks` passes an `EventChange` (a new change id plus the email payload) to the tickets module, inside the saving transaction.
  - Tickets queues one `event_changed` email per user holding a valid ticket, with ref_id `uuid5(change id, user id)`.
  - The router calls `notify.send_soon` after the commit.
  - `POST /api/organiser/events/{id}/change-preview` runs the same edit, counts the holders (through the hook `counts_ticket_holders`) and rolls back. The editor shows "N ticket holders will be emailed about this change." before saving. If the preview fails for any reason but a 422, nothing is saved and the editor says so (D-076).
- **Reminder:**
  - `tickets/reminders.queue_reminders` runs every 10 minutes from the ARQ cron `send_event_reminders`.
  - It covers published events starting in the next 24 hours (`inventory.published_starting_between`), with one `event_reminder` per user with valid tickets. Users whose valid tickets were all issued within 24 hours of the start are skipped.
  - The ref_id is made from the event, the user and the start time, so a reminder is sent once and again only after a reschedule.

### Check-in (Milestone 8, D-055, D-057)

`tickets/checkin.py` and `tickets/checkin_router.py`, under `/api/checkin`. Every endpoint first asks `events.staff.scan_access`; anyone who may not scan the event gets 404.

- `POST /{event_id}/scan` `{token}` or `{code}`:
  - Rate limit: 20 per 10 seconds per user.
  - Window: open from 12 hours before the start to 6 hours after the end. Cancelled or unpublished events get 409.
  - The ticket is found from the token's Ed25519 signature or the normalised code. Another event's ticket is `wrong_event`; anything else not found is `invalid`.
  - Then one `UPDATE tickets SET status='used', checked_in_at, checked_in_by WHERE id AND event_id AND status='valid' RETURNING`. If no row comes back, a re-read explains why: `already_used` (when, and the scanner's display name) or `void` (the reason).
  - A valid result shows the tier and the buyer's first name (identity's `names_for`).
  - Every scan writes a `ticket_checkins` row in the same transaction.
- `POST /{event_id}/tickets/{ticket_id}/undo`: organisers and admins (403 for staff). Puts a used ticket back to valid and logs `undone`.
- `GET /{event_id}/stats`: checked in / total (not counting void tickets), per tier, and the last 10 scans.
- `GET /events` lists the events I may scan; `GET /{event_id}` returns one with my role, `can_undo`, `opens_at`, `closes_at` and `is_open`.
- Table `ticket_checkins`: event_id (FK, cascade), ticket_id (FK, SET NULL), scanned_by, result (`valid` | `already_used` | `void` | `wrong_event` | `invalid` | `undone`), created_at; index (event_id, created_at).

Scanner PWA (frontend, D-056):
- `hooks/useQrCamera.ts` opens the rear camera and reads it every 150ms with `lib/qrDetector.ts`: the native BarcodeDetector, or the lazily loaded `barcode-detector` ponyfill with its `.wasm` served from our own assets.
- `lib/checkin.ts` holds the API calls, `formatTicketCode` and `ScanGate`, which ignores the same QR for 3 seconds after a result.
- `components/scanner/ScanResultScreen.tsx`: green results clear themselves after 3 seconds, red ones wait for a tap.
- `pages/scanner/*`: the stats refetch every 15 seconds and after each scan, and `useOnline` shows the offline banner and blocks sending.
- `vite.config.ts` (`VitePWA`): the manifest "Pravesh Scanner" with `start_url` `/scan`, and a Workbox service worker that precaches the app shell and the `.wasm` and keeps the public keys (network first). It caches no other API response.

Settings: `RESEND_API_KEY`, `EMAIL_FROM` (default `Pravesh <onboarding@resend.dev>`), `EMAIL_OUTBOX_DIR`, `TICKET_SIGNING_KEY`, `TICKET_KEY_ID`, `TICKET_KEY_FILE`.

## Dashboard and admin (Milestone 9, D-059, D-060, D-063, D-064)

Organiser endpoints (`/api/organiser`; the event's organiser or an admin, otherwise 404):
- `GET /overview?all=`: per event, sold / capacity (the sum of tier quantities), net and status, plus totals across upcoming events.
- `GET /events/{id}/dashboard`: everything on the event dashboard in one response:
  - tiers (sold, held, remaining);
  - money (gross, refunded, refunding, net, in paise);
  - orders by status, and tickets per day in the event's time zone;
  - check-in stats and the 10 most recent orders;
  - refunds (pending, done, and the failed list).
- `GET /events/{id}/attendees?q&tier&status&page&per_page`: one row per ticket. The search matches the buyer's name or email (through `identity.user_ids_matching`) or a ticket-code prefix.
- `GET /events/{id}/exports/attendees.csv` and `/exports/orders.csv`:
  - streamed in keyset batches of 500;
  - UTF-8 with a BOM, the event's time zone, rupees with two decimals;
  - cells that could run as formulas get a leading apostrophe;
  - 10 an hour per user;
  - each export is logged in `export_logs`.
- `POST /events/{id}/orders/{order}/refund` `{reason}` and `POST …/refund/retry`.

Admin endpoints (`/api/admin`, admins only):
- `GET /users?q`, and `POST /users/{id}/suspend` and `/reactivate`. Suspending deletes every session of that user. Suspending yourself gets 409, and so does suspending the last active admin, decided with the active admins' rows locked (D-065).
- `GET /events`.
- `GET /attention`: payments with a `review_note`, failed refunds, and failed emails.

Frontend:
- `/organiser`: the events table with sold, net and a Dashboard link, plus a strip of upcoming totals.
- `/organiser/events/:id/dashboard`:
  - the failed-refund warning with "Retry refund";
  - tickets and money figures, and the tiers table;
  - the sales bar chart (with a "Show as table" alternative) and orders by status;
  - recent orders with a Refund dialog;
  - live check-in, polled every 10 seconds.
- `/organiser/events/:id/attendees`: search, tier and status filters, pages of 50, CSV links, and Refund per row.
- `/admin` (`RequireRole admin`): needs attention, users, all events.

## Demo mode (Milestone 12, D-077, D-078)

- `DEMO_MODE` (default false) is read by the frontend at runtime from `GET /api/site` (`app/api/site.py`, `{"demo_mode": bool}`, cached 60s). One build serves the demo site and any other.
- With it on, buyer pages (those with `SiteHeader`: Discover, event, checkout, My tickets, not found) show a slim "Demo site" strip. The event page hides `SiteHeader` on phones, so it renders the strip on its own above the hero there (D-079). The checkout hold links to Razorpay's test card details, and "we've emailed your tickets" adds that emails may not arrive on the demo. The scanner, ticket QR page, organiser and admin pages don't change.
- The seed's venues and street addresses are invented; the cities are real (D-079).
- `app/demo.py` `ensure_demo_events`: the worker runs it daily at 00:30 UTC and at startup, and it does nothing when the flag is off.
  - It reuses the seed's published event specs (`app/seed.py`).
  - It only ever **adds** events: each sample event that has no upcoming edition gets a new one with slug `<seed slug>-e<YYYYMMDD>` (or `-2`… if that is taken). It looks only at the demo organiser's events.
  - A transaction-scoped Postgres advisory lock serialises overlapping runs.
  - The demo organiser is created without a password; in production any password it had is removed and its sessions end. `make seed` still refuses to run in production.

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

  Becoming paid (step 6, or a late payment that retakes its seats) also issues the tickets and queues the confirmation email, in the same transaction. Deciding a refund queues the refund notice. Refund jobs and email jobs are queued **after** the commit.
- **Late payments (D-015, D-044):** if the event is still published, the seats are taken again with the same conditional updates as a hold, all tiers or none (savepoint), and the order becomes paid. Otherwise the order becomes `refund_pending`, and the `refund_payment` job refunds in full (Razorpay's idempotency header makes a retry safe) and marks the payment and the order `refunded`. The cron re-queues refunds whose job was lost. The refund notice email is queued with the refund decision.
- **Releasing seats (D-035):** the counters change only through conditional updates, so an expired hold keeps its seats until it is released. Releases happen in four places:
  - the ARQ cron `release_expired_holds`, every 30 seconds;
  - inline before reserving (for that event);
  - when an order is read or listed;
  - on cancel, and when an event is cancelled.

  Every path locks pending orders `FOR UPDATE`, re-checks `status = 'pending_payment'`, adds up the seats per tier, applies the decrements in tier id order (and then the promo uses), and marks the orders `expired` or `cancelled`. A hold is therefore released exactly once, even when the cron and a checkout race.
- **Organiser refund (Milestone 9):**
  1. The organiser clicks Refund on an order, gives a reason, and confirms.
  2. One transaction: the order becomes `refund_pending`, its tickets are voided at once, the seats go back on sale (only before the event starts), the promo use is returned (only if it was counted), and the email is queued.
  3. After the commit, the `refund_payment` job asks Razorpay for a full refund with an idempotency key. On success, the payment and the order become `refunded`.
  4. `refund.processed` and `refund.failed` webhooks confirm the result. A failure becomes `refund_failed` and shows on the dashboard with "Retry refund". The tickets never become valid again.
- **States:** a pending order is the hold (D-036). Order: `pending_payment` (held), `paid`, `expired`, `cancelled`, `refund_pending`, `refunded`. Payment: `created`, `authorized`, `captured`, `failed`, `refunded`, `refund_failed`.
- **Later fast gate (Milestone 10):** an atomic per-tier counter in Redis rejects sold-out requests before they reach Postgres. Postgres stays the source of truth; before/after measured with k6.
- **Check-in (Milestone 8):** the scanner sends the QR text (or a typed code) to `/api/checkin/{event}/scan`. The API checks access, the time window and the signature, then one conditional `UPDATE … WHERE status='valid'` admits the ticket. Postgres re-checks that condition after any concurrent update, so the same ticket scanned on two phones at once is admitted exactly once, and the other phone sees "Already used".

## Repository layout

```
backend/            uv project (Python 3.14)
  app/main.py       FastAPI app factory, CORS, lifespan (closes DB pool and Redis)
  app/core/         config.py (pydantic-settings, reads repo-root .env), db.py (async engine, Base with naming convention),
                    redis.py, ratelimit.py (Redis fixed window), origin_check.py (CSRF middleware),
                    errors.py (domain errors -> HTTP), storage.py (Storage interface, LocalStorage)
  app/api/health.py GET /api/health: SELECT 1 + Redis PING, 503 if either fails; in production only the status
                    publicly (detail for loopback and admins)
  app/devdb.py      resets a throwaway database (*_loadtest or *_e2e only) for the load and e2e tests
  app/loadtest.py   the load test's setup, confirm and check commands
  Dockerfile        production image for the API and worker
  app/modules/      identity (Milestone 2), events (Milestones 3-4), booking (Milestone 5), payments (Milestone 6), tickets and notify (Milestone 7),
                    dashboard and admin (Milestone 9)
  app/seed.py       `make seed` demo data (development only; composes identity and events)
  app/worker.py     ARQ WorkerSettings (noop example job, daily expired-session cleanup, hold release every 30s,
                    payment reconcile every 2 minutes, refund jobs, email delivery jobs, the 30-second
                    email cron, the 10-minute event reminder cron and the daily demo-events job)
  app/core/queue.py one shared ARQ pool for queueing jobs from the API
  migrations/       Alembic (async), URL taken from settings
  tests/            pytest + pytest-asyncio + httpx against real Postgres/Redis, using a separate `<db>_test`
                    database and Redis DB 15 (conftest.py creates and migrates it)
frontend/           React 19 + Vite 8 + TypeScript 6, Tailwind 4, shadcn/ui, TanStack Query, React Router 8
  src/index.css     D-013 theme tokens (CSS variables mapped to Tailwind and shadcn)
  vite.config.ts    dev server on FRONTEND_PORT, proxy /api -> localhost:API_PORT (both read from the repo-root .env), *.trycloudflare.com allowed (phone testing), the PWA (VitePWA), preview on the same port, Vitest config
  vercel.json       Vercel rewrites (/api, /media to the server), SPA fallback, CSP and security headers
e2e/                Playwright: playwright.config.ts starts stack/api.sh (APP_ENV=test, pravesh_e2e, Redis db 13,
                    port 8190, DEMO_MODE on) and stack/web.sh (vite preview of the build, port 5190);
                    tests/journey.spec.ts with axe checks (tests/a11y.ts); stack/env.sh (shared env) and
                    stack/cli.sh (backend commands on the e2e database); playwright.screens.config.ts +
                    screens/ + stack/screens_data.py + stack/compress.py (`make screenshots`)
docs/images/        README screenshots (WebP, made by `make screenshots`)
loadtest/           hold.js (k6), run.sh (`make loadtest`), results/ (saved JSON), out/ (git-ignored)
deploy/             neon-backup.sh (free setup, from your computer); own server: Caddyfile, backup.sh (nightly), pull-backup.sh (over SSH)
docker-compose.yml  Postgres 19 + Redis 8 only; the apps run natively
docker-compose.prod.yml  the "own server" production stack (project name pravesh-prod)
.env.production.example  every production setting, with notes
media/              uploaded files in development (git-ignored; LocalStorage, served at /media)
outbox/             development emails, .html and .txt (git-ignored; OutboxFileSender)
.ticket-signing-key the development QR signing key (git-ignored; generated on first use)
```

Local ports (defaults, all set in `.env`): API 8000 (`API_PORT`), web 5180 (`FRONTEND_PORT`), Postgres 5432, Redis 6379 (all bound to localhost).

## To be designed next

Milestone 10b: the real deployment with the user on Vercel + Render + Neon (docs/DEPLOY.md, D-084), after the planning chat's review of D-085. The public site runs with `DEMO_MODE=true` (D-077). Later: server-rendered social previews (D-031).
