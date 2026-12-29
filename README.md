# Pravesh

*Pravesh* means "entry". It is an event-ticketing platform, a small BookMyShow: organisers create
events and sell tickets, buyers pay with Razorpay (test mode) and get QR tickets by email, and door
staff scan them on their phones.

The hard part of ticketing isn't the pages, it's the moment 500 people try to buy the last 100
seats. Pravesh is built around that: **it never oversells, and a load test proves it.**

> Status: Milestone 14 done. All features are built, with load, end-to-end and accessibility tests,
> a labelled demo mode, and a free hosting setup (Vercel + Render + Neon) tested to fit. Next:
> deploying it (Milestone 10b, [docs/DEPLOY.md](docs/DEPLOY.md)).

<table>
  <tr>
    <td><img src="docs/images/discover.webp" width="200" alt="Discover on a phone: city, category and date filters above poster cards for upcoming events, with a demo-site notice at the top."></td>
    <td><img src="docs/images/event.webp" width="200" alt="An event page: a marquee-style poster for Sufi Nights at the Fort, the date and venue, and a gold bar to book one General ticket for ₹1,499."></td>
    <td><img src="docs/images/checkout.webp" width="200" alt="Checkout: two seats held with a 10:00 countdown, the order total of ₹2,998, a Pay button and a hint to use Razorpay's test card details."></td>
    <td><img src="docs/images/ticket.webp" width="200" alt="A ticket with a large QR code, the ticket code, Valid status, and buttons to add it to a calendar or email it again."></td>
    <td><img src="docs/images/scanner.webp" width="200" alt="The door scanner after a scan: a full green screen with a tick, Valid, the buyer's first name, the tier and the ticket code."></td>
  </tr>
  <tr>
    <td colspan="5"><img src="docs/images/dashboard.webp" alt="The organiser dashboard on a laptop: tickets sold, held and remaining, money in rupees, a table per tier, a bar chart of sales per day, and recent orders."></td>
  </tr>
</table>

Screenshots come from `make screenshots` (demo data on a throwaway database; the QR codes are
signed with a test-only key).

## What it does

**Buyers**
- Browse events by city and category, search, and open a marquee-style event page.
- Pick up to 4 tickets across tiers, apply a promo code, and hold the seats for 10 minutes.
- Pay with Razorpay Checkout (test mode) and get a confirmation email with one QR per seat.
- Keep tickets under *My tickets*; a late payment either gets its seats back or is refunded automatically.

**Organisers**
- Create events in their own time zone, with ticket tiers, promo codes and a cover image, then publish or cancel.
- A live dashboard: sold, held and remaining per tier; gross, refunded and net in ₹; sales per day; check-ins.
- Full refunds with a reason, attendee lists with search, and CSV exports that open correctly in Excel.
- Invite door staff by email, for one event only.

**At the door**
- An installable scanner app: camera scanning (with torch), or typing the short code.
- Green **Valid**, red **Already used** (when and by whom). Ten phones scanning one ticket at once admit it exactly once.

**Admins**
- Search users, suspend and reactivate them, see every event and what needs attention.

## Architecture

```mermaid
flowchart LR
    subgraph Browser
        SPA["React app<br/>(buyers, organisers, scanner PWA)"]
        RZP["Razorpay Checkout"]
    end
    subgraph Vercel["Vercel (Hobby)"]
        Static["Static build<br/>+ /api, /media proxy<br/>(covers cached)"]
    end
    subgraph Render["Render (free, Singapore)"]
        API["FastAPI modular monolith<br/>+ ARQ worker in the same process"]
        Redis[("Key Value (Redis)<br/>fast gate, queue,<br/>rate limits")]
    end
    PG[("Neon PostgreSQL 19<br/>source of truth,<br/>covers too")]
    Razorpay["Razorpay API<br/>(test mode)"]
    Resend["Resend<br/>(email)"]

    SPA --> Static --> API
    API --> PG
    API --> Redis
    SPA -.-> RZP
    Razorpay -- "signed webhooks" --> API
    API --> Razorpay
    API --> Resend
```

