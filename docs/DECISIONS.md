# Pravesh: decision log

Every important decision gets a numbered entry. Newest at the bottom. Never edit an old decision's meaning.
To change one, add a new entry and mark the old one **Superseded by D-xxx**.

Format: **D-xxx: Title** · date · status (Proposed / Accepted / Superseded) · Decision · Why · Alternatives considered

---

**D-001: Project name is Pravesh** · 2026-12-12 · Accepted
- Decision: the project is called Pravesh (it was drafted as "EventPass"; that name is no longer used).
- Why: user's choice. *Pravesh* means "entry", which fits ticketing and check-in.

**D-002: React frontend + Python (FastAPI) backend (option "B1")** · 2026-12-12 · Accepted
- Decision: separate React + Vite + TypeScript frontend and a FastAPI backend, instead of an all-in-one Next.js app.
- Why: the user wants real, full-scale Python backend experience. The extra time (about 40% more than Next.js) is acceptable.
- Alternatives: Next.js all-in-one (option A: fastest, but no Python); full microservices + micro frontends from the start (option B2: about 2.5 times the effort of A).

**D-003: Backend is a modular monolith; microservices are a later stretch goal** · 2026-12-12 · Accepted
- Decision: one FastAPI app split into `identity`, `events`, `booking`, `tickets` and `notify` modules with strict boundaries. Splitting into services (Notify first, then Tickets) is optional later work, only after the MVP works.
- Why: a working product first; boundaries are designed so a later split is cheap. Avoids debugging a distributed system while learning the basics.
- Alternatives: microservices from day one (rejected for now: much slower, high risk of an unfinished project).

**D-004: Inventory, holds, orders and payments stay in one module (`booking`)** · 2026-12-12 · Accepted
- Decision: seat reservation and order creation happen in one PostgreSQL transaction with row locks.
- Why: the no-overselling guarantee depends on one transaction. Splitting it would require sagas.

**D-005: Orders are confirmed only by a verified Razorpay webhook** · 2026-12-12 · Accepted
- Decision: never trust the frontend's "payment done". Check the webhook signature, and make handling idempotent so the same event twice creates no duplicate tickets.

**D-006: One React app with three areas** · 2026-12-12 · Accepted
- Decision: buyer pages, organiser dashboard and scanner PWA live in one React app. Micro frontends are a stretch goal only.

**D-007: Stay free or nearly free** · 2026-12-12 · Accepted
- Decision: build and test locally with Docker (cost ₹0). Deploy on free tiers: Vercel, Neon, Upstash, Resend, Oracle Cloud Always Free (or a small VPS for about ₹600/month only while a demo is live).
- Why: personal project with no revenue.
- Note: run the k6 load test locally, not against free cloud tiers (it would use up their monthly limits).

**D-008: Code lives inside WSL2, not in OneDrive** · 2026-12-12 · Accepted
- Decision: the Git repo lives in the WSL filesystem (for example `~/projects/pravesh`), with GitHub as the backup and sync point.
- Why: OneDrive syncing `node_modules`/`.git` is slow and can corrupt files; WSL accessing Windows drives is slow.

**D-009: The repo is the shared memory between the two Claude accounts** · 2026-12-12 · Accepted
- Decision: `CLAUDE.md`, `docs/PROJECT.md`, `docs/ARCHITECTURE.md`, `docs/DECISIONS.md`, `docs/PROGRESS.md`, `CHANGELOG.md` and later `DESIGN.md` are read at the start and updated at the end of every session.
- Why: each account starts every session with no memory of the other.

**D-010: Frontend design workflow uses the shared design skills** · 2026-12-12 · Accepted
- Decision: both accounts use the same skills (impeccable, emil-design-eng, animate, improve-animations, find-animation-opportunities, review-animations) and the same workflow, with `DESIGN.md` as the design source of truth (created with `impeccable init`).

**D-011: Brain/builder workflow between the two accounts** · 2026-12-13 · Accepted
- Decision: Account A (claude.ai web chat) is the "brain": it plans, writes standalone prompts and reviews code by reading the GitHub repo. Account B (Claude Code) is the "builder": it runs each prompt on `main`, updates `CHANGELOG.md` and `docs/PROGRESS.md`, and pushes. The user and Account A review each pushed commit.
- Why: splits planning and building across accounts, and the brain always reviews the real code rather than relying on memory.
- Note: refined by D-012 (originally the builder used a feature branch and the user merged; now the builder works on `main`).
- Alternatives: task files in `docs/tasks/` with written reports (rejected: the user wants no extra files; `CHANGELOG.md` and `PROGRESS.md` already carry the results).

