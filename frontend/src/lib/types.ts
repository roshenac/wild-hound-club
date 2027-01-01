// Hand-written mirrors of backend/models/core.py — keep in sync.

export type MembershipStatus = "none" | "active" | "past_due" | "cancelled" | "expired";

export interface Profile {
  has_photo: boolean;
  user_id: string;
  email: string;
  first_name: string;
  last_name: string;
  phone: string;
  country: string;
  instagram_handle: string;
  role: string;
  membership_status: MembershipStatus;
  membership_provider: "none" | "stripe" | "apple" | "admin";
  membership_renews_at: string | null;
  created_at: string | null;
  deletion_requested_at: string | null;
  deletion_scheduled_for: string | null;
  membership_cancels_at_period_end: boolean;
}

export interface ProfileUpdate {
  first_name: string;
  last_name: string;
  phone: string;
  country: string;
  instagram_handle: string;
}

export interface DogIn {
  name: string;
  breed: string;
  date_of_birth: string | null;
}

export interface Dog {
  id: string;
  owner_id: string;
  name: string;
  breed: string;
  date_of_birth: string | null;
  has_photo: boolean;
  created_at: string;
}

export interface Stage {
  number: number;
  title: string;
  points: number;
  optional: boolean;
  objectives: string;
  instructions: string;
  exercises: string[];
  guidance: string;
}

export type SkillStatus = "locked" | "not_started" | "in_progress" | "passed";

export interface SkillCard {
  slug: string;
  order: number;
  name: string;
  description: string;
  requires_all_previous: boolean;
  status: SkillStatus;
  is_favourite: boolean;
}

export interface SkillDetail {
  slug: string;
  order: number;
  name: string;
  description: string;
  requires_all_previous: boolean;
  stages: Stage[];
}

export interface Milestone {
  key: string;
  order: number;
  title: string;
  threshold: number | null;
  reward: string;
  kind: "rank" | "special";
}

export interface AppConfig {
  membership_price_gbp: number;
  skill_unlock_price_gbp: number;
  walk_price_gbp: number;
  assessment_price_gbp: number;
  unlock_skill_points: number;
  membership_points: number;
  walk_booking_points: number;
  reward_delivery_note: string;
  shop_visible: boolean;
  adventures_visible: boolean;
  rewards_visible: boolean;
  ad_banner_enabled: boolean;
  ad_banner_label: "advertisement" | "recommendation";
  ad_banner_title: string;
  ad_banner_text: string;
  ad_banner_url: string;
}

export interface SkillRef {
  slug: string;
  name: string;
  description: string;
}

export interface Overview {
  dog_id: string;
  points: number;
  rank: { title: string | null; threshold: number };
  next_rank: { title: string; threshold: number; points_to_go: number } | null;
  progress_pct: number;
  skills_unlocked: number;
  skills_total: number;
  unlocked_skills: SkillRef[];
  activity: {
    assessments_booked: number;
    walks_booked: number;
    walks_attended: number;
    skills_passed: number;
  };
}

export interface MemberRow {
  access_state: "active" | "suspend_pending" | "suspended" | "cleanup";
  user_id: string;
  email: string;
  first_name: string;
  last_name: string;
  instagram_handle: string;
  role: string;
  membership_status: MembershipStatus;
  dog_count: number;
  created_at: string | null;
  deletion_scheduled_for: string | null;
}

export interface MembersResponse {
  roles: string[];
  members: MemberRow[];
}

// ---- Training Pods (backend/models/pods.py) ----
export type PodStatus = "open" | "active" | "completed" | "cancelled";
export type Outcome = "great" | "good" | "tough";

export interface PodIn {
  name: string;
  objective: string;
  category: string;
  skill_slug: string | null;
  start_date: string;
  duration_weeks: number;
  capacity: number;
  weekly_target_sessions: number;
}

