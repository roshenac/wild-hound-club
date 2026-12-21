# Wild Hound Club: migration status report (21 Dec 2026)

No development was done for this report. Results below come from commands run just before writing it.

## Short answer

**No, the Django migration is not complete.** Only Stage 0 of 9 (the foundation) is finished. The app that runs today,
in the preview and anywhere else, is still the **FastAPI** backend on **PostgreSQL**. That part is complete: the
MongoDB → PostgreSQL migration is finished.

## Status per item

| # | Item | Status | Evidence / what's missing |
|---|---|---|---|
| 1 | FastAPI backend completely migrated to Django | **Incomplete** | Stage 0 of 9 done. FastAPI still serves the whole API. |
| 2 | All API endpoints in Django REST Framework | **Not started** | 0 of 158 endpoints ported. Django only answers `GET /api/` (a placeholder root). The endpoint list is in `ENDPOINTS.md`. |
| 3 | All SQLAlchemy models migrated to Django ORM | **Complete and tested** | All 48 tables in `backend/apps/data/models/`. Test: a Django-built database is identical to the Alembic-built one (columns, types, defaults, 78 foreign keys with ON DELETE/ON UPDATE, 12 unique constraints, 51 indexes, 26 checks, sequences). |
| 4 | Alembic migrations replaced with Django migrations | **Implemented but not tested** (the Django side is complete and tested) | `apps/data/migrations/0001_initial.py` builds the full schema, is reversible (tested), and is recorded as applied on the preview DB (`--fake-initial`, data unchanged). **Alembic is still in use** by the running FastAPI app; removing it belongs to Stage 8. |
| 5 | PostgreSQL working correctly | **Complete and tested** | `pg_isready`: accepting connections. Both apps' test suites pass against it (results below). |
| 6 | Clerk authentication and permissions | **Complete and tested in FastAPI · Not started in Django** | FastAPI: working and tested (browser + API, 8/8 regression criteria at the end of the Postgres migration). Django: the logic has been read and designed but **no code is written yet** (Stage 1). |
| 7 | Stripe preserved and tested | **Complete and tested in FastAPI · Not started in Django** | FastAPI: Stripe test-mode checkout, webhook, refunds and fulfilment-race tests passed in the Postgres migration. Django: Stage 5. |
| 8 | Redis, Celery worker, Celery Beat | **Not started** | Celery and Redis packages are installed, and the Redis server package is installed in this workspace but **not running or configured**. There's no `config/celery.py` and no tasks. The 5 timed jobs still run inside FastAPI. |
| 9 | Local file storage + production R2/S3 storage | **Not started** | Researched (Cloudflare R2/S3/MinIO via boto3). No code yet, and your R2/S3 keys haven't been requested yet. Today, uploads use **Emergent's** storage, so uploads won't work outside Emergent. |
| 10 | Resend with a local email testing option | **Not started** | Researched (Resend REST API + idempotency keys + console/file mailer for local use). No code yet, and your Resend key hasn't been requested yet. Today, email uses **Emergent's** service, so emails won't send outside Emergent. |
| 11 | React frontend tested against the Django API | **Not started** | No Django endpoints exist yet. The frontend is tested against FastAPI on Postgres (8/8 criteria passed). |
| 12 | Automated tests run | **Complete and tested** for the work done so far | See the actual results below. |
| 13 | Docker Compose and required config files | **Not started** (a few files are done) | Missing: `docker-compose.yml`, `Dockerfile`, root `.env.example`, Docker-focused README, GitHub Actions check, startup script. Present: `backend/manage.py`, Django settings (dev/test/prod), `backend/requirements-django.txt`, `backend/.env.example` (FastAPI), `SELF_HOSTING.md` (FastAPI on Linux, no Docker). `README.md` is still the original template README. |
| 14 | Clone onto a fresh Mac and run the complete application without Emergent | **Incomplete** | The Django version can't run yet. The current FastAPI version **can** run on a Mac (commands below), but uploads and emails still depend on Emergent, and the frontend installs two Emergent-hosted packages. |

## Actual automated test results (run today)

```
cd backend && ../.venv-django/bin/pytest -c pytest-django.ini -q
8 passed in 11.99s                      # Django Stage 0 (schema identical, reversible migrations, seed, cascades, constraints)

cd backend && python -m pytest -q tests/test_pg_stage{1..6}*.py   # (the 7 PostgreSQL test files)
18 passed in 7.59s                      # FastAPI on PostgreSQL
```

