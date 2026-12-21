# Wild Hound Club: FastAPI → Django migration assessment

Status: **assessment only. Nothing has been changed.** Waiting for approval before Stage 0.
Generated appendices: `ENDPOINTS.md` (every route, access level, body, query and response model) and
`MODELS.md` (every table, its keys, foreign keys with ON DELETE, uniques, indexes and checks). Both were
read from the running code, not written by hand.

Choices already made (your answers):
1. **File storage and email:** move to your own providers during this migration. Storage goes to an
   S3-compatible service (Cloudflare R2, AWS S3, or MinIO for local Docker); email goes to your own Resend account.
2. **Timed jobs:** run on a separate job worker with a queue (Celery + Redis), with one scheduler.
3. **Django Admin sign-in:** staff use their normal Wild Hound (Clerk) admin login. There are no separate passwords.

---

## 1. Existing architecture and dependencies

| Layer | Today |
|---|---|
| Frontend | React 19 + TypeScript (strict) + Vite + Tailwind v4 + shadcn/ui + TanStack Query. 27 pages and 879 lines of hand-written API types (`src/lib/types.ts`). All calls are relative `/api/...` through `src/lib/api.ts` (182 call sites). **It stays unchanged.** |
| Backend | FastAPI 0.141 on uvicorn, fully async (~9,300 lines of app code). There are 19 router modules, 23 data-access modules (`lib/*_repo.py`, `members.py`, `progress.py`, `catalogue.py`, …) and 109 Pydantic v2 request/response classes with 22 custom validators. |
| Database | PostgreSQL via SQLAlchemy 2.0 async + asyncpg, managed by 7 Alembic migrations. **48 tables, 78 foreign keys** (53 ON DELETE CASCADE, 24 SET NULL, 1 RESTRICT), 12 unique constraints, 51 indexes (1 partial) and 26 check constraints. UUID primary keys, except Clerk user ids (text). 5 link tables have composite primary keys. 12 JSONB and 8 ARRAY columns. |
| Auth | Clerk. The backend verifies the RS256 session token (Bearer header or the `__session` cookie) against Clerk's JWKS. The member row is created on first sign-in: role from `ADMIN_EMAIL`, a sign-up gate (waiting list when sign-ups are closed), and a preview/production environment flag. In production, Clerk's Frontend API is proxied through `/api/__clerk/*`. Roles are member/admin, plus "paid member" gating for the guide. |
| Payments | Stripe SDK 14.4. Checkout Sessions for membership (subscription), skill unlocks, walk/assessment bookings and the shop, plus the Billing Portal, refunds, webhooks (`/api/stripe/webhook`), a fulfilment retry, a stuck-payments admin view and a catalogue sync on startup. |
| Storage | `storage.py` → Emergent object storage (HTTP). It holds photos, training media, chat photos, admin files, certificates and the guide PDF. |
| Email | `emailer.py` → Emergent managed email (Resend underneath). It sends welcome, booking, order and waiting-list emails, reminders and the contact form, with idempotency keys. |
| Background work | 5 asyncio loops inside the web process: purge every 6 h, booking reminders hourly, pack matching every 3 h, pod housekeeping hourly and the payment-fulfilment retry every 10 min. There are also fire-and-forget tasks for welcome emails. |
| Cross-cutting | In-memory per-IP rate limit (600 req/min, 120 writes/min, 40 uploads/10 min) with a 429 + `Retry-After` response. Security headers, `Cache-Control: no-store` + `Vary` on `/api`, and CORS from `CORS_ORIGINS`. |
| Generated files | PDF certificates and the guide (reportlab/pypdf), `.ics` calendar invites, CSV report exports and a JSON data export. |
| Tests | 27 test files (~1,600 lines). Most are HTTP-level tests against a running server, so they can be **re-pointed at Django as contract tests**. |

**Unused or Emergent-only dependencies to drop:** `emergentintegrations` (no imports left), `passlib`/`bcrypt`,
`pandas`/`numpy`/`openpyxl`, `jq`, `typer`, `requests-oauthlib`, `black`/`isort`/`flake8`/`mypy` (these move to dev
requirements), and at the end `fastapi`, `uvicorn`, `sqlalchemy`, `asyncpg` and `alembic`.

**Endpoints (ENDPOINTS.md):** 158 application endpoints, plus the API root and the Clerk proxy (5 methods).
- By access: 87 signed-in, 58 admin, 16 public, 3 paid-member.
- 21 return files or streams, 6 accept file uploads (multipart) and 17 return untyped dicts. The untyped ones need
  their exact shape captured before porting.