export interface PodSummary {
  id: string;
  name: string;
  objective: string;
  category: string;
  skill_slug: string | null;
  start_date: string;
  end_date: string;
  duration_weeks: number;
  capacity: number;
  weekly_target_sessions: number;
  status: PodStatus;
  current_week: number;
  member_count: number;
  participation_pct: number;
  is_member: boolean;
  my_dog_id: string | null;
  my_completed: boolean;
  eligible_dog_ids: string[]; // your dogs with this pod's skill unlocked
}

export interface PodMemberView {
  user_id: string;
  first_name: string;
  is_me: boolean;
  dog: { id: string; name: string; breed: string; has_photo: boolean } | null;
  share_progress: boolean;
  progress_visible: boolean;
  checkins_done: number | null;
  sessions_logged: number | null;
  completed: boolean | null;
}

export interface CheckIn {
  id: string;
  week: number;
  sessions_done: number;
  confidence: number;
  note: string;
  created_at: string;
}

export interface PodDetail extends PodSummary {
  members: PodMemberView[];
  my_share_progress: boolean;
  my_checkins: CheckIn[];
  current_week_checked_in: boolean;
}

export interface CheckInIn {
  sessions_done: number;
  confidence: number;
  note: string;
}

export interface TrainingLogIn {
  date: string;
  duration_min: number;
  outcome: Outcome;
  location: string;
  notes: string;
  video_url: string;
}

export interface PracticeLogIn extends TrainingLogIn {
  dog_id: string;
  skill_slug: string | null;
  stage: number | null;
}

export interface TrainingLog extends TrainingLogIn {
  id: string;
  owner_id: string;
  owner_name: string;
  dog_id: string;
  dog_name: string;
  pod_id: string | null;
  skill_slug: string | null;
  stage: number | null;
  created_at: string;
}

// ---- Phase 2 progression (backend/routers/training.py) ----
export type StageStatus = "locked" | "available" | "in_progress" | "pending_approval" | "completed";

export interface StageState {
  number: number;
  accessible: boolean;
  status: StageStatus;
  checked: number[];
  checklist: string[];
  submission_method: "" | "in_person" | "video";
  video_url: string;
  feedback: string;
  completed_at: string | null;
}

export interface SkillProgress {
  skill: SkillDetail;
  unlocked: boolean;
  passed: boolean;
  stages: StageState[];
}

export interface Approval {
  id: string;
  dog_id: string;
  dog_name: string;
  owner_name: string;
  owner_email: string;
  skill_slug: string;
  skill_name: string;
  submitted_at: string | null;
  practice_logs: number;
  submission_method: "" | "in_person" | "video";
  video_url: string;
}

export interface StageEdit {
  number: number;
  points: number;
  objectives: string;
  instructions: string;
  exercises: string[];
  guidance: string;
}

export interface SkillEdit {
  name: string;
  description: string;
  stages: StageEdit[];
}

export interface PodMessage {
  id: string;
  pod_id: string;
  user_id: string;
  author_name: string;
  text: string;
  media_id: string | null;
  media_type: string | null;
  is_me: boolean;
  created_at: string;
}

export interface Report {
  id: string;
  kind: "pod_message" | "pack_message";
  target_id: string;
  pod_id: string;
  pod_name: string;
  reporter_id: string;
  reporter_email: string;
  reason: string;
  message_text: string;
  message_author: string;
  media_types: string[];
  status: "open" | "dismissed" | "removed";
  created_at: string;
}

export interface AppNotification {
  id: string;
  text: string;
  link: string;
  read: boolean;
  created_at: string;
}

export interface Achievement {
  id: string;
  key: string;
  badge: string;
  title: string;
  detail: string;
  dog_id: string;
  created_at: string;
}

// ---- Phase 3 rewards (backend/routers/rewards.py) ----
export type ClaimStatus = "requested" | "processing" | "dispatched" | "fulfilled" | "cancelled";

export interface Address {
  name: string;
  line1: string;
  line2: string;
  city: string;
  postcode: string;
}

export interface RewardState {
  key: string;
  order: number;
  title: string;
  threshold: number | null;
  reward: string;
  kind: string;
  physical: boolean;
  eligible: boolean;
  progress_note: string;
  claim_status: ClaimStatus | null;
  claimed_at: string | null;
}

