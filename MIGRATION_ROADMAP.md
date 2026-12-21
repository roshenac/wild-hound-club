# Wild Hound: FastAPI → Django migration, live status

Updated by the migration agent at every milestone. Details: `memory/django_migration/` (PROGRESS.md, RETENTION.md,
API_CHANGES.md, ASSESSMENT.md). Running locally: `DOCKER.md`.

## Current stage
**Stage 8: Cut-over and clean-up — passed in the preview.** The hosted preview now runs the Django backend
(Django 5.2 LTS on Python 3.11). FastAPI, SQLAlchemy and Alembic are removed. Production is unchanged until you publish.

## Endpoint progress (158 application endpoints; 164 routes including the API root and 5 Clerk proxy routes)
| Stage | Scope | Endpoints | On Django | Status |
|---|---|---|---|---|
| 0 | Foundation (models, migrations, schema proof) | 0 | — | **Passed** |
| 1 | Core platform (sign-in, roles, errors, settings, files, storage, email) | 14 | 14 | **Passed** |
| 2 | Members and dogs (My Account, dogs, photos, export, deletion, admin members) | 17 | 17 | **Passed** |
| 3 | Training and rewards (training 17, rewards 6, dog skills/overview/achievements 3, reports 2) | 28 | 28 | **Passed** |
| 4 | Pods and community (pods 26, packs 19, weather/geocode 2) | 47 | 47 | **Passed** |
| 5 | Payments, bookings and shop (payments 8, bookings 10, shop 9) | 27 | 27 | **Passed** |
| 6 | Explore, guide, ops (adventures 7, reviews 5, guide 7, contact 1, waiting list 5) + jobs | 25 | 25 | **Passed** (jobs on Celery, proven equal) |
| 7 | Django Admin | 0 | — | **Passed** |
| 8 | Cut-over and clean-up (preview on Django; FastAPI removed; Mac Docker run pending) | 0 | — | **Passed (preview)** |
| | **Total** | **158** | **158** | **all endpoints and jobs on Django** |

Scheduled jobs (5): on the hosted app they run through `.emergent/crons.yml` → `POST /api/cron/<job>` (bearer
secret), calling the same Django job code as Celery. Docker runs them on Celery beat. FastAPI's loops no longer exist.

## Latest test results
- Django 5.2 LTS on Python 3.11 (the hosting runtime): schema built by Django identical to the original (48 tables,
  constraints incl. ON DELETE/ON UPDATE rules); 83 tests passed; side by side with FastAPI before removal 872/872
  identical across all groups; job parity identical.
- Hosted preview on Django: testing agent regression of all React flows passed (iteration 16); Django Admin at
  `/api/django-admin/`; cron webhooks reachable and authenticated. Tests after FastAPI removal: 81 passed.
- Stage 5 side by side: shop 51/51, commerce 77/77 (bookings, checkouts on Stripe test mode, signed webhooks:
  expired hold released, paid unlock handed over once on redelivery).
- Django: 63 passed (offline), 4 live checks passed (R2 + Resend).
- Stage 4 side by side: pods 123/123 (journeys: join/leave/share, check-in, graduation, certificate, chat + photo,
  moderation, admin create/edit/cancel/delete), packs 27/27, packs2 99/99 (admin pack review, walk planner,
  calendar file, photos, weather). Monthly matching proven identical to FastAPI on a realistic 27-member test month
  (eligibility, 20 km, capacity 2-5, reactive-dog safety, no repeat pairs, waiting list first) in a test database.
- Weather outages (Open-Meteo down / HTTP 500): same answers as FastAPI; the React chip hides, the walk card works.
- Side by side with FastAPI: core 56/56, members 82/82, training 226/226 (includes full journeys: levels, undo,
  Mastery approval, Stretch Goal, unlocks, practice logs with media, reward claims, certificates, reports, CSVs).
- Stage 3 React journeys on Django: skill levels/undo, Mastery approval, skill editor, practice logs with photo,
  reward claim with address, certificate PDF, admin rewards, admin reports and CSVs. No console errors.
- Testing agent: 6/6 (iteration 14). Frontend typecheck clean.
- Docker: Compose config (dev and prod), hadolint and shellcheck clean; Celery worker and beat booted. A real
  `docker compose up` is pending on a Mac (and in GitHub Actions on push).

## Rollback
Git tag `pre-fastapi-removal` is the last commit that still contains FastAPI (`backend/server_fastapi.py`).
To roll back: check that tag out (or copy `server_fastapi.py` back to `server.py` with its folders and pip deps) and
remove `.emergent/crons.yml`. The database schema never changed, so either backend works on it. A pre-removal
preview database dump is at `/root/backups/` (preview only). Production still runs the last published (FastAPI) build.

## Blockers
None.

## Needs your input (work continues around these)
1. **Resend:** finish verifying your sending domain and set `EMAIL_FROM_ADDRESS` on it (needed before real member
   emails; the integration itself is verified).
2. **Stripe:** nothing needed for testing: the Emergent-managed Stripe sandbox (test mode) is already connected.
   Real (live) payments need you to claim the sandbox or connect your Stripe account before going live.
3. **Six-year retention period:** confirm it with your accountant (implemented as the default review point).
4. **Production Clerk proxy and the R2 storage copy:** need your production setup at cut-over. I'll prepare
   everything and give you exact steps; I never change production myself.
5. **Fresh-Mac Docker run:** the 8-point checklist in `DOCKER.md`.
6. **Optional, after cut-over:** audit columns on `deletion_log` (a schema change).

## Background jobs (after cut-over)

| Job | Hosted (Emergent cron → webhook) | Docker (Celery beat) | Schedule |
| --- | --- | --- | --- |
| Account purge | `/api/cron/purge` | `apps.accounts.tasks.purge_accounts` | every 6 h |
| Booking reminders | `/api/cron/reminders` | `apps.commerce.tasks.send_reminders` | hourly |
| Stuck payment retry | `/api/cron/payments` | `apps.commerce.tasks.retry_stuck_payments` | every 10 min |
| Pod housekeeping | `/api/cron/pods` | `apps.community.tasks.pod_housekeeping` | hourly |
| Monthly pack matching | `/api/cron/matching` | `apps.community.tasks.pack_matching` | every 3 h, acts on the 1st once |

Each job claims its rows before acting (reminder_sent, min_checked, the payment row, last_pack_run), so an overlap
cannot double-send or double-act.
