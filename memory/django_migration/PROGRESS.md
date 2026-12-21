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

## Next: Stage 1 (Core platform)
- Clerk authentication class.
- Member setup on first sign-in, the sign-up gate, roles.
- Permissions.
- Pydantic↔DRF bridge with FastAPI-identical errors (422 `{detail:[{loc,msg,type}]}`).
- Security, no-store and CORS middleware, plus the Redis rate limit.
- Clerk proxy.
- Config, catalogue, brand, About and file endpoints.
- Storage interface (S3/R2/MinIO + local) and email interface (Resend + console).
- Golden-response parity harness recorded against FastAPI.

This stage needs the user's Resend key and S3/R2 bucket, collected through a secure card.
