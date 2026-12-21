# Self-hosting Wild Hound Club on your own server (PostgreSQL)

This guide sets up the app on a Linux server (Ubuntu 22.04/24.04 used in the examples) with your own PostgreSQL
database. The app is two parts:

- **Backend**: Python (FastAPI) in `backend/`. It serves everything under `/api` and talks to PostgreSQL.
- **Frontend**: a React site in `frontend/`, built once into static files and served by nginx.

nginx serves the site and forwards `/api` to the backend. MongoDB is no longer used.

---

## Before you go live: services that need your own accounts

The database is fully yours. Four outside services were managed by Emergent in the preview, and their keys won't
work on your server:

| Service | What it does | What you need |
|---|---|---|
| **Clerk** | Sign-in, sign-up, password reset | Your own Clerk application → `CLERK_PUBLISHABLE_KEY`, `CLERK_SECRET_KEY` |
| **Stripe** | Membership, skill unlocks, bookings, shop | Your own Stripe account → `STRIPE_SECRET_KEY`, `STRIPE_PUBLISHABLE_KEY`, `STRIPE_WEBHOOK_SECRET` |
| **File storage** | Dog photos, profile photos, training and chat media, admin files | `backend/storage.py` calls Emergent object storage. It needs a small change to use your own storage (e.g. S3, Cloudflare R2 or Backblaze B2) |
| **Email** | Booking and order confirmations, waiting-list welcome, contact form | `backend/emailer.py` calls Emergent's managed email. It needs a small change to use your own Resend (or similar) account |

**Note:** until storage and email are switched over, uploads and emails will fail. Everything else works.

**Start fresh:** the database begins empty. Skills, levels, rewards, shop products, starter UK walks and settings
are created automatically on first start. Members sign up again with your own Clerk application.

---

## 1. Server packages

```bash
sudo apt update
sudo apt install -y postgresql nginx python3.11 python3.11-venv git
# Node 20 + yarn (only needed to build the frontend; you can also build on your laptop and copy frontend/dist)
curl -fsSL https://deb.nodesource.com/setup_20.x | sudo -E bash -
sudo apt install -y nodejs && sudo corepack enable
```

PostgreSQL **14 or newer** is required. Ubuntu 22.04 ships 14, and 24.04 ships 16.

## 2. Create the database

```bash
sudo -u postgres psql <<'SQL'
CREATE ROLE wildhound LOGIN PASSWORD 'choose-a-long-password';
CREATE DATABASE wildhound OWNER wildhound;
SQL
```

If PostgreSQL runs on another machine, allow the app server in that machine's `pg_hba.conf`, and use
`sslmode=require` in the URL: `postgresql+asyncpg://...?ssl=require`.

## 3. Get the code and install the backend

```bash
sudo mkdir -p /srv/wildhound && sudo chown $USER /srv/wildhound
git clone <your-repo-url> /srv/wildhound && cd /srv/wildhound/backend
python3.11 -m venv .venv
.venv/bin/pip install -r requirements.txt
cp .env.example .env   # then edit .env (next step)
```

## 4. Fill in `backend/.env`

Every setting is explained in `backend/.env.example`. At minimum:

```
DATABASE_URL=postgresql+asyncpg://wildhound:choose-a-long-password@127.0.0.1:5432/wildhound
APP_URL=https://www.your-domain.co.uk
CORS_ORIGINS=https://www.your-domain.co.uk
ADMIN_EMAIL=you@your-domain.co.uk
CLERK_PUBLISHABLE_KEY=...   CLERK_SECRET_KEY=...
STRIPE_SECRET_KEY=...       STRIPE_PUBLISHABLE_KEY=...   STRIPE_WEBHOOK_SECRET=...
STRIPE_MODE=live
```

Keep the file private: `chmod 600 backend/.env`.

## 5. Create the tables and the starting data

```bash
cd /srv/wildhound/backend
.venv/bin/alembic upgrade head     # creates every table (safe to re-run; only applies new migrations)
.venv/bin/python seed.py           # skills, levels, rewards, shop, walks, settings (safe to re-run)
```

The backend also runs both commands each time it starts (`DB_AUTO_MIGRATE=true`). Running them by hand first
shows any problem straight away.

## 6. Stripe set-up (once)

1. **Products.** The app sells membership (£35/month) and a skill unlock (£4.99) using Stripe prices with lookup
   keys `whc_membership_monthly` and `whc_skill_unlock`. Create them once:
   ```bash
   cd /srv/wildhound/backend
   .venv/bin/python -c "from dotenv import load_dotenv; load_dotenv('.env'); import os, stripe; stripe.api_key = os.environ['STRIPE_SECRET_KEY']; from routers.payments import sync_catalog; sync_catalog(); print('Stripe products ready')"
   ```
   Shop items, walks and assessments need no Stripe products, because their prices come from the database.
2. **Webhook.** In Stripe → Developers → Webhooks, add the endpoint `https://www.your-domain.co.uk/api/stripe/webhook`
   with these events:
   `checkout.session.completed`, `checkout.session.async_payment_succeeded`, `checkout.session.async_payment_failed`,
   `checkout.session.expired`, `customer.subscription.created`, `customer.subscription.updated`,
   `customer.subscription.deleted`, `charge.refunded`.
   Copy its signing secret into `STRIPE_WEBHOOK_SECRET`.
3. **Billing portal.** In Stripe → Settings → Billing → Customer portal, switch the portal on so members can manage
   or cancel their membership.
