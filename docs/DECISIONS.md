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
- Decision: Account A (claude.ai web chat) is the "brain": it plans, writes standalone prompts and reviews code by reading the GitHub repo. Account B (Claude Code) is the "builder": it runs each prompt on a feature branch, updates `CHANGELOG.md` and `docs/PROGRESS.md`, and pushes. The user reviews and merges.
- Why: splits planning and building across accounts, and the brain always reviews the real code rather than relying on memory.
- Alternatives: task files in `docs/tasks/` with written reports (rejected: the user wants no extra files; `CHANGELOG.md` and `PROGRESS.md` already carry the results).
