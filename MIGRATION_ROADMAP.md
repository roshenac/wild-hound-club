# Wild Hound: FastAPI → Django migration, live status

Updated by the migration agent at every milestone. Details: `memory/django_migration/` (PROGRESS.md, RETENTION.md,
API_CHANGES.md, ASSESSMENT.md). Running locally: `DOCKER.md`.

## Current stage
**Stage 8: Cut-over and clean-up (in progress; hosting decision needed).** Stages 0-7 passed; every React flow passes on Django locally.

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
| 8 | Cut-over and clean-up (Docker files done early; Mac run pending) | 0 | — | In progress |
| | **Total** | **158** | **158** | **all endpoints and jobs on Django** |

Scheduled jobs (5): all five still run only on FastAPI in the preview (Celery beat is not started there, so nothing
runs twice). Account purge already has its Celery task + beat entry (used by the Docker setup, which has no FastAPI).
Reminders, pack matching, pod housekeeping and fulfilment retry get their Celery tasks in Stage 6; each FastAPI loop is
switched off in the same change that turns its Celery job on.

## Latest test results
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
FastAPI serves the public preview. On the local dev server, `frontend/django-routes.json` lists the paths that go to
Django; delete the file to send everything back to FastAPI. The database is unchanged (identical schema), so both APIs
work on it at any time.

## Blockers
1. **Hosting runtime:** the Emergent-hosted backend runs Python 3.11; the Django backend (Django 6.1) needs Python
   3.12+. Your choice decides how the hosted preview/app switches over (see PROGRESS.md, Stage 8C). Docker is unaffected.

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

## Background jobs: who runs them where (until cut-over)

| Job | FastAPI loop (hosted preview today) | Celery task (Docker today; everywhere after cut-over) | Schedule |
| --- | --- | --- | --- |
| Account purge | `purge_loop` | `apps.accounts.tasks.purge_accounts` | every 6 h (:17) |
| Booking reminders | `reminder_loop` | `apps.commerce.tasks.send_reminders` | hourly (:05) |
| Stuck payment retry | `fulfilment_retry_loop` | `apps.commerce.tasks.retry_stuck_payments` | every 10 min |
| Pod housekeeping | `housekeeping_loop` | `apps.community.tasks.pod_housekeeping` | hourly (:25) |
| Monthly pack matching | `matching_loop` | `apps.community.tasks.pack_matching` | every 3 h (:40), acts on the 1st once |

Only one side runs against a database: the hosted preview has no Celery worker, and Docker has no FastAPI. Each job
also claims its rows before acting (reminder_sent, min_checked, the payment row, last_pack_run) and holds a Redis
lock, so an overlap at cut-over cannot double-send or double-act. The FastAPI loops are switched off in the same
change that starts the Django jobs on the hosted app (Stage 8), never before.