## 2. Migration complexity and risks

Overall complexity: **High.** The data model and business rules move over mostly unchanged. The risk is in matching
the exact API behaviour and the concurrency guarantees.

| # | Risk | Why it matters | Mitigation |
|---|---|---|---|
| R1 | **API contract drift** | The frontend depends on exact JSON. Pydantic writes datetimes as `2026-05-01T09:00:00+00:00` (DRF writes `Z`). Pydantic models drop unknown fields and fill defaults. Errors are `{"detail": "..."}`, and validation errors are **422 `{"detail": [{loc, msg, type}]}`**; the frontend reads `loc`, `msg` and `type` to highlight form fields. DRF answers 400 with `{"field": ["msg"]}`. | Keep the 109 Pydantic models as the request/response schema layer inside DRF views (see §4, decision D2). Add a DRF exception handler that writes FastAPI's exact error bodies and status codes. Build a **golden-response parity harness**: record the FastAPI responses for a scripted run of every endpoint, replay it against Django and diff. |
| R2 | **Concurrency guarantees** | Last place on a walk, last item in a size, one fulfilment per payment, one order per Stripe session, one live waiting-list entry per email. Today these use `UPDATE … WHERE stock >= n RETURNING`, `INSERT … ON CONFLICT`, `SELECT … FOR UPDATE` and `xmax = 0`. | Re-implement each with Django ORM equivalents: conditional `QuerySet.update()` row counts, `select_for_update()`, `bulk_create(update_conflicts=…)`, and short raw SQL where RETURNING/xmax is needed. Port the existing race tests (5 buyers for the last item, 4 concurrent fulfilments, 3 dogs for the last place). |
| R3 | **Async → sync** | Django's ORM has no async transactions. The current code is async end to end. | Run Django synchronously under gunicorn (several workers). This scales horizontally and is simpler and safer. Async-only libraries (httpx) are called synchronously. |
| R4 | **Schema fidelity** | Django must manage the *same* tables: names, columns, FK ON DELETE rules (the account purge relies on database cascades), checks, partial index and server defaults. | Use explicit `db_table`, `db_column` and constraint names, `db_default` for server defaults, and **Django 6.1's `DB_CASCADE` / `DB_SET_NULL`** for database-level ON DELETE. A schema-diff test compares `pg_dump --schema-only` of the Alembic-built DB with the Django-built DB and must come out identical. |
| R5 | **Composite primary keys** (5 link tables) | Django supports `CompositePrimaryKey`, but those models **can't be registered in Django Admin**, and FKs can't point at them. | Keep them as composite keys (nothing points at them). Edit them through custom sections on the parent's admin page, e.g. per-size stock on the Product page and pack members on the Pack page. |
| R6 | **Clerk in Django** | Token checks, first-sign-in setup, the sign-up gate, roles and the production proxy. Django Admin must accept the same Clerk login. | Add a DRF authentication class with the same JWKS check. Admin login reads the Clerk `__session` cookie (first-party on your domain) and signs the person into Django Admin only while their role is admin. They are mapped to a Django staff user, which is re-checked on every request, so demoting someone removes access straight away. |
| R7 | **Stripe** | Webhook signature checks on the raw body, idempotent fulfilment, refunds restoring stock, and subscription status sync. | Port route by route. Test offline with a mocked Stripe client and webhook payloads signed with a test secret, then run one end-to-end pass in Stripe test mode. |
| R8 | **Background jobs in a queue** | There must be one scheduler. Jobs must be safe if retried, and emails must not be sent twice. | Celery worker(s) + a single Celery beat. Every job already uses guarded updates. Email keeps its idempotency keys. |
| R9 | **Rate limit across workers** | The in-memory limit breaks with several gunicorn workers or servers. | Move it to Redis with the same rules, client-IP logic, 429 body and `Retry-After`. |
| R10 | **Own storage and email** | Changes where files live and how mail is sent. Existing file paths in the `files` table must keep working. | Add a storage interface with S3 (R2/AWS/MinIO) and local-disk drivers that keep the same object paths, and an email interface with Resend and console/file drivers. Automated tests use local drivers; one live check uses your keys (collected through a secure card when we reach that stage). |
| R11 | **This environment** | Docker isn't available inside this workspace. The preview runs Python 3.11, and Django 6.1 needs 3.12+. | Install Python 3.13 in a separate virtualenv for Django here, and run Postgres/Redis as preview services. I'll write the Compose files and check them as far as possible without Docker, but **their first real `docker compose up` will be on your Mac.** I'll give exact commands and fix anything you report. |
| R12 | **Safeguards** | No production database exists for this fork (the live site is still the original MongoDB app, which this work never touches). Nothing will be deployed. | All work stays in this fork's preview database and scratch test databases. Every stage ends with tests, and I don't deploy or publish. |