**D-012: Work directly on `main` for now** · 2026-12-14 · Accepted
- Decision: the builder works directly on `main`, with one commit per feature and a clear commit message. The user and Account A (the planning chat) review each pushed commit. Feature branches may come back later.
- Why: for a single builder, branches and merges add steps without adding safety. Reviewing each pushed commit gives the same check with less overhead.
- Refines D-011 (which said the builder works on a feature branch and the user merges).

**D-013: Visual direction: premium dark "cinema lobby" with a Marquee gold accent** · 2026-12-14 · Accepted
- Decision:
  - Colours: page `#0E0D0B`, cards `#1A1815`, text `#F3EEE4`, muted text `#A39C8E`, gold accent `#D4A853` (bulb highlight `#F6D58A`).
  - Gold only for main actions, prices and selection. Red only for errors / sold out / already used; green for valid / success; orange `#F2A65A` for urgency such as "only 12 left".
  - Fonts: Playfair Display for poster and event titles, Instrument Sans for the interface.
  - Signature elements: twinkling marquee bulbs on the event hero, tear-off ticket stubs for tiers, a gold date stub, a CTA that names the action and shows the live total.
  - Motion: buttons scale to 0.97 on press over 160ms with ease-out `cubic-bezier(0.23, 1, 0.32, 1)`; colour changes take about 200ms; only one ambient animation (the bulbs); always respect `prefers-reduced-motion`.
- Why: it feels like walking into a cinema at night, which suits event tickets and stands out from generic white SaaS screens.
- Note: the reference screen is a mock-up in the planning chat. The full design system goes into `DESIGN.md` after Milestone 1.

**D-014: Holds live in Postgres, not Redis** · 2026-12-14 · Accepted
- Decision: a hold is a Postgres row with `expires_at`, created in the same transaction that locks the ticket tier and checks availability, so overselling is impossible. The locked part is kept tiny and makes no network calls. Redis is used for the ARQ job queue and rate limiting. Later (Milestone 10) a Redis "fast gate" goes in front: an atomic per-tier counter that rejects sold-out requests early, while Postgres stays the source of truth. The before/after is measured with k6 for the README.
- Why: keeping holds and inventory in one database means one transaction decides everything; holds in Redis would need two systems kept in sync, which is where overselling bugs come from.
- Refines D-004.
- Alternatives: holds in Redis with TTL keys (rejected: two sources of truth).

**D-015: Late payments** · 2026-12-14 · Accepted
- Decision: if a payment arrives after its hold expired: if the seats are still free, honour it and issue tickets; if not, refund automatically and email the buyer.
- Why: the buyer paid in good faith; never keep money without giving a ticket, and never oversell to honour a payment.

**D-016: Purchase limits** · 2026-12-14 · Accepted
- Decision: at most 4 tickets per order, and at most one active hold per buyer per event.
- Why: stops one buyer from locking up inventory or scalping.

**D-017: Two development machines** · 2026-12-14 · Accepted
- Decision: the project is developed on Windows (WSL2 Ubuntu) and macOS. GitHub is the sync point: always pull before starting and push before switching machines. Tool versions are pinned in the repo (`.nvmrc`, `.python-version`, `uv.lock`, `package-lock.json`); `.env` and local database data are per machine (rebuilt with migrations and, later, a seed script).
- Why: both machines must behave the same; pinned versions and LF line endings avoid "works on my machine" problems.

**D-018: DESIGN.md is the design system; one red; full token set** · 2026-12-15 · Accepted
- Decision: `DESIGN.md` (repo root) is the single source of truth for the look of Pravesh and expands D-013 with exact tokens, a type scale, spacing, radii, motion, signature components (event hero, date stub, ticket stub, checkout bar), area guidance and content rules. `frontend/src/index.css` must match it exactly; both change in the same commit. There is one red, `#F28B82`, used both as text on dark and as a fill with dark text (scanner); the earlier `#E5604F` is retired. New tokens: secondary text `#C9BFAE`, gold text `#E6C27A`, text on gold `#1A1408`, hero backdrop `#1A120A`, velvet curtain `#3A0F14` (decoration only), plus ticket-stub and checkout-bar surfaces. Tailwind's `hover:` variant only applies under `(hover: hover) and (pointer: fine)`.
- Why: both Claude accounts need one written reference so screens stay consistent; `#F28B82` reads better as small text on the dark surfaces (7.4–8.1:1) and still works as a fill, so a second red isn't needed.
- Refines D-013 (D-013 did not fix a red hex; nothing in it changes).

