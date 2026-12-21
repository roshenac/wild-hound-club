# FastAPI endpoint inventory (generated from the running app's routes + OpenAPI schema)

Total: 164 endpoints. By access: signed-in 87, admin 58, public 16, member (paid) 3

Access: public = no sign-in; clerk token = valid Clerk session only; signed-in = provisioned member (any role);
member (paid) = active Wild Hound membership; admin = role admin. `*` = required query parameter.

| Module | Method | Path | Access | Body | Query | Response model | Status |
|---|---|---|---|---|---|---|---|
| admin | GET | `/api/admin/members` | admin |  |  | MembersResponse | 200 |
| admin | GET | `/api/admin/members/{user_id}/dogs` | admin |  |  | list[Dog] | 200 |
| admin | PATCH | `/api/admin/members/{user_id}/role` | admin | RoleIn |  | dict/untyped | 200 |
| bookings | PATCH | `/api/admin/bookings/{kind}/{booking_id}` | admin | AttendanceIn |  | Booking | 200 |
| bookings | GET | `/api/admin/events` | admin |  |  | list[Event] | 200 |
| bookings | POST | `/api/admin/events` | admin | EventIn |  | Event | 201 |
| bookings | PUT | `/api/admin/events/{event_id}` | admin | EventIn |  | Event | 200 |
| bookings | GET | `/api/admin/events/{event_id}/bookings` | admin |  |  | list[Booking] | 200 |
| bookings | POST | `/api/admin/events/{event_id}/cancel` | admin |  |  | CancelOut | 200 |
| bookings | GET | `/api/bookings` | signed-in |  |  | list[Booking] | 200 |
| bookings | POST | `/api/bookings/{kind}/{booking_id}/cancel` | signed-in |  |  | CancelOut | 200 |
| bookings | GET | `/api/events` | signed-in |  |  | list[Event] | 200 |
| bookings | POST | `/api/events/{event_id}/book` | signed-in | BookIn |  | BookOut | 200 |
| brand | GET | `/api/brand/logo-{size}.png` | public |  |  | file/stream | 200 |
| catalog | PUT | `/api/admin/config/monthly-skill` | admin | MonthlySkillIn |  | AppConfig | 200 |
| catalog | GET | `/api/config` | public |  |  | AppConfig | 200 |
| catalog | GET | `/api/milestones` | signed-in |  |  | list[Milestone] | 200 |
| catalog | GET | `/api/skills` | signed-in |  |  | list[SkillRef] | 200 |
| catalog | GET | `/api/skills/{slug}` | signed-in |  |  | SkillDetail | 200 |
| clerk_auth | DELETE | `/api/__clerk/{path:path}` | public |  |  | dict/untyped | 200 |
| clerk_auth | GET | `/api/__clerk/{path:path}` | public |  |  | dict/untyped | 200 |
| clerk_auth | PATCH | `/api/__clerk/{path:path}` | public |  |  | dict/untyped | 200 |
| clerk_auth | POST | `/api/__clerk/{path:path}` | public |  |  | dict/untyped | 200 |
| clerk_auth | PUT | `/api/__clerk/{path:path}` | public |  |  | dict/untyped | 200 |
| clerk_auth | GET | `/api/clerk/config` | public |  |  | dict/untyped | 200 |
| community | GET | `/api/admin/adventures` | admin |  |  | list[Adventure] | 200 |
| community | POST | `/api/admin/adventures` | admin | AdventureIn |  | Adventure | 201 |
| community | DELETE | `/api/admin/adventures/{adv_id}` | admin |  |  | (no body) | 204 |
| community | PUT | `/api/admin/adventures/{adv_id}` | admin | AdventureIn |  | Adventure | 200 |
| community | GET | `/api/admin/packs` | admin |  |  | list[Pack] | 200 |
| community | GET | `/api/admin/packs/available` | admin |  |  | list[PackMember] | 200 |
| community | POST | `/api/admin/packs/run` | admin |  |  | RunOut | 200 |
| community | POST | `/api/admin/packs/{pack_id}/add/{user_id}` | admin |  |  | Pack | 200 |
| community | POST | `/api/admin/packs/{pack_id}/remove/{user_id}` | admin |  |  | Pack | 200 |
| community | POST | `/api/admin/packs/{pack_id}/{decision}` | admin |  |  | Pack | 200 |
| community | GET | `/api/adventures` | signed-in |  |  | list[Adventure] | 200 |
| community | DELETE | `/api/adventures/{adv_id}/favourite` | signed-in |  |  | (no body) | 204 |
| community | PUT | `/api/adventures/{adv_id}/favourite` | signed-in |  |  | (no body) | 204 |
| community | GET | `/api/pack/mine` | signed-in |  |  | list[Pack] | 200 |
| community | GET | `/api/pack/profile` | signed-in |  |  | PackProfile | 200 |
| community | PUT | `/api/pack/profile` | signed-in | PackProfileIn |  | PackProfile | 200 |
| community | GET | `/api/packs/{pack_id}/messages` | signed-in |  |  | list[PackMessage] | 200 |
| community | POST | `/api/packs/{pack_id}/messages` | signed-in | PackMessageIn |  | PackMessage | 201 |
| community | POST | `/api/packs/{pack_id}/messages/{message_id}/report` | signed-in | ReportIn |  | dict/untyped | 201 |
| community | POST | `/api/packs/{pack_id}/photos` | signed-in | multipart file, str, str |  | PackMessage | 201 |
| community | GET | `/api/packs/{pack_id}/photos/{photo_id}` | signed-in |  |  | file/stream | 200 |
| community | GET | `/api/packs/{pack_id}/walks` | signed-in |  |  | list[PackWalk] | 200 |
| community | POST | `/api/packs/{pack_id}/walks` | signed-in | PackWalkIn |  | PackWalk | 201 |
| community | GET | `/api/packs/{pack_id}/walks/{walk_id}/calendar.ics` | signed-in |  |  | file/stream | 200 |
| community | POST | `/api/packs/{pack_id}/walks/{walk_id}/cancel` | signed-in |  |  | (no body) | 204 |
| community | POST | `/api/packs/{pack_id}/walks/{walk_id}/respond` | signed-in | RespondIn |  | PackWalk | 200 |
| contact | POST | `/api/contact` | signed-in | ContactIn |  | ContactOut | 200 |
| content | PUT | `/api/admin/content/about` | admin | AboutIn |  | AboutContent | 200 |
| content | GET | `/api/admin/files` | admin |  |  | list[AdminFile] | 200 |
| content | POST | `/api/admin/files` | admin | multipart file |  | AdminFile | 201 |
| content | DELETE | `/api/admin/files/{file_id}` | admin |  |  | (no body) | 204 |
| content | GET | `/api/content/about` | public |  |  | AboutContent | 200 |
| content | GET | `/api/files/{file_id}` | signed-in |  |  | file/stream | 200 |
| dogs | GET | `/api/dogs` | signed-in |  |  | list[Dog] | 200 |
| dogs | POST | `/api/dogs` | signed-in | DogIn |  | Dog | 201 |
| dogs | DELETE | `/api/dogs/{dog_id}` | signed-in |  |  | (no body) | 204 |
| dogs | PUT | `/api/dogs/{dog_id}` | signed-in | DogIn |  | Dog | 200 |
| dogs | GET | `/api/dogs/{dog_id}/achievements` | signed-in |  |  | dict/untyped | 200 |
| dogs | GET | `/api/dogs/{dog_id}/overview` | signed-in |  |  | Overview | 200 |
| dogs | GET | `/api/dogs/{dog_id}/photo` | signed-in |  |  | file/stream | 200 |
| dogs | POST | `/api/dogs/{dog_id}/photo` | signed-in | multipart file |  | Dog | 200 |
| dogs | GET | `/api/dogs/{dog_id}/skills` | signed-in |  |  | list[SkillCard] | 200 |
| guide | GET | `/api/guide/checklist` | member (paid) |  |  | PackingChecklist | 200 |
| guide | PUT | `/api/guide/checklist` | member (paid) | ChecklistIn |  | PackingChecklist | 200 |
| guide | GET | `/api/guide/download` | member (paid) |  |  | file/stream | 200 |
| guide | GET | `/api/guide/emergency-plan` | signed-in |  |  | EmergencyPlanOut | 200 |
| guide | PUT | `/api/guide/emergency-plan` | signed-in | EmergencyPlan |  | EmergencyPlanOut | 200 |
| guide | GET | `/api/guide/medical-card/{dog_id}` | signed-in |  |  | MedicalCardOut | 200 |
| guide | PUT | `/api/guide/medical-card/{dog_id}` | signed-in | MedicalCardIn |  | MedicalCardOut | 200 |
| me | GET | `/api/me` | signed-in |  |  | Profile | 200 |
| me | PATCH | `/api/me` | signed-in | ProfileUpdate |  | Profile | 200 |
| me | POST | `/api/me/delete-request` | signed-in | DeletionIn |  | Profile | 200 |
| me | GET | `/api/me/export` | signed-in |  |  | dict/untyped | 200 |
| me | DELETE | `/api/me/photo` | signed-in |  |  | Profile | 200 |
| me | GET | `/api/me/photo` | signed-in |  |  | file/stream | 200 |
| me | POST | `/api/me/photo` | signed-in | multipart file |  | Profile | 200 |
| me | POST | `/api/me/restore` | signed-in |  |  | Profile | 200 |
| payments | GET | `/api/admin/payments/stuck` | admin |  |  | list[StuckPayment] | 200 |
| payments | POST | `/api/admin/payments/{session_id}/retry` | admin |  |  | PaymentStatus | 200 |
| payments | POST | `/api/admin/shortcuts/end-membership` | signed-in |  |  | (no body) | 204 |
| payments | POST | `/api/payments/checkout` | signed-in | CheckoutIn |  | CheckoutOut | 200 |
| payments | POST | `/api/payments/portal` | signed-in | PortalIn |  | PortalOut | 200 |
| payments | GET | `/api/payments/pricing` | public |  |  | Pricing | 200 |
| payments | GET | `/api/payments/status/{session_id}` | public |  |  | PaymentStatus | 200 |
| payments | POST | `/api/stripe/webhook` | public |  |  | dict/untyped | 200 |
| pods | GET | `/api/admin/pods` | admin |  |  | list[PodDetail] | 200 |
| pods | POST | `/api/admin/pods` | admin | PodIn |  | PodSummary | 201 |
| pods | DELETE | `/api/admin/pods/{pod_id}` | admin |  |  | (no body) | 204 |
| pods | PUT | `/api/admin/pods/{pod_id}` | admin | PodIn |  | PodSummary | 200 |
| pods | POST | `/api/admin/pods/{pod_id}/cancel` | admin |  |  | (no body) | 204 |
| pods | POST | `/api/admin/pods/{pod_id}/members` | admin | AssignIn |  | dict/untyped | 201 |
| pods | DELETE | `/api/admin/pods/{pod_id}/members/{user_id}` | admin |  |  | (no body) | 204 |
| pods | GET | `/api/admin/reports` | admin |  |  | list[Report] | 200 |
| pods | POST | `/api/admin/reports/{report_id}/resolve` | admin | ResolveIn |  | (no body) | 204 |
| pods | GET | `/api/notifications` | signed-in |  |  | list[Notification] | 200 |
| pods | POST | `/api/notifications/read-all` | signed-in |  |  | (no body) | 204 |
| pods | GET | `/api/pods` | signed-in |  |  | list[PodSummary] | 200 |
| pods | GET | `/api/pods/categories` | public |  |  | dict/untyped | 200 |
| pods | GET | `/api/pods/{pod_id}` | signed-in |  |  | PodDetail | 200 |
| pods | GET | `/api/pods/{pod_id}/certificate` | signed-in |  |  | file/stream | 200 |
| pods | POST | `/api/pods/{pod_id}/checkins` | signed-in | CheckInIn |  | CheckIn | 201 |
| pods | POST | `/api/pods/{pod_id}/join` | signed-in | JoinIn |  | PodSummary | 200 |
| pods | POST | `/api/pods/{pod_id}/leave` | signed-in |  |  | (no body) | 204 |
| pods | PATCH | `/api/pods/{pod_id}/me` | signed-in | ShareIn |  | (no body) | 204 |
| pods | GET | `/api/pods/{pod_id}/media/{file_id}` | signed-in |  |  | file/stream | 200 |
| pods | GET | `/api/pods/{pod_id}/messages` | signed-in |  |  | list[PodMessage] | 200 |
| pods | POST | `/api/pods/{pod_id}/messages` | signed-in | MessageIn |  | PodMessage | 201 |
| pods | POST | `/api/pods/{pod_id}/messages/media` | signed-in | multipart file, str |  | PodMessage | 201 |
| pods | POST | `/api/pods/{pod_id}/messages/{message_id}/report` | signed-in | ReportIn |  | dict/untyped | 201 |
| pods | GET | `/api/pods/{pod_id}/sessions` | signed-in |  |  | list[TrainingLog] | 200 |
| pods | POST | `/api/pods/{pod_id}/sessions` | signed-in | TrainingLogIn |  | TrainingLog | 201 |
| reports | GET | `/api/admin/reports/summary` | admin |  |  | ReportSummary | 200 |
| reports | GET | `/api/admin/reports/{kind}.csv` | admin |  |  | dict/untyped | 200 |
| reviews | GET | `/api/admin/reviews` | admin |  | status | list[AdminReview] | 200 |
| reviews | POST | `/api/admin/reviews/{review_id}/decision` | admin | ReviewDecision |  | Review | 200 |
| reviews | GET | `/api/adventures/{adv_id}/reviews` | signed-in |  |  | list[Review] | 200 |
| reviews | DELETE | `/api/adventures/{adv_id}/reviews/mine` | signed-in |  |  | (no body) | 204 |
| reviews | PUT | `/api/adventures/{adv_id}/reviews/mine` | signed-in | ReviewIn |  | Review | 200 |
| rewards | PUT | `/api/admin/milestones/{key}` | admin | MilestoneEdit |  | (no body) | 204 |
| rewards | GET | `/api/admin/reward-claims` | admin |  |  | list[Claim] | 200 |
| rewards | PATCH | `/api/admin/reward-claims/{claim_id}` | admin | ClaimUpdate |  | (no body) | 204 |
| rewards | GET | `/api/dogs/{dog_id}/points-history` | signed-in |  |  | list[LedgerRow] | 200 |
| rewards | GET | `/api/dogs/{dog_id}/rewards` | signed-in |  |  | list[RewardState] | 200 |
| rewards | POST | `/api/dogs/{dog_id}/rewards/{key}/claim` | signed-in | ClaimIn |  | RewardState | 200 |
| server | GET | `/api/` | public |  |  | dict/untyped | 200 |
| shop | PUT | `/api/admin/shop/delivery` | admin | DeliveryIn |  | (no body) | 204 |
| shop | GET | `/api/admin/shop/orders` | admin |  |  | list[Order] | 200 |
| shop | PATCH | `/api/admin/shop/orders/{order_id}` | admin | OrderUpdate |  | (no body) | 204 |
| shop | GET | `/api/admin/shop/products` | admin |  |  | list[Product] | 200 |
| shop | POST | `/api/admin/shop/products` | admin | ProductIn |  | Product | 201 |
| shop | DELETE | `/api/admin/shop/products/{product_id}` | admin |  |  | (no body) | 204 |
| shop | PUT | `/api/admin/shop/products/{product_id}` | admin | ProductIn |  | Product | 200 |
| shop | GET | `/api/shop/orders` | signed-in |  |  | list[Order] | 200 |
| shop | GET | `/api/shop/products` | signed-in |  |  | list[Product] | 200 |
| training | GET | `/api/admin/approvals` | admin |  |  | list[Approval] | 200 |
| training | POST | `/api/admin/approvals/{approval_id}` | admin | DecisionIn |  | (no body) | 204 |
| training | POST | `/api/admin/dogs/{dog_id}/unlocks` | admin | UnlockIn |  | dict/untyped | 201 |
| training | PUT | `/api/admin/skills/{slug}` | admin | SkillEdit |  | SkillDetail | 200 |
| training | GET | `/api/dogs/{dog_id}/skills/{slug}/certificate` | signed-in |  |  | file/stream | 200 |
| training | GET | `/api/dogs/{dog_id}/skills/{slug}/progress` | signed-in |  |  | SkillProgress | 200 |
| training | PUT | `/api/dogs/{dog_id}/skills/{slug}/stages/{n}/checks` | signed-in | ChecksIn |  | SkillProgress | 200 |
| training | POST | `/api/dogs/{dog_id}/skills/{slug}/stages/{n}/complete` | signed-in |  |  | SkillProgress | 200 |
| training | POST | `/api/dogs/{dog_id}/skills/{slug}/stages/{n}/undo` | signed-in |  |  | SkillProgress | 200 |
| training | PUT | `/api/skills/{slug}/favourite` | signed-in | FavouriteIn |  | (no body) | 204 |
| training | GET | `/api/training-logs` | signed-in |  | dog_id, skill_slug, date_from, date_to | list[TrainingLog] | 200 |
| training | POST | `/api/training-logs` | signed-in | PracticeLogIn |  | TrainingLog | 201 |
| training | POST | `/api/training-logs/bulk-delete` | signed-in | BulkIds |  | (no body) | 204 |
| training | DELETE | `/api/training-logs/{log_id}` | signed-in |  |  | (no body) | 204 |
| training | PUT | `/api/training-logs/{log_id}` | signed-in | PracticeLogIn |  | TrainingLog | 200 |
| training | POST | `/api/training-logs/{log_id}/media` | signed-in | multipart file |  | TrainingLog | 200 |
| training | GET | `/api/training-logs/{log_id}/media/{file_id}` | signed-in |  |  | file/stream | 200 |
| waitlist | GET | `/api/admin/signups` | admin |  |  | SignupAdmin | 200 |
| waitlist | PUT | `/api/admin/signups` | admin | SignupStatus |  | SignupStatus | 200 |
| waitlist | GET | `/api/admin/waitlist/map` | admin |  |  | WaitlistMap | 200 |
| waitlist | DELETE | `/api/admin/waitlist/{entry_id}` | admin |  |  | (no body) | 204 |
| waitlist | GET | `/api/signup-status` | public |  |  | SignupStatus | 200 |
| waitlist | POST | `/api/waitlist` | public | WaitlistIn |  | WaitlistOut | 200 |
| weather | GET | `/api/admin/geocode` | admin |  | q* | Optional[Place] | 200 |
| weather | GET | `/api/weather` | signed-in |  | at*, place, lat, lng | Weather | 200 |
