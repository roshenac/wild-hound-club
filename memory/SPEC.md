# Wild Hound Club — SPEC (Phases 1–3, Training Pods and Phase 6 admin/launch built)

Dog-training progression PWA. Stack: Django 5.2 LTS + PostgreSQL (Django ORM, Django migrations) backend, Vite/React 19/TS frontend,
Emergent-managed Clerk sign-in (email + password, email verification, password reset), Emergent object storage (dog photos).
Mock-up reference: 5 PDFs (Progress Overview, Skills Overview, Points & Rewards, Booking Overview, Logged Skills).

## Roles
- `admin`, `member` (lib/auth.py). Role stored on `users` doc, read from DB every request.
- First admin: ADMIN_EMAIL=roshenac@mitchell.ch (granted on first sign-in when Clerk-verified).
- Members only reach their own dogs (404 otherwise); admins can read any dog; only owners edit photo/delete.

## Collections (historical Mongo names; the live schema is the PostgreSQL tables in backend/orm/)
- users {user_id(clerk), email, first_name, last_name, phone, country, role, env, membership_status(none|active|past_due|cancelled|expired), membership_renews_at, created_at}
- dogs {id, owner_id, name, breed, date_of_birth(YYYY-MM-DD), photo_path, created_at}
- files {id, owner_id, dog_id, storage_path, content_type, size, is_deleted}
- skills {slug, order, name, description, default_unlocked, requires_all_previous, active, stages[5]{number,title,points,objectives,instructions,exercises,guidance}} — 14 mock-up skills, stage text = PLACEHOLDER
- milestones {key, order, title, threshold|null, reward, kind(rank|special)} — 7 ranks 75..1250 + 3 special
- app_config {key:"main", prices (35 / 4.99 / 25 / 40 GBP), points (unlock 10, membership 20, walk 12), monthly_skill_slug, reward_delivery_note}
- skill_unlocks {dog_id, skill_slug, source} unique(dog_id, skill_slug)
- points_ledger {source_key UNIQUE, dog_id, points, reason, created_at} — idempotent awards
- walk_bookings / assessment_bookings / skill_passes — counted on overview, populated in later phases
Seeding: lib/seed_pg.py runs at startup (data constants in lib/seed.py), INSERT ... ON CONFLICT DO NOTHING (never overwrites admin edits).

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

## Phase 2 – Training (built)
- stage_progress {id, dog_id, owner_id, skill_slug, stage 1-5, checked[], status available|in_progress|pending_approval|completed, feedback, submitted_at, completed_at, approved_by}
- Rules: skill must be unlocked (default Loose-Lead Legends or skill_unlocks); Level n needs n-1 completed; Stretch (5) needs Level 4. Checklist = stage.exercises (fallback single item "I've worked through this level's objectives").
  Levels 1-3 + Stretch: member ticks all → complete → points via points_ledger source_key stage:<dog>:<slug>:<n> (once). Stretch → achievement stretch-star.
  Level 4: submit → pending_approval → admin /admin Approvals approve (points +20, skill_passes, achievement skill-master, notification) or send back with feedback.
- Admin manual unlock POST /api/admin/dogs/{dog}/unlocks (+unlock points once, source_key unlock:<dog>:<slug>) — member sheet in /admin Members. Paid unlocks come in Phase 4.
- Admin skill editor (/admin Training): name, description, per-level points/objectives/instructions/exercises/guidance.
- Practice logs: /api/training-logs GET (filters dog_id, skill_slug, from, to), POST, PUT /{id}, POST /bulk-delete (soft delete), POST/GET /{id}/media (photos/videos ≤50MB, max 6). UI /logged: filters, Group by Skill, Select Multiple + delete, edit, add. "Log practice" on each level.
## Phase 3 – Rewards (built)
- reward_claims {id, dog_id, owner_id, milestone_key unique per dog, title, reward, physical, address (UK), status requested|processing|dispatched|fulfilled|cancelled, note}
- Eligibility server-side: rank → points ≥ threshold; membership-active; attend-10-walks (walk_bookings attended); all-14-skills-passed. Digital-only rewards (Digital Badge / App Title) are fulfilled immediately; physical require address.
- GET /api/dogs/{id}/rewards, POST /api/dogs/{id}/rewards/{key}/claim, GET /api/dogs/{id}/points-history; admin GET/PATCH /api/admin/reward-claims, PUT /api/admin/milestones/{key}. /admin Rewards tab.
- Seed state: member's dog Luna has 78 pts, Loose-Lead Legends passed, Reliable Recalls L1-3 done, claimed Trail Dog Starter (fulfilled) + Trail Dog Rookie (dispatched, test claim).

## Pending user requests (next builds, in order)
Community (user answers: Explore = show adventures only, no booking until payments; admin sees only reported pack-chat messages): Find Your Pack + monthly matching, member profiles/privacy + pack chat, Explore listings, more Passport achievements → Phase 4 Stripe → Merch Shop → Phase 5 bookings.

