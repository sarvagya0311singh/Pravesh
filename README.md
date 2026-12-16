# Pravesh

*Pravesh* means "entry". It is an event-ticketing platform: organisers create events and sell tickets,
buyers pay with Razorpay (test mode) and get a QR ticket by email, and staff scan the QR at the door.
The headline goal is **no overselling under load**, proven with a k6 load test.

Stack: React + Vite + TypeScript frontend, FastAPI (Python) modular-monolith backend, PostgreSQL, Redis, ARQ worker.
See [`docs/`](docs/) for scope, architecture and decisions.

> Status: Milestone 7 done (accounts, events, public pages, checkout with seat holds, Razorpay test payments, QR tickets and emails). Next: the check-in scanner.

## Quickstart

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
make frontend   # web app on http://localhost:5180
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

### 4. Tests and linters

```bash
make test       # pytest (needs `make up`; uses a separate pravesh_test database) + vitest
make lint       # ruff, mypy, eslint, prettier, tsc
```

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
- Events: `payment.captured`, `order.paid` and `payment.failed` (add `refund.processed` too, for later).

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

### Day to day

- `make down` stops Postgres and Redis. Your data is kept in Docker volumes.
- Switching machines: push before you leave and pull when you arrive. Then run `make install` and `make migrate` if dependencies or migrations changed.
- Run `make help` to see every command.

## Layout

```
backend/    FastAPI app (app/), Alembic migrations, pytest tests. Managed with uv.
frontend/   React + Vite + TypeScript, Tailwind CSS, shadcn/ui, TanStack Query.
docs/       Project overview, architecture, decisions, progress.
docker-compose.yml   Postgres + Redis for local development.
```