4. **Tax (optional).** Add your head-office address in Stripe Tax settings, and Stripe will calculate VAT.

If the webhook is missed, payments still complete. The success page checks with Stripe, and a background job
retries any paid order that hasn't been handed over yet. Admins can also retry from Admin → Payments.

## 7. Clerk set-up (once)

In your Clerk application, enable **Email + password** and **email verification**. Add your domain under
**Domains**. With `pk_live_` keys, the app treats this as the production environment.

The first person to sign in with an `ADMIN_EMAIL` address becomes an admin.

## 8. Run the backend as a service

`/etc/systemd/system/wildhound.service`:

```ini
[Unit]
Description=Wild Hound Club API
After=network.target postgresql.service

[Service]
User=www-data
WorkingDirectory=/srv/wildhound/backend
ExecStart=/srv/wildhound/backend/.venv/bin/uvicorn server:app --host 127.0.0.1 --port 8001 --proxy-headers --forwarded-allow-ips=127.0.0.1
Restart=always
RestartSec=3

[Install]
WantedBy=multi-user.target
```

```bash
sudo chown -R www-data /srv/wildhound/backend
sudo systemctl daemon-reload && sudo systemctl enable --now wildhound
curl -s http://127.0.0.1:8001/api/payments/pricing    # should print the prices as JSON
```

**Use one backend process** (no `--workers`). It is asynchronous and handles many members at once.

The background jobs start inside it: account purge, booking reminders, monthly pack matching, pod housekeeping and
the payment retry. If you ever run several processes, set `DB_AUTO_MIGRATE=false` and run step 5 during each deploy
instead.

## 9. Build the frontend and configure nginx

```bash
cd /srv/wildhound/frontend
yarn install --frozen-lockfile
yarn build                      # output: frontend/dist
```

The frontend needs no settings of its own. It calls `/api/...` on the same domain, and it fetches the Clerk key
from the backend.

`/etc/nginx/sites-available/wildhound`:

```nginx
server {
    listen 80;
    server_name www.your-domain.co.uk;

    root /srv/wildhound/frontend/dist;
    index index.html;
    client_max_body_size 25m;          # photo, video and PDF uploads (up to 20 MB)

    location /api/ {
        proxy_pass http://127.0.0.1:8001;
        proxy_set_header Host $host;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Host $host;
        proxy_set_header X-Forwarded-Proto $scheme;
        proxy_read_timeout 120s;
    }

    location /assets/ {                # built files have hashed names: cache for a year
        expires 1y;
        add_header Cache-Control "public, immutable";
        try_files $uri =404;
    }

    location / {
        try_files $uri /index.html;    # app routes like /skills or /shop/orders
    }
}
```

```bash
sudo ln -s /etc/nginx/sites-available/wildhound /etc/nginx/sites-enabled/
sudo nginx -t && sudo systemctl reload nginx
sudo apt install -y certbot python3-certbot-nginx && sudo certbot --nginx -d www.your-domain.co.uk   # HTTPS
```

## 10. Check it works

1. Open the site, sign up with your `ADMIN_EMAIL` address and add a dog.
2. Open **Admin**. Skills, the shop and the walks list should all be filled in.
3. Make a small real purchase (e.g. a sticker), then refund it in Stripe. The order should show **Refunded** and
   the stock should go back up.

---

## Updating to a new version

```bash
cd /srv/wildhound && git pull
backend/.venv/bin/pip install -r backend/requirements.txt
(cd backend && .venv/bin/alembic upgrade head && .venv/bin/python seed.py)
(cd frontend && yarn install --frozen-lockfile && yarn build)
sudo systemctl restart wildhound
```

Migrations only add or change what is new. The seed only inserts missing rows, so it never overwrites admin edits.

## Backups

```bash
# nightly, e.g. from cron: keeps 14 days
pg_dump -Fc -U wildhound -h 127.0.0.1 wildhound > /var/backups/wildhound-$(date +%F).dump
find /var/backups -name 'wildhound-*.dump' -mtime +14 -delete
# restore into an empty database
pg_restore -U wildhound -h 127.0.0.1 -d wildhound --clean --if-exists /var/backups/wildhound-YYYY-MM-DD.dump
```

Uploaded photos and files live in your file storage, not the database, so back that up separately.

## Troubleshooting

- **The backend won't start:** run `journalctl -u wildhound -n 100`. A `DATABASE_URL` or password problem shows
  up here as `postgres migrate/seed: ...`.
- **The database restarted:** the backend reconnects by itself (connections are checked before use). No restart
  is needed.
- **"Invalid origin_url" at checkout:** `APP_URL` must match the address members use, including `www`.
- **Payments complete but nothing unlocks:** check the webhook's signing secret, and look under
  Admin → Payments → stuck payments. Pressing **Retry** there re-runs the hand-over safely.
- **Schema check (for developers):** `cd backend && .venv/bin/alembic check` should report
  "No new upgrade operations detected".

## Where things are (for developers)

- Tables: `backend/orm/*.py` (SQLAlchemy 2.0). Migrations: `backend/alembic/versions/`. Seed: `backend/lib/seed_pg.py`.
- Data access: `backend/lib/*_repo.py`, `members.py`, `progress.py`, `catalogue.py`, `notifications.py`.
- Connection and sessions: `backend/lib/pg.py`. The migration history is in `memory/POSTGRES_MIGRATION_PLAN.md`.