export interface Claim {
  id: string;
  dog_id: string;
  dog_name: string;
  owner_id: string;
  owner_name: string;
  owner_email: string;
  milestone_key: string;
  title: string;
  reward: string;
  physical: boolean;
  address: Address | null;
  status: ClaimStatus;
  note: string;
  created_at: string;
  updated_at: string | null;
}

export interface LedgerRow {
  id: string;
  points: number;
  reason: string;
  created_at: string;
}

// ---------- Phase 6: content, files, reports (models/ops.py) ----------
export interface AboutSection {
  id: string;
  title: string;
  body: string;
  file_id: string | null;
  file_name: string;
  file_type: string;
}

export interface AboutContent {
  sections: AboutSection[];
  updated_at: string | null;
}

export interface AdminFile {
  id: string;
  name: string;
  content_type: string;
  size: number;
  url: string;
  created_at: string;
}

export interface CountRow {
  label: string;
  count: number;
}

export interface ReportSummary {
  generated_at: string;
  members: { total: number; new_30d: number; pending_deletion: number; by_status: CountRow[] };
  payments: {
    live: boolean;
    active_subscriptions: number;
    note: string;
    revenue_30d_gbp: number;
    revenue_total_gbp: number;
    paid_count: number;
    by_kind: CountRow[];
  };
  progress: {
    dogs: number;
    levels_completed: number;
    skills_passed: number;
    pending_approvals: number;
    logs_30d: number;
    minutes_30d: number;
    top_skills: CountRow[];
  };
  claims: { total: number; open: number; by_status: CountRow[] };
}

// ---------- Payments + shop (models/payments.py) ----------
export type CheckoutKind = "membership" | "skill_unlock" | "shop";
export type OrderStatus = "paid" | "processing" | "dispatched" | "fulfilled" | "cancelled" | "refunded";

export interface CartItem {
  product_id: string;
  quantity: number;
  size?: string | null;
}

// ---- sign-up switch + waiting list (backend/models/waitlist.py) ----
export interface SignupStatus {
  open: boolean;
}

export interface WaitlistIn {
  name: string;
  email: string;
  postcode: string;
  dogs: string;
  interests: string;
}

export interface WaitlistOut {
  ok: boolean;
  already: boolean;
}

export interface WaitlistEntry {
  id: string;
  name: string;
  email: string;
  postcode: string;
  dogs: string;
  interests: string;
  created_at: string;
  has_account: boolean;
}

export interface WaitlistArea {
  district: string;
  lat: number;
  lng: number;
  count: number;
  nearby: number;
  pack_ready: boolean;
  names: string[];
}

export interface WaitlistMap {
  areas: WaitlistArea[];
  unplaced: number;
  radius_km: number;
  min_pack: number;
}

export interface SignupAdmin {
  open: boolean;
  waitlist: WaitlistEntry[];
  registration_requests: RegistrationRequest[];
  closed_since: string | null;
}

export interface RegistrationRequest {
  id: string;
  first_name: string;
  last_name: string;
  email: string;
  status: "pending" | "approved" | "denied";
  created_at: string;
  reviewed_at: string | null;
  reviewed_by: string | null;
}

export interface StuckPayment {
  session_id: string;
  kind: string;
  description: string;
  amount_gbp: number;
  member_email: string;
  member_name: string;
  attempts: number;
  error: string;
  paid_at: string | null;
}

export interface CheckoutIn {
  kind: CheckoutKind;
  origin_url: string;
  dog_id?: string | null;
  skill_slug?: string | null;
  items?: CartItem[];
  terms_version: string;
  admin_free?: boolean;
}

export interface CheckoutOut {
  checkout_url: string;
  session_id: string;
}

export interface PaymentStatus {
  confirmation?: string | null;
  session_id: string;
  kind: string;
  status: string;
  payment_status: string;
  fulfilled: boolean; // what was bought has been handed over
}

export interface PortalOut {
  url: string;
}

export interface Pricing {
  membership_gbp: number;
  skill_unlock_gbp: number;
  delivery_gbp: number;
  payments_ready: boolean;
}

