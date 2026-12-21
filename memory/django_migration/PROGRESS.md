# Django migration: progress log

Plan and decisions: `ASSESSMENT.md` (approved approach: port the whole API first, then Docker; containers proven by
a GitHub Actions check plus checks here; development seed = catalogue only).

## Stage 0: Foundation (DONE)

**Environment**
- Python 3.13 virtualenv at `/app/.venv-django`. It sits outside `backend/` so FastAPI's `--reload` doesn't watch it.
- Installed: Django 6.1.4, DRF 3.18.3, Celery 5.7.0 and the rest of `backend/requirements-django.txt`.
- Run commands from `backend/` with `../.venv-django/bin/python manage.py ...`.

**Project files**
- `backend/manage.py` (defaults to `config.settings.dev`).
- `backend/config/settings/{base,dev,test,prod}.py`. `wsgi.py` defaults to prod.
- `prod.py` refuses to start without a 40+ character `DJANGO_SECRET_KEY` and `DJANGO_ALLOWED_HOSTS`. It sets
  secure, HttpOnly, SameSite cookies; secure CSRF cookies with trusted origins; HSTS; SSL redirect; and trusts
  `X-Forwarded-Proto` from nginx.
- `DATABASE_URL` accepts the old `postgresql+asyncpg://` format, and `?ssl=` is mapped to `sslmode`.

**Data layer: one app, `apps.data`**
- All 48 tables live here, with one module per domain: accounts, training, pods, community, explore, commerce,
  content.
- Reason (deviation from the assessment layout): the domain tables reference each other in circles (files ↔ pods ↔
  training logs ↔ users). Spread over several apps, Django splits those circles across migrations, which breaks
  composite keys.
- Feature apps (`apps/accounts`, `training`, … `content`) hold the services and DRF views, ported from Stage 1 on.
- The models were generated from the SQLAlchemy metadata by a one-off script (not kept). `apps/data/models/*.py`
  is now the source of truth.

**Schema fidelity helpers**
- `apps/core/db/backend` is Django's PostgreSQL backend with these changes:
  - original names: `pk_<table>` and `fk_<table>_<col>_<ref>`
  - foreign keys are NOT DEFERRABLE (Django's default is deferred)
  - no extra `*_like` indexes
  - `ON DELETE RESTRICT` and `ON UPDATE CASCADE` support
- `apps/core/db/fields.py`:
  - `UUIDStrField`: a `uuid` column that reads back as `str`
  - `BigSerialField`: a `bigserial` primary key, as the old log tables use
  - `DbSQL`: a literal-SQL database default
  - `RestrictForeignKey`, `CascadeUpdateForeignKey`
- `apps/core/db/constraints.py` `RawCheck`: CHECK constraints keep their exact SQL text and names.
- ON DELETE rules use Django 6.1's `DB_CASCADE` / `DB_SET_NULL`, so they are enforced by the database as before.
  Every FK sets `related_name='+'`, so query child tables directly.
- Composite primary keys (5 link tables) use `models.CompositePrimaryKey`. `0001_initial` puts them last, with their
  FK fields inline. Nothing references those tables.

**Migrations**
- `apps/data/migrations/0001_initial.py` builds the full schema from empty.
- The preview DB was backed up first (`/app/.backups/wildhound-before-django-*.dump`), then compared: IDENTICAL.
  `migrate --fake-initial` then recorded `data.0001` as applied and created only Django's own tables (auth, admin,
  contenttypes, sessions). The data was untouched.
- `alembic/env.py` now ignores the `django_*` / `auth_*` tables so `alembic check` stays clean during the
  transition.

**Seed**
- `manage.py seed` = catalogue only (skills + level content, milestones, settings, 30 walks, 22 shop products + 6
  hoodie sizes). It only inserts what's missing.
- It produces the same rows as the old `python seed.py`, compared row by row on scratch DBs.
- The shop constants moved to `lib/shop_catalogue.py`, which both backends share.

**Tests:** `cd backend && ../.venv-django/bin/pytest -c pytest-django.ini` → 8 passed.
- `apps/core/schema_diff.py`: Django-built vs Alembic-built schema, column by column, every constraint and index
  definition, and sequences.
- `makemigrations --check`.
- Migrate to zero and back.
- Seed idempotent, and admin edits survive a re-seed.
- String ids, database defaults, bigserial.
- Member delete cascades.
- RESTRICT and ON UPDATE CASCADE.
- Check constraints and the partial unique index (one live waiting-list entry per email).

**Preview Postgres fix:** `scripts/pg_preview.sh` now waits for the postgres OS user and binaries after a pod resume,
supervisor retries 10 times, and the `wildhound` role has CREATEDB (needed for test databases).

## Stage 1: Core platform (DONE: live R2 and Resend checks passed)

**Built (backend/apps/core unless noted)**
- `api.py`: the DRF bridge. The `@endpoint(method, access=, body=, response=, status=, file=)` decorator and
  `api_path` / `api_re_path` routes.
  - Bodies and responses use the existing Pydantic models, so the JSON is identical.
  - FastAPI's error shapes are kept: `{"detail": ...}` and 422 `{"detail": [{type, loc, msg, input, ctx}]}`.
  - Unknown `/api` paths return 404, wrong methods return 405, and responses are JSON only.
- `clerk.py`: Clerk RS256 token verification through JWKS (Bearer header or `__session` cookie),
  `/api/clerk/config`, and the production `/api/__clerk/*` proxy. The Emergent user agent was removed.
- `access.py`: the member is set up on first sign-in (role from `ADMIN_EMAIL` verified addresses), plus the sign-up
  gate, the pending-deletion lock, the preview/live environment split, and the access levels public | clerk |
  member | admin.
- `middleware.py`:
  - rate limits (600/min, 120 writes/min, 40 uploads per 10 min), **shared through Redis** (`REDIS_URL`), with
    in-memory fallback
  - `RATE_LIMIT_PROXY_HOPS` for nginx/Docker
  - security headers and `no-store` + `Vary`
  - CORS reproducing Starlette exactly, including preflights
