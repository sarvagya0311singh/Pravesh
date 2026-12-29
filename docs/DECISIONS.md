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

**D-047: Review of D-046** · 2026-12-16 · Accepted (planning chat)
- Decision: D-046 (the Milestone 6 builder choices) is approved as written.

**D-048: Tickets** · 2026-12-16 · Accepted (planning chat)
- Decision: a new `tickets` module.
  - The `tickets` table has: id, order_id, order_item_id, event_id, tier_id, user_id, code, status (`valid` | `used` | `void`), issued_at, checked_in_at, checked_in_by (nullable, for Milestone 8), voided_at, void_reason, created_at and updated_at.
  - `code` is a unique short code for manual entry: 8 characters of Crockford base32 from a cryptographic random source, shown as `XXXX-XXXX`.
  - One ticket per seat. Tickets are created inside the same transaction that marks an order paid (payments settlement calls a tickets public function), idempotently: unique (order_item_id, seat_number), so repeated confirmations never create extra tickets.
  - When an order becomes refunded (late payment, double payment, Milestone 9 refunds) or its event is cancelled, its tickets become void in the same transaction.

**D-049: QR token** · 2026-12-16 · Accepted (planning chat)
- Decision: QR tokens are signed with Ed25519 (the `cryptography` library), so a scanner can check them with only the public key (offline scanning is a stretch goal).
  - Format: base64url without padding of a version byte, a key id byte, the ticket id (16 bytes), the event id (16 bytes), then the 64-byte signature over everything before it. The QR text is `PV1.` followed by that string.
  - No personal data in the token. The token proves authenticity only: whether a ticket is valid (not used, not void, the right event) always comes from the database.
  - Settings: `TICKET_SIGNING_KEY` (base64 private key) and `TICKET_KEY_ID`. `make ticket-key` prints a new key. In development, if it is unset, a key is generated into a git-ignored local file on first use, with a warning.
  - `GET /api/tickets/public-keys` lists the public key(s) by key id, for the scanner. The private key is never logged.
- Note: supersedes the "PyJWT-signed payloads" line in the original stack (ARCHITECTURE).

