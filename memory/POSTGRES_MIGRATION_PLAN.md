# Wild Hound Club: MongoDB to PostgreSQL migration plan

## Status
- Approved by the owner. Build it in a **FORK** of this project. The original project stays on MongoDB, because wildhound.com is hosted on Emergent, which only provides MongoDB.
- **No data transfer needed.** Production starts fresh on Postgres. Seed data (skills, milestones, shop products, walks, site content) must still be created by the seed step.
- **Work one stage at a time.** Verify each stage before starting the next, and leave a working checkpoint after each one.
- **Target PostgreSQL 14 or newer** (the owner skipped the version question).
- The owner's production is a self-hosted PostgreSQL server, configured with a standard `DATABASE_URL`.

## Audit (current MongoDB implementation)
- Stack: FastAPI, Pydantic v2, motor 3.7.1 and pymongo 4.18.3. No ORM.
- Connection and indexes: `backend/lib/db.py` (`MONGO_URL`, `DB_NAME`, `INDEXES` dict, `ensure_indexes()`).
- 27 backend files touch `db`, about 6,700 lines of Python.
- About 470 calls: find_one 142, update_one 108, find 106, insert_one 48, count_documents 26, update_many 11, delete_one 10, find_one_and_update 7, delete_many 7, aggregate 5.
- Operators used: $set, $ne, $in, $setOnInsert (19 upserts), $gte, $lte, $lt, $or, $inc, $exists, $pull, $addToSet, $unset, $regex, $nin. Aggregations use $match, $group, $sum and $avg.
- Collections (approximate number of references):
  - users 52, dogs 42, skills 24, pods 23, payment_transactions 19, training_logs 18, app_config 18
  - pod_members 17, packs 17, adventures 14, stage_progress 13, shop_products 13, shop_orders 12, points_ledger 12
  - skill_passes 10, events 10, achievements 9, notifications 8, files 8, adventure_reviews 8
  - reward_claims 7, milestones 7, waitlist 6, pack_walks 6, admin_files 6
  - walk_bookings 5, skill_unlocks 5, reports 5, pod_checkins 5, pack_profiles 5, pack_messages 5
  - pod_messages 4, geo_cache 4, emergency_plans 4, medical_cards 3, contact_messages 3, booking_locks 3, adventure_favourites 3
  - weather_cache 2, waitlist_attempts 2 (TTL index, 24h), site_content 2, packing_checklists 2, deletion_log 1, assessment_bookings 1
- Behaviour that must survive the move:
  - Unique idempotency keys: points_ledger.source_key, payment_transactions.session_id, shop_orders.session_id, skill_unlocks (dog, skill), reward_claims (dog, milestone).
  - Atomic stock decrement and restore, and capacity-safe bookings (booking_locks plus conditional updates).
  - Retry-safe payment fulfilment, refund sync, upserts, and the users.env split between preview and production.
  - packs.member_ids is an array; it becomes a link table.
  - Account purge list in `backend/lib/purge.py`, and the data export in `backend/routers/me.py` (25 sections).
- External services do not change: Clerk sign-in, Stripe, object storage and email.
  - On a self-hosted server, the Emergent-managed keys will not work. The owner must supply their own Clerk, Stripe, storage and email keys. This is outside the database scope; flag it in the deployment instructions.

