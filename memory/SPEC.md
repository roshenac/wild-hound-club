# Wild Hound Club — SPEC (Phase 1 built)

Dog-training progression PWA. Stack: FastAPI + MongoDB (motor) backend, Vite/React 19/TS frontend,
Emergent-managed Clerk sign-in (email + password, email verification, password reset), Emergent object storage (dog photos).
Mock-up reference: 5 PDFs (Progress Overview, Skills Overview, Points & Rewards, Booking Overview, Logged Skills).

## Roles
- `admin`, `member` (lib/auth.py). Role stored on `users` doc, read from DB every request.
- First admin: ADMIN_EMAIL=roshenac@mitchell.ch (granted on first sign-in when Clerk-verified).
- Members only reach their own dogs (404 otherwise); admins can read any dog; only owners edit photo/delete.

## Collections
- users {user_id(clerk), email, first_name, last_name, phone, country, role, env, membership_status(none|active|past_due|cancelled|expired), membership_renews_at, created_at}
- dogs {id, owner_id, name, breed, date_of_birth(YYYY-MM-DD), photo_path, created_at}
- files {id, owner_id, dog_id, storage_path, content_type, size, is_deleted}
- skills {slug, order, name, description, default_unlocked, requires_all_previous, active, stages[5]{number,title,points,objectives,instructions,exercises,guidance}} — 14 mock-up skills, stage text = PLACEHOLDER
- milestones {key, order, title, threshold|null, reward, kind(rank|special)} — 7 ranks 75..1250 + 3 special
- app_config {key:"main", prices (35 / 4.99 / 25 / 40 GBP), points (unlock 10, membership 20, walk 12), monthly_skill_slug, reward_delivery_note}
- skill_unlocks {dog_id, skill_slug, source} unique(dog_id, skill_slug)
- points_ledger {source_key UNIQUE, dog_id, points, reason, created_at} — idempotent awards
- walk_bookings / assessment_bookings / skill_passes — counted on overview, populated in later phases
Seeding: lib/seed.py runs at startup, $setOnInsert only (never overwrites admin edits).

## API (all /api)
GET/PATCH /me, GET /me/export · GET/POST /dogs, PUT/DELETE /dogs/{id}, POST/GET /dogs/{id}/photo,
GET /dogs/{id}/skills, GET /dogs/{id}/overview · GET /config (public), GET /milestones, GET /skills, GET /skills/{slug}
Admin: GET /admin/members, GET /admin/members/{uid}/dogs, PATCH /admin/members/{uid}/role, PUT /admin/config/monthly-skill

## Frontend routes
/sign-in, /sign-up (Clerk), / Home, /skills, /skills/:slug, /rewards, /booking, /logged, /about, /dogs, /account, /account/security (Clerk UserProfile), /admin.
Mobile bottom nav (6 items) / desktop top nav. Active dog persisted in localStorage (whc.activeDog).

## Not yet built (by design, Phase 2+)
Stage completion & practice logs, unlock purchases, Stripe, membership codes, reward claims, bookings, assessments, admin content editing, reporting, service worker/offline, rate limiting, account deletion.