- `storage.py`: `STORAGE_BACKEND=local` (default; `var/storage`) or `s3` (R2/AWS/MinIO via `S3_*`). Object paths
  are unchanged.
- `mailer.py`: `EMAIL_BACKEND=resend` (your account: `RESEND_API_KEY`, `EMAIL_FROM_ADDRESS`), `smtp` (Mailpit in
  Docker), `console` (default), `file` or `memory`. The safety guard and idempotency keys are kept.
- `brand.py`: the logos are bundled in `backend/assets/brand` (no Emergent CDN). Email logos use
  `APP_URL/api/brand/logo-192.png`.
- `accounts/welcome.py`: the welcome email (same content). It is claimed atomically and sent after commit; it moves
  to Celery in Stage 6.
- Endpoints ported: **14 of the 158 application endpoints**, plus the API root and the Clerk proxy (5 methods), which
  sit outside the 158:
  - `/api/`, `/api/clerk/config`, `/api/__clerk/*`, `/api/brand/logo-{192,512}.png`
  - `/api/config`, `/api/milestones`, `/api/skills`, `/api/skills/{slug}`, `/api/admin/config/monthly-skill`
  - `/api/content/about` (GET), `/api/admin/content/about` (PUT)
  - `/api/admin/files` (GET/POST), `/api/admin/files/{id}` (DELETE), `/api/files/{id}`
  - `/api/signup-status`
- Shared pure-data modules: `lib/content_defaults.py`, `lib/shop_catalogue.py`.

**Preview services**
- `django` (gunicorn, 2 workers, `127.0.0.1:8002`, dev settings, local storage, console email) and `redis`, both in
  `/etc/supervisor/conf.d/django.conf`.
- FastAPI is still on 8001 and serves the frontend (the rollback option).

**Evidence**
- `apps/core/parity.py --group core` gives **41/41 identical** between FastAPI and Django. It covers status, JSON
  body and headers (cache, vary, security, content-type, disposition, CORS), with no token, a bad token, a bad
  cookie, member and admin callers. Cases include:
  - 401, 403, 404 and 405 answers
  - 422 for no body, bad JSON, wrong type and missing field
  - duplicate About ids
  - uploads with no file, the wrong type, or an empty file
  - logo bytes
  - unknown path
  - CORS simple and preflight requests, allowed and disallowed
- `pytest -c pytest-django.ini` gives **15 passed** (8 Stage 0 + 7 Stage 1). Stage 1 covers:
  - sign-in errors, the cookie and Clerk not being configured
  - first sign-in roles, and the welcome email sent exactly once
  - the sign-up gate (admins still allowed), and the deletion lock
  - error shapes
  - rate limits in memory **and through real Redis**
  - the admin file upload → download → delete round trip on local storage
  - the email guard, and Resend headers/payload/errors (mocked HTTP)
- The FastAPI Postgres tests still pass (9/9 spot check) and the frontend typecheck is clean.

**React frontend against Django**
- The public preview URL sends `/api` straight to FastAPI on 8001 (Emergent ingress), so browser tests there
  exercise FastAPI only.
- Instead, `frontend/django-routes.json` makes the Vite dev server send the migrated paths to Django on 8002.
  Deleting that file sends everything back to FastAPI (rollback).
- The browser was tested against `http://localhost:3000` as the admin. Django's access log confirms Chrome requests
  served by Django.
- 12 of the 14 endpoints were used by the real UI, all 2xx, with no console errors:
  - Clerk config, settings, sign-up status, both logos
  - About view and save (edited, then restored)
  - file list, upload and remove
  - skills list, monthly skill (changed, then restored), milestones
- Not reachable from the UI here: skill detail (needs a dog) and file download (needs an attached About file).
  Both are covered by parity and the pytest suite.
- The parity harness now also compares the write flows: About save, and upload → download (bytes) → listed →
  delete → gone. **47/47 identical.**

**Live provider checks (your development credentials):**
`LIVE_PROVIDER_CHECKS=1 pytest -c pytest-django.ini apps/core/tests/test_live_providers.py` gives **3 passed**:
- R2 bucket put → get (bytes) → delete → gone.
- Admin upload → member download (byte-identical) → delete through the API with `STORAGE_BACKEND=s3`.
- A real Resend send to `delivered@resend.dev`. A retry with the same idempotency key returned the same email id
  (no second send).

Findings:
- `S3_REGION` held R2's location label ("Western Europe (WEUR)"). The code now always uses `auto` for
  `*.r2.cloudflarestorage.com`, as Cloudflare documents.
- **User action:** `EMAIL_FROM_ADDRESS` is a googlemail.com address. Resend only sends from a domain you have
  verified in Resend (gmail/googlemail can never be verified), so the live check sends from Resend's test sender
  `onboarding@resend.dev`. Before real member emails go out, verify your own domain (e.g. `mail.<yourdomain>`) in
  Resend and set `EMAIL_FROM_ADDRESS` to an address on it. Then re-run with `LIVE_FROM_OWN_DOMAIN=1`.