The backend is one FastAPI app split into modules (identity, events, booking, payments, tickets,
notify, dashboard, admin) that call each other only through small public functions. An ARQ worker
runs the background jobs: releasing expired holds, reconciling payments, sending refunds and
emails.

**Hosting (D-084):** everything runs on free plans, ₹0 a month with no payment card: the web app
on Vercel, the API and its worker as one Render web service, Redis on Render Key Value and Postgres
on Neon, all in Singapore. The API sleeps after 15 quiet minutes, so the first visit after that
shows "Waking up the demo server" for about a minute, and every wake-up catches up on the jobs it
missed. It was measured to fit Render's 512 MB and 0.1 CPU (about 110 MB at rest, 350 MB at peak).
Step-by-step guide: [docs/DEPLOY.md](docs/DEPLOY.md); a single-server Docker Compose setup is kept
as an alternative. More in [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md); every choice and its reason is
logged in [docs/DECISIONS.md](docs/DECISIONS.md).

## Key design decisions, in plain words

- **Postgres decides who gets a seat.** Each tier has `reserved` and `sold` counters, and taking
  seats is one `UPDATE ... WHERE reserved + sold + n <= quantity`. Two buyers can never both get the
  last seat, because the database applies these updates one at a time.
- **Redis is only a fast "no".** When an event sells out, thousands of hopeless requests would
  still queue up for Postgres. A Redis counter per tier answers "sold out" in microseconds, and
  Postgres still has the final say for everyone it lets through. If Redis is down or unsure, the
  request simply goes to Postgres, so Redis can never cause an oversell.
- **A hold is just a pending order.** Holding seats creates an order that expires after 10
  minutes; a 30-second job (and every new request) gives expired seats back.
- **Payments are confirmed only by Razorpay's own word.** The signed webhook, a server-side check
  after Checkout, and a 2-minute reconcile job all call one function that confirms an order exactly
  once, whichever arrives first.
- **QR codes are signed, but the database decides.** A ticket's QR holds an Ed25519-signed token, so
  fakes are rejected instantly, while "already used" or "refunded" always comes from the database.
  Checking in is one conditional update, so a ticket is admitted once.
- **Emails go through an outbox.** An email is written to the database in the same transaction as
  the change that caused it, then sent by the worker with retries, so it is never lost or sent twice.

## Load test: 500 buyers, 100 seats

k6 fires 500 hold requests at the same instant, from 500 logged-in buyers, at one tier of 100
seats. Then every hold is paid through a signed webhook, and the database is checked. The test runs
twice, with the Redis fast gate off and then on (`make loadtest`).

| Redis gate | Holds / sold out | p50 | p95 | p99 | Requests/s | Requests reaching Postgres | Errors |
|---|---|---|---|---|---|---|---|
| off | 100 / 400 | 3307 ms | 5104 ms | 5345 ms | 92 | 500 of 500 | 0 |
| on | 100 / 400 | 2728 ms | 3714 ms | 3974 ms | 123 | **100 of 500** | 0 |

Both runs pass every check:
- exactly 100 holds and 400 "sold out";
- no 5xx errors;
- `reserved = sold = 100`;
- 100 paid orders and 100 valid tickets.

**No overselling, with or without Redis.** The gate turns away the 400 extra requests before they
reach Postgres. That takes 80% of the load off the database, cuts p95 latency by about a quarter
and lifts throughput by a third.

The latencies are queueing: all 500 requests arrive in the same instant at a laptop (Intel
i7-9750H, WSL2, 7 GB) running 4 API workers, so the last ones wait seconds for their turn. The
point of the test is that the answers stay right under that pressure. Raw results:
[loadtest/results/](loadtest/results/).

## Stack