## Not yet built (by design)
Unlock purchases, Stripe, membership codes, bookings, assessments, merch shop, community beyond Training Pods.

## Phase 6 – Admin and launch (built)
- About content: site_content {key:"about", sections[{id,title,body,file_id,file_name,file_type}]}; GET /api/content/about (public, defaults if unset), PUT /api/admin/content/about. "Install on Your Phone" section is fixed in the UI.
- Admin file library: admin_files {id,name,content_type,size,storage_path,is_deleted}; POST/GET /api/admin/files, DELETE (soft), GET /api/files/{id} (any signed-in member). JPG/PNG/WebP/PDF ≤20 MB. /admin "Content & files" tab.
- Reports: GET /api/admin/reports/summary (members, payments placeholder until Stripe, progress, claims), GET /api/admin/reports/{members|progress|claims}.csv (formula-injection guarded). /admin "Reports" tab; old pod-message reports tab renamed "Moderation".
- Rate limiting (lib/ratelimit.py, middleware in server.py): per IP (CF-Connecting-IP) 600 req/min all, 120 writes/min, 40 uploads/10 min → 429 + Retry-After. In-memory per worker.
- Account deletion: POST /api/me/delete-request {confirm:true} → deletion_scheduled_for = +30 days, leaves active pods; account hidden (lib/auth blocks everything except GET /me, POST /me/restore, GET /me/export → 403). POST /api/me/restore. lib/purge.py loop (every 6h) hard-deletes only that member's records + Clerk user after the date. Last remaining admin can't delete.
- PWA/offline: public/sw.js network-first cache for app shell + /api GETs (not Clerk, media, CSV, certificates); manifest with 192/512/maskable icons; install button on About (Android/Chrome). OFFLINE_BOOT (lib/offline.ts): opened offline by a previously signed-in user → app renders from cache without Clerk, reloads when online. Practice logs saved offline queue in localStorage (whc.pendingLogs) and sync automatically (OfflineSync banner in AppShell, "Waiting to sync" on /logged). Offline: no edits, no media upload. API cache + queue cleared on sign-out/session change.
- Security headers on /api (nosniff, X-Frame-Options DENY, Referrer-Policy, HSTS). CORS never sends credentials with a wildcard origin.

## Phase 4 – Payments + Merch Shop (built, Emergent-managed Stripe sandbox)
- backend/routers/payments.py: CATALOG lookup keys whc_membership_monthly (£35/mo subscription), whc_skill_unlock (£4.99); synced to Stripe on startup. Shop uses price_data from shop_products (server amounts), flat UK delivery (app_config.shop_delivery_pence, default 395), GB-only shipping.
- POST /api/payments/checkout {kind membership|skill_unlock|shop, dog_id, skill_slug, items, origin_url}; GET /api/payments/status/{session_id} (public); POST /api/payments/portal (Stripe billing portal: manage/cancel); GET /api/payments/pricing; POST /api/stripe/webhook (signed).
- payment_transactions {session_id unique, user_id, kind, amount_cents, status, payment_status, fulfilled}. Fulfil exactly once (payment_status guard + fulfilled flag):
  membership → users.membership_status active, stripe_customer_id/subscription_id, renews_at; every skill (except requires_all_previous Trail Etiquette Pro) unlocked for all dogs (source membership) + 20 pts once per dog ever. Dogs added while active also get it. Unlocks are KEPT when membership ends. Subscription webhooks map status → active/past_due/cancelled/expired.
  skill_unlock → skill_unlocks source purchase + unlock points once. Trail Etiquette Pro purchasable only after first 13 passed.
  shop → shop_orders {lines, address from Stripe, totals, status paid|processing|dispatched|fulfilled|cancelled, stock_issue}; stock decremented.
- Tax: membership/unlocks = Stripe-managed tax (falls back to calc-only), shop = Stripe calculates only (needs Stripe Tax enabled).
- Shop: /shop (basket in localStorage whc.cart), /shop/orders; admin /admin Shop tab (products CRUD w/ image from file library, stock, hide; orders status/notes; delivery fee). 3 placeholder products seeded.
- Frontend: /payment/success (polls status), /payment/cancel (public routes). Skills page Buy Membership / Unlock buttons; Account membership join/manage. Reports payments panel shows revenue (first payments; renewals are in Stripe Dashboard).