## Target design
- SQLAlchemy 2.0 async ORM with the asyncpg driver. Alembic for migrations (`backend/alembic/`).
- `DATABASE_URL` (postgresql+asyncpg://...) is read from the environment. Use an async engine with a connection pool (`pool_pre_ping=True`) and one session per request through a FastAPI dependency.
- Keys:
  - UUID primary keys on entities.
  - users.user_id stays as a text key: it is the Clerk ID.
  - Slugs and keys stay natural unique text where they are already identifiers (skills.slug, milestones.key, app_config.key).
- Integrity:
  - Foreign keys with explicit ON DELETE rules (cascade for owned child rows, for example dogs → logs).
  - Unique constraints mirror the Mongo unique indexes, and all INDEXES entries carry over.
- JSONB only for: app_config values, site_content, geo/weather caches, payment metadata, skill level content (stages and requirements), notification payloads.
- Upserts use `INSERT ... ON CONFLICT`. Stock and capacity use `UPDATE ... WHERE stock >= n RETURNING` or `SELECT ... FOR UPDATE`.
- waitlist_attempts TTL becomes a periodic delete of rows older than 24h (on insert).

## Stages
1. Postgres in the preview (apt install), dependencies, engine and session setup, every SQLAlchemy model, the first Alembic migration, and the seed step. Verify that `alembic upgrade head` runs on an empty DB and that the seed works.
2. Users, auth provisioning and the sign-up gate, dogs, files and profile photos. Verify sign-in plus dog CRUD.
3. Skills, the four stage levels and progress, training logs, skill passes, certificates, points, achievements and rewards.
4. Pods (members, check-ins, messages, auto-create) and packs (profiles, monthly matching, messages, walks).
5. Events, bookings and capacity, payments and fulfilment retry, refunds, the shop and stock.
6. Everything else: reviews, favourites, reports and moderation, notifications, waitlist, contact, emergency and medical, packing, weather and geo caches, admin, export and purge, reminders.
7. Remove motor and pymongo, update `.env.example`, write the deployment guide for self-hosted Postgres, run a full regression with the testing agent, and verify a restart reconnects.

## Stage 1 — DONE (schema, migrations, seed)
- Preview Postgres: PostgreSQL 15 (apt), supervisor program `postgres` (/etc/supervisor/conf.d/postgres.conf) runs
  `backend/scripts/pg_preview.sh`: data dir **/app/.pgdata** (persistent volume, git-ignored; /var/lib was wiped on a pod
  resume), initdb if empty, creates role `wildhound`/`wildhound` + databases `wildhound`, `wildhound_test` (stage-1 suite
  rebuilds it) and `wildhound_test_members` (stage-2 suite). Socket: /var/run/postgresql.
  If the pod image is ever rebuilt without the apt packages / conf: `apt-get install -y postgresql`, copy the conf block
  from this file's Stage 2 notes, `supervisorctl reread && update`. If supervisord is not running after a resume:
  `sudo /usr/bin/supervisord -c /etc/supervisor/supervisord.conf`.
- `DATABASE_URL` in backend/.env (postgres://, postgresql:// and postgresql+asyncpg:// all accepted by lib/pg.py).
- Code: `backend/orm/` (Base + 5 table modules, 48 tables), `backend/lib/pg.py` (engine, `get_session` dependency,
  `session_scope()` for loops/scripts), `backend/alembic/` (async env, revision 0001), `backend/lib/seed_pg.py` + `backend/seed.py`.
- Commands: `cd backend && alembic upgrade head && python seed.py` (seed is idempotent: ON CONFLICT DO NOTHING).
- Tests: `backend/tests/test_pg_stage1_schema.py` (fresh upgrade, no drift, idempotent seed, integrity rules).
- The running app is STILL on MongoDB (lib/db.py untouched). Stages 2–6 switch routers over one area at a time.

### Schema decisions the later stages must follow
- UUID columns are `UUID(as_uuid=False)`: Python sees plain `str`, so route params / Pydantic ids need no conversion.
- Every datetime column is timestamptz (Base.type_annotation_map) → aware UTC datetimes; no naive/aware TypeErrors.
- Natural text keys: users.user_id (Clerk ID), skills.slug, milestones.key, app_config.key, shop_products.id ("whc-mug").
- Arrays → link tables: packs.member_ids → `pack_members`; pack_walks.responses → `pack_walk_responses`;
  pack message photos → `pack_message_photos`; users.favourite_skills → `user_favourite_skills`;
  product sizes dict → `shop_product_sizes`; order lines → `shop_order_lines`; training_logs.media → `files.log_id`.
- walk_bookings + assessment_bookings → one `event_bookings` table with `kind`. booking_locks is gone: lock the
  event row (`SELECT ... FOR UPDATE`) while counting/creating bookings.
- Money: shop orders/lines store integer pence (`subtotal_pence`, `delivery_pence`, `total_pence`, `unit_pence`);
  API models still return *_gbp = pence / 100.
- payment_transactions: shop cart snapshot `lines` goes in `meta` JSONB (`meta["lines"]`).
- JSONB only in: app_config.value ("main" holds the old Mongo config doc), site_content.data, skills.stages,
  weather_cache.data, packs.meeting_point (computed cache), reward_claims.address, payment_transactions.meta, adventures.route.
- geo_cache is columns (q PK, name, lat, lng; NULL lat/lng = negative cache).
- Purge: `DELETE FROM users` cascades owned rows; payment_transactions/shop_orders/files keep rows with user NULL
  (files also get purged=true first so storage objects can be cleaned).
- waitlist: partial unique index on email WHERE NOT removed (upsert via ON CONFLICT (email) WHERE NOT removed).
  waitlist_attempts TTL: delete rows older than 24h when inserting.

## Stage 2 — DONE (members, sign-in provisioning, sign-up gate, dogs, dog/profile photos)
- `backend/lib/members.py` = the Postgres repository for users, user_favourite_skills, dogs, dog-photo files and
  deletion_log. Returns Mongo-shaped dicts (dog date_of_birth ISO str, user["favourite_skills"] list) so routers still
  on Mongo use it unchanged. `ENV` + `in_env()` (Clerk instance split) live here; lib.auth re-exports ENV (IN_ENV removed).
- Rewritten: lib/auth.py (provision_user = UPDATE role-if-missing + INSERT ON CONFLICT DO NOTHING), lib/welcome.py
  (claim_welcome = UPDATE ... WHERE welcome_sent=false RETURNING), lib/terms.py, lib/purge.py (members.purge_user),
  routers/me.py, routers/dogs.py (create_dog locks the owner row so MAX_DOGS holds under double-clicks), routers/admin.py.
- Every other `db.users` / `db.dogs` read in training, rewards, bookings, pods, guide, shop, mailers, reminders, payments,
  reviews, community, waitlist, reports now goes through lib.members (pods.py, community.py, reports.py import it as
  `member_repo` because they have local variables named `members`).
- Still on Mongo on purpose: `files` rows for training-log media (training.py) and pod-chat media (pods.py) — their FKs
  point at training_logs/pods, which move in stages 3/4. Move them then (and drop the Mongo line in lib/purge.py).
- server.py lifespan: `lib.pg.migrate_and_seed()` runs FIRST (alembic upgrade head + seed_pg.seed_all; disable the
  migration with DB_AUTO_MIGRATE=false), then the background loops start; engine disposed on shutdown.
- tests/clerk_helper.py sets the test role in Postgres (and calls 127.0.0.1, not localhost — IPv6 issue).
- Verified: 32-check API smoke (profile, dogs CRUD, cap, ownership 404s, malformed id 404, photos via real storage,
  favourites, admin list/dogs/last-admin guards, deletion grace + restore, export), sign-up gate closed/open, 6 parallel
  first sign-ins -> 1 row, tests/test_pg_stage2_members.py (3) + stage 1 (3) pass in parallel, browser add-dog flow.
- Expected mixed-state effect: Mongo still holds old notifications/progress keyed by the same Clerk user ids, so the
  bell count shows legacy Mongo notifications until stage 6. Old Mongo users/dogs are simply no longer read.

## Stage 3 — DONE (skills, levels, logs, points, certificates, rewards)
- 3a DONE: `backend/lib/catalogue.py` (skills, milestones, app_config "main" via get_config/set_config; set_config merges
  with `value || :patch` bound as JSONB — never cast a json *string*, that appends a string and turns the object into an array).
  Every db.skills / db.milestones / db.app_config call outside lib/seed.py now uses it. Smoke-tested.
- 3b DONE: `backend/lib/progress.py` is the Postgres repository for skill_unlocks, stage_progress, skill_passes,
  training_logs (+ media = PG `files` rows with log_id; log["media"] is derived, never stored), points_ledger,
  achievements and reward_claims. All writes are INSERT ... ON CONFLICT DO NOTHING on the unique keys (award/unlock/
  add_pass/achieve/create_claim return True only when newly created). Rewritten owners: routers/training.py,
  routers/rewards.py; cross-refs moved in dogs, me (export), payments, bookings, pods, community, reviews, shop, reports
  (pods/community/reports import it as `progress_repo`: they have locals named `progress`). lib/purge.py no longer
  touches these Mongo collections (Postgres cascades from users/dogs cover them).
- Alembic 0002 drops FK training_logs.pod_id → pods (pod sessions still carry Mongo pod ids). **Stage 4 must add
  migration 0003 re-creating `fk_training_logs_pod_id_pods` (ON DELETE SET NULL) and restore the ForeignKey in
  orm/training.py.** Pod-chat media (pods.py db.files) also moves to PG files.pod_id in stage 4.
- Still Mongo by design until stage 5: walk_bookings/assessment_bookings (master_requirements + rewards eligibility read
  walk attendance from Mongo). lib/seed.py seed_defaults still seeds Mongo skills/config/walks: dead for skills/config,
  still needed for Mongo adventures until stage 6; delete it in stage 7.
- Verified: 40-check API smoke (levels 1–3, undo rules + point removal, mastery submit → admin approve → pass,
  certificate PDF, achievements, admin unlock 409 on repeat, logs CRUD/filter/media/bulk delete, points history,
  rewards incl. claim + 409 repeat + admin update, reports summary + CSV, export), tests/test_pg_stage3_progress.py
  (3) + stages 1–2 (6) pass together, browser: log a session (+2 pts) and skill page.


## Stage 4 — DONE (pods, packs, chat, walks, moderation, geo/weather caches)
- `backend/lib/pods_repo.py`: pods, pod_members (one row per pod+member; `join` upserts so rejoining reuses it),
  pod_checkins (unique pod+member+week), pod_messages, pod-chat media (PG `files.pod_id`), and moderation `reports`
  for BOTH pod and pack chat (add_report/reports/get_report/set_report_status).
- `backend/lib/packs_repo.py`: pack_profiles, packs (+ ordered `pack_members`; dicts keep `member_ids`), pack_messages
  (+ `pack_message_photos`; dicts keep `photos`), pack_walks (+ `pack_walk_responses`; dicts keep `responses`),
  geo_cache (postcodes + place names, NULL lat/lng = negative cache) and weather_cache (stored with model_dump(mode="json")).
- Rewritten: routers/pods.py, routers/community.py (pack part), routers/weather.py; cross-refs in dogs.py
  (shared pod photo = pods_repo.shares_pod), me.py (leave pods on deletion request). lib/purge.py no longer touches
  any pod/pack collection (Postgres cascades from users/dogs).
- Alembic 0003 restored FK training_logs.pod_id → pods (orphan Mongo pod ids nulled first). Alembic 0004 dropped FK
  pack_walks.adventure_id → adventures because Explore adventures are still in MongoDB. **Stage 6 must add a migration
  that nulls orphan adventure ids and re-creates `fk_pack_walks_adventure_id_adventures` (ON DELETE SET NULL), and
  restore the ForeignKey in orm/community.py.**
- Fixed two stage-2 regressions in pods.py (`members.` used where the module is `member_repo`, shadowed by local
  lists): joining a pod / admin-assign and the pods list (`_unlocked_by_dog`) were raising NameError/AttributeError.
- Still Mongo until stage 6: notifications (pods.notify, pack notifications), adventures/favourites/reviews.
- Verified: 55-check API smoke (pod create/list/join/409s/busy dog, detail, shared dog photo, sessions, chat + media,
  report → admin resolve hides it, check-in + weekly 409, graduation certificate, share toggle, leave; pack profiles,
  matching run, remove/available/add-back, approve, my packs, chat, walk propose/respond/upsert, calendar.ics,
  photos + photo get, pack report in admin list, cancel rules, outsider 404, weather + geo cache), housekeeping loop
  cancelled an under-filled pod and moved its member to an auto-created pod, tests/test_pg_stage4_pods_packs.py (2) +
  stages 1–3 (9) pass together, browser: Connect → pod page, Find Your Pack page with meet-up, chat and photos.

## Stage 5 — DONE (5a events + bookings; 5b payments, shop, orders)
- `backend/lib/bookings_repo.py`: events + `event_bookings` (walk and assessment in one table, `kind` column).
  `book()` locks the event row (SELECT ... FOR UPDATE) to check duplicate dog + capacity + insert in one transaction —
  the Mongo `booking_locks` collection and `event_lock()` are gone. Places held = confirmed + pending_payment younger
  than HOLD (35 min). `set_booking(id, only_if={...}, **changes)` gives guarded updates (returns rows changed).
- Alembic 0005 added event_bookings.payment_intent (refunds) + cancel_reason.
- Rewritten: routers/bookings.py (confirm_booking is now guarded: concurrent fulfilments confirm/award once),
  lib/reminders.py (claim = guarded set reminder_sent), cross-refs in dogs.py (activity counts), rewards.py,
  lib/progress.py (master walks), me.py (export key `event_bookings`), payments.sync_refund (booking part), purge.
- `_booking_out` must exclude the row's own `kind` when spreading into Booking (it's passed explicitly).
- 5b TODO (still MongoDB): db.payment_transactions (payments.py ~17 calls, bookings.py checkout insert, me.py export,
  reports.py), db.shop_products (shop.py 10, payments.py 3 — atomic stock decrement incl. per-size stock → use
  UPDATE ... WHERE stock >= n RETURNING on shop_products/shop_product_sizes), db.shop_orders (payments 8, shop 4,
  me 1; store pence ints + shop_order_lines), shop.seed_shop() in server.py lifespan (Postgres seed already covers it —
  remove the call). event_bookings.booking_id FK from payment_transactions is already in the schema.
- Verified 5a: 28-check API smoke (create events, member-free walk booking + points + walk skill unlock, duplicate 409,
  3-way race for the last place → [200, 409, 409], my bookings, cancel + points clawback + place freed, admin bookings
  list, attendance → Hill Hound badge, real Stripe test checkout for a paid assessment holds a place, terms/ownership
  guards, event cancel + 409 repeat), guarded paid fulfilment (double confirm → 1, late release_hold ignored),
  tests/test_pg_stage5_bookings.py + stages 1–4 (12 total) pass, browser booking page.

### 5b DONE (payment_transactions, shop products/sizes, orders/lines, admin files, site content, notifications)
- `lib/payments_repo.py`: create (tx["lines"] → meta["lines"], read back as tx["lines"]), get, `set_tx(sid,
  only_if_status_in=/only_if_status_not=, **changes)`, `claim_fulfilment` = one guarded UPDATE ... RETURNING (paid, not
  fulfilled, claim expired) + fulfil_attempts+1, `unfulfilled()`, `mark_refund(payment_intent)`, `for_users()`.
- `lib/shop_repo.py`: products (sizes dict rebuilt from shop_product_sizes in XS..XXL order), save_product (replaces
  size rows), `take_stock` (product total AND size row, both `WHERE stock >= n`, rolled back together),
  `restore_stock`, orders (+ lines; *_gbp derived from pence), `create_order` = INSERT ON CONFLICT (session_id) DO
  NOTHING so a fulfilment race creates one order, `update_order(status_not=)`.
- `lib/content_repo.py` (admin_files + site_content) moved here because shop_products.image_file_id FKs admin_files.
- `lib/notifications.py` (notify/latest/read_all) is used by payments, shop, pods, community, reviews, bookings.
- Alembic 0006: payment_transactions.stripe_customer_id + subscription_status, shop_orders.refunded_at.
- shop.seed_shop() and the PLACEHOLDER_PRODUCTS list are gone (lib/seed_pg.py seeds products from MERCH_V2).
- Verified: 34-check API smoke (sized product create/update, 404/422/403 guards, size/stock 409s, admin-free order
  takes stock from size + total, my/admin orders, dispatch → notification, real Stripe test checkout + status poll,
  stuck list, soft delete, About save/restore, files, reports), tests/test_pg_stage5b_shop.py (5 buyers race for the
  last size → exactly 1; 4 concurrent mark_paid → 1 fulfilment, 1 order, stock taken once; double refund webhook →
  stock restored once; purge keeps payment/order with no member; late expiry can't undo paid), browser: basket →
  Terms dialog → Stripe test checkout page.

## Stage 6 — DONE (everything else)
- `lib/explore_repo.py`: adventures, favourites (ON CONFLICT DO NOTHING), reviews (unique adventure+user upsert;
  author_name / dog_name joined from users/dogs, not copied), rating_summary (SQL avg/count), approved_count.
- `lib/ops_repo.py`: emergency plan / medical card / packing checklist upserts (partial upsert keeps other fields),
  contact messages, waiting list (`ON CONFLICT (email) WHERE NOT removed DO UPDATE ... RETURNING xmax = 0` → created
  flag), waitlist_attempts rate limit with the 24h cleanup on insert.
- Alembic 0007 nulls orphan pack_walks.adventure_id and restores `fk_pack_walks_adventure_id_adventures`; ORM matches.
- routers/me.py export reads every section from Postgres (this also fixed the stage-4 leftover where pod/pack sections
  were still read from the now-empty Mongo collections). lib/purge.py has no Mongo deletes left (cascades).
- lib/seed.py keeps only the data constants used by lib/seed_pg.py; its Mongo seed functions and the server.py
  seed_defaults() call are gone. Unused `from lib.db import db` imports removed everywhere.
- Remaining Mongo: only backend/lib/db.py (client + ensure_indexes background task started in server.py). Stage 7
  deletes it, drops motor/pymongo from requirements and MONGO_URL/DB_NAME from .env.example.
- Verified: 50-check API smoke (Explore list/favourite twice/unfavourite/404, admin adventure CRUD + image 422,
  review save/edit-same-id/pending hidden/admin queue/approve → visible + rating + notification/delete, pack walk with
  an adventure → title + pin, unknown adventure 422, checklist (bogus ids dropped), emergency plan, medical card vet
  sync keeps other plan fields, other owner 404, waiting list join/again/admin list/map/remove/rejoin/429, read-all,
  export sections with Postgres data), tests/test_pg_stage6_rest.py (3) and all 18 stage 1–6 tests pass together,
  browser: Explore favourite, Packing page emergency plan.

## Stage 7 — DONE (MongoDB removed, self-hosting guide, regression)
- Deleted backend/lib/db.py and its ensure_indexes() startup task + client.close() in server.py; motor and pymongo
  uninstalled and removed from requirements.txt (`pip check` clean). Removed dead lib/progress.backfill_log_points.
- tests/test_tscheck_pod_delete.py now sets up/cleans up through SQL on Postgres (was pymongo).
- backend/.env.example lists every setting; /app/SELF_HOSTING.md = Postgres + uvicorn (systemd, ONE process) + nginx
  (static frontend/dist + /api proxy, 25m uploads) + Stripe products/webhook/portal + Clerk + backups + updates.
  It flags that file storage (storage.py) and email (emailer.py) use Emergent-managed keys that need replacing.
- Verified: fresh empty DB → `alembic upgrade head` (7 migrations) + seed twice (idempotent) + `alembic check` clean;
  `sync_catalog` one-liner from the guide works; `supervisorctl restart postgres` → next requests 200 with no backend
  restart (pool_pre_ping); cold backend restart with the mongodb program STOPPED → boots, 5b smoke 34/34, stage-6 smoke
  50/50, all 18 Postgres tests + 18 tscheck tests pass.
- Test-suite notes: run tests/test_tscheck_*.py with `-n 0` (in parallel they trip the 120 writes/min per-IP limit),
  and test_tscheck_training_rewards / undo_stage assume NON-member accounts — member and member2 are active members
  (pack-matching test data), so set membership_status='none' for the run and restore 'active' afterwards.
- Testing agent regression (iteration_13): 8/8 browser criteria pass on Postgres. Fixed the one bug found, which also
  existed before the migration: PUT /guide/medical-card/{dog} returned 500 when vet_name/vet_phone were left out
  (None.strip()). Now 200, and the plan's vet is kept. Its new backend tests live in tests/test_tscheck_*_pg.py
  (7 tests, all pass with -n 0).