| Part | Choice |
|---|---|
| Frontend | React 19, Vite, TypeScript, Tailwind CSS, shadcn/ui, TanStack Query; the scanner is a PWA |
| Backend | Python 3.14, FastAPI, async SQLAlchemy 2, Alembic, Pydantic |
| Data | PostgreSQL 19 (source of truth), Redis 8 (fast gate, job queue, rate limits) |
| Jobs | ARQ worker with crons |
| Payments and email | Razorpay (test mode only), Resend |
| Tests | pytest (340 tests, real Postgres and Redis), Vitest, Playwright end to end, k6 load test |
| Hosting | Free plans: Vercel (web app), Render (API + worker, Key Value for Redis), Neon (Postgres); a single-server Docker Compose option ([docs/DEPLOY.md](docs/DEPLOY.md)) |
| CI | GitHub Actions: lint, types, all tests, end to end, dependency audits; Dependabot weekly |

## Running locally

Works on **Windows (WSL2 Ubuntu)** and **macOS** (Intel or Apple silicon).

### 1. Prerequisites (one-time)

| Tool | Windows (inside WSL2 Ubuntu) | macOS |
|---|---|---|
| Git, make | `sudo apt install git make` | `xcode-select --install` |
| Docker | Docker Desktop for Windows, with *Settings → Resources → WSL integration* turned on for your Ubuntu distro | Docker Desktop for Mac |
| uv (Python) | `curl -LsSf https://astral.sh/uv/install.sh \| sh` | same, or `brew install uv` |
| Node (via nvm) | [nvm](https://github.com/nvm-sh/nvm#installing-and-updating), then `nvm install` in the repo | same |

On Windows, keep the repo **inside the WSL filesystem** (for example `~/projects/pravesh`), not on `C:` or in OneDrive.
You don't need to install Python yourself: uv downloads the version pinned in `.python-version`.
`nvm install` reads the Node version from `.nvmrc`.

### 2. First run

```bash
git clone https://github.com/sarvagya0311singh/Pravesh.git pravesh
cd pravesh
cp .env.example .env      # local settings; .env is never committed
nvm use                   # Node version from .nvmrc
make install              # backend (uv sync) + frontend (npm ci)
make up                   # start Postgres + Redis in Docker, waits until healthy
make migrate              # apply database migrations
```

### 3. Run the app (one terminal each)

```bash
make backend    # API on http://localhost:8000  (docs: http://localhost:8000/docs)
make frontend   # web app on http://localhost:5180 (make frontend-preview: the built app, installable scanner)
make worker     # background jobs: releases expired seat holds (30 s), checks payments with Razorpay (2 min), refunds
```

Open http://localhost:5180. The page shows whether the API, database and Redis are up.
You can also check the API directly: `curl localhost:8000/api/health`.

### Changing ports

If another project already uses one of these ports, change it in your `.env`:

| Setting | Default | Used by |
|---|---|---|
| `FRONTEND_PORT` | 5180 | `make frontend` (Vite dev server) |
| `API_PORT` | 8000 | `make backend`, and the Vite `/api` proxy target |
| `POSTGRES_PORT` | 5432 | docker compose (then also update `DATABASE_URL`) |
| `REDIS_PORT` | 6379 | docker compose (then also update `REDIS_URL`) |

If you change `FRONTEND_PORT`, update `CORS_ORIGINS` to match. For a one-off run, put the value on the command line: `make frontend FRONTEND_PORT=5190`.

### 4. Tests, end-to-end tests and the load test

```bash
make test       # pytest (needs `make up`; uses a separate pravesh_test database) + vitest
make lint       # ruff, mypy, eslint, prettier, tsc
make e2e        # Playwright in Chromium, with accessibility checks (needs `make up`)
make screenshots  # the README images and the share image, from demo data (needs `make up`)
make loadtest   # k6: 500 buyers for 100 seats, gate off and on (needs `make up` and Docker)
```

**End-to-end tests** start their own API and the built frontend on ports 8190 and 5190, with a
separate database (`pravesh_e2e`, emptied each run). The API runs with `APP_ENV=test`, where
Razorpay is faked on the server and Checkout is replaced in the browser, so no keys or network are
needed. The journey:
1. an organiser signs up, creates and publishes an event;
2. a buyer signs up, finds it, books two tickets, pays and sees the ticket's QR;
3. the organiser types the ticket's code into the scanner and gets **Valid**, then **Already used**;
4. an admin opens the admin page.

On the way, every screen (14 in all) is checked with axe-core, and serious or critical
accessibility problems fail the test. The e2e API runs with `DEMO_MODE=true`.

**Screenshots** (`make screenshots`) use the same throwaway stack. `e2e/stack/screens_data.py`
creates the demo-mode sample events, fictional buyers and sales over the last days. The run
then saves WebP images to `docs/images/` and the 1200×630 share image to
`frontend/public/og-image.png`. Run it again whenever the UI changes.

The first run downloads Chromium (on Linux it may ask you to run `npx playwright install-deps`
once, in `e2e/`).

**The load test** uses its own database (`pravesh_loadtest`) and Redis database 14, so development
data is never touched. It builds the production API image and runs it next to Postgres and Redis
in Docker, with k6 from its official image, so nothing else needs installing. A run takes about 3
minutes; results go to `loadtest/results/`.

### 5. Accounts

Open http://localhost:5180, then use "Create an account" to make a buyer account. On the account page, "Become an organiser" switches on organiser mode.

**Create an admin.** Admins can only be made from the command line, never on the website:

```bash
make create-admin EMAIL=you@example.com                       # asks for a password
make create-admin EMAIL=you@example.com ADMIN_NAME="Your Name"
```

If the email already has an account, it is promoted to admin. Otherwise a new admin account is created.

**Demo data.** To fill the site with sample events, run:

```bash
make seed
```

It creates a demo organiser and seven events in different cities: five on sale, one draft and one cancelled. It prints the login, for example:

```
  Demo organiser: demo-organiser@example.com
  Password:       (a new random password)
```

Log in with those at http://localhost:5180/login, then open http://localhost:5180/organiser. The password changes every time you run `make seed`, so use the latest one. Running it again doesn't add duplicates: it refreshes the same events and moves their dates forward so they stay upcoming. It only works in development (it refuses when `APP_ENV=production`).

**Browse as a buyer.** http://localhost:5180 lists what's on. Open an event, add up to 4 tickets and press "Book". You're asked to log in if needed, and after logging in you come back to the event with the same tickets selected. At checkout, try a promo code from the event's editor, then press "Reserve tickets": your seats are held and a countdown starts. "Cancel and release seats" gives them back, and your orders are listed on your account page. "Pay ₹X" opens Razorpay Checkout in test mode once you've added test keys (see "Razorpay test mode" below); without keys it says payments aren't set up.

**How seat holds work.** Reserving takes the seats at once with one database update that refuses to go past the tier's quantity, so two people can never get the last seat. A hold lasts `HOLD_MINUTES` (default 10, set in `.env`); if you don't pay in time, the seats go back on sale automatically.

**Create and publish an event.** On your account page, choose "Become an organiser", then "Open the organiser dashboard" (or go to http://localhost:5180/organiser). The steps are: "Create event" → fill in the details → add ticket tiers (prices in rupees) → optionally upload a cover and add promo codes → "Publish event". Use "Preview" in the editor to see the public page, even for a draft (only you and admins can see a draft).

**Uploaded cover images in development** are stored in `media/` at the repo root (git-ignored, one folder per event under `media/covers/`) and served at `http://localhost:5180/media/...`. Treat it like the database: if you reset the database, delete `media/` too (deleting only `media/` leaves events pointing at missing images). Each machine has its own `media/` folder, like its own database.

### 6. Set up Google sign-in (optional)

Without these settings the "Continue with Google" button is simply hidden.

1. In the [Google Cloud console](https://console.cloud.google.com/), create a project (or pick one). Go to **APIs & Services → OAuth consent screen**, choose **External**, and fill in the app name and your email. Add yourself as a test user.
2. Go to **APIs & Services → Credentials → Create credentials → OAuth client ID**, application type **Web application**.
3. Under **Authorised redirect URIs**, add `http://localhost:5180/api/auth/google/callback`. It must match `GOOGLE_REDIRECT_URL` exactly, so change both if you change `FRONTEND_PORT`.
4. Copy the client ID and secret into your `.env` as `GOOGLE_CLIENT_ID` and `GOOGLE_CLIENT_SECRET`, then restart `make backend`.

Each machine (WSL2 and Mac) uses the same redirect URI, so one OAuth client works on both. Never commit the secret.

### 7. Razorpay test mode (payments)

Pravesh only ever uses Razorpay **test mode**: no real money moves, and the app refuses to start with a key that isn't a test key (`rzp_test_…`). Without keys, everything else works and "Pay" says payments aren't set up.

1. Create a free account at [razorpay.com](https://razorpay.com) and open the Dashboard. Switch to **Test Mode** (the toggle at the top).
2. Go to **Account & Settings → API Keys** and generate a test key. Copy the **Key ID** (starts with `rzp_test_`) and the **Key Secret** (shown once).
3. Put them in `.env` and restart `make backend` and `make worker`:
   ```
   RAZORPAY_KEY_ID=rzp_test_...
   RAZORPAY_KEY_SECRET=...
   RAZORPAY_WEBHOOK_SECRET=        # only if you set up the webhook below
   ```
4. Check **Account & Settings → Payment capture** is on **automatic capture** (the default). Pravesh confirms only *captured* payments.
5. Pay on a held order with Razorpay's test details ([test cards](https://razorpay.com/docs/payments/payments/test-card-details/)):
   - Card `4100 2800 0000 1007` (Visa) or `5555 5100 0008 1006` (Mastercard), any future expiry, any CVV. On the mock bank page, an OTP of 4 to 10 digits succeeds.
   - UPI: `success@razorpay` succeeds, `failure@razorpay` fails.

**How a payment gets confirmed.** The browser's "success" is never trusted on its own. After Checkout, the server checks Razorpay's signature and asks Razorpay for the payment, then marks the order paid. A Razorpay webhook does the same. The worker also asks Razorpay every 2 minutes about recent orders, so **the webhook is optional in development**: keep `make worker` running and payments are confirmed even without it. Whichever arrives first wins, and the others change nothing.

**Optional: receive webhooks locally.** Razorpay can't reach `localhost`, so use a tunnel to the API port, for example a [cloudflared quick tunnel](https://developers.cloudflare.com/cloudflare-one/connections/connect-networks/do-more-with-tunnels/trycloudflare/):
```bash
cloudflared tunnel --url http://localhost:8000
```
In the Dashboard (Test Mode) go to **Account & Settings → Webhooks → Add new webhook**:
- URL: `https://<your-tunnel>.trycloudflare.com/api/payments/webhook`
- Secret: any long random string. Put the same value in `.env` as `RAZORPAY_WEBHOOK_SECRET`, then restart `make backend`.
- Events: `payment.captured`, `order.paid`, `payment.failed`, `refund.processed` and `refund.failed`.

Razorpay may ask for an OTP when you save a test-mode webhook (their webhook docs list the test one). Some popular tunnel domains are blocked by Razorpay; a quick tunnel's address changes on every run, so update the webhook URL each time.

**Late payments.** If a payment arrives after the hold ended, Pravesh takes the seats again when they're free. If they've gone (or the event was cancelled), it refunds the payment in full through Razorpay automatically; the order shows "Refund on its way" and then "Refunded".

### 8. Tickets and emails

**Tickets.** When an order is paid, Pravesh issues one ticket per seat, in the same database step. Each ticket has a QR code and a short code like `7K3M-QX9P`, which staff can type if the QR won't scan. Buyers find them under **My tickets** (`/tickets`). The QR holds a token signed with an Ed25519 key, so the scanner (Milestone 8) can tell a real ticket from a fake one. Whether the ticket is still valid (not used, refunded or cancelled) is always checked in the database.

**The ticket signing key.** In development you don't need to do anything: the first time a ticket is shown, Pravesh creates a key in `.ticket-signing-key` at the repo root (git-ignored) and logs a warning. Each machine gets its own key, so a QR made on one machine won't verify on the other. That's fine for development. To use one key everywhere, and always outside development:
```bash
make ticket-key        # prints two lines; paste them into .env, then restart backend and worker
```
```
TICKET_SIGNING_KEY=...   # the private key: never commit or share it
TICKET_KEY_ID=1
```
The scanner gets the public key from `GET /api/tickets/public-keys`.

**Emails in development (no account needed).** Without `RESEND_API_KEY`, every email is written to the **`outbox/`** folder at the repo root (git-ignored). Each email becomes an `.html` file you can open in a browser (QR images included) and a `.txt` copy, and the worker logs the path. Keep `make worker` running: it sends each email right after the change that caused it, and retries anything pending every 30 seconds. To try it, sign up or reset your password, or pay for a hold, then open the newest file in `outbox/`.

Emails sent so far:
- ticket confirmation, with the QR codes;
- refund notice;
- verify your email, on sign-up (the link works for 24 hours);
- password reset, from "Forgot password?" on the log-in page (the link works once, for 1 hour).

**Sending real emails with Resend (optional).**
1. Create a free account at [resend.com](https://resend.com), then go to **API Keys → Create API key** (permission "Sending access" is enough).
2. Put it in `.env` and restart `make backend` and `make worker`:
   ```
   RESEND_API_KEY=re_...
   EMAIL_FROM=Pravesh <onboarding@resend.dev>
   ```
3. **Without your own domain**, Resend's test sender `onboarding@resend.dev` can only send to the email address of your Resend account, so sign up in Pravesh with that address to receive its emails. Emails to anyone else are refused (403), and Pravesh marks them failed without retrying. To email other people, verify a domain in Resend (**Domains → Add domain**, then add the DNS records it shows) and set `EMAIL_FROM` to an address on it.
4. The free plan allows 100 emails a day and 3,000 a month. Pravesh sends a Resend idempotency key with every email, so a retry never sends it twice.

### 9. Check-in scanner (door staff)

**Who can scan.** An event's organiser, admins, and the event's **check-in staff**. To add staff, open the event in the organiser area (published events) and use **Check-in staff → Send invite**. The person gets an email with a link that works for 7 days. They log in, or sign up, **with that same email address**, and they're on the door team for that event only. In development the invite email lands in `outbox/` like every other email. The organiser can remove staff, or cancel a pending invite, from the same panel.

**Scanning.** Open **`/scan`** (organisers can also use **Open scanner** in the event editor) and pick the event.
- Point the phone at a ticket's QR. A green **Valid** screen with the guest's first name and tier clears itself after 3 seconds. Red screens (**Already used**, with when and by whom; **Not a valid ticket**, with why) stay until tapped.
- **Type code** checks in a ticket by its short code (`XXXX-XXXX`) when the QR won't scan.
- **Last scans** shows the last 10 scans. The counter at the top ("312 / 450 checked in") refreshes after every scan and every 15 seconds.
- Organisers (not staff) get **Undo check-in** on an "Already used" screen, for mistakes at the door.

Check-in opens 12 hours before the event starts and closes 6 hours after it ends. Without a connection, the scanner shows "No connection, scans can't be checked" and never guesses a result.

**Try the scanner on a phone.** Phone browsers only allow the camera on `https://` pages (or `localhost`), so use a free tunnel to the frontend port, for example a [cloudflared quick tunnel](https://developers.cloudflare.com/cloudflare-one/connections/connect-networks/do-more-with-tunnels/trycloudflare/). It works the same in WSL2 and on macOS (`brew install cloudflared`; on WSL2/Linux, download the binary from Cloudflare's releases page).
1. Keep `make backend` running. For the web app, use `make frontend`, or `make frontend-preview` if you want to install the scanner (see below).
2. In another terminal, run:
   ```bash
   cloudflared tunnel --url http://localhost:5180
   ```
   It prints an address like `https://random-words.trycloudflare.com`. The web app forwards `/api` to the API, so one tunnel is enough.
3. **Temporarily** add that address to `.env`, then restart `make backend` (and `make worker`, so invite emails link to it):
   ```
   CORS_ORIGINS=http://localhost:5180,https://random-words.trycloudflare.com
   FRONTEND_URL=https://random-words.trycloudflare.com
   ```
   The API refuses changes from addresses it doesn't know, so without `CORS_ORIGINS` logging in from the phone fails.
4. Open the tunnel address on the phone, log in, go to `/scan` and allow the camera. Show it a ticket from another screen: `/tickets/<id>` on your laptop works.
5. When you're done, stop the tunnel and put `CORS_ORIGINS` and `FRONTEND_URL` back to `http://localhost:5180`. A quick tunnel's address changes every time, so repeat step 3 for each new tunnel.

**Install the scanner on the home screen.** The scanner is an installable app ("Pravesh Scanner") with a dark theme and its own icon. It caches the app itself and the ticket public keys, but scans always need a connection. The development server doesn't include the install files, so run `make frontend-preview` (it builds the app and serves it on the same port, with the same `/api` forwarding) and open it through the tunnel.
- **Android (Chrome):** menu (⋮) → **Install app** (or **Add to Home screen**).
- **iPhone (Safari):** Share → **Add to Home Screen**.

The installed app opens on `/scan`. After code changes, run `make frontend-preview` again; the installed app picks up the new version the next time it opens.

The camera reads QR codes with the browser's built-in BarcodeDetector where there is one (Chrome on Android). Elsewhere (iPhone Safari, Firefox, most desktop browsers) it uses the `barcode-detector` library, a small WebAssembly build of ZXing served with the app. The torch button appears where the phone allows it (most Android phones; not iPhone Safari).

### 10. Organiser dashboard, refunds and admin

Open **Events** as an organiser and click **Dashboard** on a published event:
- **Dashboard:** tickets and money, tiers, sales per day, orders, and live check-in (it refreshes every 10 seconds). All numbers are added up by the server.
- **Refund** (on a paid order): full refunds only. Type a reason (the buyer sees it) and confirm.
  - The tickets stop working at once.
  - The seats go back on sale if the event hasn't started.
  - The buyer gets an email.
  - The worker (`make worker`) asks Razorpay for the money. Without Razorpay keys, the order stays "Refund pending".
  - If Razorpay reports a failed refund, the dashboard shows it with **Retry refund**.
- **Attendees:** one row per ticket, with search and filters, and **Attendees CSV** and **Orders CSV** downloads (up to 10 an hour; they open correctly in Excel).
- **Cancel event** (in the editor) refunds everyone who paid.

**Admin page.** Make an admin with `make create-admin` (see "Accounts" above), log in as them and open **Admin** in the header to search users (and suspend or reactivate them), see every event, and see what needs attention (payments held for review, failed refunds, failed emails).

### 11. Demo mode

Set `DEMO_MODE=true` in `.env` and restart `make backend` and `make worker` (no frontend rebuild:
the web app reads it from `GET /api/site`). Buyer pages then show "Demo site: events aren't real
and no money is charged.", the payment step links to Razorpay's test card details, and the
worker keeps 5 sample events upcoming. When one has passed, it adds a new edition with a new slug
and never changes or deletes an event. This is meant for the public demo (D-077).

### Day to day

- `make down` stops Postgres and Redis. Your data is kept in Docker volumes.
- Switching machines: push before you leave and pull when you arrive. Then run `make install` and `make migrate` if dependencies or migrations changed.
- Run `make help` to see every command.

## Deploying

[docs/DEPLOY.md](docs/DEPLOY.md) is a step-by-step guide for the free setup: Neon (Postgres 19),
Render Key Value (Redis) and a Render web service (the API with its worker), all in Singapore, the
web app on Vercel, Razorpay test webhooks, optional Resend email, a smoke test, and weekly backups
with `deploy/neon-backup.sh`. It costs ₹0 and needs no payment card. A short section covers running
`docker-compose.prod.yml` on your own server instead.

## Layout

```
backend/     FastAPI app (app/), Alembic migrations, pytest tests, Dockerfile. Managed with uv.
frontend/    React + Vite + TypeScript, Tailwind CSS, shadcn/ui, TanStack Query; vercel.json.
e2e/         Playwright end-to-end tests.
loadtest/    k6 script, runner and saved results.
deploy/      neon-backup.sh (free setup); Caddyfile and backup scripts for the own-server option.
docs/        Project overview, architecture, decisions, progress, deployment guide.
docker-compose.yml        Postgres + Redis for local development.
docker-compose.prod.yml   The whole stack on one server.
```
