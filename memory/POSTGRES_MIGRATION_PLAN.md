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
- Preview Postgres: PostgreSQL 15 (apt), run by supervisor program `postgres` (/etc/supervisor/conf.d/postgres.conf).
  Role/password `wildhound`/`wildhound`; databases `wildhound` (app) and `wildhound_test` (pytest rebuilds it).
  NOTE: apt packages and /etc live outside /app — if the pod is recreated, re-run the apt install + supervisor conf + CREATE ROLE/DATABASE.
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