## 3. Features that need special attention

1. **Membership logic:** subscription → `membership_status`; an active member gets every skill unlocked plus 20
   joining points for each new dog; end-of-membership shortcuts; guide gating; webhook-driven status changes.
2. **Training engine:** stage progress, skill passes, the points ledger (undo without double points), achievements
   and badges (Hill Hound, Trail Critic and others), reward claims, the monthly skill, certificates (PDF) and the
   progress CSV.
3. **Training pods:** capacity, start dates, check-ins, chat with media, reports and moderation, graduation, and
   hourly housekeeping.
4. **Find Your Pack:** pack profiles, monthly matching (geocoding and weather caches via Postcodes.io/Open-Meteo),
   pack chat with photos, pack walks with responses and `.ics` invites, and Explore adventures linked to walks.
5. **Bookings:** walks and assessments with capacity under concurrency, paid and free bookings, held places during
   checkout, cancellation and refunds, points reversal, attendance awarding badges, and reminder emails.
6. **Shop:** per-size stock, members-only items, skill-locked patches, UK delivery, admin-free orders, dispatch
   notifications, refunds restoring stock exactly once, and stuck-payment retry.
7. **Accounts:** dog limit (10), photo uploads (15 MB) and video (larger), JSON data export, account deletion with a
   delay and then purge through database cascades (payments and orders kept with no member attached), and the
   deletion log.
8. **Ops:** waiting list with per-IP limits and a welcome email, contact form (limit per hour), emergency plan and
   medical cards (vet details shared), packing checklist, About page and the admin file library.
9. **Uploads and downloads:** multipart limits, content-type checks (413/415 codes), streamed media with access
   checks, and file names.

## 4. Proposed Django project structure

```
backend/
  manage.py
  config/
    settings/{base,dev,test,prod}.py     # 12-factor: everything from environment variables
    urls.py                              # /api/... (same paths), /django-admin/
    wsgi.py  asgi.py  celery.py
  apps/
    core/        # Clerk auth class + admin login bridge, permissions (IsMember, IsPaidMember, IsAdmin),
                 # Pydantic↔DRF bridge, FastAPI-compatible error handler, rate limit (Redis), headers/no-store
                 # middleware, storage + email interfaces, dates (server-anchored "today"), Clerk proxy view
    accounts/    # users, user_favourite_skills, dogs, files, deletion_log, terms, welcome, purge, me/export
    training/    # skills, milestones, app_config, skill_unlocks, stage_progress, skill_passes, training_logs,
                 # points_ledger, achievements, reward_claims, certificates
    pods/        # pods, pod_members, pod_checkins, pod_messages, reports
    community/   # pack_profiles, packs, pack_members, pack_messages(+photos), pack_walks(+responses),
                 # notifications, geo_cache, weather_cache, matching
    explore/     # adventures, adventure_favourites, adventure_reviews, emergency_plans, medical_cards,
                 # packing_checklists (guide)
    commerce/    # payment_transactions, Stripe (checkout/webhook/portal/refunds/fulfilment), events,
                 # event_bookings, shop_products(+sizes), shop_orders(+lines)
    content/     # site_content, admin_files, contact_messages, waitlist, waitlist_attempts, brand logos
    each app/: models.py  schemas.py (existing Pydantic models)  services.py (business logic, ported from lib/)
               views.py (DRF)  urls.py  admin.py  tasks.py (Celery)  migrations/  tests/
  tests/contract/          # golden-response parity + the existing HTTP tests, pointed at Django
docker/
  backend.Dockerfile       # python:3.13-slim, gunicorn
  web.Dockerfile           # node build of frontend → nginx serving dist + /api proxy
  nginx.conf
docker-compose.yml         # web(nginx) · api(gunicorn) · worker(celery) · beat(celery beat) · db(postgres 16) · redis
docker-compose.dev.yml     # macOS dev: bind mounts, runserver, MinIO, Mailpit (catches emails), Vite on the host
.env.example               # no secrets
```

**Recommended decisions (please confirm or change):**
- **D1, versions:** Django **6.1** + DRF **3.18.3** on Python 3.13. These are the latest stable releases, and 6.1 is
  needed for database-level ON DELETE, which keeps your schema and cascades exactly. Plan a straightforward upgrade
  to 6.2 LTS when it's released (April 2027). The fallback is 5.2 LTS, which would need Python-side cascades and a
  small schema difference.