The 18 older end-to-end tests (`tests/test_tscheck_*.py`) and the browser regression (8/8 criteria) last passed at
the end of the PostgreSQL migration. They weren't re-run for this report.

## Remaining blockers

1. **The Django API isn't built.** All 158 endpoints, Stages 1–6, have to be ported before anything can run on Django.
2. **Your keys:**
   - a Cloudflare R2 (or AWS S3) bucket and access key, for file storage
   - a Resend API key and a verified sending domain, for email
   - **your own Clerk development instance** (`pk_test_` / `sk_test_`), because the current Clerk keys are Emergent-managed
   - your own Stripe test-mode keys, because the current Stripe keys are an Emergent sandbox
3. **Emergent-only pieces that need removing:**
   - `storage.py` and `emailer.py` (Emergent storage and email)
   - frontend packages `@emergentbase/overlay` and `@emergentbase/visual-edits`, downloaded from `assets.emergent.sh`, plus the `visualEdits()` Vite plugin
   - the unused `emergentintegrations` Python package
   - The club logo was also served from Emergent's file server. Both sizes are now saved in `backend/assets/brand/` but not yet wired in.
4. **Docker can't run inside this workspace.** Containers will be proven by a GitHub Actions check and by your Mac.
5. **Existing uploaded files are in Emergent storage.** The fork starts fresh, so nothing has to be copied, but files
   uploaded in this preview won't move to R2.

## Exact local setup commands (today's runnable version: FastAPI + PostgreSQL)

These run the **current** app on a Mac (Apple Silicon or Intel), without Docker. Before you start, set up your own
Clerk development instance (keys from https://dashboard.clerk.com) and your own Stripe test-mode keys.
**Photo uploads and emails won't work** until Stage 1's own storage and email are built.

```bash
# 1. Tools (Homebrew: https://brew.sh)
brew install git python@3.11 node@20 postgresql@16
brew services start postgresql@16
corepack enable

# 2. Database (local only; never point this at production)
"$(brew --prefix postgresql@16)/bin/psql" postgres -c "CREATE ROLE wildhound LOGIN CREATEDB PASSWORD 'wildhound';"
"$(brew --prefix postgresql@16)/bin/psql" postgres -c "CREATE DATABASE wildhound OWNER wildhound;"

# 3. Code + backend
git clone <your-github-repo-url> wildhound && cd wildhound/backend
python3.11 -m venv .venv && .venv/bin/pip install -r requirements.txt
cp .env.example .env
#   edit .env:  DATABASE_URL=postgresql+asyncpg://wildhound:wildhound@127.0.0.1:5432/wildhound
#               APP_URL=http://localhost:3000   CORS_ORIGINS=http://localhost:3000   ADMIN_EMAIL=<your email>
#               CLERK_PUBLISHABLE_KEY=pk_test_...  CLERK_SECRET_KEY=sk_test_...
#               STRIPE_SECRET_KEY=sk_test_...  STRIPE_PUBLISHABLE_KEY=pk_test_...  and DELETE the STRIPE_MODE=live line
.venv/bin/uvicorn server:app --host 127.0.0.1 --port 8001 --reload   # creates tables + catalogue on first start

# 4. Frontend (second terminal)
cd wildhound/frontend
yarn install
DISABLE_VISUAL_EDITS=true yarn dev        # open http://localhost:3000

# Optional: the Django Stage 0 checks
brew install python@3.13
cd wildhound/backend && python3.13 -m venv ../.venv-django && ../.venv-django/bin/pip install -r requirements-django.txt
../.venv-django/bin/pytest -c pytest-django.ini -q
```

`yarn install` still downloads two packages from `assets.emergent.sh` (blocker 3), so it needs that address to be
reachable until Stage 8 removes them.

## Recommended next step

Continue with Stage 1: Clerk sign-in, access levels, FastAPI-identical errors, rate limits, the settings endpoints,
your own storage (R2/S3 + local) and your own email (Resend + local), plus side-by-side answer checks against
FastAPI. Then Stages 2–8, the last of which delivers Docker Compose, the Dockerfile, README, startup script and the
GitHub Actions check.