## Phase 5 – Walks & assessments (built)
- events {id, kind walk|assessment, title, description, location, start_at, duration_min, capacity (dogs), skill_slug (walks), cancelled}. Prices from app_config walk_price_gbp (25) / assessment_price_gbp (40).
- Bookings in walk_bookings / assessment_bookings {id, event_id, dog_id, owner_id, status pending_payment|confirmed|cancelled, paid, amount_pence, payment_intent, refunded, attended, result passed|not_yet}. Capacity = confirmed + checkout holds < 35 min old. One booking per dog per event.
- Walks are FREE for active members (confirmed instantly); otherwise Stripe checkout (kind walk/assessment, 30-min expiry; expired webhook releases the hold). Confirmation: walk → +12 pts (booking:<id>) and unlocks the walk's skill (+10 unlock pts once). Notifications sent.
- Member cancel: ≥48h before start → automatic full Stripe refund; <48h → cancelled, no refund. Walk points reversed with booking-cancel:<id> (-12); skill unlock kept. Admin cancel event → refunds every paid booking + notifies.
- Routes: GET /api/events, POST /api/events/{id}/book, GET /api/bookings, POST /api/bookings/{kind}/{id}/cancel; admin GET/POST/PUT /api/admin/events, POST /api/admin/events/{id}/cancel, GET /api/admin/events/{id}/bookings, PATCH /api/admin/bookings/{kind}/{id} (attended / result).
- UI: /booking (Explore → Walks & Assessments), admin tab "Walks & assessments" (create/edit/cancel, attendee sheet with Attended/Missed/Passed/Not yet).

