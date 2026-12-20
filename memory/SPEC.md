# Wild Hound Club — SPEC (Phase 1 + Training Pods built)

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

## Skill structure
Each skill: Level 1 – Foundation (+5), Level 2 – Developing (+5), Level 3 – Advanced (+5), Level 4 – Mastery (+20), Stretch Goal (+8, optional=True, never blocks completion). Skill Master = 4 formal levels.

## Navigation (round 2)
Bottom/top nav: Train (/, /skills, /logged) · Connect (/connect pods, /connect/pack placeholder) · Explore (/booking, /explore placeholder) · Progress (/rewards, /progress/passport) · About. Section sub-tabs rendered by AppShell.

## Training Pods
- pods {id, name, objective, category (6 fixed), skill_slug?, start_date, duration_weeks 1-12, capacity 3-5, weekly_target_sessions, cancelled}
  status derived from dates (open before start, active, completed after end; cancelled flag). Joinable while open or in week 1 and not full.
- pod_members {pod_id,user_id,dog_id,status active|left|removed,share_progress,completed_at}; one unfinished pod per dog.
- pod_checkins unique(pod,user,week) — week from server date. Checking in all weeks → completed_at + achievement "wild-hound-graduate" + notification.
- training_logs {owner_id,dog_id,pod_id?,date,duration_min,outcome great|good|tough,location,notes} — 10 logs for a dog → "consistency-club" achievement.
- pod_messages (text or media up to 50MB video/photo via object storage, served only to pod members), reports (members report messages; admin dismiss/remove).
- notifications (in-app bell). achievements {key unique, badge, title, detail, dog_id}.
- Visibility: non-members get 404 on pod detail/messages/sessions/media; members with share_progress=false have progress hidden from others (not admins). Pod co-members can see each other's dog photo.
- Graduation certificate: GET /api/pods/{id}/certificate (A4 landscape PDF via reportlab, lib/certificate.py) — only the member who completed the pod (403 if not completed, 404 if not in pod). Download buttons on pod header + Passport history.
- Admin (/admin tabs Members | Training Pods | Reports | Training): create/edit/cancel pods, add member+dog (notifies), remove member, moderate reports.

## Agreed spec for next build: Monthly pack matching
Auto-generate DRAFT packs on the 1st (opted-in active members only), match on location/radius/availability/interests/dog compatibility (dog safety first, never force unsuitable groups, 3-5 ideal, smaller OK), admin review/edit/approve/reject, manual run/re-run, notify only after approval, avoid repeat pairings using match history.

## Not yet built (by design)
Stage completion & practice logs, unlock purchases, Stripe, membership codes, reward claims, bookings, assessments, admin content editing, reporting, service worker/offline, rate limiting, account deletion.