**D-019: Database conventions** · 2026-12-16 · Accepted
- Decision: primary keys are UUIDv7, generated by Postgres's built-in `uuidv7()` as the server default (Postgres 18+). All timestamps are `timestamptz` stored in UTC and shown in IST in the UI. Money is stored as integer paise. Emails are stored lower-cased with a unique index. Every table has `created_at` and `updated_at` where it makes sense.
- Why: UUIDv7 keys are unguessable in URLs but still time-ordered, so indexes stay compact; integer paise avoid floating-point rounding; one time zone in storage avoids conversion bugs.

**D-020: Sessions, not JWTs** · 2026-12-16 · Accepted
- Decision: login creates a random 256-bit session token; only its SHA-256 hash is stored in a `sessions` table. The token goes in an httpOnly cookie `pravesh_session` (SameSite=Lax, Secure outside development, Path=/). Absolute lifetime 14 days; `last_seen_at` is updated at most once per hour. Logout deletes the session. In production the frontend (Vercel) proxies `/api` to the backend so the cookie stays same-origin, exactly like the Vite proxy in development. CSRF: every non-GET request must carry an `Origin` header that is in the allowed origins list, otherwise it is rejected (middleware).
- Why: server-side sessions can be revoked instantly (logout, deactivation) and never expose anything useful if the table leaks; an httpOnly cookie can't be read by injected scripts.
- Alternatives: JWT access + refresh tokens (rejected: hard to revoke, more moving parts, no benefit for one backend).

**D-021: Roles** · 2026-12-16 · Accepted
- Decision: `users.role` is one of `buyer` (default), `organiser`, `admin`. A buyer can switch on organiser mode themselves (POST endpoint; needs an organiser display name). Admins are created only by a CLI command (`make create-admin EMAIL=...`), never via the web. Check-in staff is not a global role: it will be a per-event assignment in Milestone 8.

**D-022: Auth security** · 2026-12-16 · Accepted
- Decision: passwords hashed with argon2id (pwdlib); 8 to 128 characters; generic error messages ("Wrong email or password") so accounts can't be discovered. Redis rate limit on login: at most 5 failed attempts per (email, IP) per 15 minutes, then 429 with a clear message. Registration is also rate-limited per IP.

**D-023: Google sign-in** · 2026-12-16 · Accepted
- Decision: Authlib, OpenID Connect authorization-code flow with state, nonce and PKCE. Optional: if `GOOGLE_CLIENT_ID`/`GOOGLE_CLIENT_SECRET` are not set, the backend reports it as disabled and the frontend hides the button. A Google login links to an existing user with the same email only if Google says the email is verified; otherwise it creates a new user. Google users may have no password.

**D-024: Email verification and password reset wait for Milestone 7** · 2026-12-16 · Accepted
- Decision: both need email, which arrives in Milestone 7. The `users.email_verified_at` column exists now (set for Google users with a verified email).