- **D2, schemas:** use DRF for routing, authentication, permissions, throttling, parsers and the browsable API, but
  **keep the existing 109 Pydantic models** as the request/response contract inside the views. This is the
  lowest-risk way to keep every response and every 422 byte-identical. The alternative is rewriting them all as DRF
  serializers, which is more "pure Django", but more work and a much higher risk of silent API changes.
- **D3, server:** synchronous Django under gunicorn. Celery + Redis for jobs and the rate limit.

## 5. Database migration strategy

1. **Model the existing schema exactly** in Django, with the same table, column and constraint names, plus
   `db_default`, `DB_CASCADE` / `DB_SET_NULL`, the partial index and the composite keys.
2. **One initial Django migration per app** (`0001_initial`) that builds the full current schema from empty. A new
   Docker install runs `python manage.py migrate`, and that's all.
3. **Existing databases** (this preview, or any DB built by Alembic): run `migrate --fake-initial`. Django records
   the migrations as applied without touching tables or data. A guard check refuses to fake unless the live schema
   matches the models.
4. **Proof of equivalence:** an automated test builds one scratch DB with Alembic and one with Django, and compares
   their normalised `pg_dump --schema-only` output. Any difference fails the build.
5. **Seed data:** the current idempotent seed (skills, levels, milestones, config, shop, 30 walks) becomes the
   `manage.py seed` command (insert only what's missing, never overwrite).
6. **Retire Alembic** after cut-over: remove `alembic/` and the `alembic_version` table (the table drop is also a
   reversible Django migration).
7. **Rollback** (written up in the guide):
   - Take a `pg_dump -Fc` before every migrate.
   - `python manage.py migrate <app> <previous_migration>` reverses a change.
   - Every future migration must have a working reverse (checked by a CI test that applies and reverses each one).
   - Code rollback means redeploying the previous image tag.
   - Until the last stage, the FastAPI app still runs on the same schema, so you can switch back instantly.

## 6. Estimated implementation stages

Each stage ends with automated tests plus parity checks against FastAPI. I'll stop after each stage for your go-ahead.

| Stage | Scope | Size |
|---|---|---|
| **0. Foundation** | Django project, settings, Python 3.13 env, Postgres/Redis/Celery wiring, all 48 models, initial migrations, schema-diff proof, fake-initial on the preview DB, `seed` command, golden-response recorder run against FastAPI. | L |
| **1. Core platform** | Clerk auth class + member setup + sign-up gate + roles, permissions, Pydantic bridge + FastAPI-style errors, middleware (headers, no-store, CORS, Redis rate limit), Clerk proxy, config/catalogue/brand/About/file serving. Storage interface (S3 + local) and email interface (Resend + console). | L |
| **2. Members and dogs** | `/me` (profile, photo, terms, export, deletion), dogs + photos, favourites, admin members/roles, purge job. | M |
| **3. Training and rewards** | Skills, stage progress, logs + media, points ledger and undo, achievements, rewards and claims, milestones, monthly skill, PDF certificates, progress CSV. | L |
| **4. Pods and community** | Pods (all 26 endpoints), check-ins, chat, reports and moderation, notifications, packs, matching, pack chat/photos, pack walks + `.ics`, weather/geo caches. | L |
| **5. Payments, bookings and shop** | Stripe checkout/status/portal/webhook/refunds/fulfilment retry/stuck list/catalogue sync, events and bookings (concurrency), shop products/sizes/orders, reminders, admin bookings. | L |
| **6. Explore, guide and ops + jobs** | Adventures, favourites, reviews, guide tools, contact, waiting list. All 5 timed jobs + email sends as Celery tasks with beat. | M |
| **7. Django Admin** | Users, dogs, skills, achievements, packs, memberships, pods, events/bookings, products (with size stock), orders, payments, reviews and waiting list, with search, filters, safe actions and Clerk-login access. | M |
| **8. Cut-over and clean-up** | Switch the preview to Django, full browser regression, remove FastAPI/SQLAlchemy/Alembic and unused packages, finish Docker Compose (prod + macOS dev), write `.env.example`, the self-hosting + migration/rollback guide and the test guide. | M |

**Your input will be needed at:** Stage 1 (Resend API key, and S3/R2 bucket + keys; collected through a secure
card, never in chat) and Stage 8 (running `docker compose up` once on your Mac and telling me the result).

Nothing will be deployed or published, and the live MongoDB site is never touched.