export interface Product {
  id: string;
  name: string;
  description: string;
  price_gbp: number;
  stock: number;
  active: boolean;
  image_file_id: string | null;
  sizes: Record<string, number>; // size -> stock; empty = one size
  members_only: boolean;
  requires_skill: string | null; // sew-on patch: buyable once one of your dogs passed this skill
  can_buy: boolean;
}

export interface ProductIn {
  name: string;
  description: string;
  price_gbp: number;
  stock: number;
  active: boolean;
  image_file_id: string | null;
  sizes: Record<string, number>;
  members_only: boolean;
  requires_skill: string | null;
}

export const SIZES = ["XS", "S", "M", "L", "XL", "XXL"] as const;

export interface OrderLine {
  product_id: string;
  size: string;
  name: string;
  quantity: number;
  unit_gbp: number;
}

export interface Order {
  id: string;
  user_id: string;
  customer_name: string;
  customer_email: string;
  lines: OrderLine[];
  subtotal_gbp: number;
  delivery_gbp: number;
  total_gbp: number;
  address: string;
  status: OrderStatus;
  note: string;
  stock_issue: boolean;
  created_at: string;
}

// ---------- Phase 5: walks + assessments (models/bookings.py) ----------
export type EventKind = "walk" | "assessment" | "workshop";
export type BookingStatus = "pending_payment" | "confirmed" | "cancelled";
export type AssessmentResult = "passed" | "not_yet";

export interface EventIn {
  kind: EventKind;
  title: string;
  description: string;
  location: string;
  lat: number | null;
  lng: number | null;
  start_at: string;
  duration_min: number;
  capacity: number;
  distance_km?: number | null;
  difficulty?: string;
  dog_suitability?: string;
  lead_requirements?: string;
  price_gbp?: number | null;
  skill_slug: string | null;
}

export interface WhcEvent extends EventIn {
  id: string;
  source: "official" | "community";
  skill_name: string;
  price_gbp: number;
  member_free: boolean;
  cancelled: boolean;
  spots_left: number;
  booked_dog_ids: string[];
  can_manage: boolean;
}

export interface BookOut {
  status: "confirmed" | "checkout";
  checkout_url: string | null;
  booking_id: string;
}

export interface Booking {
  id: string;
  kind: EventKind;
  event_id: string;
  event_title: string;
  start_at: string;
  location: string;
  dog_id: string;
  dog_name: string;
  owner_name: string;
  owner_email: string;
  status: BookingStatus;
  paid: boolean;
  amount_gbp: number;
  refunded: boolean;
  attended: boolean | null;
  result: AssessmentResult | null;
  event_cancelled: boolean;
  created_at: string;
}

export interface EventReportRow {
  id: string;
  event_id: string;
  event_title: string;
  reporter_id: string;
  reason: string;
  details: string;
  created_at: string;
}

export interface CancelOut {
  refunded: boolean;
  message: string;
}

// ---------- Community (models/community.py) ----------
export type Difficulty = "easy" | "moderate" | "challenging";
export type Availability = "weekday_mornings" | "weekday_evenings" | "weekends";
export type Interest = "hill_walks" | "woodland" | "beaches" | "mantrailing" | "training" | "social";
export type Temperament = "calm" | "some_reactivity" | "reactive";

export interface AdventureIn {
  title: string;
  area: string;
  terrain: string;
  difficulty: Difficulty;
  distance_km: number;
  duration_hours: number;
  dog_suitability: string;
  description: string;
  map_url: string;
  image_file_id: string | null;
  active: boolean;
  lat: number | null;
  lng: number | null;
  route: [number, number][];
}

export interface Adventure extends AdventureIn {
  seed_key?: string | null;
  id: string;
  created_at: string;
  is_favourite: boolean;
  rating_avg: number | null;
  rating_count: number;
}

// ---- walk reviews (backend/models/reviews.py) ----
export type ReviewStatus = "pending" | "approved" | "rejected";

export interface ReviewIn {
  rating: number;
  text: string;
  tip: string;
  dog_id: string | null;
}