**D-025: Milestone 2 implementation choices (builder)** · 2026-12-16 · Accepted (builder; for the planning chat to review)
- Decision:
  - `users.role` is a `varchar(20)` with a CHECK constraint (backed by a Python `StrEnum`), not a native Postgres enum, so adding a role later is a one-line migration.
  - Roles are not hierarchical: `require_role(...)` lists every allowed role (organiser pages use `require_role(ORGANISER, ADMIN)`).
  - Google: Authlib builds the PKCE challenge and authorization URL; joserfc (Authlib's own JOSE library) verifies the ID token signature, issuer, audience, expiry and nonce; the token exchange is a plain httpx POST. Authlib's httpx client integration is deprecated, so it is not used. State and nonce live in Redis (10 minutes, single use) and the state is also bound to the browser by a short-lived cookie, which stops login CSRF.
  - D-023 edge case: if Google reports the email as **unverified** and a Pravesh account with that email already exists, sign-in is refused (emails are unique, so a second user can't be created, and linking would allow account takeover).
  - Tests use a separate database `<db>_test` (created and migrated automatically) and Redis database 15, so wiping data between tests never touches development data.
  - The Makefile reads only `FRONTEND_PORT` and `API_PORT` from `.env`, so variables set in the shell are never overridden by `.env`.
  - The client IP used for rate limits is the direct peer address. Behind the production proxy, uvicorn must run with `--proxy-headers --forwarded-allow-ips=<proxy>` (Milestone 10, deployment).

**D-026: Events and ticket tiers model** · 2026-12-16 · Accepted
- Decision:
  - `events`: id, organiser_id (FK users), slug (unique; from the title plus a short random suffix; never changes after publishing), title (3–120 chars), description (plain text with line breaks, up to 5,000 chars), category (fixed list: concert, comedy, theatre, workshop, sports, festival, conference, other), venue_name, venue_address, city, timezone (IANA name, default `Asia/Kolkata`), starts_at, ends_at (timestamptz in UTC; ends_at after starts_at), capacity (1–100,000), cover_image_key (nullable), status (draft | published | cancelled, CHECK constraint like users.role), published_at, cancelled_at, created_at, updated_at.
  - `ticket_tiers`: id, event_id (FK, cascade), name (1–60), description (optional, up to 300), price_paise (minimum 100, i.e. ₹1; free events are a later stretch goal), quantity (≥ 1), sale_starts_at and sale_ends_at (optional; the sale must end no later than the event starts), sort_order, created_at, updated_at. The sum of tier quantities must not exceed the event's capacity.
  - Inventory counters for holds and sales are not added now; Milestone 5 adds them with the hold design (D-014).
  - Organisers enter local date and time in the event's time zone; the API stores UTC and returns both UTC and the time zone so the UI can show local time.
  - Prices include all taxes and fees for now (no GST breakdown).

**D-027: Promo codes** · 2026-12-16 · Accepted
- Decision: `promo_codes`: id, event_id (FK, cascade), code (3–20 chars, letters/digits/hyphen, stored upper-case, unique per event), kind (percent | flat), value (percent 1–100, or flat amount in paise ≥ 100), max_uses (optional), valid_from / valid_until (optional), is_active, created_at, updated_at. Event-wide only. Usage counting and applying discounts happen at checkout in Milestone 5. A discount can never make a ticket cost less than ₹1.

**D-028: Publishing and editing rules** · 2026-12-16 · Accepted
- Decision: an event can be published only if it has a title, venue, city, a start time in the future, and at least one tier; a cover image is recommended but optional. Published events can still be edited (text, cover, venue, adding tiers); stricter rules for changing prices or quantities after sales arrive in Milestone 5. Cancelling sets status `cancelled` (the refund flow comes in Milestone 9). Drafts can be deleted; published or cancelled events cannot. Organisers see and edit only their own events (others get 404, not 403, so event IDs can't be probed); admins can see all.

**D-028b: Cover images** · 2026-12-16 · Accepted
- Decision: upload JPEG, PNG or WebP up to 5 MB; validate the real file type (not just the extension); strip metadata (EXIF/GPS) and convert to WebP at max 1600px wide with Pillow; generate the file name ourselves (never trust the uploaded name). A small storage interface with a local-disk implementation for development (files under a git-ignored `media/` folder, served at `/media/...`); a cloud implementation (e.g. S3-compatible) is added at deployment.

**D-029: Milestone 3 implementation choices (builder)** · 2026-12-16 · Accepted (builder; for the planning chat to review)
- Decision:
  - A draft needs a title, category, start and end times and capacity. Venue, address, city and description may stay empty until publishing (D-028 checks venue and city then).
  - Admins can read every event (`GET /api/organiser/events?all=true` lists all) but change only their own (403 on someone else's, since they already know it exists).
  - Changing an event's time zone keeps the wall-clock times (8:00 PM stays 8:00 PM in the new zone) for the event and for tier sale windows. Tier sale windows and promo validity are also entered in the event's local time.
  - A published event's start time can only move to another future time. A published event can't lose its last tier. Only published events can be cancelled (drafts are deleted instead). Cancelled events are read-only.
  - Sanity caps: a tier costs at most ₹10,00,000 and holds at most 1,00,000 tickets.
  - Promo codes: `PATCH` updates (including `is_active`), `POST …/deactivate` deactivates. The editor UI creates codes and switches them on or off; editing values and validity windows is API-only for now.
  - Services raise domain errors (`app/core/errors.py`); one handler turns them into 404/403/409/422. Field-level rule errors use FastAPI's validation shape, so the UI shows them next to the field.
  - Covers: images over 50 megapixels are refused (decompression-bomb guard); WebP quality 82; the old file is deleted when a cover is replaced or removed. The `events.organiser_id` FK uses `ON DELETE RESTRICT`.