## Community + reminders (built)
- Walk/assessment reminder emails: lib/reminders.py hourly loop (in-process) emails confirmed bookings for events starting in 20–30h, once (reminder_sent flag). Emergent managed email (emailer.py + email_guard.py, sender name "Wild Hound Club").
- Explore adventures: adventures {id,title,area,terrain,difficulty easy|moderate|challenging,distance_km,duration_hours,dog_suitability,description,map_url(https only),image_file_id,active,is_deleted}. GET /api/adventures; admin CRUD /api/admin/adventures. /explore page with search + difficulty filter.
- Find Your Pack: pack_profiles {user_id, opted_in, postcode, availability[], interests[], temperament calm|some_reactivity|reactive, good_with_dogs, behaviour_notes, share_behaviour, bio}. GET/PUT /api/pack/profile (opt-in needs postcode, availability, interests, a dog).
  Matching (routers/community.py run_matching): opted-in, not pending deletion, has dog; same postcode area letters, ≥1 shared availability + interest, dog safety (reactive only with calm+dog-friendly, never two reactive), no pairs from approved packs in last 90 days; greedy groups 2–5; leftovers unmatched. Drafts only (status draft); auto-run on the 1st (matching_loop, app_config.last_pack_run) or admin "Run matching now" (supersedes the month's drafts).
  Admin (/admin "Packs & adventures"): review drafts with reasons, remove members, approve (notifies + Pack Starter badge) / reject; history list.
  Members: GET /api/pack/mine (approved only); members see first name, district, dogs, bio; behaviour only if share_behaviour (admins always). Pack chat GET/POST /api/packs/{id}/messages (members only, 404 otherwise), report → reports kind pack_message → Moderation tab (admin sees only reported messages).
- Passport badges: hill-hound (first walk attended), trail-regular (3 walks), assessment-ace (passed), pack-starter (first approved pack).
- Pack walk planner: pack_walks {id, pack_id, title, start_at, meeting_point, adventure_id?, note, created_by, responses{user_id: in|maybe|out}, cancelled}. GET/POST /api/packs/{id}/walks, POST .../walks/{wid}/respond, POST .../walks/{wid}/cancel (creator only). Members only (404 otherwise); proposer auto "in"; other members notified. UI "Walk plans" in each pack card, can prefill from saved adventures.
- Adventure favourites: adventure_favourites {user_id, adventure_id} unique; PUT/DELETE /api/adventures/{id}/favourite; GET /api/adventures returns is_favourite. Explore heart button + "Saved" filter.
- Welcome email: lib/welcome.py sent once in the background on a member's first sign-in (welcome_sent claim flag, idempotency key whc-welcome-<uid>). Existing members are not emailed retroactively.
- Walk calendar export: GET /api/packs/{id}/walks/{wid}/calendar.ics (pack members only; 2h event + 2h-before alert). UI shows "Add to calendar" (.ics download → phone calendar) and a Google Calendar link once the member replied "I'm in".
- Pack walk photos: POST /api/packs/{id}/photos (multipart files ≤4 images JPG/PNG/WebP/HEIC ≤10 MB, text, optional walk_id) → pack_messages with photos[{id,path,content_type}] + walk_title; GET /api/packs/{id}/photos/{photo_id} members only. Chat camera button, preview, optional "which walk" picker (finished walks). Upload rate limit covers "/photos".
- Skill Master certificate: GET /api/dogs/{dog_id}/skills/{slug}/certificate (owner or admin; 403 until skill_passes exists) → PDF via lib/certificate.render_certificate(line=..., badge="SKILL MASTER"), owner name from the dog's owner. Buttons on the skill page passed banner and on Passport Skill Master entries.
- Pack draft editing: GET /api/admin/packs/available (opted-in, not in this month's draft/approved packs); POST /api/admin/packs/{id}/add/{user_id} adds (moves out of other drafts that month), max 5, refuses unsafe dog pairings (409), refuses members already in an approved pack. UI: "Add or move a member here…" select on each draft.
- Scent Explorer badge removed.
- Walk-day weather: GET /api/weather?at=&place=&lat=&lng= (members) → Open-Meteo (no key) hourly forecast ≤15 days ahead, geocodes free-text UK places (geo_cache), weather_cache 1h; returns summary, temp, feels, rain %, wind, packing tips. WeatherChip on hill walk/assessment cards and pack walks (uses linked adventure's pin if set).
- Adventure map: adventures have optional lat/lng (UK bounds); admin "Find from area" (GET /api/admin/geocode). Explore shows a Leaflet/OpenStreetMap map with pins (lazy-loaded), tapping a pin scrolls to the card.
- Certificate sharing: lib/shareCard.ts draws a 1080×1080 Skill Master PNG in the browser; navigator.share (phone share sheet) or download fallback. Buttons on the skill passed banner and Passport Skill Master entries.
- Temp images: products/adventures with no image_file_id show a keyword-matched AI placeholder from frontend/public/temp/*.jpg (shop-apparel|bandana|treats|generic, adv-hills|woodland|coast|rocky) with a "TEMP IMAGE" badge (ProductImage in pages/Shop.tsx; compact "TEMP" strip on admin thumbnails). Uploading a real image replaces it automatically.
- Brand logo: user-supplied logo (public assets, URLs in backend/lib/brand.py, overridable via BRAND_LOGO_192_URL/BRAND_LOGO_512_URL) served same-origin at GET /api/brand/logo-{192|512}.png (memory-cached). Used by BrandMark (header/auth), sign-in hero, favicon/apple-touch, PWA manifest icons, SW precache (whc-shell-v2), Skill Master share image and PDF certificates (fallback to drawn seal if fetch fails).
- Trail-Ready guide (members only = membership_status active|past_due, or admin): /explore/packing (Explore tab "Packing List"). Compressed PDF at backend/assets/trail-ready-dog-starter-guide.pdf → GET /api/guide/download (403 non-members). Tickable lists (dog kit, human kit, pre-walk checks; defined in routers/guide.py) → GET/PUT /api/guide/checklist, stored per user in packing_checklists {user_id, checked[]}; "Start a fresh walk" clears. Non-members see a locked card + Become a member checkout. Weather chip links to it; reminder emails link to it.
- Emails: welcome + walk reminder show the logo at top (lib/brand.email_logo_html).
- Launch screen: #splash in index.html (logo on forest green), removed by hideSplash() once Clerk loads (8s safety timeout).
- Shop fallback images are logo merch mock-ups (/temp/mock-tee|bandana|pouch.jpg) labelled "MOCK-UP".
- Walk kit reminder: each upcoming booking row (/booking) links to /explore/packing; within 36h it shows "Tick off your kit tonight".
- Printable sheet: "Print one-page sheet" on /explore/packing → #print-sheet portal (A4, 3 columns, ☑ ticked items + emergency plan); print CSS in index.css hides everything else.
- Emergency plan (members only): GET/PUT /api/guide/emergency-plan → emergency_plans {user_id, vet_name, vet_phone, ice_name, ice_phone, route, parking, grid_ref, dog_notes, updated_at}; phones validated ^[0-9+()\- ]*$ (422 otherwise). Card with tap-to-call, "use my location", 999 button; viewable offline via SW API cache. Purged with account.
- Confirmation emails (lib/mailers.py, logo header, best-effort): booking confirmed (free or paid, from confirm_booking; idempotency whc-booking-{id}; links packing list) and shop order (from payments.fulfil; whc-order-{id}).
- Club dog photos (owner's dog, public assets) in frontend/src/lib/photos.ts (CLUB_DOG): sign-in hero background, adventure "TEMP IMAGE" fallbacks (lake/river/forest/roots by keyword), packing locked card.
- Share walk plan: emergency plan has finish_time; card builds a message (route, parking, grid ref, back-by time) → Text (sms:), WhatsApp (wa.me, UK 0→44) or Web Share/copy. 999 is an info label only (deliberately NOT a tel: link, to avoid accidental calls).
- Weather-based kit: /explore/packing "Kit for the forecast" picks an upcoming confirmed booking (?booking=ID preselects, linked from booking rows), fetches /api/weather, maps rain/heat/cold/wind/fog/ice to checklist ids (weatherKit() in Packing.tsx) and pre-ticks the missing ones.
- Dog medical card (members): GET/PUT /api/guide/medical-card/{dog_id} (owner's dogs only) → medical_cards {dog_id,user_id,microchip,owner_phone,insurer,policy_no,allergies,medication,conditions}; vet pulled from emergency plan. Printable fold-over wallet card (#print-medical-card) via lib/print.ts printSheet(id) (.print-active print CSS). Deleted with the dog / account.
- Legal: public /legal/privacy|terms|cookies (pages/Legal.tsx, DRAFT wording with [Business legal name]/[contact email]/[address] placeholders). Footer links in AppShell + sign-in. Terms acceptance: confirmTerms() dialog (components/TermsDialog.tsx) before every checkout (startCheckout) and booking; requests carry terms_version; backend lib/terms.require_terms → 400 if not current TERMS_VERSION (2026-12-21, keep FE/BE in sync), records users.terms_version/terms_accepted_at.
- Security: CORS_ORIGINS locked to wildhound.com, www, emergent.host and preview; security headers middleware (nosniff, X-Frame-Options DENY, Referrer-Policy, Permissions-Policy, HSTS). APP_URL=https://wildhound.com (email links).
- Mobile section tabs use short labels (Walks / Packing) under sm.
- Explore map ↔ cards: clicking a card selects it, scrolls to the map, flies to its pin (zoom ≥13) and opens the popup; clicking a pin selects/highlights the card and scrolls to it. Selected pin is larger and red.
- Adventures: optional `route` [[lat,lng]…] (≤2000) uploaded as GPX in admin (lib/geo.parseGpx, thinned ≤1500, auto-fills pin + km). Map draws routes (dashed; selected = solid red), "Get directions" (Google Maps directions URL, opens phone maps app) in pin popup and on cards. "Near me" toggle uses browser geolocation → sorts cards nearest first with "X km away" and a blue you-are-here dot.
- Pack matching is location-first: profiles' postcodes geocoded via postcodes.io (full postcode, then district; cached in geo_cache "pc:…"); everyone in a pack must be within MATCH_RADIUS_KM=20 of each other (no coords → same district), plus shared availability + dog safety (required); interests are only a tie-breaker; each next member is the nearest fitting candidate. Reason line: "Everyone lives within N km of each other".
- Pack meeting point: Pack.meeting_point {kind adventure|area, name, lat, lng, adventure_id, max_km} = midpoint of members postcode points; nearest active adventure within MEET_ADVENTURE_KM=12 of it, else reverse-geocoded parish/ward + district via postcodes.io. Cached on pack (meeting_point_sig = member ids) and recalculated when members change. UI card on each pack with Directions and "Plan a walk here" (prefills the walk planner).
- Dog health in Manage dog: DogFormDialog "Health, vet & insurance" section → PUT /api/guide/medical-card/{dog_id} (any owner; accepts optional vet_name/vet_phone which upsert the owner's emergency plan). Medical card panel, emergency plan and dog dialog share data and invalidate each other's queries. Emergency plan + medical card GET/PUT are open to all owners; checklist/guide download stay members-only.
- Shop is a top-level nav section (tabs Shop / My orders); bottom nav has 6 items.
- Admin tabs: single horizontally scrollable row on mobile (main grid minmax(0,1fr) prevents page-wide overflow).
- Field errors: 422 responses highlight the matching input (aria-invalid via data-testid/id/name match, aliases in lib/api.ts) + friendly toast; :user-invalid inputs get a red ring.
- Saved adventures: orange heart pins + "Saved / Other" legend on the map.
- Skill levels: POST /api/dogs/{dog}/skills/{slug}/stages/{n}/undo undoes the latest completed level (removes its points-ledger entry, stretch badge) or withdraws a pending Mastery; approved Mastery → 409. Locked levels hide objectives/instructions/guidance/exercises.
- Dog breed: BreedInput type-ahead (components/BreedInput.tsx, list in lib/breeds.ts ~170 UK breeds + popular crosses); suggestions as you type, keyboard nav, and a "Use “…” (not listed)" option keeps any custom breed. Breed stays free text in the API (max 80).
- Dog photo upload: server sniffs bytes (jpg/png/webp/heic) and ignores filename; max 15 MB; client re-encodes to ≤1400px JPEG (accept image/*).
- Admin can DELETE /api/admin/pods/{id} (soft delete) for non-running pods (upcoming/cancelled/completed; running → 409). Graduates keep certificates.
- 30 starter UK walks: backend/assets/uk_walks.json (built by backend/scripts/build_walks.py from OSM foot routing) seeded once by seed_key in lib/seed.seed_walks. Cards have a GPX download (lib/geo.downloadGpx).
- Profile photo: POST/GET/DELETE /api/me/photo (users.photo_path; Profile.has_photo computed). MyAvatar component (header + Account "Profile photo" panel) falls back to initials. Photo responses (me + dogs) are Cache-Control private, no-cache so a changed photo is never served stale from the phone's cache.
- Milestone badges: static frontend/public/badges/{milestone key}.png (AI-generated patches), shown on Rewards list; locked = greyscale.

## Badge showcase, walk photos, walk reviews, admin shortcuts (built)
- Badge Showcase: components/BadgeShelf.tsx on each /dogs card — earned milestone rewards (eligible or claimed, artwork /badges/<key>.png) + Passport badges (BADGES exported from Passport.tsx, ×count) "N of 18 collected", See all → /rewards.
- Walk photos: Admin → Packs & adventures list shows thumbnail + "Add photo/Change" per walk (uploads compressed JPEG to /admin/files then PUTs adventure image_file_id); "X of N walks have a photo"; edit dialog has "Upload new photo" + preview. No new backend.
- Walk reviews: adventure_reviews {id, adventure_id, user_id, author_name, dog_name, rating 1-5, text ≤1500, tip ≤300, status pending|approved|rejected, admin_note} unique(adventure_id,user_id). Any signed-in member. routers/reviews.py:
  GET /api/adventures/{id}/reviews (approved + own), PUT /api/adventures/{id}/reviews/mine (upsert → pending again), DELETE .../mine,
  admin GET /api/admin/reviews?status=pending|approved|rejected|all, POST /api/admin/reviews/{id}/decision {status, note} (notifies author).
  Adventure out has rating_avg / rating_count (approved only). UI: Explore card stars/"Reviews" → ReviewsDialog (components/WalkReviews.tsx); Admin "Walk reviews" panel (Waiting / Live / Not published). Purged with account.
- Admin shortcuts (admins only, 403 otherwise): CheckoutIn.admin_free / BookIn.admin_free skip Stripe + terms; payments._admin_fulfil records a zero-amount payment_transactions row (session_id "admin-…", admin_free true) and runs fulfil() → normal /payment/success page shows "Admin shortcut — no payment was taken". Shop admin orders get note "Admin shortcut — no payment taken". POST /api/admin/shortcuts/end-membership switches off a membership without a Stripe subscription (409 if real subscription).
  Buttons (dashed gold, components/AdminShortcut.tsx): Skills (activate membership free, unlock free), Account (activate free / switch membership off), Shop basket (place order free), Walks & assessments cards (book free).
- Trail Critic badge: routers/reviews.award_trail_critic — on each approval, if the member has ≥3 approved reviews, achievement key trail-critic:<dog_id> (badge "trail-critic") for every dog they own, once; notification on first award. Kept if a review is later unpublished. Listed in Passport BADGES (so BadgeShelf shows "of 19").
- Explore "Top rated (n)" toggle: sorts by rating_avg desc, then rating_count, unrated last, distance as tie-break when Near me is on.

## Shop range v2 (built)
- New products seeded once by id (routers/shop.MERCH_V2, $setOnInsert — admin edits/deletes are never overwritten): whc-mug £14, whc-beanie £18, whc-hoodie £45 (sizes XS–XXL), whc-sticker £3, whc-journal £15 (Dog Training Journal), whc-skills-book £20 (members_only, printed/posted). Existing tee/bandana/pouch kept. Images: /temp/mock-*.jpg labelled "Mock-up" until a real photo is set.
- Product.sizes {size: stock} (empty = one size; stock = sum of sizes), Product.members_only. CartItem.size, OrderLine.size (line name "Hoodie (M)"). Checkout: size required/validated per size stock; members_only → 403 unless membership active (admin shortcut too). Fulfil decrements stock and sizes.<size>.
- UI: ProductCard size picker (sold-out sizes struck out), "Members only" badge + "Become a member to buy" link for non-members; basket lines per product+size. Admin product dialog: "Sold in sizes" with per-size stock, "Members only" checkbox.

## Skill badges, patches & Dec-21 batch (built)
- Skill badges: /badges/skill-<slug>.png (14, embroidered style). Earned = SkillCard.status "passed" (all four levels / Skill Master). Passport "Skill badges" grid (components/SkillBadges.tsx), BadgeShelf on /dogs (total = milestones + 14 + passport badges excl. generic skill-master), Skills cards show badge, SkillDetail passed banner shows it.
- Skill patches: shop products whc-patch-<slug> (£6, stock 50, seeded once) with requires_skill; Product.can_buy computed per member (any of their dogs passed the skill); checkout 403 otherwise. "Skill patches" section; image = badge art ("Patch design").
- Shop also: whc-suncap £20, whc-bottle £18. Search box, category chips (All/Clothing/For your dog/Drinkware & kit/Books & journals/Skill patches — regex on name), "In stock only".
- Training sessions: DELETE /api/training-logs/{id} (own only, soft delete) — trash button per row on /logged and on your own sessions in a pod.
- Packing list: weather suggestions are HIGHLIGHTED (gold row + "Forecast" tag), never auto-ticked; ticked items are no longer struck through.
- Skills page: favourites (PUT /api/skills/{slug}/favourite {favourite}, users.favourite_skills, per member) → order = favourites, then unlocked, then locked (progression order within). Passed skills: green card + green "✓ Passed" pill.
- Pods: tabs order Progress · Sessions · Check-in · Discussion. routers/pods.housekeeping_loop (hourly + startup): (1) pods whose start_date is today/yesterday with < 2 active members → cancelled (cancel_reason not_enough_members), members moved (status "moved") into the next upcoming pod for that skill (created if needed) + notified; (2) every active skill always has ≥1 upcoming pod with space (auto_created, next Monday ≥7 days out, 4 weeks, capacity 5, 3 sessions/week).
- Packs: unmatched members get users.pack_waiting_since (month) + one notification per month; next run sorts them first; cleared when their pack is approved. Admin "Waiting for a pack" list (PackMember.waiting_since on /api/admin/packs/available).
- Booking page: List / Calendar toggle (components/EventCalendar.tsx month grid, Mon-first, dots by kind, ring = you're booked, click day → event cards).
- Skill content: backend/assets/skill_content.json (from the owner's app-core.js SKILL_STAGE_CONTENT). lib/seed.fill_skill_content fills only PLACEHOLDER fields / empty exercises: objectives = level focus line, exercises = the guide's sentences (tickable checklist), instructions/guidance emptied (hidden in UI when empty). Admin edits never overwritten.
- Points rules from the guide: Log Training Session +2 (lib/progress.sync_log_points, source_key log:<dog>:<date>, once per dog per day; removed when that day's last session is deleted; one-off backfill flag app_config.log_points_backfilled). Trail Dog Master also needs all 14 skills unlocked + 5 walks attended (master_requirements; rank + reward eligibility).
- Pod access: GET /api/pods lists pods to join only when one of your dogs has the pod's skill unlocked (PodSummary.eligible_dog_ids); your own pods always show; pods without a skill are open to all dogs. POST /pods/{id}/join 403 if the chosen dog hasn't unlocked the skill. Join dialog lists only eligible dogs. Admin assigning and the 2-member auto-move are not restricted.
- Find Your Pack: opting in requires membership_status "active" (403 otherwise; opting out always allowed); matching candidates are active members only. Non-members see a "Pack matching is for members" panel instead of the profile form; existing pack chats stay visible.
- Membership perks: components/MembershipPerks.tsx (Find Your Pack highlighted gold card "Members only" + other perks; compact = pack card only) on Skills membership panel, My Account membership panel and the Find Your Pack members-only panel. Stripe membership checkout has custom_text.submit.message mentioning Find Your Pack.
- GET /api/me/export now returns 25 sections: profile, dogs, unlocks, points, medical cards, emergency plan, packing list, walk/assessment bookings, shop orders, payments, reward claims, training logs, stage progress, passes, achievements, pack profile/messages/walks, pod memberships/check-ins/messages, walk reviews, favourites, notifications.
- Payment safety: payments.mark_paid → _try_fulfil (claim with fulfil_claimed_until 5 min, fulfil_attempts, fulfil_error_message; fulfilled only set True after success). Retried by webhook redelivery, /payments/status poll (paid & !fulfilled), fulfilment_retry_loop (every 10 min, up to 12 attempts) and admin POST /api/admin/payments/{session_id}/retry. GET /api/admin/payments/stuck → Admin "Payments needing attention" panel. Shop fulfil is retry-safe (order per session once; stock_taken flag). PaymentStatus.fulfilled → success page shows "finishing setup" while pending.
- Refund sync (charge.refunded webhook → sync_refund, idempotent): full refund marks walk/assessment booking refunded and cancels it if still confirmed (frees the place) + notifies; shop order → status "refunded" + stock (and size stock) restored once (skipped if order had a stock issue); partial refunds only noted. Memberships/unlocks are not revoked.
- Bookings: routers/bookings.event_lock (booking_locks collection, 15 s TTL) serialises the duplicate-dog + capacity check and insert per event, across processes.
- Contact form: About & FAQ "Contact" section (id contact) renders components/ContactForm.tsx (name/email prefilled, topic, message 10–3000). POST /api/contact (signed-in, 5/hour per member) → emails CONTACT_EMAIL (backend/.env, wildhoundclub@hotmail.com) via emailer.send_email, subject "[Wild Hound contact] <topic> — <name>", HTML-escaped, sender email shown for reply; stored in contact_messages (purged with account). PLACEHOLDER body text is hidden.
- Contact form message hint: "Minimum 10 characters" / "N more characters needed" under the box (no bare red border).
- Sign-up switch + waiting list: app_config.signups_open (default open). GET /api/signup-status (public); PUT /api/admin/signups {open}; GET /api/admin/signups (state + waitlist with has_account); DELETE /api/admin/waitlist/{id} (soft). POST /api/waitlist (public, 10/hour per IP, upsert by email → already flag). lib/auth.current_member refuses to create a NEW member (403 detail "signups_closed") while closed unless the login is an admin; existing members unaffected. Frontend: /sign-up shows WaitlistForm when closed; /sign-in drops withSignUp + "Join the waiting list" link; App SignupGate shows SignupsClosedScreen (waitlist + sign out) for a fresh login (e.g. Google). Admin → Members tab "New sign-ups" panel: OPEN/CLOSED badge, Close/Open button (confirm), waiting list, Copy emails, Download CSV, remove. useMe no longer retries 4xx.
- Waitlist welcome email: new entries only (not updates) get "You're on the Wild Hound Club waiting list" (lib/mailers.send_waitlist_welcome, background, idempotency whc-waitlist-<id>, sets welcome_sent_at).
- Waitlist map: GET /api/admin/waitlist/map → areas by postcode district (postcodes.io via community.postcode_point, cached) with count, nearby (within 15 km) and pack_ready (≥ MIN_PACK 2); unplaced count. components/WaitlistMap.tsx in the Admin "New sign-ups" panel (gold = could form a pack), auto-fits to markers.

## Backend: Django (migration from FastAPI complete — history in memory/django_migration/PROGRESS.md)
- backend/server.py is the hosted ASGI entry (`uvicorn server:app`, Python 3.11): settings `config.settings.hosted`,
  runs `migrate --fake-initial` + idempotent seed at boot, then syncs the Stripe catalogue in the background.
- Code: backend/apps/{core,data,accounts,training,community,commerce,explore}; models in apps/data/models (the same
  48 tables, schema pinned by apps/data/tests/schema_snapshot.json). Static catalogue data in apps/data/catalogue/.
- Email `EMAIL_BACKEND=emergent` and storage `STORAGE_BACKEND=emergent` on the hosted app; Docker uses Resend/S3.
- Jobs: .emergent/crons.yml → POST /api/cron/<purge|reminders|payments|pods|matching> (bearer WEBHOOK_CRON_SECRET);
  Docker uses Celery beat (JOBS_RUNNER=celery).
- Django Admin: /api/django-admin/ on the hosted app (only /api reaches the backend), /django-admin/ locally; Clerk
  admins only.
- Tests: `cd backend && /root/.venv/bin/python -m pytest -c pytest-django.ini`. Rollback point: git tag
  `pre-fastapi-removal`. frontend/django-routes.json is now [] (all /api goes to :8001).

## Database (PostgreSQL — migration complete; history in memory/POSTGRES_MIGRATION_PLAN.md, hosting in /app/SELF_HOSTING.md)
- Stage 1 done: SQLAlchemy 2.0 async models in backend/orm/, Alembic in backend/alembic/, seed via `python seed.py`.
- Stage 2 done: members, sign-up gate, dogs and photos read/write Postgres via backend/lib/members.py.
- Stage 3 done: skills/milestones/settings (backend/lib/catalogue.py) and all training progress — levels, logs + media,
  points, passes, achievements, certificates, reward claims (backend/lib/progress.py) — are on Postgres.
- Stage 4 done: training pods (backend/lib/pods_repo.py) and Find Your Pack (backend/lib/packs_repo.py), chat
  moderation reports and the geo/weather caches are on Postgres.
- Stage 5a done: hill walks, assessment days and their bookings (backend/lib/bookings_repo.py) are on Postgres.
- Stage 5b done: Stripe payment records (backend/lib/payments_repo.py; shop cart snapshot in meta["lines"]), the shop
  (backend/lib/shop_repo.py: products + per-size stock rows, orders + order lines in pence; stock moves with
  UPDATE ... WHERE stock >= n), admin file library + About page (backend/lib/content_repo.py), and the notification
  bell (backend/lib/notifications.py).
- Stage 6 done: Explore adventures, favourites, walk reviews (backend/lib/explore_repo.py; review author/dog names are
  joined live), emergency plan, medical cards, packing checklist, contact messages and the waiting list + its per-IP
  rate limit (backend/lib/ops_repo.py), and the data export (routers/me.py) all read Postgres. Account purge relies on
  ON DELETE CASCADE from users/dogs (payments + shop orders kept with no member).
- Stage 7 done: MongoDB removed entirely (lib/db.py deleted, motor/pymongo uninstalled and out of requirements.txt;
  MONGO_URL/DB_NAME in backend/.env are unused leftovers). Settings documented in backend/.env.example; self-hosting
  guide in /app/SELF_HOSTING.md. The app boots and passes its tests with the preview's mongodb program stopped.
- (Historical: the FastAPI/SQLAlchemy/Alembic code referenced above was removed at the Django cut-over.)