export interface Review {
  id: string;
  adventure_id: string;
  author_name: string;
  dog_name: string;
  rating: number;
  text: string;
  tip: string;
  status: ReviewStatus;
  admin_note: string;
  mine: boolean;
  created_at: string;
}

export interface AdminReview extends Review {
  adventure_title: string;
  author_email: string;
}

export interface ReviewDecision {
  status: "approved" | "rejected";
  note: string;
}

export type WalkResponse = "in" | "maybe" | "out";

export interface PackWalkIn {
  title: string;
  start_at: string;
  meeting_point: string;
  adventure_id: string | null;
  note: string;
}

export interface PackWalk extends PackWalkIn {
  id: string;
  pack_id: string;
  adventure_title: string;
  adventure_lat: number | null;
  adventure_lng: number | null;
  created_by: string;
  created_by_name: string;
  is_mine: boolean;
  my_response: WalkResponse | null;
  replies: { user_id: string; first_name: string; response: WalkResponse }[];
  cancelled: boolean;
}

export interface PackProfile {
  opted_in: boolean;
  postcode: string;
  included_dog_ids: string[];
  availability: Availability[];
  interests: Interest[];
  temperament: Temperament;
  good_with_dogs: boolean;
  behaviour_notes: string;
  share_behaviour: boolean;
  bio: string;
  updated_at?: string | null;
}

export interface PackMember {
  user_id: string;
  first_name: string;
  area: string;
  bio: string;
  dogs: { name: string; breed: string }[];
  temperament: Temperament | null;
  behaviour_notes: string;
  is_me: boolean;
  waiting_since: string | null; // admin view: missed out on a pack since this month (matched first next run)
}

export interface Pack {
  id: string;
  name: string;
  month: string;
  status: "draft" | "approved" | "rejected" | "superseded";
  reasons: string[];
  members: PackMember[];
  created_at: string;
  meeting_point: MeetingPoint | null;
}

export interface MeetingPoint {
  kind: "adventure" | "area";
  name: string;
  lat: number;
  lng: number;
  adventure_id: string | null;
  max_km: number;
}

export interface RunOut {
  month: string;
  drafts: number;
  matched: number;
  unmatched: number;
}

export interface PackMessage {
  id: string;
  pack_id: string;
  user_id: string;
  author_name: string;
  text: string;
  is_me: boolean;
  created_at: string;
  photo_ids: string[];
  walk_title: string;
}

// ---------- Weather + places (routers/weather.py) ----------
export interface Weather {
  available: boolean;
  reason: string;
  place: string;
  summary: string;
  temp_c: number | null;
  feels_c: number | null;
  rain_chance: number | null;
  wind_kmh: number | null;
  tips: string[];
}

export interface Place {
  name: string;
  lat: number;
  lng: number;
}

// ---- Trail-Ready guide (models/guide.py) ----
export interface ChecklistItem { id: string; label: string }
export interface ChecklistGroup { title: string; items: ChecklistItem[] }
export interface ChecklistSection { key: string; title: string; groups: ChecklistGroup[] }
export interface PackingChecklist { sections: ChecklistSection[]; checked: string[] }
export interface ChecklistIn { checked: string[] }
export interface EmergencyPlan {
  vet_name: string;
  vet_phone: string;
  ice_name: string;
  ice_phone: string;
  route: string;
  parking: string;
  grid_ref: string;
  dog_notes: string;
  finish_time: string;
}
export interface EmergencyPlanOut extends EmergencyPlan { updated_at: string | null }
export interface MedicalCard {
  microchip: string;
  owner_phone: string;
  insurer: string;
  policy_no: string;
  allergies: string;
  medication: string;
  conditions: string;
}
export interface MedicalCardIn extends MedicalCard {
  vet_name?: string | null;
  vet_phone?: string | null;
}
export interface MedicalCardOut extends MedicalCard {
  dog_id: string;
  dog_name: string;
  breed: string;
  date_of_birth: string | null;
  vet_name: string;
  vet_phone: string;
}