- The Resend key is "sending access" only (it can't list domains). That's correct for an app key.
- The production Clerk proxy needs `pk_live_` keys, so it gets tested at deployment.
- The preview's Django process still uses `STORAGE_BACKEND=local` and `EMAIL_BACKEND=console`, so development
  activity doesn't fill your bucket or send mail. Switch them in `/etc/supervisor/conf.d/django.conf` when wanted.

**Known deviation:** `/api/brand/logo-abc.png` (not a number) returns 404 in Django. FastAPI returns 422 (int path
parsing). The frontend never requests it.

## Stage 2: Members and dogs (DONE: offline tests, parity, live R2 and the React app all pass)
**17 endpoints** on Django (31 of the 158 so far), in `apps/accounts/views.py`:
- My Account: `GET/PATCH /me`, `POST/GET/DELETE /me/photo`, `GET /me/export`, `POST /me/delete-request`, `POST /me/restore`.
- Dogs: `GET/POST /dogs`, `PUT/DELETE /dogs/{id}`, `POST/GET /dogs/{id}/photo`.
- Admin: `GET /admin/members`, `GET /admin/members/{id}/dogs`, `PATCH /admin/members/{id}/role`.

Supporting code:
- `apps/accounts/members.py`: data access, photo checks, erasure.
- `apps/accounts/export.py`: the GDPR export.
- `apps/accounts/purge.py` + `manage.py purge_accounts`: the account purge.
- `apps/training/progress.py`: the membership unlocks a paying member's new dog gets.
- `manage.py copy_legacy_storage`: copies files from the old storage into Django's, under the same paths.

Moved to later stages:
- `/dogs/{id}/skills|overview|achievements` and the skill favourite go to Stage 3 (training).
- Adventure favourites go with Explore.
- Terms acceptance is checked inside bookings and payments, so it moves with them.

Retention and deletion rules: `RETENTION.md`.

**Evidence**
- `pytest -c pytest-django.ini`: **27 passed** (12 Stage 2 + 15 Stage 1), 4 skipped (the live checks).
  - The purge test checks every table that links to a member or a dog.
  - Also covered: member vs admin permissions, pod co-member photo access, the photo type and size checks.
- `LIVE_PROVIDER_CHECKS=1 ... test_live_providers.py`: **4 passed** on the real R2 bucket.
  - Dog photo upload, download, replace (old object erased) and dog deletion (erased).
  - Profile photo upload and removal, and the purge erasing what was left.
- `parity.py --group members`: **82/82 identical**.
  - 53 error and permission cases, using the member, member2 and admin accounts.
  - 29 flow steps with the throwaway parity account (add, edit, photos, export, delete request, lockout, restore).
  - Includes the full export of a member with data in 22 of 24 sections.
  - `--group core` is still 47/47.
- React on Django (Vite dev server at localhost:3000; Django's access log confirms it served the calls).
  - Profile edit, and profile photo upload and remove.
  - Add a dog with a photo, edit it, delete it.
  - Download my data, and the refused only-admin deletion.
  - A member's delete request, lockout screen and restore.
  - The admin member list, member detail sheet (dog photos) and role change both ways.
  - No unexpected errors.
- `yarn typecheck` passes.

**Found and fixed**
- When a field check failed with a custom message (e.g. a future date of birth), Django answered 500 instead of
  422. The shared encoder now turns the error object into `{}`, as FastAPI does.
- Photos uploaded through FastAPI live in the old platform storage, so Django returned 404 for them.
  `copy_legacy_storage` copied all 16 referenced files into the preview's local storage (repeatable, read-only on the
  old side). It must be run against R2 at cutover.
- `backend/var/` (Django local storage) was not git-ignored, and 6 Stage 1 test images were tracked. It is now
  ignored and untracked.

**Kept as in FastAPI** (findings, not changed):
- A dog name of only spaces is accepted and saved empty.
- The export's dogs section reports `has_photo: false`.
- The last-admin check counts admins with a pending deletion.

**Not yet done:** the 6-hourly purge schedule in Django arrives with Celery Beat (jobs stage). Until then the preview's
purge is still FastAPI's loop. The Django command is complete and tested.

## Owner decisions after Stage 2 (DONE)
- **Six-year anonymisation** of payments and orders, with legal holds (`manage.py retention_hold`).
- **Purge:** waiting-list and contact entries matched by email are deleted, and an audit line records the counts.
- **ZIP data export** (`GET /api/me/export/archive`); the React button falls back to JSON on FastAPI.
- **Fixes:** blank dog names refused (in the shared request model, so FastAPI too), `has_photo` correct in the export,
  and a sweep confirms no endpoint answers 500 to malformed bodies.
- Rules: `RETENTION.md`. Changes: `API_CHANGES.md`.
- **Evidence:** 35 Django tests pass; parity members 82/82 and core 47/47; the testing agent passed 6/6
  (`test_reports/iteration_14.json`).

## Docker infrastructure (DONE; still to run on a Mac, see DOCKER.md)
- `docker-compose.yml` (base), `docker-compose.override.yml` (dev, automatic), `docker-compose.prod.yml`.
- `backend/Dockerfile` + `backend/docker/entrypoint.sh` (web | worker | beat | migrate).
- `frontend/Dockerfile` (dev | prod nginx) + `frontend/nginx.conf`, root `.env.example`, `.github/workflows/docker.yml`.
- Celery: `config/celery.py` (beat runs the purge at :17 every 6 hours), `apps/accounts/tasks.py`, and an
  `apps/core/jobs.py` Redis lock.
- **Checks here:** Compose v2.39 `config` (dev and prod), hadolint, shellcheck, `.env.example` coverage. A real Celery
  worker and beat booted against Redis.

## Stage 3: Training and rewards (IN PROGRESS: 6 of 28 endpoints on Django)
**Done** (`apps/training/dog_views.py`):
- `GET /dogs/{id}/skills`, `/overview`, `/achievements`, `/rewards`, `/points-history`.
- `PUT /skills/{slug}/favourite`.

**Evidence**
- `parity.py --group training`: **63/63** (every dog of member and member2, plus admin, other-member 404, bad id, no
  token, and the favourite on/off/again cases).
- core 47/47, members 82/82. 37 Django tests pass (`apps/training/tests/test_stage3_dogviews.py`).
- React on Django: the dashboard, skills, rewards and dogs pages and the favourite star. Django's access log confirms
  it served them, with no errors.

**Found and fixed**
- The rewards list missed claims: in Django the milestone link returns the record, not the key text; it now uses
  `milestone_key_id`.
- 204 answers carried a `Content-Type` header that FastAPI never sends; removed in `apps/core/api.py`. This also
  covers the Stage 1 and 2 deletes.

**PROCEDURE (important):** the Vite dev server reads `frontend/django-routes.json` only when it starts. After adding
routes, run `sudo supervisorctl restart frontend`, then confirm in `/var/log/supervisor/django.access.log` that Django
served the browser calls. Earlier stages were confirmed this way.

**Remaining 22 Stage 3 endpoints (all FastAPI today)**
- `routers/training.py`:
  - skill progress, stage checks, complete and undo: `/dogs/{id}/skills/{slug}/progress|stages/{n}/checks|complete|undo`
  - practice logs: CRUD, bulk delete, media upload and download
  - `/admin/dogs/{id}/unlocks`
  - the certificate PDF `/dogs/{id}/skills/{slug}/certificate`
  - admin approvals and skill edits
- `routers/rewards.py`:
  - `POST /dogs/{id}/rewards/{key}/claim`
  - `GET /admin/reward-claims`, plus claim updates and milestone edits
- `routers/reports.py`: `/admin/reports/summary` and `/admin/reports/{members|progress|claims}.csv`.
- Shared helpers they need:
  - from `routers/training.py`: `_achieve` (achievements)
  - from `routers/pods.py`: `notify` and `_first_name` (notifications; port a minimal `notify` into Django)
  - from `lib/progress.py`: `sync_log_points`, `award`, `revoke_points`
  - from `lib/certificate.py`: the reportlab PDF
- Compare PDFs by text and page count, not bytes. Port the undo and double-points tests.

## Next: Stage 3 (Training and rewards)
- Skills on a dog (cards, overview, achievements), levels and stage checks, practice logs and media.
- Points, passes, certificates, rewards and claims, the skill favourite, admin unlocks and approvals.

### Stage 3, part 2: reward administration (3 endpoints, 40/158 total)
- `GET /api/admin/reward-claims`, `PATCH /api/admin/reward-claims/{claim_id}`, `PUT /api/admin/milestones/{key}`: `apps/training/admin_rewards.py`.
- Shared `apps/core/notify.py` (`notify`, `first_name`), to be reused by pods/community/bookings.
- 204 headers: FastAPI sends `Content-Type: application/json` on a 204 when the handler returns None (38 routes), and no
  Content-Type when it returns an explicit `Response(status_code=204)` (13 routes: dogs.py:84, pods.py x7, training.py x5).
  Django `endpoint(..., status=204)` now defaults to the JSON header; pass `bare_204=True` for the explicit-Response ones.
  This also fixed a silent Stage 1 header difference on `DELETE /api/admin/files/{id}`.
- Evidence: parity training 75/75, core 47/47, members 82/82; pytest 38 passed, 4 skipped; React admin rewards screen
  (claims list 200, milestone save 204) served by Django per access log, no console errors.

### Stage 3, part 3: skill progression engine (8 endpoints, 48/158 total)
- `apps/training/stages.py`: `GET .../skills/{slug}/progress`, `PUT .../stages/{n}/checks`, `POST .../stages/{n}/complete`,
  `POST .../stages/{n}/undo`, `GET /api/admin/approvals`, `POST /api/admin/approvals/{id}` (bare 204),
  `PUT /api/admin/skills/{slug}`, `POST /api/admin/dogs/{dog_id}/unlocks` (201).
- Rules kept: levels open in order, Stretch needs Mastery, Mastery goes to a trainer, undo only the latest step,
  approved Mastery cannot be undone by the member, points/badges keyed once (`stage:`, `stretch:`, `skill-master:`, `unlock:`),
  admins can view but not tick another member's dog.
- Shared: `endpoint(..., path={"n": int})` typed path parameters; errors are merged with body errors after the sign-in
  check, exactly as FastAPI (`[["path","n"],["body","checked"]]`).
- Parity: `VOLATILE` now also masks `completed_at` / `submitted_at`; `training_flows` runs a full journey per server
  (parity account) and compares notification counts.
- Evidence: parity training 139/139 (incl. the journey); pytest apps/training 6 passed; React: member ticks/completes/
  undoes/re-completes Level 1 (confirm prompt accepted), admin approves Mastery with feedback and saves the skill editor,
  all served by Django per access log; DB shows 1 pass, 1 Skill Master badge, 1 Mastery points row.

### Stage 3, part 4: practice logs and media (7 endpoints, 55/158 total)
- `apps/training/logs.py`: `GET/POST /api/training-logs`, `PUT/DELETE /api/training-logs/{id}`, `POST .../bulk-delete`,
  `POST .../{id}/media`, `GET .../{id}/media/{file_id}` (Cache-Control `private, max-age=3600`).
- Rules kept: own logs only (admins may view media), soft delete, +2 points once per dog per day following that day's
  remaining sessions, pod sessions keep the pod's dog on edit, 6 files per log, 50 MB, MP4/MOV/WEBM/JPG/PNG/WEBP by extension.
- FastAPI route quirk reproduced: `PUT`/`DELETE /training-logs/bulk-delete` fall through to the `{log_id}` route
  (404 "Log not found" / "Session not found"); Django serves those methods on the bulk-delete path the same way.
- Self-hosting fix: Docker nginx `client_max_body_size` 20m → 55m (50 MB videos were being refused before the API).
- Inherited UI bug fixed (front end only, no API change): the points badge did not refresh after saving or deleting a
  practice session; `LogDialog.tsx` and `Logged.tsx` now refresh `["overview"]`. Recorded in API_CHANGES.md.
- Parity note: two full runs inside a minute trip Django's shared-cache rate limit (FastAPI's in-memory counters reset on
  every dev reload); wait ~60 s between runs.
