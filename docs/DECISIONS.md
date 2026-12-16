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
- Note: refined by D-046 (payments got their own module; seat and order changes still run in one transaction through booking's public settlement functions).

**D-005: Orders are confirmed only by a verified Razorpay webhook** · 2026-12-12 · Accepted
- Decision: never trust the frontend's "payment done". Check the webhook signature, and make handling idempotent so the same event twice creates no duplicate tickets.
- Note: refined by D-041 (a server-side check against Razorpay's API, after Checkout and by a cron, may confirm too; the browser's word alone never does).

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

**D-030: Review of builder choices** · 2026-12-16 · Accepted (planning chat)
- Decision: D-025 and D-029 are approved as written. The DESIGN.md assumptions that were listed as open questions are approved too: the desktop buyer layout (1120px container, checkout as a sticky side panel at ≥1024px), the 240px dashboard sidebar, and the scanner's "valid" result dismissing itself after 3 seconds.

**D-031: Public catalogue and event page** · 2026-12-16 · Accepted (planning chat)
- Decision:
  - **Public API (no login needed).** `GET /api/events` lists published events that haven't ended, soonest first. Filters: city, category, from/to date and `q` (search in title and venue). Cursor pagination, 20 per page. `GET /api/events/{slug}` returns a published or cancelled event with its tiers in sort order. Drafts return 404, except to their owner (preview) or an admin. Never expose promo codes, the organiser's email or internal IDs beyond what the page needs.
  - **Tier sale state.** Each tier has a computed `sale_state`: `on_sale`, `not_started` (with `sale_starts_at`) or `ended`. Real sold-out and remaining counts come with inventory in Milestone 5. The response is designed so a `remaining` field can be added then without breaking the frontend.
  - **Times** are always shown in the event's own time zone, with its label ("Sat, 24 Jan · 8:00 PM IST").
  - **Event page** is the DESIGN.md reference screen:
    - Hero: the marquee frame with twinkling bulbs, spotlights, the velvet curtain, back and share buttons, and the category chip. With a cover image, the cover fills the hero, darkened so the marquee frame and title stay readable (contrast must still pass). Without one, the drawn stage design is used as-is.
    - Below the hero: the date stub, the title, the time (and doors time, if given), the venue as a link to a Google Maps search, the description, the tiers as ticket stubs, and the checkout bar.
  - **Selection** is client-side only for now: at most 4 tickets per order across all tiers (D-016). The stepper stops at the limit and a short note explains why. Tiers that aren't on sale show their state instead of "Add".
  - **"Book N tickets":**
    - Logged out: go to /login, then come back to the same event with the selection kept.
    - Logged in: go to `/checkout?event=<slug>&<tier selections>`. For now that page is a placeholder showing the selection, the total and "Checkout opens in the next update". Real checkout is Milestone 5.
  - **Cancelled and past events:** a cancelled event shows a clear banner ("This event was cancelled") and no booking controls. An event that has ended shows "This event has ended".
  - **Share** uses the Web Share API when available, otherwise copies the link.
  - **Page titles:** `document.title` is set on every page. Social preview tags need server rendering, so they are a later improvement.

**D-032: Demo data** · 2026-12-16 · Accepted (planning chat)
- Decision: `make seed` creates demo data, idempotently and for development only:
  - a demo organiser (`demo-organiser@pravesh.local`, with the password printed by the command);
  - 4–5 published events in different cities and categories over the next weeks, with 2–3 tiers each, and one tier whose sale starts in the future;
  - one draft event and one cancelled event.
  
  It refuses to run when `APP_ENV=production`.

**D-033: Milestone 4 implementation choices (builder)** · 2026-12-16 · Accepted (builder; for the planning chat to review)
- Decision:
  - **Demo login email.** The demo organiser is `demo-organiser@example.com`, not `demo-organiser@pravesh.local` (this supersedes that one detail of D-032). The email check on register and login (pydantic `EmailStr`) refuses special-use domains such as `.local`, so the account could never log in. Loosening identity's validation for a demo account wasn't worth it. `example.com` is reserved for exactly this kind of placeholder.
  - **Demo seed behaviour.** Every run sets and prints a fresh random password, because only the password hash is stored, so an existing password can't be shown again. The demo events use fixed `demo-…` slugs. Tiers are matched by name, so their ids stay stable across runs. Dates move forward on each run so the events stay upcoming. Two events get drawn, flat covers that go through the normal upload pipeline. The seed lives in `app/seed.py`, outside the modules, because it composes identity and events (like `app/main.py`). It uses `identity.service.upsert_organiser`, which exists only for the seed.
  - **Identity additions.** `optional_user` / `OptionalUser` (a user or None, never raises) is a new public dependency, used only for the owner and admin draft preview.
  - **Sale state:**
    - With no sale end set, a tier stays on sale until the event starts.
    - The edges are exact: a tier is on sale from its opening instant and has ended at its closing instant.
    - Every tier of a cancelled event reports `ended`, and the event has no "from" price.
  - **Listing:**
    - Events already under way (started but not ended) are still listed.
    - The city filter ignores case, and cities differing only in case are grouped.
    - `from`/`to` compare each event's own local calendar date (00:30 IST on 10 Jan counts as 10 Jan).
    - `q` matches the title or venue name as literal text (`%` and `_` are not wildcards).
    - The page cursor encodes (starts_at, id).
    - New endpoint `GET /api/events/filters` returns the cities and categories that have upcoming events, for the filter chips.
  - **Database index.** A new (status, starts_at) index replaces the single-column status index. No city index: city is filtered within the small set of upcoming events.
  - **Event page:**
    - The page follows D-031's order (description before tickets).
    - The marquee reads "<venue> presents", then an italic line chosen by category ("An evening of comedy"), then the title, then the first sentence of the description as the tagline. Long titles step down in size to fit two lines.
    - There is no doors-time field yet, so the time line shows the start and "Until <end>".
    - DESIGN.md's "We hold your seats for 10 minutes" note is left out until holds exist (Milestone 5).
    - In a draft preview, tiers are shown without controls and the CTA says "Booking opens once published".
  - **Selection** travels in the URL as `t=<tier id>:<quantity>`. It is checked when read (only existing tiers that are on sale, at most 4 in total), so a hand-edited link can't get past the rules. `/checkout` needs a login. Unknown pages show a not-found page.
  - **Discover:**
    - The date filter offers presets (Today, This weekend, Next 7 days, This month) based on the browser's calendar.
    - Search runs 300ms after typing stops.
    - Filters live in the URL, so a filtered list can be shared.
    - Loading placeholders are static, with no shimmer.

**D-034: Review of D-033** · 2026-12-16 · Accepted (planning chat)
- Decision: D-033 (the Milestone 4 builder choices, including the `@example.com` demo login) is approved as written.

**D-035: Inventory counters** · 2026-12-16 · Accepted (planning chat)
- Decision: refines D-014 on the same principle: Postgres is the only source of truth, and each step happens in one transaction.
  - `ticket_tiers` gains `reserved_count` (active holds plus sold) and `sold_count`, both ≥ 0, with CHECKs `reserved_count <= quantity` and `sold_count <= reserved_count`.
  - **Reserving** is a single conditional statement per tier: `UPDATE ticket_tiers SET reserved_count = reserved_count + :q WHERE id = :id AND reserved_count + :q <= quantity RETURNING …`. Zero rows means there aren't enough seats. The tiers in one order are updated in a fixed order (sorted by id) to avoid deadlocks. No network calls inside the transaction.
  - **Releasing expired holds:**
    - An ARQ cron job runs every 30 seconds. It works in batches (`SELECT … FOR UPDATE SKIP LOCKED`), marks each order expired and subtracts its quantities.
    - Checkout also releases expired holds inline for the tiers it needs before deciding "sold out", so seats come back on time even if the worker is late.
    - Releasing is idempotent: an order is released at most once.
  - **Remaining** = quantity − reserved_count. The public API adds `remaining` and a `sold_out` sale state. The event page shows "Sold out", and "Only N left" when remaining ≤ 10 or ≤ 10% of quantity.

**D-036: Orders as holds** · 2026-12-16 · Accepted (planning chat)
- Decision:
  - `orders`: id, user_id, event_id, status (`pending_payment` | `paid` | `expired` | `cancelled` | `refunded`), hold_expires_at, subtotal_paise, discount_paise, total_paise, promo_code_id (nullable), currency (`INR`), idempotency_key, razorpay_order_id (nullable, used in Milestone 6), paid_at, cancelled_at, created_at, updated_at. A `pending_payment` order **is** the hold. D-014's hold states map like this: active = `pending_payment`, converted = `paid`, expired = `expired`, released = `cancelled`.
  - `order_items`: id, order_id, tier_id, quantity, plus unit_price_paise and tier_name snapshotted at hold time.
  - **One active hold per buyer per event** (D-016) is enforced by a partial unique index on `orders(user_id, event_id) WHERE status = 'pending_payment'`. Before creating a hold, the buyer's own expired pending order for that event is released inline.
  - At most 4 tickets per order (D-016). The hold length is a setting, `HOLD_MINUTES`, default 10.
  - **Idempotency:** the client sends an `Idempotency-Key` header, unique per user. The same key with the same request returns the same order. The same key with a different request is 409.

**D-037: Pricing and promo usage** · 2026-12-16 · Accepted (planning chat)
- Decision:
  - The server calculates every price from the tiers (it never trusts client prices) and snapshots it on the order.
  - `promo_codes` gains `used_count`. A promo use is reserved in the same transaction with a conditional update (`used_count < max_uses` when max_uses is set), and given back when the hold expires or is cancelled.
  - Checked at hold time: the code is active, inside its validity window, belongs to this event, and the buyer hasn't already used it on a pending or paid order.
  - Percent discounts round down to whole paise. A discount never makes the order cost less than ₹1 per ticket.
  - `POST /api/checkout/quote` returns the same calculation without reserving anything, so the UI can show the discount before reserving.

**D-038: Organiser guardrails once seats are reserved** · 2026-12-16 · Accepted (planning chat)
- Decision:
  - A tier's quantity can't go below its reserved_count, and a tier with reserved_count > 0 can't be deleted.
  - Price changes are allowed but only affect new orders; existing orders keep their snapshot.
  - Cancelling an event releases all of its pending holds. Paid orders are handled by refunds in Milestone 9.

**D-039: Milestone 5 implementation choices (builder)** · 2026-12-16 · Accepted (builder; for the planning chat to review)
- Decision: choices made while building D-035 to D-038, all within those decisions:
  - **Module boundary:**
    - Booking touches tiers and promo codes only through `app/modules/events/inventory.py`: conditional-update functions that run in booking's transaction.
    - Cancelling an event releases holds through a hook registry (`events/hooks.py`). Booking registers its release function at import, and `cancel_event` runs the hooks before it commits. The dependency stays one way (booking → events).
  - **Cancel race:** the reservation transaction takes a share lock on the event row (`FOR SHARE`). Cancelling takes the row lock that organiser writes already use. A hold therefore either commits before the cancel, and the cancel's hook releases it, or it waits and then sees "cancelled". No hold can survive a cancellation.
  - **Lock order everywhere:** event row, then orders, then tiers in id order, then promo codes.
  - **Inline release** frees *all* expired holds of the event being booked, not only the tiers in the request (a superset of D-035; simpler and still cheap). Reading or listing orders also releases the buyer's expired holds, so nobody sees a stale "on hold". Releasing locks orders `FOR UPDATE`, re-checks `pending_payment` and adds up the decrements before applying them.
  - **Extra columns:**
    - `orders.request_hash` (SHA-256 of the canonical request) tells "same retry" from "same key, different request".
    - `orders.promo_code` keeps the code text for display.
    - `order_items.position` keeps the line order.
    - `order_items.tier_id` is `ON DELETE SET NULL`, so a tier with no live holds can still be deleted and the order keeps its copied name.
    - `orders.event_id` and `user_id` are `RESTRICT`.
    - CHECK `total = subtotal − discount`, and item quantity 1–4.
  - **Promo once per buyer** is checked inside the reservation transaction. Two simultaneous holds by one buyer for one event are impossible anyway (the partial unique index), so a race can't use a code twice.
  - **Errors:**
    - Sold out is 409, with one entry per short tier at `loc ["body","items",<tier id>]` ("Only 1 left for General." / "General is sold out.").
    - A second hold is 409 with the blocking `order_id`.
    - Limits and tier rules are 422 on `items`; promo problems are 422 on `promo_code`.
    - An event that has started is 422 "sales have closed".
    - Cancelling a paid order is 409. Cancelling a hold that has already expired marks it `expired`.
  - **Promo guardrail:** `max_uses` can't be set below `used_count` (the same idea as D-038 for tiers).
  - **Public tiers** get `low_stock` worked out by the server (the D-035 rule), so the web app doesn't repeat the threshold. `price_from` skips sold-out tiers.
  - **Web:**
    - `/checkout?order=<id>` shows a hold, so a refresh keeps the countdown.
    - The countdown uses `server_now` from each order response to correct for a wrong device clock.
    - At 00:00 the page asks the server every 2 seconds until the order says expired.
    - The Idempotency-Key is stored in sessionStorage per (event, items, promo) and cleared once a hold succeeds. A retry after a lost answer reuses it, and a later checkout of the same seats gets a new one.
    - "Pay ₹X" only explains that payment arrives in Milestone 6.

**D-040: Review of D-039** · 2026-12-16 · Accepted (planning chat)
- Decision: D-039 (the Milestone 5 builder choices) is approved as written.

**D-041: How an order becomes paid** · 2026-12-16 · Accepted (planning chat)
- Decision: refines D-005: an order is never paid on the browser's word alone. Two server-verified paths both call one idempotent function, `confirm_payment`:
  1. **The Razorpay webhook** (`payment.captured` and `order.paid`; `payment.failed` is only recorded).
     - `X-Razorpay-Signature` is checked before parsing: HMAC-SHA256 of the raw body with `RAZORPAY_WEBHOOK_SECRET`, compared in constant time.
     - Duplicates are caught by inserting the `x-razorpay-event-id` header into `webhook_events` in the same transaction as the processing. A duplicate does nothing and still gets 200.
     - The webhook answers within a few seconds; slow work (refunds) goes to ARQ jobs.
     - The webhook path skips the Origin check (D-020) and has no session.
  2. **A server-side check against Razorpay's API:**
     - (a) When Checkout's handler reports success, `POST /api/payments/verify` checks the payment signature (HMAC-SHA256 of `"<razorpay_order_id>|<razorpay_payment_id>"` with the key secret). It then fetches the payment from Razorpay and confirms only if it is captured with the right amount and currency.
     - (b) An ARQ cron every 2 minutes looks at pending orders older than 2 minutes that have a `razorpay_order_id`, and fetches each order's payments from Razorpay.

     This covers missed webhooks, and local development without a public webhook URL.
  - `confirm_payment` checks four things: the payment belongs to our `razorpay_order_id`, the amount equals the order total in paise, the currency is INR, and the status is captured. A wrong amount or currency never confirms; it is recorded and logged for manual review. Confirming the same payment twice (webhook, verify and cron) changes nothing the second time.

**D-042: Payments data** · 2026-12-16 · Accepted (planning chat)
- Decision:
  - The `payments` table has: id, order_id, razorpay_payment_id (unique), razorpay_order_id, amount_paise, currency, status (`created`|`authorized`|`captured`|`failed`|`refunded`), method, error_code, error_description, refund_id, refunded_at, created_at and updated_at.
  - The `webhook_events` table has: event_id (primary key), event_type, received_at and processed_at.
  - Orders gain nothing new; they use the existing `razorpay_order_id`.
  - When paid: `order.status = paid`, `paid_at` is set, each tier's `sold_count += quantity` (`reserved_count` already counts those seats), and the promo use is kept.

**D-043: Creating the Razorpay order** · 2026-12-16 · Accepted (planning chat)
- Decision: `POST /api/orders/{id}/pay` works on a pending hold that hasn't expired.
  - It locks the order row and reuses `razorpay_order_id` if there is one. Otherwise it creates a Razorpay order (amount = total_paise, currency INR, receipt = our order id, notes with our order id) and stores its id.
  - The network call never happens inside a seat-reservation transaction.
  - It returns what Checkout needs: key_id, razorpay_order_id, amount, currency, name "Pravesh", description (the event title), prefill (the buyer's name and email) and timeout (the seconds left on the hold).
  - It refuses if the hold has expired or less than 30 seconds remain.

**D-044: Late and invalid payments** · 2026-12-16 · Accepted (planning chat)
- Decision: implements D-015.
  - If a captured payment arrives for an order that has expired or been cancelled, the seats are taken again in one transaction, with the same conditional update as a hold. The promo use is taken too, without the max_uses limit, because the buyer already paid the discounted price. If that works, the order becomes paid.
  - If the seats are gone, or the event is cancelled, the order is marked refund pending and an ARQ job is queued. The job issues a full refund through Razorpay's Refunds API (with Razorpay's refund idempotency header), then marks the payment and the order refunded.
  - The refund email comes in Milestone 7; a clear TODO marks the place.

**D-045: Test-mode guard and config** · 2026-12-16 · Accepted (planning chat)
- Decision:
  - Settings: `RAZORPAY_KEY_ID`, `RAZORPAY_KEY_SECRET` and `RAZORPAY_WEBHOOK_SECRET`. If any of them is set and `RAZORPAY_KEY_ID` doesn't start with `rzp_test_`, the app refuses to start.
  - If keys are missing, the payment endpoints return a clear "Payments aren't set up" error, and the UI shows it.
  - Razorpay is called with httpx (async, Basic auth, 10-second timeout), not the synchronous SDK. All calls go through one small client module, which the tests mock.
  - Secrets and full card data are never logged.

**D-046: Milestone 6 implementation choices (builder)** · 2026-12-16 · Accepted (builder; for the planning chat to review)
- Decision: choices made while building D-041 to D-045, within those decisions:
  - **Module boundary (refines D-004):** payments live in their own `payments` module, as the Milestone 6 brief asked. D-004 said payments would stay inside `booking`; its reason (one transaction for seats and orders) still holds, because every order and seat change goes through booking's public `booking/settlement.py`, inside the payments transaction. `settlement` is the only booking code that payments calls. Events are reached only through `events/inventory.py` (new: `sell_seats`, `retake_promo_use`).
  - **One decision function:** D-041's `confirm_payment` is `payments.service.apply_payment`. The webhook, verify and the cron all call it.
    - It share-locks the event row, then locks the order row (the D-039 lock order), so simultaneous confirmations of one order queue up.
    - It records the payment, and a payment already seen as `captured` changes nothing.
    - Payment status only moves forward: once `captured`, a late `payment.failed` or `authorized` doesn't overwrite it, because webhooks arrive in any order and Razorpay says a failed UPI payment can still be captured later.
  - **Extra columns on `payments`:**
    - `review_note`: why a captured payment was not accepted (wrong amount or currency), for manual review.
    - `refund_requested_at`: set when a refund is decided. The reconcile cron re-queues any refund requested more than 2 minutes ago that hasn't completed, so a lost job (Redis down) is retried.
  - **New order status `refund_pending`** (D-044's "refunded-pending"), added to the orders CHECK. Cancelling such an order is refused, like a paid one.
  - **Extra index:** a partial unique index on `orders.razorpay_order_id` (where not null). Webhooks and the cron look orders up by it.
  - **A second captured payment for an order that is already paid** (for example, the buyer paid twice) is refunded in full. The order stays paid.
  - **Reconcile scope** goes a little beyond D-041(b). It also checks orders that expired or were cancelled in the last 60 minutes and have a Razorpay order, so a payment made just before expiry whose webhook was lost is still found (and then honoured or refunded under D-044). Each run does at most 50 orders.
  - **Late payments:** the seats are taken again all-or-nothing (a savepoint), and only while the event is `published`. A deleted tier means a refund.
    - The promo use is taken again ignoring `is_active` and the validity window. The database CHECK `used_count <= max_uses` (D-037) still stands, so when the code is fully used the order is honoured without counting that use. That is rare; Milestone 9 refunds should keep it in mind.
  - **Refund job:** `X-Refund-Idempotency: pravesh-refund-<payment id>`, a full refund (no amount), and an ARQ job id `refund:<payment id>`. The payment is marked refunded once Razorpay accepts the refund (the refund may still be `pending` on Razorpay's side; `refund.processed` comes later). A refund job holds no database transaction open during the network call.
  - **Pay endpoint:**
    - It holds the order row lock during the one Razorpay call (at most 10 seconds), so two clicks can't create two Razorpay orders. No seats are locked during the call.
    - Expired holds, holds with less than 30 seconds left, and paid orders get 409 with a message.
    - If Razorpay fails, the answer is 502 and nothing is stored, so the next click tries again.
  - **Error shapes:** a bad signature is 400 (webhook and verify). Missing keys are 503 with `code: "payments_not_configured"`. A Razorpay failure is 502 ("We couldn't reach the payment service…").
  - **Verify answer:** `{order_id, status}`, where status is `paid`, `processing` (not captured yet) or the order's own status.
  - **Unknown Razorpay orders** (for example, another app on the same account) are acknowledged with 200 and ignored.
  - **Web:**
    - `checkout.js` is loaded on the first "Pay", once.
    - Checkout's theme is Marquee Gold, and its `timeout` is the hold's seconds left.
    - After success the page asks for the order every 2 seconds for up to 60 seconds, then shows "Still confirming" with "Check again".
    - Cancel is hidden while confirming.
    - The confirmation ("You're in!") is the one celebratory entrance, documented in DESIGN.md (Motion), and instant with reduced motion.
    - The account's order rows link to the order page for paid and refunded orders.
