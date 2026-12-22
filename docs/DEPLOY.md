# Deploying Pravesh

A step-by-step guide for a first deployment (D-066). At the end you'll have:

- **one server** (Oracle Cloud Always Free, or any small VPS) running the API, the worker,
  Postgres, Redis and Caddy with Docker Compose, plus a nightly database backup;
- **the web app on Vercel**, which forwards `/api` and `/media` to the server;
- Razorpay **test mode** payments with webhooks, and real emails through **Resend**.

It costs nothing: Oracle's Always Free tier, Vercel's Hobby plan, Razorpay test mode and Resend's
free plan. Plan on about an hour.

**Accounts you need:** Oracle Cloud (or a VPS provider), GitHub (the repo), Vercel (sign in with
GitHub), Razorpay (test mode) and Resend.

Commands in grey boxes run **on the server** unless the step says otherwise.

---

## 1. Create the server

**Oracle Cloud (Always Free).**
1. Sign up at [cloud.oracle.com](https://cloud.oracle.com). A card is needed to verify you, but
   Always Free resources are never charged.
2. **Compute → Instances → Create instance.**
   - Image: **Ubuntu 24.04** (or newer).
   - Shape: **Ampere (VM.Standard.A1.Flex)**, 2 OCPUs and 12 GB memory, which is within Always
     Free. If Ampere is "out of capacity", try another availability domain, or later.
   - Networking: keep "Assign a public IPv4 address" on.
   - SSH keys: upload your public key (`~/.ssh/id_ed25519.pub`; make one with `ssh-keygen -t ed25519`).
3. Note the instance's **public IP**, for example `203.0.113.7`.

**Any other VPS** (Hetzner, DigitalOcean and so on) works the same: Ubuntu 24.04, 2 GB of memory
or more, and a public IPv4 address.

**Open ports 80 and 443.**
- Oracle has two firewalls:
  1. Instance → **Subnet → Security list → Add ingress rules**. Add source `0.0.0.0/0`, TCP,
     destination port `80`, then the same for `443`.
  2. On the server itself (Oracle's Ubuntu images block everything but SSH):
     ```bash
     sudo iptables -I INPUT 6 -m state --state NEW -p tcp --dport 80 -j ACCEPT
     sudo iptables -I INPUT 6 -m state --state NEW -p tcp --dport 443 -j ACCEPT
     sudo netfilter-persistent save
     ```
- Other VPS providers: open 80 and 443 in their firewall panel if they have one.

**Your server's hostname.** You don't need a domain: [sslip.io](https://sslip.io) turns an IP into
a hostname. Write the IP with dashes: `203.0.113.7` becomes **`203-0-113-7.sslip.io`**. Caddy gets
a free HTTPS certificate for it automatically. (With your own domain, point an A record at the IP
and use that name instead.)

## 2. Install Docker and get the code

Log in: `ssh ubuntu@203.0.113.7` (the user is `ubuntu` on Oracle's Ubuntu image).

```bash
curl -fsSL https://get.docker.com | sudo sh        # Docker Engine and the compose plugin
sudo usermod -aG docker $USER                       # use docker without sudo...
exit                                                # ...after logging in again
```

```bash
ssh ubuntu@203.0.113.7
git clone https://github.com/sarvagya0311singh/Pravesh.git pravesh
cd pravesh
docker compose version                              # should print v2.x or newer
```

## 3. Point the web app at your server (on your laptop)

Vercel forwards `/api` and `/media` to the server named in `frontend/vercel.json`. In your
laptop's copy of the repo, replace both `YOUR-SERVER.sslip.io` with your hostname:

```bash
sed -i.bak 's/YOUR-SERVER.sslip.io/203-0-113-7.sslip.io/g' frontend/vercel.json && rm frontend/vercel.json.bak
git commit -am "chore(deploy): point Vercel at the server" && git push
```

## 4. Create the Vercel project

1. Sign in at [vercel.com](https://vercel.com) with GitHub, then **Add New → Project** and import the
   Pravesh repository.
2. **Root Directory: `frontend`**. Vercel detects Vite; `vercel.json` sets the rest. No
   environment variables are needed.
3. **Deploy.** Note the address, for example **`https://pravesh.vercel.app`**. This is your
   `FRONTEND_URL`.

The site loads, but the API isn't running yet, so logging in fails until step 7.

The share preview in `index.html` (`og:image`) needs the site's full address. On Vercel it is
filled in at build time from `VERCEL_PROJECT_PRODUCTION_URL` (e.g. `https://pravesh.vercel.app`), so
nothing needs setting. With a custom domain, add an environment variable `SITE_URL` (e.g.
`https://tickets.example.com`, no trailing slash) to the Vercel project and redeploy. To check, open
the live page source and look for `og:image`: it must start with `https://`.

## 5. Get the Razorpay test keys

In the [Razorpay Dashboard](https://dashboard.razorpay.com), switch to **Test Mode** (toggle at the
top), then **Account & Settings → API Keys → Generate test key**. Copy the **Key ID**
(`rzp_test_…`) and the **Key Secret** (shown once). Also check **Account & Settings → Payment
capture** is on automatic capture.

## 6. Fill in `.env` on the server

```bash
cd ~/pravesh
cp .env.production.example .env
openssl rand -hex 24      # run twice: one for POSTGRES_PASSWORD, one for RAZORPAY_WEBHOOK_SECRET
docker compose -f docker-compose.prod.yml run --rm --no-deps -e APP_ENV=development api \
  python -m app.modules.tickets.cli    # prints TICKET_SIGNING_KEY and TICKET_KEY_ID
nano .env
```

The `run` command builds the image the first time (a few minutes). Fill in at least:

| Setting | Value |
|---|---|
| `SITE_ADDRESS` | `203-0-113-7.sslip.io` |
| `POSTGRES_PASSWORD` | the first `openssl rand -hex 24` |
| `FRONTEND_URL` and `CORS_ORIGINS` | `https://pravesh.vercel.app` (no trailing slash) |
| `RAZORPAY_KEY_ID`, `RAZORPAY_KEY_SECRET` | from step 5 |
| `RAZORPAY_WEBHOOK_SECRET` | the second `openssl rand -hex 24` (you'll paste it into Razorpay in step 8) |
| `TICKET_SIGNING_KEY`, `TICKET_KEY_ID` | the two lines the ticket command printed |
| `DEMO_MODE` | `true` for the public portfolio demo (D-077). It shows a "Demo site" notice and test-payment hints, and the worker keeps 5 sample events upcoming. It only ever adds events, and the demo organiser has no password. `make seed` stays development-only. |

Save a copy of `TICKET_SIGNING_KEY` in your password manager: without it, tickets already sold
can't be checked in. Never commit `.env`.

The API checks these on start and refuses to run in production with a weak or default database
password, a missing ticket key, non-test Razorpay keys, or `http://` addresses. If it stops, the
first lines of `docker compose -f docker-compose.prod.yml logs api` say which setting is wrong.

## 7. Start everything

```bash
docker compose -f docker-compose.prod.yml up -d --build
docker compose -f docker-compose.prod.yml run --rm api alembic upgrade head      # create the tables
docker compose -f docker-compose.prod.yml ps                                      # api should be "healthy"
```

Check it from your laptop: `curl https://203-0-113-7.sslip.io/api/health` answers
`{"status":"ok"}`. The first request can take a few seconds while Caddy gets the certificate.
Through Vercel, `https://pravesh.vercel.app/api/health` should answer the same.

**Create your admin account** (it asks for a password):

```bash
docker compose -f docker-compose.prod.yml exec api \
  python -m app.modules.identity.cli create-admin --email you@example.com --name "Your Name"
```

## 8. Add the Razorpay webhook

Razorpay calls the server directly. In the Dashboard (Test Mode): **Account & Settings → Webhooks →
Add new webhook**.
- **Webhook URL:** `https://203-0-113-7.sslip.io/api/payments/webhook`
- **Secret:** the same value as `RAZORPAY_WEBHOOK_SECRET` in `.env`
- **Active events:** `payment.captured`, `order.paid`, `payment.failed`, `refund.processed`,
  `refund.failed`

Razorpay may ask for an OTP to save it. Payments are still confirmed without the webhook (the
check after Checkout, and the worker every 2 minutes), but the webhook makes it instant and is
how refund failures are reported.

## 9. Add Resend for email

Without a key, emails aren't sent. To send them:
1. Sign up at [resend.com](https://resend.com) → **API Keys → Create API key** (sending access).
2. On the server, set `RESEND_API_KEY=re_…` in `.env`.
3. Without your own domain, keep `EMAIL_FROM=Pravesh <onboarding@resend.dev>`. Resend then only
   delivers to **your Resend account's email address**, which is fine for a demo. To email anyone,
   verify a domain (**Domains → Add domain**, add the DNS records) and set `EMAIL_FROM` to an
   address on it.
4. Apply it: `docker compose -f docker-compose.prod.yml up -d` (recreates the API and worker).

## 10. Smoke test

On `https://pravesh.vercel.app`:

- [ ] The home page loads; `/api/health` says `{"status":"ok"}`.
- [ ] Sign up as a buyer; the verify email arrives (at your Resend address).
- [ ] Log in as the admin; **Admin** appears in the header.
- [ ] On a second account: **Become an organiser**, create an event (starting within 12 hours, so
      check-in is open), add a tier, upload a cover, publish.
- [ ] The cover shows on the event page (served from the server's `/media`).
- [ ] As the buyer: book 2 tickets, **Reserve**, **Pay** with card `4100 2800 0000 1007` (any future
      expiry, any CVV, OTP of 4 to 10 digits) or UPI `success@razorpay`.
- [ ] "You're in!" appears; the ticket email arrives; the ticket shows a QR under **My tickets**.
- [ ] Razorpay Dashboard → Webhooks shows the deliveries as successful.
- [ ] As the organiser on a phone: open `/scan`, allow the camera, scan the QR → **Valid**; scan
      again → **Already used**.
- [ ] Dashboard: refund the order → the buyer gets the refund email; the order ends up "Refunded".
- [ ] `docker compose -f docker-compose.prod.yml exec backup pravesh-backup now` writes a backup.

## Updating to a new version

```bash
cd ~/pravesh
git pull
docker compose -f docker-compose.prod.yml up -d --build
docker compose -f docker-compose.prod.yml run --rm api alembic upgrade head
```

Vercel redeploys the frontend by itself on every push to `main`. Look at the logs with
`docker compose -f docker-compose.prod.yml logs -f api worker`.

## Backups and restoring

The `backup` service runs `pg_dump` every night at 21:00 UTC (02:30 in India) and keeps the newest
7 files in the `backups` volume. Covers live in the `media` volume.

```bash
C="docker compose -f docker-compose.prod.yml"
$C exec backup ls -lh /backups                     # list backups
$C exec backup pravesh-backup now                  # make one now
$C cp backup:/backups/pravesh-2026-12-17.dump .     # copy one off the container (then scp it home)
```

Backups on the same server don't survive losing the server, so copy one home now and then:
`scp ubuntu@203.0.113.7:~/pravesh/pravesh-2026-12-17.dump .`

**Restore a backup.** This replaces everything in the database with the backup's contents, so
make a fresh backup first:

```bash
C="docker compose -f docker-compose.prod.yml"
$C exec backup pravesh-backup now                  # safety copy of the current state
$C stop api worker                                 # nobody writes during the restore
$C exec backup sh -c 'pg_restore --clean --if-exists --no-owner --dbname="$PGDATABASE" /backups/pravesh-2026-12-17.dump'
$C start api worker
```

To restore a file from your laptop, copy it in first:
`$C cp pravesh-2026-12-17.dump backup:/backups/`.

## If something goes wrong

| Symptom | Likely cause |
|---|---|
| `curl https://<host>/api/health` times out | Ports 80/443 not open (both Oracle firewalls, step 1) |
| Certificate errors | `SITE_ADDRESS` doesn't match the IP, or port 80 is blocked (Let's Encrypt checks it) |
| `api` keeps restarting | A setting is refused: `docker compose -f docker-compose.prod.yml logs api` |
| Logging in fails with "a page that isn't allowed to call the API" | `CORS_ORIGINS` isn't exactly the Vercel address |
| Pages load but `/api` gives 404 on Vercel | `frontend/vercel.json` still says `YOUR-SERVER` (step 3) |
| Payments stay pending | Wrong webhook secret, or the worker isn't running (`ps`) |
| No emails | `RESEND_API_KEY` missing, or sending to an address other than your Resend account's |