- Evidence: parity training 193/193; pytest 44 passed, 4 skipped; React Training Logs: add session with photo, photo
  loads, delete, points badge 0 → 2 → 0, all on Django; typecheck exit 0.

### Stage 3, part 5: claims, certificates, reports (4 endpoints). STAGE 3 PASSED: 28/28 (59/158 total)
- `apps/training/claims.py`: `POST /api/dogs/{id}/rewards/{key}/claim` (digital rewards fulfilled at once, physical
  ones need a UK address and start "requested", one claim per dog and reward, reward badge), and
  `GET /api/dogs/{id}/skills/{slug}/certificate` (PDF; renderer copied to `apps/core/certificate.py`, Django brand logo).
- `apps/training/reports.py`: `GET /api/admin/reports/summary`, `GET /api/admin/reports/{kind}.csv` (formula-injection
  guard kept). `GET /api/admin/reports` (no suffix) is the pods moderation list: Stage 4.
- Cross-cutting FastAPI parity: trailing-slash 307 redirect (Starlette redirect_slashes) in `apps.core.api.not_found`,
  and `/api` itself now caught (was Django's HTML 404).
- Security hardening: `RATE_LIMIT_TRUST_CLOUDFLARE` (default true for hosted; Docker defaults false). Without
  Cloudflare in front, a visitor could send CF-Connecting-IP to dodge rate limits. FastAPI has the same weakness;
  it goes away at cut-over.
- Parity harness: unique `CF-Connecting-IP` per run, `Location` compared (server address masked), PDF compared by
  text/pages/title/images with certificate ids masked, `generated_at` masked.
- Stage 3 acceptance evidence: parity core 56/56, members 82/82, training 226/226; pytest 46 passed, 4 skipped;
  typecheck 0; React journeys listed in MIGRATION_ROADMAP.md, all served by Django (access log). Test dogs removed.

## Stage 4: pods and community (PASSED, 47/47 endpoints)
### Slice A: pods for members (10 endpoints, 69/158 total)
- `apps/community/pods.py`: `GET /api/pods/categories`, `GET /api/pods`, `GET /api/pods/{id}`, `POST .../join`,
  `POST .../leave` (bare 204), `PATCH .../me` (bare 204), `POST .../checkins` (201), `GET/POST .../sessions`,
  `GET .../certificate` (PDF). Shared pod helpers (`timing`, `summary`, `pod_for_member`, `add_member`) for the next slices.
- `apps/core/dates.py`: the club's "today" from APP_TZ (= lib/dates.py).
- Rules kept: member-only visibility (404 to others), share-off hides progress except from admins, skill must be
  unlocked for the dog, one unfinished pod per dog, capacity, joining until the end of week 1, one check-in per week,
  graduation badge + notice once, pod sessions pay the daily log points, Consistency Club at 10 sessions.
- Note for slice C (admin create pod): `pods.weekly_target_sessions` is NOT NULL with no usable default from Django;
  always pass it (FastAPI's PodIn always does).
- Parity group `pods`: 73/73 incl. a journey (join/leave/share/rejoin, then a pod starting today created through
  FastAPI admin: session, check-in, graduation, certificate PDF, removal). pytest 48 passed. React pod page,
  share toggle and pods list served by Django.
- Leftover `TEST_tscheck-*` pods from earlier testing-agent runs are visible to members; remove once pod admin is on Django.

### Slice B: pod chat, media, reports, notification bell (6 endpoints, 75/158 total)
- `apps/community/chat.py`: `GET/POST /api/pods/{id}/messages`, `POST .../messages/media` (multipart file + text),
  `GET .../media/{file_id}`, `POST .../messages/{message_id}/report`, `GET /api/notifications`,
  `POST /api/notifications/read-all` (bare 204). Admins can read a pod's chat but only members post.
- Reports table: `pod_id` is a plain id column (pack chat reports put the pack id there): fine for slice D.
- Parity pods 99/99 (journey adds chat text + photo, admin views photo, report, bell + read-all; only this run's
  notices compared). pytest 49 passed. React pod Discussion tab: message + photo posted and shown, bell loaded.
  Test messages hidden afterwards.

### Slice C: pod admin and moderation (10 endpoints, 85/158 total). Pods: 26/26 on Django
- `apps/community/pod_admin.py`: `GET/POST /api/admin/pods`, `PUT/DELETE /api/admin/pods/{id}`, `POST .../cancel`,
  `POST .../members` (201), `DELETE .../members/{user_id}`, `GET /api/admin/reports` (pod + pack chat reports),
  `POST /api/admin/reports/{id}/resolve` (dismiss / remove_message). 204s are bare (FastAPI explicit Response).
- Pod housekeeping job (minimum size, an open pod per skill) NOT ported yet: stays on FastAPI's hourly loop until the
  Stage 6 job cut-over (port + Celery beat + disable FastAPI loop together, so it never runs twice).
- Parity pods 123/123 (journey now creates/edits/cancels/deletes the pod through each server's own admin endpoints and
  resolves the chat report). pytest 50 passed. React admin pods tab: list + delete served by Django.
- Preview data: removed 3 leftover `TEST_tscheck-del-*` pods from earlier testing-agent runs. A browser-script slip also
  soft-deleted 3 cancelled `tscheck-pod-*` leftovers; restored at once (is_deleted=false).

### Slice D1: Find Your Pack for members (6 endpoints, 91/158 total)
- `apps/community/packs.py`: `GET/PUT /api/pack/profile`, `GET /api/pack/mine` (with the cached halfway meeting point:
  postcodes.io lookups cached in `geo_cache`, nearest listed adventure within 12 km else the named area),
  `GET/POST /api/packs/{id}/messages`, `POST /api/packs/{id}/messages/{message_id}/report`.
- Shared helpers for D2/D3: `get_pack`, `with_members`, `profiles`, `with_photos`, `postcode_point`, `km`,
  `meeting_point`, `pack_out`, `member_pack`, `area_of`, `district_of`.
- Parity group `packs`: 27/27 (profiles, my packs, pack chat for members/non-members/admin, opt-in refusals, profile
  journey). pytest 50 passed. React Find Your Pack page (pack, meeting point, chat, profile) served by Django.

### Slice D2: pack matching and admin pack review (6 endpoints)
- `apps/community/pack_admin.py`: `POST /api/admin/packs/run`, `GET /api/admin/packs`, `GET /api/admin/packs/available`,
  `POST /api/admin/packs/{id}/remove/{user_id}`, `POST .../add/{user_id}`, `POST /api/admin/packs/{id}/{approve|reject}`.
  `run_matching(month)` is the same algorithm (20 km radius or same district without coordinates, shared walking time,
  dog safety: never two reactive dogs and reactive only with calm dog-friendly dogs, no pair repeated within 90 days,
  last month's unmatched seed first, 2-5 per pack, nearest first then shared interests; unmatched told once a month).
- The automatic 1st-of-month run stays on FastAPI's `matching_loop` (Stage 6 job cut-over), so it never runs twice.
- Proof: `apps/community/tests/test_stage4_packs.py` builds a realistic month (27 members: eligible, ineligible,
  reactive, far away, no coordinates, recent pair, waiting, already placed) in pytest's own database and runs
  FastAPI's own `run_matching` and Django's on it: identical packs, order, reasons, notifications and flags.

### Slice D3: pack walks, photos, calendar file (7 endpoints)
- `apps/community/pack_walks.py`: `GET/POST /api/packs/{id}/walks`, `POST .../walks/{walk_id}/respond`,
  `POST .../cancel` (204 with JSON content type, as FastAPI), `GET .../calendar.ics`, `POST /api/packs/{id}/photos`
  (1-4 images, optional walk tag), `GET /api/packs/{id}/photos/{photo_id}`.
- Form errors are checked before the pack check (FastAPI validates the form before the handler runs).

### Slice E: weather and admin place lookup (2 endpoints). Stage 4 complete: 106/158
- `apps/community/weather.py`: `GET /api/weather` (Open-Meteo, 1 h cache), `GET /api/admin/geocode` (null when nothing).
- Outages: a failed place lookup answers "Couldn't find this place for a forecast" and is not cached; a failed
  forecast answers 502 "Weather is unavailable right now"; the React chip hides on 502. Same as FastAPI (proven by
  running both on the same outage).
- Core fix: a missing query parameter reports `input: null` (FastAPI checks query parameters one by one); unknown
  API paths are CSRF-exempt so a POST to a trailing-slash path gets FastAPI's 307, not Django's CSRF page.

### Stage 4 evidence
- Parity (preview data, FastAPI vs Django): `packs2` 99/99 (admin review on throwaway TEST_ members and TEST_ drafts:
  available list, unsafe add refused, move between drafts, remove, approve with notifications + Pack Starter, reject;
  walk journey on a throwaway TEST_ pack: invite + notification, replies, calendar file, photos, cancel rules,
  permissions; weather and geocode with real Open-Meteo), `packs` 27/27, `pods` 123/123, `core` 56/56.
  Every TEST_ record is deleted at the end; the monthly run itself is never run on preview data.
- pytest 57 passed, 4 skipped (7 new: matching parity + safety, admin review, meeting point, walks, calendar + photos,
  weather fallbacks, weather outage parity).
- React on Django: walk proposed (weather chip, calendar download), second member replies, proposer cancels; admin
  removes, adds and approves/rejects a TEST_ draft; weather chip with unknown place (message) and service down
  (hidden, card still works). No console errors.
- Fixed (React, existing bug): the admin "Add or move a member" picker sent a second, empty add request after a
  pick (Base UI resets the value to null), showing an error toast. It now ignores the empty value.

## Stage 5: payments, bookings and shop (PASSED, 27/27 endpoints)
Stripe: the Emergent-managed Stripe sandbox (test mode) keys are already available to both apps, so the test-mode
checks need nothing from the owner. The Stripe webhook stays pointed at FastAPI until cut-over; fulfilment is
exactly-once through the shared `payment_transactions` claim, so either app can safely handle a redelivery.

### Slice A: shop (9 endpoints, 115/158 total)
- `apps/commerce/shop.py`: `GET /api/shop/products` (can_buy for skill patches), `GET /api/shop/orders`,
  `GET/POST /api/admin/shop/products`, `PUT/DELETE /api/admin/shop/products/{id}` (soft delete),
  `GET /api/admin/shop/orders`, `PATCH /api/admin/shop/orders/{id}` (dispatched/fulfilled notify once),
  `PUT /api/admin/shop/delivery`. Stock helpers `take_stock` / `restore_stock` (conditional UPDATEs in one
  transaction) and `create_order` (once per checkout session: ON CONFLICT DO NOTHING) for the payments slice.
- Parity group `shop`: 51/51 (all reads for 6 callers, validation and refusals; flow on TEST_ records only: sized
  product create, update to unsized/members-only/inactive, delete, order dispatch/fulfil with notifications,
  delivery saved with its current value). TEST_ records and their notifications deleted afterwards.

### Slices B-C: payments (8) and bookings (10). Stage 5 complete: 133/158
- `apps/commerce/payments.py`: `GET /api/payments/pricing`, `POST /api/payments/checkout` (membership subscription,
  skill unlock, shop basket; amounts from the server only; admin shortcut), `GET /api/payments/status/{id}`
  (public, status fields only; retries a paid-but-unfulfilled hand-over), `GET /api/admin/payments/stuck`,
  `POST /api/admin/payments/{id}/retry`, `POST /api/payments/portal`, `POST /api/admin/shortcuts/end-membership`,
  `POST /api/stripe/webhook` (signature verified; completed/async, expired/failed, subscription, refunds).
- `apps/commerce/bookings.py`: events, booking (free for members on walks, otherwise a 30-minute Stripe checkout with
  a 35-minute hold under a row lock), my bookings, member cancel (refund 48h+ before), admin events CRUD/cancel
  (refunds everyone), event bookings, attendance/results with badges and notifications.
- `apps/commerce/mailers.py`: booking/order confirmation emails, same HTML and idempotency keys as FastAPI.
- Exactly once: the hand-over claims the `payment_transactions` row (shared with FastAPI), stock is taken once
  (`stock_taken`), orders are unique per checkout session, bookings confirm under a status guard.
- The Stripe webhook endpoint in Stripe still points at the public preview (FastAPI) until cut-over; the
  fulfilment retry job stays on FastAPI's 10-minute loop (Django task `retry_stuck_payments` ready for Stage 6).
- Evidence: parity `commerce` 77/77 (reads for 4 callers, 35 refusals/validations, flow on a TEST_ dog + TEST_ events:
  free walk booking with points, duplicate, paid assessment -> real Stripe test checkout, hold while pending, signed
  `checkout.session.expired` releases it, attendance badge, cancel with points reversed, event cancel; real Stripe
  test sessions for membership, unlock and shop; signed `checkout.session.completed` delivered twice -> handed over
  once). pytest 63 passed (6 new: concurrent exactly-once, failed hand-over + admin retry, webhook signature + shop
  refund restock + hold release + subscription sync, stock never below zero + capacity holds, free booking + 48h rule,
  terms version = FastAPI = React). React on Django: shop basket -> Stripe's hosted test checkout (correct £6.95),
  admin Walks & assessments, Shop and stuck payments. Paying on Stripe's hosted page with a test card was not
  automated (its card fields are inside Stripe's own frames); the paid path is proven by signed webhook events.
- Test records created by these runs are deleted; the parity account's terms acceptance is put back as it was.

## Stage 6: Explore, guide, ops and jobs (in progress)
### Slice A: adventures (7). 140/158
- `apps/explore/adventures.py`: member list with favourites and approved-review ratings, favourite/unfavourite,
  admin list/create/update/soft-delete with the file-library image check.
- Evidence: parity `explore` 32/32 (reads for 4 callers, 15 refusals/validations, TEST_ adventure flow: create,
  favourite twice, hide, favourite refused while hidden, unfavourite, delete). React on Django: member saves and
  un-saves a TEST_ adventure on /explore, survives reload, no errors; the TEST_ adventure is deleted afterwards.
- Parity tokens: `python tests/clerk_helper.py <email> <role> <name>` (see memory/test_credentials.md) for member,
  member2, parity and admin before each parity run (they expire).
### Slice B: walk reviews (5). 145/158
- `apps/explore/reviews.py`: list (approved + own), save/edit (always back to pending), delete own, admin queue by
  status, approve/reject with notification and the Trail Critic badge at three approved reviews.
- Evidence: parity `explore` 62/62 (adds 25 review reads/refusals and a TEST_ flow: pending hidden from others,
  approve -> visible + rating 4.0 (1), edit -> pending again + rating gone, reject with note, both notices, delete).
  pytest: Trail Critic once at the third approval, hidden adventure refuses reviews/favourites, own dog only,
  one review per member.
### Slice C: guide, contact, sign-ups and waiting list (13). All 158 endpoints on Django
- `apps/explore/guide.py` (+ `checklist.py`, the printed guide's list copied verbatim): packing list (paying members),
  PDF download, emergency plan, per-dog medical card (vet details live on the plan).
- `apps/explore/ops.py`: contact form (5 an hour, escaped, idempotent email to CONTACT_EMAIL), sign-up status,
  public waiting list (one live entry per email, welcome email once in the background, 10 tries an hour per visitor),
  admin sign-ups switch, waiting-list map by postcode district, remove entry.
- Deliberate hardening: the waiting list's hourly limit uses Django's trusted visitor address (CF-Connecting-IP /
  right-counted X-Forwarded-For); FastAPI trusted the left-most X-Forwarded-For, which anyone can set.
- Evidence: parity `guide` 36/36 (member's packing list and parity's emergency plan saved as JSON and restored
  byte-identical; medical card on a TEST_ dog), `ops` 33/33 (waiting list on Resend's test inbox
  delivered+...@resend.dev, sign-ups switch restored, only this run's rows deleted). pytest 67 passed.
  React on Django: packing list tick/untick survives reload (restored), guide PDF download, admin sign-ups,
  reviews queue and adventures load with no errors.
- Incident: one parity case ("contact blank name") reached FastAPI's real contact form and sent one test message
  to CONTACT_EMAIL (subject "[Wild Hound contact] General question — "); its two rows were deleted and contact
  success is now tested only offline (pytest, memory email). Note: a name of only spaces passes validation in both
  backends (strip runs after the length check); kept identical to FastAPI.
### Slice D: background jobs on Celery. Stage 6 PASSED
- `apps/commerce/reminders.py` + `tasks.send_reminders` (hourly), `tasks.retry_stuck_payments` (10 min),
  `apps/community/housekeeping.py` + `tasks.pod_housekeeping` (hourly), `tasks.pack_matching` (3-hourly, acts on
  the 1st once a month). Beat timetable in `config/celery.py`; every task has a Redis single-run lock, retries on
  database/connection errors and acks late.
- Evidence: `apps/core/job_parity.py` runs FastAPI's job function and Django's on the same TEST_ set-up (emails
  captured, never sent) and compares: reminders SAME (2 emails: walk + assessment in the window; not the cancelled
  booking, the 50h walk or the already-reminded one; a second tick sends 0; same DB marks), pod housekeeping SAME
  (under-filled TEST_ pod cancelled, member moved to the next pod with the same notice; full pod only checked).
  Preconditions checked first: no real booking in the window, no real pod due. Nothing left behind.
  pytest 74 passed (7 new: schedule = FastAPI cadence, reminders once + failed send released, retry job hands over
  once, housekeeping opens one Monday pod per skill and is idempotent, under-filled move, matching only on the 1st
  and once). Real worker smoke: Redis broker, `pack_matching` received and succeeded (`{'ran': False}`, not the 1st).
- Found and fixed while comparing: Django's email logo block had drifted (round crop); now FastAPI's exact style
  (the logo URL stays self-hosted, as documented in Stage 1).
- Who runs the jobs until cut-over: see MIGRATION_ROADMAP.md "Background jobs". FastAPI loops stay on in the hosted
  preview (no Celery there); Docker runs Celery only.
- Stage 8 note: the Emergent hosting starts `uvicorn server:app` on :8001 and has no Celery worker. Cut-over plan:
  `server.py` becomes a thin ASGI entry that serves Django, and the five jobs run from platform cron webhooks
  (`.emergent/crons.yml`, scheduled-recurring-tasks skill) that call the same task functions; Docker keeps Celery.

## Stage 7: Django Admin (PASSED)
- `/django-admin/` (Vite and Docker nginx forward it to Django). Sign-in: `apps/core/admin_auth.py` reads the Clerk
  `__session` cookie of the React app on the same domain, verifies it like the API, and lets in Wild Hound admins only,
  as a Django staff user named after the Clerk id with no usable password. `AdminAccessMiddleware` re-checks the role
  on every admin request: demotion or a scheduled deletion logs them out at once. Sessions last 8 hours / browser.
  Django's own Users and Groups are hidden (no passwords anywhere).
- `apps/data/admin.py`: members (search/filters, Make admin / Make member keeping at least one admin), dogs (rename,
  breed, birthday), skills (name, description), achievements (view), packs with members (view; approval stays in the
  app because it notifies), pods with members (name, objective), events with bookings (title, description, location;
  time/capacity/cancel-with-refunds stay in the app), bookings and payments (view only), products (with per-size stock
  shown; sized stock is edited in the app; no negatives), orders (status + note with the app's dispatched/fulfilled
  notice), adventures (editable, https-only map link), reviews (Approve/Reject actions call the API's own `decide`
  with notices and the Trail Critic badge), waiting list (Remove action, soft). Nothing can be added or hard-deleted.
- Evidence: pytest 81 passed (7 new: Clerk-only sign-in incl. bad token/member 403/no password, open-redirect refused,
  demotion and pending deletion end access on the next request, no add/delete + payments view-only + dog edit,
  keep-one-admin, order notice once + invalid status refused, review/waitlist actions). Every list and a change page
  per model return 200 against the preview data; real browser: the signed-in admin opens /django-admin/ straight from
  the app's Clerk session, lists orders and users, no delete action offered. Parity explore 62/62 after the
  review-decision refactor.

## Stage 8: cut-over and clean-up (IN PROGRESS)
### 8A. Everything on Django locally: PASSED
- `frontend/django-routes.json` is now a catch-all (`/api(/|?|$)`): every React call on localhost:3000 goes to Django
  (the previous per-path list is kept in `django-routes.partial.json`). Rollback: put back the partial list or delete
  the file, then `sudo supervisorctl restart frontend`.
- Correction found here: Vite reads django-routes.json only when it starts. Some per-slice browser checks after a
  routes edit therefore went to FastAPI (proved for the Stage 6 adventures check from the access logs). The full
  regression below supersedes them: it ran after a restart with every call served by Django (checked in
  django.access.log). Always restart the frontend after editing django-routes.json.
- Full browser regression (testing agent iteration 15, localhost:3000, all on Django): 10/10, zero 5xx: My Account +
  dog create/edit/delete, training log create/delete with points 47 -> 49 -> 47, Connect pods + pod detail + Find Your
  Pack, Explore adventures/map/save toggle/packing list/guide PDF, Walks & Assessments + shop checkout to Stripe's
  hosted test page (no payment), all 8 React admin tabs + admin event create/cancel, Django Admin (admin in, member
  "Admins only"). No TEST_ rows left. (There are no upcoming events in the preview database at all, on either backend.)
### 8B. Hosting pieces ready (not switched on)
- `apps/core/cron.py`: `POST /api/cron/<job>` (purge, reminders, payments, pods, matching) for platform crons: bearer
  `WEBHOOK_CRON_SECRET` (constant-time), 401/404/400 rules, ack 202 at once, de-duplicated by X-Webhook-Id, job runs in
  a background thread (or queued to Celery with JOBS_RUNNER=celery). Live smoke on :8002: wrong secret 401, right one
  202 and `cron matching: {'ran': False}` in the log. `.emergent/crons.yml.pending` holds the five schedules (payment
  retry every 15 min, the platform's minimum in production; the rest as Celery). It is renamed to crons.yml at the
  switch, not before.
- `apps/core/storage.py`: `STORAGE_BACKEND=emergent` reads/writes the files already in Emergent Object Storage
  (verified: an existing dog photo read back from Django). `payments.sync_catalog_on_startup()` ported.
  `config/asgi.py` added. `WEBHOOK_CRON_SECRET` generated into backend/.env.
### 8C. BLOCKED: switching the hosted preview/app to Django
- The Emergent hosting runs `uvicorn server:app` with its Python 3.11 environment and backend/requirements.txt.
  The Django backend is built on Django 6.1 (database-level ON DELETE in 77 model fields), which needs Python 3.12+.
  So it cannot run inside the hosted backend process as is. Options put to the user (see the latest summary).
- FastAPI, SQLAlchemy and Alembic are NOT removed: they still serve the public preview and are the rollback.

## Stage 8 — cut-over (preview) DONE
- Moved to Django 5.2 LTS (Python 3.11 hosting). Django 6.1-only DB-level delete rules reproduced in
  apps/core/db (fields + backend); fresh-database schema proof identical; 83 tests; parity 872/872; job parity identical.
- backend/server.py now serves Django (config.settings.hosted); emergent email + storage backends; /health;
  .emergent/crons.yml active; Django Admin under /api/django-admin/. Testing agent regression passed.
- Removed: FastAPI server/routers/lib/orm/alembic, emailer/storage/clerk_auth/seed modules, FastAPI-era tests, parity
  harnesses; fastapi, sqlalchemy, asyncpg, alembic, emergentintegrations uninstalled. Tag `pre-fastapi-removal`.
- Production untouched (needs a publish, with your approval).