**D-050: Email with an outbox** · 2026-12-16 · Accepted (planning chat)
- Decision: a new `notify` module.
  - The `notifications` table has: id, kind (`ticket_confirmation` | `refund_notice` | `verify_email` | `password_reset`), user_id, ref_id (an order or token reference), status (`pending` | `sent` | `failed`), attempts, last_error, next_attempt_at, sent_at and created_at; unique (kind, ref_id), so the same email is never queued twice.
  - Rows are inserted in the same transaction as the business change (order paid, refund decided, sign-up, reset request). After the commit an ARQ job sends it right away; an ARQ cron every 30 seconds also sends any pending rows (`SKIP LOCKED`), with retries and backoff up to 5 attempts, then `failed`.
  - Sending goes through an `EmailSender` interface: `ResendSender` when `RESEND_API_KEY` is set (with Resend's idempotency key, keyed on the notification id) and `OutboxFileSender` for development (writes each email as an `.html` file into a git-ignored outbox folder and logs its path). `EMAIL_FROM` defaults to Resend's test sender.
  - Templates: Jinja2 with autoescape on, simple email-safe HTML (inline styles, tables) in DESIGN.md's colours and tone, plus a plain-text version.

**D-051: Emails in Milestone 7** · 2026-12-16 · Accepted (planning chat)
- Decision:
  - **Ticket confirmation** (on paid): the event, the date and time in the event's time zone, the venue, the order summary, each ticket's code and its QR as an inline PNG (made on the server with `segno`), and a "View your tickets" link.
  - **Refund notice:** when an automatic refund happens (late payment with no seats, double payment, cancelled event), in plain words, with the amount and that it may take a few days to reach the bank.
  - **Email verification (D-024):** on sign-up with a password, a link valid for 24 hours; verifying sets `email_verified_at`. Logging in is still allowed while unverified for now; the account page shows a "Verify your email" notice with a resend button (rate-limited).
  - **Password reset (D-024):** "Forgot password?" always answers the same way whether or not the account exists; the link is valid for 1 hour and works once; setting a new password logs out all other sessions. Rate-limited per email and per IP.
  - **Tokens for verify and reset:** 32 random bytes; only the SHA-256 hash is stored, in a small `auth_tokens` table (id, user_id, purpose, token_hash, expires_at, used_at, created_at).

**D-052: Milestone 7 implementation choices (builder)** · 2026-12-16 · Accepted (builder; for the planning chat to review)
- Decision: choices made while building D-048 to D-051, within those decisions:
  - **Where tickets are issued:** `payments.service.apply_payment` calls `tickets.issue_for_order` right after booking's settlement marks the order paid, in the same transaction. Payments hands tickets a `PaidOrder` (order, event, buyer and items), so tickets never reads booking's tables and booking doesn't import tickets.
  - **Extra ticket columns:**
    - `seat_number` (1..quantity within an order item), needed for the unique (order_item_id, seat_number);
    - `tier_name`, a snapshot like order_items has.
  - `tier_id` is `SET NULL` like order_items. The code is stored without the dash, with a CHECK on the alphabet. If a random code ever repeats, the insert skips it and the seat gets a new code (up to 5 tries).
  - **Voiding:**
    - Cancelling an event voids all its tickets through the events cancel hook (`void_reason = event_cancelled`); the paid orders themselves wait for Milestone 9 refunds.
    - The refund job voids an order's tickets when that order becomes `refunded` (`void_reason = refunded`). That is the path Milestone 9 refunds will use.
    - **A double payment refunds only the extra payment:** the order stays paid and its tickets stay valid (D-046). The buyer still gets a refund notice explaining that.
  - **QR tokens are made when shown, not stored on the ticket:** the same ticket always gives the same token. The list API carries no tokens. A void ticket's API answer has `qr: null`, so there is nothing to scan.
  - **Key format and rotation:** `TICKET_SIGNING_KEY` is base64 (url-safe or standard) of the raw 32-byte Ed25519 private key. The development key file is `.ticket-signing-key` at the repo root, created owner-only and atomically, so two processes never make two keys. One key id is live; rotating later means listing the old public key under its id in `public-keys`.
  - **Notifications:**
    - Extra column `payload` (JSONB): the template's data, captured by the module making the change. Rendering never reads other modules' tables, and an email shows what was true when it was queued. For verify and reset emails it holds the one-time link (needed because only the token's hash is stored) and is wiped once the email is sent or has failed.
    - `ref_id`s: the order id for ticket confirmations; the payment id for refund notices (each refunded payment gets its own email); the auth token id for verify and reset emails (each new link is a new email).
    - The new rows are handed to `send_soon` only if their transaction committed (SQLAlchemy session events).
  - **Delivery:**
    - The row lock is held during the send (at most 10 seconds), which is what makes "job and cron at once" send once.
    - The Resend idempotency key is `notification-<id>`.
    - Backoff is 30 seconds, 2 minutes, 10 minutes and 30 minutes; the fifth failure is final.
    - Errors that can't succeed later (Resend 4xx other than 409 and 429, such as the test sender's "only to your own address" 403, or a deleted account) fail at once.
    - The cron runs at :10 and :40 each minute, up to 50 emails a run.
    - `OutboxFileSender` is used whenever `RESEND_API_KEY` is empty.
  - **Emails:**
    - Same dark lobby look as the app, with the QR on white and the event time in the event's zone, named ("7:30 PM IST").
    - The refund notice is queued when the refund is decided (D-050). It has three wordings: seats gone, event cancelled, extra payment.
    - Images are 456px PNGs shown at 200px.
  - **Verify and reset:**
    - The link opens a page that POSTs the token, so mail scanners that prefetch links don't use it up. Verifying also works when logged out.
    - Resending the verify link: 3 an hour per user, 409 if already verified.
    - Reset requests: over 10 an hour per IP gives 429; over 3 an hour per email still gets the same answer but sends nothing, which would otherwise reveal that the account exists.
    - Using a reset link retires the user's other reset links, logs out every session except the browser making the request (if it is the same user), and marks the email verified.
    - A Google-only account can use reset to set its first password.
    - The form lives at `/forgot-password`, linked from `/login`.
  - **Backfill:** the migration issues tickets for orders already paid (test payments from Milestone 6), void if their event was cancelled, with no emails. It's done in the migration so both machines get it from `make migrate`.
  - **Web:**
    - QR codes are drawn in the browser with `uqr` (small, no dependencies) as one SVG path.
    - New DESIGN.md tokens QR Ink and QR Paper, the only light surface in the app.
    - "My tickets" is in the buyer header and the account page header.
    - The confirmation screen links to `/tickets`.
  - **Resend, from its docs (2026-12-16):**
    - A User-Agent is required (`pravesh/0.7`).
    - `Idempotency-Key` is kept for 24 hours.
    - Inline images are attachments with `content_id`, referenced as `cid:`.
    - Without a verified domain, `onboarding@resend.dev` only sends to the Resend account's own address.

**D-053: Review of D-052** · 2026-12-16 · Accepted (planning chat)
- Decision: D-052 is approved as written. Each development machine has its own ticket signing key, so tickets made on one machine don't verify on the other. Production uses one key.

**D-054: Check-in staff** · 2026-12-16 · Accepted (planning chat)
- Decision: check-in staff are assigned per event (D-021).
  - `event_staff` (event_id, user_id, added_by, created_at; unique (event_id, user_id)) and `staff_invites` (id, event_id, email, token_hash, invited_by, expires_at after 7 days, accepted_at, created_at).
  - The organiser invites people by email from the event editor. The invite email (notify outbox, new kind `staff_invite`) links to `/staff/accept?token=…`. Accepting needs a login with that same email, then adds the user to `event_staff`.
  - Organisers can list and remove staff and pending invites.
  - Who can scan an event: its organiser, admins, and its event staff. Staff see only the scanner for their events, nothing else of the organiser area.

**D-055: Check-in rules** · 2026-12-16 · Accepted (planning chat)
- Decision: new check-in endpoints in the tickets module.
  - `POST /api/checkin/{event_id}/scan` with either a QR token or a short code:
    - check the token's signature (or look up the code), and that the ticket belongs to this event;
    - then ONE conditional statement: `UPDATE tickets SET status='used', checked_in_at=now, checked_in_by=:user WHERE id=:id AND event_id=:event AND status='valid' RETURNING …`;
    - zero rows means already used (with when, and the staff member's display name only), void (with the reason), or not found;
    - so when two devices scan the same ticket at once, exactly one gets "valid".
  - Results: `valid` | `already_used` | `void` | `wrong_event` | `invalid`. A valid result shows the tier name and the buyer's first name, and nothing else personal.
  - Scanning works from 12 hours before the event starts until 6 hours after it ends. Outside that window the API refuses with a clear message. Cancelled events can't be scanned.
  - Undo: the organiser (or an admin) can undo a check-in (back to valid), recorded with who and when, for mistakes at the door. Staff can't undo.
  - A per-user rate limit on scans (about 20 per 10 seconds), so short codes can't be guessed in bulk.
  - `GET /api/checkin/{event_id}/stats`: checked in, total valid tickets, per tier, and the last 10 scans (for the scanner and the Milestone 9 dashboard).
  - `GET /api/checkin/events`: the events the current user may scan (today and upcoming).

**D-056: Scanner PWA** · 2026-12-16 · Accepted (planning chat)
- Decision:
  - Routes: `/scan` (pick an event) and `/scan/:eventId` (the scanner), for anyone allowed to scan.
  - Camera scanning with the browser's BarcodeDetector where available, and a maintained, small polyfill or library otherwise. Rear camera by default, a torch toggle where supported, and a manual code field (XXXX-XXXX).
  - Result screen per DESIGN.md: full-screen, huge and unmistakable.
    - Green "Valid" with the tier and first name dismisses itself after 3 seconds (D-030).
    - Red results (already used with time and by whom, void with the reason, wrong event, invalid) stay until tapped.
    - Different vibration patterns for valid and invalid where supported. Readable in a dark venue.
    - The same QR is ignored for 3 seconds after a result, so one ticket isn't scanned twice by accident.
  - A live "checked in / total" counter at the top, refreshed after each scan and every 15 seconds.
  - Installable PWA: a web manifest (name "Pravesh Scanner", icons, a dark theme colour) and a service worker that caches the app shell and the public keys. Offline: a clear "No connection, scans can't be checked" banner, and no faked results (real offline scanning is a later stretch goal).
  - The organiser editor gets a "Check-in staff" section (invite by email, list, remove, pending invites) and an "Open scanner" link.

**D-057: Milestone 8 implementation choices (builder)** · 2026-12-16 · Accepted (builder; for the planning chat to review)
- Decision: choices made while building D-054 to D-056, within those decisions:
  - **Where staff live:** `event_staff` and `staff_invites` are in the **events** module (staff are a property of the event), with `events/staff.py` (invites, acceptance, and the public `scan_access` and `scannable_events` that the tickets module asks) and `events/staff_router.py`. The check-in API and its rules are in the **tickets** module (`tickets/checkin.py`, `tickets/checkin_router.py`), as D-055 says.
  - **A scan log table, `ticket_checkins`:** id, event_id, ticket_id (null when no ticket of this event matched), scanned_by, result (`valid` | `already_used` | `void` | `wrong_event` | `invalid` | `undone`) and created_at. Every scan and every undo is recorded in the same transaction as the ticket update. It gives the "last 10 scans" (failed ones included, which help at the door) and the "who and when" of undos. The ticket row keeps only its current state (`checked_in_at` and `checked_in_by` are cleared by an undo).
  - **Emails to people without an account:** `notifications.user_id` became nullable, with a new `to_email` and a CHECK that one of them is set. `staff_invite` emails use `to_email`. Like the other link emails, their payload is wiped once sent.
  - **Invites:**
    - The address is stored lower case. Inviting the same address again deletes the pending invite and sends a new link (only the newest works).
    - Inviting yourself (the organiser), someone already on the staff, or to a cancelled event is refused (409).
    - Up to 20 invites an hour per organiser (429).
    - Only the event's own organiser can invite or remove staff. Admins can view the list, as with the rest of an event they don't own (D-028).
    - Accepting needs the logged-in account's email to equal the invited one. Otherwise 403 with a masked hint ("d***@example.com").
    - A used, expired, cancelled or unknown link gives 400. Accepting is one conditional UPDATE, so two tabs can't both use one link.
    - The accept page offers "Log out" when the wrong account is logged in.
    - Removing staff takes effect on their next scan (access is checked on every request).
  - **Who may scan:** a user who may not scan an event gets 404 for it (no probing of event ids). Not logged in gives 401. The `/api/checkin/events` list shows the user's own and staffed **published** events that end less than 6 hours ago, soonest first. For admins it shows their own and staffed events too, though they can open any event's scanner by its address.
  - **Scan details:**
    - The rate limit is 20 scans per 10 seconds per user (429). It counts every scan, before the access check.
    - A typed code is normalised (dashes and spaces dropped, upper case, O→0, I/L→1). A code that belongs to another event's ticket is `wrong_event`, so is a genuine token for another event. Tampered tokens, unknown codes and genuine signatures for tickets that don't exist are `invalid`.
    - `already_used` shows the check-in time and the scanner's display name (`users.name`). `valid` shows the first word of the buyer's name.
    - Window and cancelled-event refusals are 409 with the time in the event's zone. Unpublished events are refused too.
    - Undo returns 409 when the ticket isn't checked in and 403 for staff.
  - **Stats:** `total` counts valid and used tickets (void ones don't count). Per tier, grouped by the ticket's tier name snapshot, alphabetically. Tiers with only void tickets are left out.
  - **Web:**
    - QR reading uses the native BarcodeDetector when it supports QR. Otherwise it uses **`barcode-detector` 3.2** (a ponyfill on ZXing compiled to WebAssembly). It is actively maintained (released December 2026), about 50 KB of JS plus a 940 KB .wasm, and loaded only when needed. The .wasm is served with the app, not from a CDN. `qr-scanner` was passed over: no release since 2022.
    - The camera is read about 7 times a second.
    - "Couldn't check" results (no connection, window closed, rate limit) are a neutral Raised screen, not red or green, because they aren't a verdict on the ticket.
    - Organisers undo from the "Already used" screen.
    - Vibration: 120ms for valid, three 200ms pulses otherwise.
  - **PWA:**
    - `vite-plugin-pwa` 2.0 generates the service worker. It precaches the app shell (including the .wasm) and keeps `/api/tickets/public-keys` (network first, 30 days). Nothing else from `/api` is cached.
    - One manifest for the whole site, named "Pravesh Scanner", starting at `/scan`.
    - The service worker is only in built apps. `make frontend-preview` builds the app and serves it on the frontend port with the same `/api` proxy, for installing on a phone.
    - The Vite dev and preview servers accept `*.trycloudflare.com` hosts for phone testing over a tunnel.
  - **Routes:** `/scan`, `/scan/:eventId` and `/staff/accept` need a login but no role; the API decides which events each user can scan.

**D-058: Review of D-057** · 2026-12-16 · Accepted (planning chat)
- Decision: D-057 (the Milestone 8 builder choices) is approved as written.

**D-059: Organiser dashboard** · 2026-12-16 · Accepted (planning chat)
- Decision: for the event's organiser and admins; staff never.
  - **Per event** (`/organiser/events/:id/dashboard`):
    - tickets sold, held and remaining per tier (from the counters);
    - money: gross paid, refunded and net (from payments, in ₹ with Indian grouping);
    - orders by status;
    - sales over time: tickets per day in the event's time zone, as a simple bar chart;
    - live check-in (checked in / total, per tier, last scans), refreshing every 10 seconds;
    - recent orders.
  - **Overview** (`/organiser`): the events list gains sold / capacity, net revenue and a status per event, plus totals across upcoming events.
  - All numbers come from SQL aggregates on the server (one dashboard endpoint per event, one overview endpoint), never summed in the browser.

**D-060: Attendees and CSV** · 2026-12-16 · Accepted (planning chat)
- Decision:
  - **Attendee list per event:** one row per ticket: code, tier, ticket status, checked-in time and by whom, buyer name and email, order id, paid at.
    - Search (name, email, code), filter by tier and status, and pagination.
    - Visible only to the event's organiser and admins (staff see nothing but the scanner).
  - **CSV exports:** attendees and orders.
    - Streamed, UTF-8 with a BOM (so Excel opens it correctly).
    - Times in the event's time zone; amounts in rupees with two decimals.
    - File name `<event-slug>-attendees-<date>.csv`.
    - **Formula injection:** any cell starting with `=`, `+`, `-`, `@`, a tab or a carriage return gets a leading apostrophe.
    - Exports are logged (who, when) and rate-limited.

**D-061: Organiser refunds** · 2026-12-16 · Accepted (planning chat)
- Decision:
  - Full refund of one paid order (partial refunds are out of scope), by its organiser or an admin, with a required reason (free text, up to 200 characters) and a confirmation step in the UI.
  - **In one transaction:**
    - lock the order (only paid orders; `refund_pending` and `refunded` are refused, so a double click refunds once);
    - set it to `refund_pending`;
    - void its tickets (`void_reason` `organiser_refund`), so they can't be used at the door;
    - if the event hasn't started, give the seats back (`reserved_count` and `sold_count` down by the quantities) so they can be sold again;
    - give the promo use back only if that order's use was actually counted (D-046 edge: a flag on the order says whether its promo use was counted, backfilled sensibly);
    - queue the refund notice email (refunded by the organiser, with the reason).
  - The money moves through the existing refund job (the Refunds API with the refund idempotency header, D-046), which marks the payment and the order refunded once Razorpay accepts it.
  - **Refund webhooks:** Razorpay's refund processed and failed events go through the existing signed, deduplicated webhook. A failed refund:
    - marks the payment `refund_failed` (a new state);
    - shows a clear warning on the dashboard, with a "Retry refund" button for the organiser and admins;
    - never makes the tickets valid again.

**D-062: Cancelling an event refunds everyone** · 2026-12-16 · Accepted (planning chat)
- Decision: cancelling a published event (D-028) now also moves every paid order to `refund_pending` and queues one refund job per payment (batched, idempotent), with the "event cancelled" refund notice. Tickets are already voided by the cancel hook (D-052). The organiser sees refund progress on the dashboard.
- Note: completes the refund flow that D-028 and D-038 left for Milestone 9.

**D-063: Minimal admin** · 2026-12-16 · Accepted (planning chat)
- Decision: `/admin`, for admins only.
  - Search users by email or name, and suspend or reactivate them. Suspending logs them out everywhere, and admins can't suspend themselves.
  - List all events with their organiser and status.
  - A "Needs attention" list: payments with a `review_note` (amount or currency mismatch), failed refunds, and notifications that ended `failed`.
  - Read-only otherwise.

**D-064: Milestone 9 implementation choices (builder)** · 2026-12-16 · Accepted (builder; for the planning chat to review)
- Decision: choices made while building D-059 to D-063, within those decisions:
  - **Where code lives:**
    - a new **dashboard** module (the organiser endpoints, the CSV streams and the `export_logs` table);
    - a new **admin** module (only a router).
    - Neither owns business tables except `export_logs`. They read through public `reports.py` files that each owning module now has: `booking/reports.py`, `events/reports.py`, `payments/reports.py`, `notify/reports.py`, plus `tickets/attendees.py` and `identity/admin.py`.
    - Organiser refunds live in `payments/refunds.py`, which changes orders only through `booking.settlement` (new `start_refund`, `lock_paid_orders`, `reopen_refund`) and seats through `events.inventory.unsell_seats`.
  - **New columns:**
    - orders: `promo_use_counted`, `refund_reason` (the organiser's text, at most 200 characters), `refund_requested_by` and `refund_requested_at`;
    - payments: `refund_reason`, `refund_status`, `refund_attempts`, `refund_processed_at` and `refund_failed_at`, plus the new status `refund_failed`.
  - **Refund reason codes** on the payment (also sent to Razorpay in the refund's notes): `organiser_refund`, `event_cancelled`, `seats_gone` (a late payment whose seats were sold) and `extra_payment`. The email wording follows the notice kind (`organiser_refund` with the organiser's reason, or `event_cancelled_refund`).
  - **The promo flag backfill:**
    - true for promo orders that are `pending_payment` or `paid`;
    - then, per promo, any orders beyond `used_count` are unmarked, starting with late-retaken ones and then the newest.
    - A late payment that retakes its seats sets the flag from whether the retake took a promo use.
  - **A failed refund** (a `refund.failed` webhook, or a refund call that answers `failed`):
    - the payment becomes `refund_failed`, and the order stays `refund_pending` (the money is still owed);
    - the tickets stay void and the seats stay returned;
    - the reconcile cron skips it, so nothing retries by itself.
    - "Retry refund" (organiser or admin) puts the payment back to `captured`, adds one to `refund_attempts` and queues the job again. The new attempt sends the idempotency key `pravesh-refund-<payment id>-r<n>` (the first attempt keeps Milestone 6's key), because Razorpay won't start a second refund with a key whose refund already ended.
    - Webhooks for an older refund id are ignored. `refund.processed` arriving before the job's own answer settles the refund too.
  - **Money on the dashboard:**
    - gross = payments captured or refunded (or refunding), excluding payments held for review (a wrong amount isn't revenue until someone looks);
    - refunded = refunds done;
    - "refunding" = refunds still in progress;
    - net = gross − refunded − refunding (money owed back isn't counted as earned).
  - **Capacity** on the overview is the sum of tier quantities (what can actually be sold), not the event's capacity field.
  - **Sales chart:** paid orders only, counted per day in the event's time zone, from the first sale to today (or the event's last day, whichever comes first), with empty days filled. At most 400 days.
  - **Exports:**
    - 10 per hour per user (429 with Retry-After);
    - rows read in keyset batches of 500;
    - an `export_logs` row is written before streaming, and its `row_count` is filled in when the stream ends;
    - both CSVs carry the short order ref (what buyers see in emails) and the full order id.
  - **Live check-in** on the dashboard polls the existing stats endpoint every 10 seconds; the rest of the dashboard refreshes every 60 seconds.
  - **Chart colour:** Chart Gold `#BF9645`, a slightly deeper step of the brand gold. `#D4A853` fails the dataviz lightness check on the card surface; `#BF9645` passes lightness, chroma and contrast.
  - **Admin:**
    - admins can suspend other admins (only not themselves);
    - user search is a case-insensitive "contains" on email or name, with `%` and `_` escaped, at most 50 results;
    - "Needs attention" shows the newest 100 of each kind.
  - **Cancelling an event** now explains in its confirmation that everyone who paid is refunded in full and emailed. Refunds of a cancelled event never give seats or promo uses back (the event won't sell again).

**D-065: Review of D-064, plus a last-admin guard** · 2026-12-17 · Accepted (planning chat)
- Decision: D-064 (the Milestone 9 builder choices) is approved, with one guard added now: the last active admin can never be suspended (409 with a clear message).
- Why: self-suspension was already refused, but two admins suspending each other at the same moment could otherwise leave no admin at all.

**D-066: Production hosting** · 2026-12-17 · Accepted (planning chat)
- Decision: supersedes the Neon and Upstash part of D-007 (the cost stays ₹0, or a small VPS).
  - One Linux server (Oracle Cloud Always Free, or a small VPS) runs everything in Docker Compose: api, worker, postgres, redis and caddy (automatic HTTPS).
  - The frontend is built and hosted on Vercel. Vercel's rewrites forward `/api/*` and `/media/*` to the server, so the session cookie stays first-party (D-020).
  - The server's address can be a free `<ip>.sslip.io` hostname; Caddy gets its certificate.
  - Covers are stored on a Docker volume on the server (the local storage backend), so no cloud storage is needed.
  - A nightly `pg_dump` backup goes to a volume, keeping 7 days.
- Why:
  - Neon's free compute hours assume the database sleeps, but our 30-second crons keep it awake all month.
  - Upstash's free command quota is far below what the ARQ worker's polling uses.

**D-067: Redis fast gate** · 2026-12-17 · Accepted (planning chat)
- Decision: implements D-014's "fast gate".
  - A per-tier counter in Redis sits in front of the Postgres reservation. An atomic Lua script checks and decrements the tier's remaining count. If there aren't enough seats, the request is rejected as sold out without touching Postgres.
  - If allowed, the normal Postgres transaction runs and stays the only source of truth. If Postgres rejects, or the request fails, the gate count is given back.
  - Every release (expiry, cancel, refund, unsell) adds seats back to the gate.
  - A job resyncs every gate counter from Postgres every 30 seconds to remove drift.
  - If Redis is unavailable or a counter is missing, checkout simply goes straight to Postgres.
  - Setting: `REDIS_GATE_ENABLED` (default true in production; configurable for the load test).
- Why: the gate can never cause overselling, because Postgres decides. Its only risk is a brief false "sold out" after drift, which the resync fixes.

**D-068: Load test method** · 2026-12-17 · Accepted (planning chat)
- Decision:
  - k6 runs from its official Docker image (no global install), against the local stack.
  - A setup command creates one published event with one tier of 100 seats, and 500 buyer accounts with ready sessions. They are written directly by a dev-only CLI, so login rate limits don't interfere.
  - k6 sends 500 hold requests at the same moment, each with its own session, Origin header and Idempotency-Key.
  - Then every successful hold is confirmed as paid through the real confirm path (signed fake webhooks), and the database is checked.
  - **Pass criteria:** exactly 100 holds succeed and 400 get sold out; reserved_count = sold_count = 100; exactly 100 paid orders and 100 valid tickets; no 5xx.
  - It runs twice, with the gate off and on. Each run records p50/p95/p99 latency, requests per second, errors, and how many requests reached Postgres. The results go in the README.

**D-069: End-to-end tests** · 2026-12-17 · Accepted (planning chat)
- Decision: Playwright, against the built app and a real local stack:
  - register → browse → open the event → select tickets → hold → payment → the ticket with its QR visible → the organiser scans the ticket code (manual entry) → "Already used" on the second scan;
  - the payment step: Razorpay is replaced in the browser by a test double, and the server confirms through a signed fake webhook, via a test-only path enabled only when `APP_ENV=test`;
  - plus: an organiser creates and publishes an event.

  They run in CI on every push.

**D-070: Hardening before going live** · 2026-12-17 · Accepted (planning chat)
- Decision:
  - `/api/health` returns only `{"status": "ok"}` publicly in production. The detailed checks are only for local requests or an admin.
  - A second login limit per email alone (20 failed attempts per hour from any IP), alongside D-022's per email+IP limit.
  - uvicorn runs with `--proxy-headers` and the trusted-proxy setting, so rate limits see real client IPs (D-025).
  - `APP_ENV=production` forces Secure cookies and refuses to start without `TICKET_SIGNING_KEY`, real secrets, and test-mode Razorpay keys (D-045 stays).
  - Security headers: HSTS and others from Caddy, and a Content-Security-Policy for the frontend (Vercel headers) that allows Razorpay Checkout and nothing unnecessary.
  - CI also runs pip-audit and npm audit (failing on high severity), and Dependabot is configured for pip, npm and GitHub Actions (weekly).

**D-071: Milestone 10a builder choices** · 2026-12-17 · Accepted (builder; approved by the planning chat in D-072)
- **Gate details (D-067):**
  - Keys are `gate:tier:<id>`. Only the resync job creates them, from Postgres, for published events that haven't started, with a 120-second TTL. The job runs every 30 seconds (at :05 and :35) and when the worker starts.
  - Giving seats back only adds to counters that exist, so a stray give-back can't invent a counter. A counter that is briefly too high only lets requests through to Postgres; one that is too low is fixed by the next resync.
  - The gate runs after the inline release of expired holds, so seats freed by that release are already counted.
  - Its own Redis client: 0.5-second socket timeouts and 2 seconds overall. An event-loop timer alone counted loop lag as "Redis is slow" under load.
  - Seat releases reach the gate through a hook registered with events (`events/hooks.py`), so events doesn't import booking.
- **APP_ENV:**
  - `development`, `test` or `production`; anything else refuses to start.
  - `test` is new. It requires a database name ending in `_test` or `_e2e`, and it is the only environment where the fake Razorpay and `/api/test/...` exist.
  - The cookie is now forced Secure only in production (it was "outside development"), so the e2e stack can run on http://localhost.
  - **Production startup rules:**
    - a ticket key is required;
    - the database password must be at least 16 characters, not on a short list of weak ones, and not contain "change";
    - Razorpay test keys are required, plus a webhook secret of at least 16 characters;
    - https is required for `FRONTEND_URL`, every CORS origin, and the Google redirect when Google is on.
- **Health (D-070):**
  - "local" means a loopback client and no `X-Forwarded-For` header, because behind Caddy every request comes from an internal address.
  - Admins are recognised from the session cookie.
  - In production, the public answer never says which part is down.
- **Per-email login limit:** a successful login resets only the per-email+IP counter, not the per-email one. Otherwise an attacker who knows one password could keep resetting the limit.
- **Proxies:**
  - uvicorn runs with `--forwarded-allow-ips=*`, because port 8000 is only reachable from Caddy.
  - Caddy trusts `X-Forwarded-For` from any address, because Vercel's egress addresses aren't published. Someone calling the server directly could therefore fake their IP for the per-IP limits; the per-email limit (D-070) still holds.
- **Load test (D-068):**
  - The database is `pravesh_loadtest` with Redis db 14. The API under test is the production image in a container on the development Docker network, with 4 workers, and k6 reaches it container to container: on Docker Desktop, port forwarding to the host dropped some of 500 simultaneous connections.
  - "Reached Postgres" is the rise in `pg_stat_user_tables.n_tup_ins` for `orders`: every reservation transaction inserts its order first, and rolled-back inserts still count. The checker waits until the number has been stable for 12 seconds, because Postgres publishes these counters lazily.
  - Requests per second = requests ÷ the slowest request's time (the burst's length).
- **E2E (D-069):**
  - The database is `pravesh_e2e` with Redis db 13, on ports 8190 (API) and 5190 (`vite preview` of the production build).
  - Razorpay's HTTP API is replaced on the server by an httpx mock transport whose state is in Redis, so "Pay" creates a real-looking order without a network.
  - The browser double answers `checkout.js` and calls `/api/test/razorpay/checkout`. That route records a captured payment, sends a correctly signed `payment.captured` webhook through the real handler, and returns the signed values Checkout would give, which then go through the real `/api/payments/verify`.
  - One serial spec: organiser, then buyer, then scan.
- **Audits:**
  - pip-audit has no severity levels, so any known Python vulnerability fails CI.
  - npm audit fails on high or above. Today the frontend has 4 moderate, build-time-only advisories (glob/minimatch through vite-plugin-pwa).
  - Dependabot uses the `uv` ecosystem for the backend (it reads `uv.lock`), npm for `frontend/` and `e2e/`, and GitHub Actions.
- **Deployment files (D-066):**
  - The compose project is named `pravesh-prod`, so its volumes never mix with development's `pravesh` volumes.
  - Caddy serves `/media` straight from the volume (read-only).
  - Backups run daily at 21:00 UTC (02:30 IST) and keep the newest 7 files, not files under 7 days old, so a stopped server never deletes its last backups.
  - `frontend/vercel.json` holds the server hostname as a placeholder that the deploy guide replaces, because Vercel rewrites can't read environment variables.
- **The last-admin guard (D-065):** when suspending an admin, the active admins' rows are locked in id order, so two admins suspending each other at the same time can't both succeed.

**D-072: Review of D-071** · 2026-12-17 · Accepted (planning chat)
- Decision: D-071 is approved as written.
- The X-Forwarded-For trade-off is accepted for now: per-IP limits can be bypassed by calling the server directly, while the per-email login limit still protects accounts.
- Revisit if the app ever handles real money or traffic.

**D-073: Windows only for now** · 2026-12-21 · Accepted (planning chat)
- Decision: development continues on Windows (WSL2 Ubuntu, using Orca).
- The Mac setup is paused, not dropped. Keep following D-017's cross-platform rules, so a Mac can be added later without changes:
  - LF line endings;
  - pinned versions;
  - a portable Makefile and scripts;
  - macOS steps in the README.
- Refines D-017.

**D-074: Finish local development before deploying** · 2026-12-22 · Accepted (planning chat)
- Decision: finish local development before deploying. Milestone 11 closes the remaining gaps:
  - event emails;
  - account settings;
  - ticket extras and navigation;
  - robustness.
- Deployment (10b) is postponed until Milestone 11 is done.
- The hosting choice is reopened: it must cost ₹0 permanently. Oracle Always Free is the leading option, not final.

**D-075: Milestone 11 builder choices** · 2026-12-22 · Accepted (builder; approved by the planning chat in D-076, with two fixes)
- **Event changed email:**
  - "Holds a valid ticket" means a ticket with status `valid`. Checked-in (`used`) and void tickets don't count.
  - A change is judged by what a buyer would see: the start and end as shown in the event's own time zone, and the venue name, address and city with spaces trimmed. Renaming a time zone to an identical one (same times, same abbreviation) sends nothing. Start and end are listed separately; an empty value shows as "Not given".
  - The change id is a fresh UUIDv7 for each save, and isn't stored anywhere. The email's ref_id is `uuid5(change id, user id)`.
  - The organiser's confirm step uses `POST /api/organiser/events/{id}/change-preview`. It runs the same checks as saving, then rolls everything back. The UI asks only when something would change and at least one person holds a ticket. If the preview fails, the save goes ahead, and the save's own error is shown next to the right field.
  - The tickets module registers two hooks in `events/hooks.py`: one queues the emails, the other counts the holders for the preview.
- **Reminder email:**
  - "Paid orders made less than 24 hours before the start" is read from the tickets' `issued_at` (set when the order is paid), so tickets doesn't read booking's tables. A buyer is reminded when at least one valid ticket was issued 24 hours or more before the start, and the ticket count includes all of their valid tickets.
  - The cron runs at second 20 of minutes :00, :10, :20 and so on, and also when the worker starts. The ref_id is `uuid5` of a fixed namespace with "event id:user id:start time in ISO".
- **Account settings:**
  - `PATCH /api/me` takes `name` and `organiser_name`, and refuses any other field (so an email change gets 422). A buyer sending `organiser_name` gets 422: becoming an organiser still goes through "Become an organiser".
  - `POST /api/me/password`: 5 attempts per 15 minutes per user, counting every attempt, not only wrong ones. A wrong current password is a 422 on `current_password`. A Google-only account gets 409.
  - A successful change also retires unused reset links, like a reset does.
  - "Set a password" sends the existing reset email to the account's own address, from the account page.
- **Tickets and navigation:**
  - "Email my tickets again" is `POST /api/me/orders/{id}/email-tickets`, in the tickets module. "A paid order" is read as "an order with at least one valid ticket", because refunds void the tickets and tickets doesn't read booking's tables. Another buyer's order is a 404; an order with no valid tickets is a 409.
  - The limit is 3 per order per hour, counted after the ownership check. Each resend is its own `ticket_resend` email, with a fresh UUIDv7 ref_id and no payment summary, so the original `ticket_confirmation` (ref_id = order id) can't be sent twice.
  - On the ticket page, the resend button and "Add to calendar" appear only for a valid ticket to an event that hasn't ended.
  - "Add to calendar" is built by the server (`GET /api/me/tickets/{id}/calendar.ics`), so the escaping and line folding are tested in pytest.
    - The UID is `event-<event id>@pravesh`: one entry per event, which a second download after a reschedule updates.
    - The description holds the tier, the ticket code and the ticket's link.
  - "Scan tickets" sits on the account page only, as a "Check-in" card shown when `/api/checkin/events` lists at least one event. The buyer header stays as it was at 360px.
- **Dependency audit:** pip-audit skips only CVE-2026-137940, a Pillow `ImageMath` crash with no fixed release yet. Pravesh never calls `ImageMath`, and cover uploads other than JPEG, PNG or WebP are refused before they are decoded. Every other known vulnerability still fails the build. Remove the skip once Pillow ships a fix; Dependabot will offer the update.
- **Robustness:**
  - The error screen has two versions: "Something went wrong" for a crash, and "This page didn't load" when a lazily loaded file can't be downloaded (detected from the browser's error message). Both offer "Reload" (gold) and "Go home". The technical detail appears only in development.
  - One router `errorElement` covers every page; a 404 thrown by a route shows the existing not-found page. An `AppErrorBoundary` around the whole app catches crashes outside the router.
  - The organiser, admin and scanner pages (including `/staff/accept`) are loaded with `React.lazy`, each in its own chunk. The loading state is a "Loading…" status that appears only after 300ms, so fast loads don't flash.
  - The service worker already precaches every file in the build, so the lazy chunks are in the precache and the installed scanner still opens offline. This was checked in a real browser: `/scan` loaded with the network off.
  - Main JS bundle: 637.49 kB before (190.74 kB gzip), 511.49 kB after (158.78 kB gzip).
- **Found, not changed:** `buttonVariants(...)` used directly on a link doesn't merge Tailwind classes, so the base `text-sm` beats the size's `text-base`, and link-buttons app-wide render smaller than real buttons. New link-buttons in this milestone use `Button asChild`, which merges correctly. Fixing it everywhere (wrapping `buttonVariants` in `cn`) would change many screens at once, so it is left for the planning chat to decide.

**D-076: Review of D-075** · 2026-12-22 · Accepted (planning chat)
- D-075 is approved, with two fixes (Milestone 12, Part 1):
  - no "event changed" email or preview for an event that had already ended before the edit;
  - the editor doesn't save when the change preview fails for a network or server reason.
- The app-wide link-button fix (`buttonVariants` merging Tailwind classes) is approved too.

**D-077: The public site is a labelled demo** · 2026-12-22 · Accepted (planning chat)
- The public site runs as a clearly labelled demo (`DEMO_MODE`), with sample events that stay upcoming.
- Razorpay stays in test mode.

**D-078: Milestone 12 builder choices** · 2026-12-22 · Accepted (builder; approved by the planning chat in D-079, with fixes)
- **Review fixes (D-076):**
  - "Already ended" means `ends_at` is before the moment of the edit. Such an edit saves, but it sends no email and the preview lists no changes.
  - The editor's preview error says "We couldn't check who would be emailed about this change, so nothing was saved. Check your connection and try again." Pressing Save again retries.
  - `buttonVariants` is now a small function that runs the cva classes through `cn` (tailwind-merge). `Button` uses the same function.
- **Demo mode:**
  - `GET /api/site` returns `{"demo_mode": bool}`, public and cached for 60s. The frontend treats a failed call as "not a demo", so no page ever waits on it.
  - The notice is a 13px muted strip with a small flask icon, above the buyer header (inside `SiteHeader`). It appears on Discover, the event page, checkout, My tickets and not found. It isn't on the ticket QR page, the scanner, account, organiser or admin pages.
  - The payment hint sits under Pay: "This is a demo, so use Razorpay's test card or UPI details. No real money is taken." It links to `https://razorpay.com/docs/payments/payments/test-card-details`, which answered 200 on 2026-12-22 and opens in a new tab.
  - The email caveat ("Emails may not arrive on this demo site, but your tickets are always in My tickets.") follows the confirmation's "we've emailed" line and the "Email my tickets again" success message.
  - The demo job keeps the 5 published sample events (the seed's draft and cancelled ones are left out). It runs daily at 00:30 UTC (06:00 IST) and at worker start.
  - New editions get the slug `<seed slug>-e<YYYYMMDD of the new start>`, with `-2` to `-9` if that is taken. They start the same number of days ahead as in the seed.
  - Overlapping runs are serialised by `pg_advisory_xact_lock`; the unique slug is a second guard.
  - The demo organiser (`demo-organiser@example.com`) is created with no password hash. In production, a hash it already had is removed and its sessions are deleted. In development a `make seed` password is kept, so local logins still work.
  - The job never deletes or updates an event. Old editions stay: they show as past, and their tickets keep working.
- **Tests:** each frontend test may take up to 15 seconds (`testTimeout`), and `findBy*` now waits up to 5 seconds (`src/test/setup.ts`). Lazily loaded pages sometimes took over a second to import under the full parallel suite, which made the admin test flaky.
- **Accessibility checks:**
  - `@axe-core/playwright` 4.14.1, pinned, in `e2e/` only. The rule set is WCAG 2.0, 2.1 and 2.2 A and AA. Only "serious" and "critical" problems fail; anything else is printed in the test output.
  - The checks run inside the existing journey (`e2e/tests/a11y.ts`) on 14 screens: login, Discover, event page, checkout (choose and hold), confirmation, My tickets, ticket, account, organiser list (empty and filled), editor, dashboard, attendees, scanner ("Valid") and admin.
  - For the admin page, the test promotes the organiser with the real `create-admin` CLI on the e2e database (`e2e/stack/cli.sh`, sharing `env.sh` with `api.sh`).
  - The e2e API runs with `DEMO_MODE=true`, so the demo notice and payment hint are checked too.
  - Found and fixed: the sales chart was `role="img"` around focusable bars, which hid them from screen readers. It is now a labelled `role="group"`.
- **Layout fixes from the 360px and 1280px sweep** (each screen with real data, long text, empty lists and server errors):
  - Tables in `overflow-x-auto` wrappers are now `relative`. Their absolutely positioned screen-reader labels escaped the scroll box and widened the whole page on phones: this affected the organiser list, attendees, dashboard and admin pages. The editor's tier and promo tables and the admin users table got the same scroll wrapper.
  - Single-column grids got `grid-cols-1`, so a wide table or a long word can't stretch a grid item past the screen. This covers Discover, the dashboard, the editor and its forms, and admin.
  - `overflow-wrap: break-word` on `body`: a word longer than its box breaks instead of pushing the page sideways.
  - The organiser header truncates the organiser name and uses 20px side padding below 640px. The editor's action buttons wrap.
  - Touch targets reach 44px without looking different:
    - `Button size="sm"` (28px, used for pagination, "Show as table", Refund and Suspend) gets a `::before` hit area;
    - "← All events" gets a `::before` hit area;
    - the header nav links get `min-w-11`;
    - dashboard inputs and selects are 44px below 1024px and keep DESIGN.md's 40px on desktop.
  - Left as they are:
    - the chart's bars (22px wide at 360px): the table view is the touch-friendly alternative;
    - inline text links inside sentences ("Create an account"): WCAG exempts them.
    - The ticket stub's Add pill and stepper already had `::before` hit areas.
- **Error states:** every screen shows an error after TanStack Query's three default retries, about 7 seconds. Their look varies (a card with "Try again" on buyer pages, an inline red line on the dashboard). That is listed in PROGRESS as an idea, not changed.
- **Portfolio presentation:**
  - `make screenshots` runs a second Playwright config (`e2e/playwright.screens.config.ts`, folder `e2e/screens/`) on the same throwaway e2e stack, so it never touches development data.
  - `e2e/stack/screens_data.py` refuses to run unless `APP_ENV=test` and `DEMO_MODE=true`. It creates:
    - the demo events, with the real demo-mode job;
    - one extra edition tonight, so the scanner can say "Valid";
    - six fictional `@example.com` buyers who pay through the real HTTP path and the e2e fake Razorpay. Their payment times are then moved back over 12 days so the chart looks real.
  - The demo organiser gets a throwaway password on that database only.
  - Images: five phone shots at 390×844 and the dashboard at 1280×1180, all at 2× and reduced motion. They are converted to WebP (quality 80, at most 1600px wide) with Pillow, which the backend already has, so nothing new is installed. The six images total 284 kB.
  - The QR codes are signed with the e2e-only key, which is useless in production.
  - README: one HTML table near the top with five phone shots in a row and the dashboard below, each with descriptive alt text.
- **Share preview:**
  - `index.html` has a meta description, `og:type`, `og:site_name`, `og:title`, `og:description`, `og:image` (1200×630, with alt text) and `twitter:card`.
  - The image URL must be absolute. A tiny Vite plugin replaces `%SITE_URL%` at build time with `SITE_URL`, else `https://$VERCEL_PROJECT_PRODUCTION_URL` (set by Vercel on every build), else nothing (a relative `/og-image.png` locally). DEPLOY.md step 4 says when to set `SITE_URL`.
  - The image is the event hero's marquee from DESIGN.md: spotlights, a gold frame with bulbs, "Pravesh" in Playfair with the bulb glow, and the velvet curtain with its gold stage edge. `make screenshots` draws it with the app's own fonts.
  - It is excluded from the service-worker precache.


**D-079: Review of D-078** · 2026-12-22 · Accepted (planning chat)
- D-078 is approved, with these fixes (Milestone 12.1):
  - the demo notice must also show on the mobile event page;
  - the seed's venue names and street addresses are replaced with invented ones (the cities stay);
  - production runs migrations in a one-shot `migrate` service before the API and worker start;
  - `deploy/pull-backup.sh` keeps off-server backups;
  - DEPLOY.md gets corrections for Oracle;
  - the screenshot data no longer depends on the time of day.

**D-080: Milestone 12.1 builder choices** · 2026-12-22 · Accepted (builder; approved by the planning chat in D-081, with fixes)
- **Demo notice on phones:** the event page renders `DemoBanner` itself with `lg:hidden`, in the normal flow above the hero, so it pushes the hero down instead of covering the back and share buttons. Desktop still gets it from `SiteHeader`.
- **Invented venues:** The Chuckle Cellar (Mumbai), Moonlit Ramparts Amphitheatre (Jodhpur), Neem Tree Courtyard (Bengaluru), Red Earth Pottery Loft (Pune), Peacock Feather Theatre (New Delhi), Monsoon Reel Cafe (Kochi) and Sandpiper Beach Stage (Goa), with invented street addresses. A web search of each name with its city found no real venue of that name. Tests reuse the same seven names, so no unchecked name is in the repo. The real "Jai Pol gate" tier note became "the east gate". The event titles stay ("Sufi Nights at the Fort" names no real fort).
- **Migrations:** the `migrate` service reuses the app's YAML anchor (same image, env and volumes) with `restart: "no"` and no healthcheck; `api` and `worker` also keep waiting for healthy Postgres and Redis.
- **Off-server backup, read-only on the server:** `pull-backup.sh` streams `pg_dump` over SSH instead of calling `pravesh-backup now`, because that would overwrite tonight's file and its rotation could delete the oldest nightly backup. Covers are read with `tar` from the api container, so no volume names are hard-coded. The dump is checked with a local `pg_restore --list` (from `postgresql-client`, or the `postgres:19-alpine` image through Docker Desktop) and must contain the `events` and `alembic_version` tables; the archive must list with `tar -t`. A failed run writes `LAST_RUN_FAILED.txt`, which matters when Task Scheduler runs it unattended. `BatchMode=yes` makes a missing SSH key fail instead of waiting for a password. Rotation only counts finished `pravesh-YYYYMMDD-HHMMSS` folders. It refuses a folder inside the repo.
- **Weekly runs:** Windows Task Scheduler calling `wsl.exe` (free, already there), or a calendar reminder. Nothing runs on a server or a third-party service.
- **Oracle:** 1 OCPU and 4 GB, as asked; DEPLOY.md step 11 suggests 3 GB (not below 2 GB) when memory stays under 25%. Facts are checked against Oracle's Always Free resources, Free Tier and Managing Regions pages; the Free Tier FAQ refused automated access, so it isn't cited.
- **Screenshots:** "tonight's" show is sold while still days away, then moved to an evening slot (6 PM to 10 PM local; an earlier day's slot covers the small hours) where the check-in window is open, so the scanner says "Valid" at any hour. Checked for every minute of the day.

**D-081: Review of D-080** · 2026-12-23 · Accepted (planning chat)
- D-080 is approved, with two fixes:
  - `deploy/pull-backup.sh` uses the local `pg_restore` only if it is version 19 or newer; otherwise the `postgres:19-alpine` image through Docker; if neither is there, it stops with a clear message that says what to do. DEPLOY.md recommends Docker Desktop first.
  - `make screenshots` takes the Discover shot while every visible event is on sale, so the first card shows a price.

**D-082: Milestone 13, small polish** · 2026-12-23 · Accepted (planning chat)
- The four ideas from the Milestone 12 visual check are approved:
  - show server errors straight away (no automatic retries for API errors);
  - one error pattern for failed page and section loads;
  - organiser and admin lists as stacked cards on phones;
  - Discover's venue line limited to two lines.
- Organiser and admin lists must now work well on phones, so DESIGN.md's "desktop-first, usable down to 768px" lines are updated to match. The desktop look doesn't change.

**D-083: Milestone 13 builder choices** · 2026-12-23 · Proposed (builder; for the planning chat to review)
- **Retry rule** (`lib/queryClient.ts`): retry only `ApiUnreachableError`, at most twice, after 0.5s and 1s; `ApiError` never. `apiFetch` already treats a 5xx with no JSON body (a proxy's 502 page while the API restarts) as unreachable, so that case still gets the two retries. The queries that set `retry` themselves (auth, providers, the public event, site settings, scanner, health, checkout quote, order polling) keep it; all of them are `false` or `1`, which the shared rule doesn't make pointless. Mutations have `retry: false`.
- **Which errors offer "Try again"** (`canRetry` in `lib/errors.ts`): unreachable, 5xx, 408 and 429. Other 4xx (403, 404, 409, 422) show the message and a way back, without the button.
- **`LoadError`:** the buyer card is the base. The quiet version (dashboard, admin, organiser sections) swaps the gold button for an outline one; nothing else changes. Title and detail are in one `role="alert"`, so it is read out as it appears. While retrying the button stays focusable (`aria-disabled`, "Trying again…"), so focus isn't dropped; when the retry works and the box is replaced, focus moves to the nearest heading of the section, or of `main`.
- **Data first:** pages check `data` before `isError`, so a failed background refresh keeps what's on screen. Checkout and the order page only changed how they display errors; polling, the hold countdown and the idempotency key are untouched.
- **Phones, one layout at a time:** `useWideLayout()` (a `matchMedia('(min-width: 768px)')` hook) renders either the table or the cards, never both with CSS hiding one. That keeps a single copy in the accessibility tree and avoids two sets of action buttons. Before hydration and in jsdom it assumes wide, so desktop stays the default.
- **`RowCards` / `RowCard`** (`components/organiser/RowCards.tsx`): one list component for all of them: a `ul` with a label, hairline dividers, an optional Card frame for lists on the page background; inside each card the title, an optional muted line, the status, a two-column `dl` of labelled values and the actions.
- **What stays a table:** the dashboard's "Orders" by status and the check-in tiers fit at 360px. The dashboard's Tiers panel (six columns) didn't, so it is cards too. "Needs attention" on the admin page is also cards on phones.
- **Discover venue line:** the venue is clamped to two lines and the city sits beside it in a span that never shrinks (at most half the line), so a long venue ends with "…" and the city still shows.
- **Checks:** a temporary Playwright sweep (deleted, not committed) captured each changed screen at 360, 768 and 1280px in normal, empty, long-text and error states and measured sideways scroll and small targets. The only small targets left at 360px are the existing "← All events" text link above the dashboard and attendees headers, and the hidden file input of the cover upload.

**D-084: Free hosting on Vercel + Render + Neon** · 2026-12-28 · Accepted (planning chat)
- D-083 is approved.
- Supersedes D-066's single-server plan:
  - frontend: Vercel Hobby;
  - API and ARQ worker together: one free Render web service (512 MB RAM, 0.1 CPU, Singapore);
  - Redis: Render Key Value free;
  - database: Neon free, Postgres 19, Singapore.
- Why: it must cost ₹0 permanently, with no payment card added. The backend sleeping after 15 idle minutes is accepted.
- D-066 rejected Neon because the crons would keep it awake all month. That no longer applies: when Render sleeps, the crons stop and Neon sleeps too.
- Accepted trade-offs: a slow first visit; while asleep, holds, payment checks and emails wait until the next wake-up, and reminders may be late or missed; Redis data may be lost at any time.
- Never use Render's free Postgres: it expires after 30 days.
- docker-compose.prod.yml, the Caddyfile and pull-backup.sh stay as the "own server" option.

**D-085: Milestone 14 builder choices** · 2026-12-29 · Proposed (builder; for the planning chat to review)
- **API and worker in one process** (`app/core/embedded_worker.py`): with `EMBEDDED_WORKER=true` the FastAPI lifespan starts an ARQ `Worker` (signals left to uvicorn, at most 4 jobs at once). Off by default; development and `docker-compose.prod.yml` keep the separate worker (compose forces it off). If the worker stops it restarts after 1, 2, 4… seconds, capped at 60, and the wait resets after 5 healthy minutes. On SIGTERM it stops taking jobs, gives running ones 5 seconds, then cancels them; uvicorn gets 20 seconds in all (Render allows 30).
- **Catch-up after every wake-up:** every cron is `run_at_startup` (and `unique`), including session clean-up, so expired holds, the gate resync, payment checks, pending emails, reminders and demo events all run as soon as the service starts. Tested with overdue holds, a pending email and an empty Redis: everything recovers and a race afterwards still sells exactly the capacity.
- **Redis briefly down:** Redis calls time out after 1 second, and the rate limits **fail open** (allow the request, log a warning) instead of failing every login and sign-up. The trade-off: no rate limit while Redis is down. The seat gate already falls back to Postgres (D-067).
- **Start command** (`start.sh` → `python -m app.start`): migrations, then uvicorn on `$PORT` (default 10000), 1 worker, in **one Python process**, so the app is imported once (a separate `alembic` process cost ~50 s at 0.1 CPU). A failed migration exits 1 and the app doesn't start. The image's own CMD stays for the own-server option.
- **Neon connection string** (`app/core/dburl.py`): accepted as copied (`postgres://` or `postgresql://`, `sslmode`, `channel_binding`). Any `sslmode` other than `disable` becomes **full certificate and hostname checking** (system CAs, TLS 1.2+), stronger than libpq's `require`. `channel_binding` is dropped: asyncpg doesn't support it, and verified TLS already protects against a man in the middle. Errors and logs never contain the string (`hide_input_in_errors`, `hide_parameters`). Proved against a local TLS Postgres: an unknown CA and a wrong hostname are refused; a trusted certificate connects.
- **Direct, not pooled, for the app and Alembic:** one process with at most 10 connections (pool 5 + 5) against Neon's 112 at 0.25 CU; full session features (advisory locks tested); migrations and `pg_dump` need it anyway. A pasted `-pooler` string still works: prepared-statement caching is turned off and statement names made unique. `pool_pre_ping` and `pool_recycle=240` (under Neon's 5-minute sleep) so a sleeping database never hands out a dead connection.
- **Covers in the database** (`STORAGE_BACKEND=database`): table `media_files` (key, content type, bytes, created time), written in its own session; replace and delete remove the old row. `GET/HEAD /media/{key}` serves only keys shaped `covers/<uuid>/<name>.webp` and only `image/webp` rows, with `nosniff`, an ETag (304 before any database read) and `Cache-Control` plus `CDN-Cache-Control: public, max-age=31536000, immutable`, so Vercel's CDN keeps covers and repeat views cost neither Render bandwidth nor Neon egress. Keys are new on every upload, so immutable caching is safe.
- **Health check path `/api/live`:** answers without touching Postgres or Redis, so Render doesn't restart the app over a Redis blip and health checks never keep Neon awake. `/api/health` is unchanged.
- **Waking-up notice:** shown when a request has waited 3 s; GET and HEAD retry an unreachable API after 1, 2, 4, then every 5 s, for up to 3 minutes, then the normal error with "Try again". A successful answer that isn't JSON (Render's or Vercel's HTML page) counts as unreachable. POST and other writes are never retried; `ApiError` still shows at once (D-082 refined). An always-present polite live region announces it; the overlay itself is `aria-hidden`; the spinner stops under reduced motion.
- **Fitting 512 MB / 0.1 CPU** (measured under Docker `--memory 512m --memory-swap 512m --cpus 0.1`, Postgres 19, a 25 MB Redis without persistence):
  - startup to first good answer: **~52–63 s** first boot, **~37–52 s** wake (was 151 s and 97 s): one process, the app precompiled in the image, and the dummy password hash made on first use instead of at import;
  - memory: **~110–117 MB at rest**, **348 MB peak** in a full journey with a worst-case cover, **296 MB** with 10 logins at once; no out-of-memory;
  - covers keep at most one full-size copy (JPEG decoded at reduced size, resize before converting); the pixel limit is now **25 MP for JPEG and 12 MP for PNG and WebP** (was 50 MP for all; a 49.7 MP PNG ran the container out of memory), with a clear message;
  - at most **2 password hashes** and **1 cover** at a time (asyncio semaphores).
- **Open question, not changed:** argon2 stays at the library defaults (D-022: 64 MiB, 3 passes). At 0.1 CPU one hash takes ~4.7 s, so 10 logins at once finish in up to ~40 s. The OWASP minimum (19 MiB, 2 passes, 1 lane) takes ~0.3 s and would make logins fast. Changing it would supersede part of D-022 (existing hashes would keep working, because each hash records its own settings); the planning chat should decide.
- **Backups:** `deploy/neon-backup.sh` (from WSL): `pg_dump` with `postgres:19-alpine`, the string from an environment variable, a private file or a hidden prompt, passed to Docker only through a private `--env-file` (never on a command line, never printed), `verify-full` TLS, a refused `-pooler` address, a check with `pg_restore --list` (events, alembic_version, media_files), a `.sha256`, the newest 14 kept outside the repo. Restore tested into an empty Postgres 19: rows and cover bytes match.
- **Deploy guide:** Vercel comes before the Render service because the API needs `FRONTEND_URL` to start. The admin account is made from the user's computer (Render Free has no shell).
