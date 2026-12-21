# Wild Hound: FastAPI → Django migration, live status

Updated by the migration agent at every milestone. Details: `memory/django_migration/` (PROGRESS.md, RETENTION.md,
API_CHANGES.md, ASSESSMENT.md). Running locally: `DOCKER.md`.

## Current stage
**Stage 4: Pods and community (in progress).** Stage 3 passed.

## Endpoint progress (158 application endpoints; 164 routes including the API root and 5 Clerk proxy routes)
| Stage | Scope | Endpoints | On Django | Status |
|---|---|---|---|---|
| 0 | Foundation (models, migrations, schema proof) | 0 | — | **Passed** |
| 1 | Core platform (sign-in, roles, errors, settings, files, storage, email) | 14 | 14 | **Passed** |
| 2 | Members and dogs (My Account, dogs, photos, export, deletion, admin members) | 17 | 17 | **Passed** |
| 3 | Training and rewards (training 17, rewards 6, dog skills/overview/achievements 3, reports 2) | 28 | 28 | **Passed** |
| 4 | Pods and community (pods 26, packs 19, weather/geocode 2) | 47 | 32 | In progress |
| 5 | Payments, bookings and shop (payments 8, bookings 10, shop 9) | 27 | 0 | Not started |
| 6 | Explore, guide, ops (adventures 7, reviews 5, guide 7, contact 1, waiting list 5) + jobs | 25 | 0 | Not started |
| 7 | Django Admin | 0 | — | Not started |
| 8 | Cut-over and clean-up (Docker files done early; Mac run pending) | 0 | — | In progress |
| | **Total** | **158** | **91** | **67 remaining on FastAPI** |

Scheduled jobs (5): account purge **on Celery** (Django task + beat schedule; FastAPI's loop still runs in the preview
until cut-over). Reminders, pack matching, pod housekeeping and fulfilment retry are still on FastAPI.

## Latest test results
- Django: 50 passed (offline), 4 live checks passed (R2 + Resend).
- Stage 4 side by side so far: pods 123/123 (journeys: join/leave/share, check-in, graduation, certificate,
  chat + photo, moderation, admin create/edit/cancel/delete), packs 27/27.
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
None at present.

## Needs your input (work continues around these)
1. **Resend:** finish verifying your sending domain and set `EMAIL_FROM_ADDRESS` on it (needed before real member
   emails; the integration itself is verified).
2. **Stripe (Stage 5):** test-mode keys for the end-to-end test-mode check, collected through a secure card when
   Stage 5 starts.
3. **Six-year retention period:** confirm it with your accountant (implemented as the default review point).
4. **Production Clerk proxy and the R2 storage copy:** need your production setup at cut-over. I'll prepare
   everything and give you exact steps; I never change production myself.
5. **Fresh-Mac Docker run:** the 8-point checklist in `DOCKER.md`.
6. **Optional, after cut-over:** audit columns on `deletion_log` (a schema change).
