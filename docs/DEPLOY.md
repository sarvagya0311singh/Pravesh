# Deploying Pravesh

A step-by-step guide for a first deployment on free plans (D-084, D-085). At the end you'll have:

- **the web app on Vercel** (Hobby), which forwards `/api` and `/media` to the API;
- **the API and the background jobs on Render**, as one free web service in Singapore;
- **Redis on Render Key Value** (free) and **Postgres 19 on Neon** (free), both in Singapore;
- Razorpay **test mode** payments with webhooks, and (optionally) real emails through **Resend**.

It costs ₹0 and needs **no payment card**. Plan on about an hour.

**What "free" means here (you accepted this in D-084):**

- The API **goes to sleep after 15 minutes without visitors**. The first visit after that waits
  about a minute while it wakes up; the site shows "Waking up the demo server" meanwhile.
- While it sleeps, nothing runs: expired seat holds, payment checks, emails and reminders wait until
  the next visit wakes it. Reminders may be late or missed.
- Redis can lose its data at any time. Nothing important lives only there: the app rebuilds what it
  needs when it wakes up.

**Accounts you need:** GitHub (the repo), [Neon](https://neon.com),
[Render](https://render.com), [Vercel](https://vercel.com) (sign in with GitHub for all three),
[Razorpay](https://dashboard.razorpay.com) (test mode) and, optionally,
[Resend](https://resend.com).

> **Three rules for the whole guide**
> 1. **Never add a payment card** anywhere. Without a card these services can't charge you; at
>    worst a service pauses until next month.
> 2. **Check that every plan says Free** before you click Create (Neon, Render Key Value, Render
>    web service, Vercel Hobby).
> 3. **Don't use uptime monitors** (UptimeRobot, cron pings and so on) to keep the API awake. Render
>    gives 750 free hours a month for all free services together; keeping it awake uses them up and
>    then everything stops until next month.

---

## 1. Before you start: make the secrets (on your own computer)

Do this in WSL, in your copy of the repo. Nothing here goes to the internet.

1. **The ticket signing key.** `make ticket-key` prints two lines, `TICKET_SIGNING_KEY=…` and
   `TICKET_KEY_ID=1`. **Save both in your password manager now.** This key signs every ticket's
   QR code: if it's lost, tickets already sold can't be checked in. Make it here, on your computer,
   never on a website.
2. **The webhook secret.** `openssl rand -hex 24` prints a random value. Save it in the password
   manager as `RAZORPAY_WEBHOOK_SECRET`.
3. **Razorpay test keys.** In the [Razorpay Dashboard](https://dashboard.razorpay.com), switch to
   **Test Mode** (toggle at the top), then **Account & Settings → API Keys → Generate test key**.
   Save the **Key ID** (`rzp_test_…`) and the **Key Secret** (shown once). Also check **Account &
   Settings → Payment capture** is set to automatic capture.
   **Don't turn on the API key IP whitelist:** Render's outgoing address is shared and changes, so
   payments would start failing at random.

## 2. Neon: the database

1. Sign in at [neon.com](https://neon.com) with GitHub. Stay on the **Free** plan; don't add a card.
2. **Create project:**
   - **Name:** `pravesh`
   - **Postgres version: 19** (the default may be 18; choose 19)
   - **Region: AWS Asia Pacific (Singapore)**, `aws-ap-southeast-1`. It must be Singapore, next to
     the Render service.
3. **Limit the compute:** pick branch `main` at the top of the sidebar, then **Computes →
   Edit → Autoscale**, and drag both ends of the slider to **0.25 CU**. Save. This makes the free
   monthly compute hours last (100 CU-hours a month at 0.25 CU is 400 hours awake; new free
   projects start at 0.25–2 CU, which can use them up 8 times faster). Neon's docs don't say
   whether the free plan allows a maximum of 0.25; if the slider won't go that low, set the lowest
   maximum it allows and tell the planning chat. Leave **Scale to zero** on: the database
   sleeps after 5 minutes without queries and wakes in under a second.
4. **Copy the connection string:** **Dashboard → Connect**. Choose branch `main`, database
   `neondb`, role `neondb_owner`. **Turn off "Connection pooling"**, then copy the string. It looks
   like this (one line):

   ```
   postgresql://neondb_owner:npg_…@ep-xxxx-xxxx.ap-southeast-1.aws.neon.tech/neondb?sslmode=require&channel_binding=require
   ```

   The address must **not** contain `-pooler`. Paste it into the password manager as
   `DATABASE_URL`. Paste it into Render exactly as copied: the app converts it itself and always
   checks the server's certificate.

   *Why direct and not pooled:* Pravesh runs as one process with at most 10 connections, far below
   Neon's limit, and the direct address keeps every Postgres feature. Migrations and backups need
   the direct address anyway. (A pooled string would still work: the app notices `-pooler` and
   adjusts.)

## 3. Render Key Value: Redis

1. Sign in at [render.com](https://render.com) with GitHub. Don't add a card.
2. **New → Key Value:**
   - **Name:** `pravesh-redis`
   - **Region: Singapore (Southeast Asia)**
   - **Maxmemory Policy: noeviction**. Redis then refuses new data when full instead of quietly
     deleting queued jobs.
   - **Instance Type: Free** (25 MB, no disk: data goes when it restarts. That's expected.)
3. **Create Key Value**, wait until it says *Available*, then open **Connect → Internal** and copy
   the **Internal Key Value URL** (`redis://red-…:6379`). Save it as `REDIS_URL`. Use the internal
   URL, not the external one: it only works from your Render services in Singapore, and it needs no
   password.

## 4. Vercel: the web app (first pass)

The API needs the web app's address before it can start, so the web app comes first.

1. At [vercel.com](https://vercel.com) (Hobby plan), **Add New → Project**, import the Pravesh
   repository.
2. **Root Directory: `frontend`**. Vercel detects Vite; `vercel.json` sets the rest. No environment
   variables are needed.
3. **Deploy.** Note the address, for example **`https://pravesh.vercel.app`** (no trailing slash).
   This is your `FRONTEND_URL`.

The site loads, but logging in fails until step 6.

The share preview (`og:image`) uses the production address automatically. With a custom domain,
add an environment variable `SITE_URL` (e.g. `https://tickets.example.com`) and redeploy.

## 5. Render web service: the API and background jobs

1. **New → Web Service**, connect GitHub, choose the Pravesh repository.
2. Fill in:

   | Field | Value |
   |---|---|
   | **Name** | `pravesh-api` (becomes `https://pravesh-api.onrender.com`; if taken, Render adds letters) |
   | **Language** | **Docker** |
   | **Branch** | `main` |
   | **Region** | **Singapore (Southeast Asia)**, the same as the Key Value |
   | **Root Directory** | `backend` |
   | **Dockerfile Path** | `./Dockerfile` (it must point at `backend/Dockerfile`) |
   | **Instance Type** | **Free** (512 MB, 0.1 CPU) |

3. **Environment Variables:** open `.env.production.example` in the repo and enter each setting
   with your values (one by one, or paste `KEY=value` lines with **Add from .env**). At least:

   | Key | Value |
   |---|---|
   | `APP_ENV` | `production` |
   | `EMBEDDED_WORKER` | `true` (runs the background jobs inside the API: free plans have no workers) |
   | `STORAGE_BACKEND` | `database` (covers in Postgres: Render's free disk is wiped on every sleep) |
   | `DATABASE_URL` | the Neon string from step 2, exactly as copied |
   | `REDIS_URL` | the internal Key Value URL from step 3 |
   | `FRONTEND_URL` | your Vercel address from step 4, e.g. `https://pravesh.vercel.app` |
   | `CORS_ORIGINS` | the same address |
   | `RAZORPAY_KEY_ID`, `RAZORPAY_KEY_SECRET` | from step 1 (must start `rzp_test_`) |
   | `RAZORPAY_WEBHOOK_SECRET` | from step 1 |
   | `TICKET_SIGNING_KEY`, `TICKET_KEY_ID` | the two values from step 1 |
   | `DEMO_MODE` | `true` for the public portfolio demo (D-077): a "Demo site" notice, test-payment hints, and 5 sample events kept upcoming |
   | `HOLD_MINUTES` | `10` |

   Leave the email and Google settings empty for now. Don't set `PORT`: Render sets it.

4. **Advanced:**
   - **Docker Command:** `sh /app/start.sh`. It runs the database migrations, then starts the
     API. If a migration fails, the API doesn't start, and the deploy fails with
     "database migration failed; not starting the app" in the logs.
   - **Health Check Path:** `/api/live`
   - **Auto-Deploy:** On Commit
   - Leave Pre-Deploy Command empty (it's for paid plans).
5. **Create Web Service.** The first build takes several minutes. When the log shows
   `Uvicorn running on http://0.0.0.0:10000` and the service is *Live*, open
   `https://pravesh-api.onrender.com/api/health`: it answers `{"status":"ok",…}`. Copy this address
   (from the top of the service page).

If the service keeps failing, the first lines of **Logs** say which setting is wrong: in production
the API refuses a missing ticket key, non-test Razorpay keys or `http://` addresses. Starting takes
about a minute at 0.1 CPU; that's normal.

## 6. Point the web app at the API

Vercel forwards `/api` and `/media` to the address in `frontend/vercel.json`. In your copy of the
repo, replace both `YOUR-SERVICE.onrender.com` with your Render address:

```bash
sed -i 's/YOUR-SERVICE.onrender.com/pravesh-api.onrender.com/g' frontend/vercel.json
git commit -am "chore(deploy): point Vercel at the Render service" && git push
```

Vercel and Render both redeploy. Then `https://pravesh.vercel.app/api/health` answers the same as
Render, and logging in works. Covers are cached by Vercel's CDN, so repeat views don't wake or load
the API.

**Create your admin account.** The free plan has no shell on Render, so run this on your computer
(WSL, in the repo). It connects to Neon directly; the string is read without showing it:

```bash
cd backend
read -rsp "Neon connection string: " NEON && echo
DATABASE_URL="$NEON" uv run python -m app.modules.identity.cli create-admin --email you@example.com --name "Your Name"
unset NEON
```

It asks for the admin password.

## 7. Razorpay test webhook

Razorpay calls the API directly. In the Dashboard (Test Mode): **Account & Settings → Webhooks →
Add new webhook**:

- **Webhook URL:** `https://pravesh-api.onrender.com/api/payments/webhook`
- **Secret:** the `RAZORPAY_WEBHOOK_SECRET` from step 1
- **Active events:** `payment.captured`, `order.paid`, `payment.failed`, `refund.processed`,
  `refund.failed`

Razorpay may ask for an OTP to save it. A webhook to a sleeping API wakes it up; Razorpay retries
if the first try is too slow. Payments are confirmed even without the webhook (the check after
Checkout, and the background check every 2 minutes while awake), but the webhook makes it instant
and is how refund failures are reported.

## 8. Resend: email (optional)

Without a key, emails aren't sent. To send them:

1. Sign up at [resend.com](https://resend.com) → **API Keys → Create API key** (sending access).
2. On Render: **pravesh-api → Environment**, set `RESEND_API_KEY=re_…` and save (the service
   restarts).
3. Without your own domain, keep `EMAIL_FROM=Pravesh <onboarding@resend.dev>`. Resend then only
   delivers to **your Resend account's email address**, which is fine for a demo. To email anyone,
   verify a domain (**Domains → Add domain**, add the DNS records) and set `EMAIL_FROM` to an
   address on it.

## 9. Smoke test

On `https://pravesh.vercel.app`:

- [ ] The home page loads; `/api/health` says `{"status":"ok"}`.
- [ ] Sign up as a buyer; the verify email arrives (at your Resend address, if you set up Resend).
- [ ] Log in as the admin; **Admin** appears in the header.
- [ ] On a second account: **Become an organiser**, create an event (starting within 12 hours, so
      check-in is open), add a tier, upload a cover, publish. The cover shows on the event page.
- [ ] As the buyer: book 2 tickets, **Reserve**, **Pay** with card `4100 2800 0000 1007` (any future
      expiry, any CVV, OTP of 4 to 10 digits) or UPI `success@razorpay`.
- [ ] "You're in!" appears; the ticket shows a QR under **My tickets**.
- [ ] Razorpay Dashboard → Webhooks shows the deliveries as successful.
- [ ] As the organiser on a phone: open `/scan`, allow the camera, scan the QR → **Valid**; scan
      again → **Already used**.
- [ ] Dashboard: refund the order; it ends up "Refunded".
- [ ] **The wake-up:** leave the site alone for 20 minutes (Render's Events tab shows the service
      spinning down), then open a ticket link. "Waking up the demo server" appears, then the page.
      You're still logged in, and the ticket and the cover are still there.
- [ ] On your computer, `deploy/neon-backup.sh` saves a backup (next section).

## Backups and restoring

Neon's free plan only keeps 6 hours of history, so keep your own copies. Covers are in the
database, so **one file is the whole backup**. `deploy/neon-backup.sh` runs on **your computer**
(WSL, with Docker Desktop running). It dumps the database with the `postgres:19-alpine` image (you
install nothing else), checks that the dump can be read back, saves it as
`~/pravesh-backups/neon/pravesh-neon-YYYYMMDD-HHMMSS.dump` (never inside the repo) and keeps the
newest 14. It never prints the connection string. If anything fails it says `BACKUP FAILED …`,
exits with an error, and leaves `LAST_RUN_FAILED.txt` until a later run succeeds.

Give it Neon's **direct** connection string (step 2) one of three ways:

```bash
# a) asked for each time (hidden while you type)
deploy/neon-backup.sh

# b) saved once in a private file, so it can run on a schedule
mkdir -p ~/.config/pravesh && (umask 077; read -rsp "Neon connection string: " u && echo "$u" > ~/.config/pravesh/neon-url)
deploy/neon-backup.sh
```

(c: the `NEON_DATABASE_URL` environment variable.) Options: `BACKUP_DIR` (default
`~/pravesh-backups/neon`), `KEEP` (default 14).

**Run it every week**, from a calendar reminder or Windows Task Scheduler: **Create Basic Task →**
Weekly **→ Start a program**, program `wsl.exe`, arguments
`-e bash -lc "~/pravesh/deploy/neon-backup.sh >> ~/pravesh-backups/neon.log 2>&1"` (use your
clone's path; this needs option b). Tick "Run task as soon as possible after a scheduled start is
missed".

**Keep the settings safe separately.** The backup doesn't hold the Render settings. Keep them in
the password manager, above all **`TICKET_SIGNING_KEY`**: without the same key, restored tickets'
QR codes stop scanning.

**Check a backup** (restore it into a throwaway local database; nothing touches Neon):

```bash
docker run -d --name restore-check -e POSTGRES_PASSWORD=check -e POSTGRES_DB=check postgres:19-alpine
sleep 5
docker exec -i restore-check pg_restore --no-owner --no-privileges -U postgres -d check \
  < ~/pravesh-backups/neon/pravesh-neon-20270103-100000.dump
docker exec restore-check psql -U postgres -d check -c "select count(*) from events"
docker rm -f restore-check
```

**Restore into Neon.** This replaces the data in the database. Safest is a fresh Neon project (or
branch) and pointing Render's `DATABASE_URL` at it; to reuse the same one, take a backup first and
suspend the Render service (**Settings → Suspend**) while restoring:

```bash
read -rsp "Neon connection string (direct): " PGURL && echo && export PGURL
docker run --rm -i -e PGURL postgres:19-alpine sh -c \
  'pg_restore --clean --if-exists --no-owner --no-privileges -d "$PGURL"' \
  < ~/pravesh-backups/neon/pravesh-neon-20270103-100000.dump
unset PGURL
```

Then resume the Render service.

## Updating to a new version

Push to `main`: Vercel and Render both redeploy by themselves. On Render, `start.sh` runs any new
migrations before the new version starts; if one fails, the deploy fails and Render keeps serving
the previous version. Logs:
**pravesh-api → Logs** on Render.

## Limits worth knowing

Checked against the official documentation on 2026-12-28. Plans change; if something here no
longer matches, the linked page wins.

| Service | Limit | What it means for Pravesh |
|---|---|---|
| Render free web service | 512 MB RAM, 0.1 CPU; sleeps after 15 min without inbound requests; about a minute to wake ([free](https://render.com/docs/free)) | Measured: ~110 MB at rest, ~350 MB peak, ~50 s to start (D-085) |
| | 750 free instance hours a month per workspace ([free](https://render.com/docs/free)) | Enough for one service that sleeps; another always-on free service would share them |
| | 5 GB outbound bandwidth a month without a card; over it, free services pause until next month ([pricing](https://render.com/pricing), [free](https://render.com/docs/free)) | Vercel caches covers, which are most of the bytes |
| | Ephemeral disk; no shell, no pre-deploy command, no background workers on Free ([free](https://render.com/docs/free), [deploys](https://render.com/docs/deploys)) | Covers in Postgres; jobs inside the API; migrations in `start.sh`; admin created from your computer |
| | Health checks need a 2xx/3xx within 5 s ([health checks](https://render.com/docs/health-checks)); SIGTERM, then 30 s to stop ([deploys](https://render.com/docs/deploys)) | `/api/live` answers without touching the database; the app stops cleanly within 20 s |
| | Outbound addresses are shared and can change ([outbound IPs](https://render.com/docs/outbound-ip-addresses)) | Don't restrict the Razorpay key by IP |
| | Regions include Singapore ([regions](https://render.com/docs/regions)); web services ([docs](https://render.com/docs/web-services)) | |
| Render Key Value free | 25 MB, 50 connections, no persistence, one per workspace ([Key Value](https://render.com/docs/key-value)) | Redis holds only rebuildable data |
| Render Postgres free | **Expires after 30 days** ([free](https://render.com/docs/free)) | Never use it: Neon instead |
| Neon free | 1 GB storage per project; 100 CU-hours a month per project; scales to zero after 5 min ([plans](https://neon.com/docs/introduction/plans), [pricing](https://neon.com/pricing), [scale to zero](https://neon.com/docs/introduction/scale-to-zero)) | Max 0.25 CU = 400 awake hours a month |
| | 5 GB egress a month; over it, the database is paused (HTTP 402) until next month ([plans](https://neon.com/docs/introduction/plans)) | Covers come from Vercel's cache, not Neon, after the first view |
| | Restore history only 6 hours ([plans](https://neon.com/docs/introduction/plans)) | Hence your own weekly backups |
| | Pooled addresses (`-pooler`) are PgBouncer in transaction mode ([pooling](https://neon.com/docs/connect/connection-pooling), [connect](https://neon.com/docs/connect/connect-from-any-app)) | Use the direct address |
| | Postgres 14–19, Singapore is `aws-ap-southeast-1` ([versions](https://neon.com/docs/postgresql/postgres-version-policy), [regions](https://neon.com/docs/introduction/regions), [compute sizes](https://neon.com/docs/guides/autoscaling-guide)) | |
| Vercel Hobby | Personal, non-commercial use ([terms](https://vercel.com/legal/terms), [fair use](https://vercel.com/docs/limits/fair-use-guidelines)) | A portfolio demo fits |
| | Rewrites to another site are proxied ([rewrites](https://vercel.com/docs/routing/rewrites)), with a 120 s limit per request ([ROUTER_EXTERNAL_TARGET_ERROR](https://vercel.com/docs/errors/ROUTER_EXTERNAL_TARGET_ERROR)) | The site's own retries cover a longer wake-up |
| | Caches proxied answers that say `CDN-Cache-Control` ([rewrites](https://vercel.com/docs/routing/rewrites), [CDN cache](https://vercel.com/docs/caching/cdn-cache)); on for projects created since 2026-04-06 | Covers are cached; for an older project add the header `x-vercel-enable-rewrite-caching: 1` |
| Razorpay | Optional API key IP whitelist ([docs](https://razorpay.com/docs/payments/dashboard/account-settings/api-key-ip-whitelist/)) | Leave it off |

## If something goes wrong

| Symptom | Likely cause |
|---|---|
| Render deploy fails, "not starting the app" | A migration failed; the lines above it say why (often a wrong `DATABASE_URL`) |
| Render deploy fails with a settings error | A refused production setting: the first lines of **Logs** name it |
| `DATABASE_URL` error mentioning the certificate | The string was changed by hand; copy it again from Neon |
| Logging in fails with "a page that isn't allowed to call the API" | `CORS_ORIGINS` isn't exactly the Vercel address |
| Pages load but `/api` gives 404 on Vercel | `frontend/vercel.json` still says `YOUR-SERVICE` (step 6) |
| "We couldn't reach Pravesh" after 3 minutes | The service failed to wake: check Render's Logs and Events; or the month's free hours or bandwidth ran out |
| Payments stay pending | Wrong webhook secret, or the API is asleep (they're checked again when it wakes) |
| No emails | `RESEND_API_KEY` missing, or sending to an address other than your Resend account's |
| Neon answers "402" or "quota exceeded" | The month's compute or egress ran out; it comes back next month |

## Own server (the other option)

If you'd rather run everything on one Linux server you control (D-066), `docker-compose.prod.yml`
still works: Caddy (HTTPS) in front of the API, a separate worker, Postgres, Redis, covers on a
volume and a nightly `pg_dump`. On the server:

```bash
git clone https://github.com/<you>/pravesh.git && cd pravesh
cp .env.production.example .env && nano .env    # also fill in the "Own server only" block
docker compose -f docker-compose.prod.yml up -d --build
```

Open ports 80 and 443, set `SITE_ADDRESS` to the server's hostname (e.g. `203-0-113-7.sslip.io`),
and point `frontend/vercel.json` at it instead of Render. Compose runs the migrations first and sets
`EMBEDDED_WORKER=false` and local cover storage itself. Back it up from your computer with
`deploy/pull-backup.sh user@server`, which copies the database and the covers over SSH (see the
comments at the top of the script).
