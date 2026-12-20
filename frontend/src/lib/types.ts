// Hand-written mirrors of backend/models/core.py — keep in sync.

export type MembershipStatus = "none" | "active" | "past_due" | "cancelled" | "expired";

export interface Profile {
  user_id: string;
  email: string;
  first_name: string;
  last_name: string;
  phone: string;
  country: string;
  role: string;
  membership_status: MembershipStatus;
  membership_renews_at: string | null;
  created_at: string | null;
}

export interface ProfileUpdate {
  first_name: string;
  last_name: string;
  phone: string;
  country: string;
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
  monthly_skill_slug: string | null;
  reward_delivery_note: string;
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
  monthly_skill: SkillRef | null;
  activity: {
    assessments_booked: number;
    walks_booked: number;
    walks_attended: number;
    skills_passed: number;
  };
}

export interface MemberRow {
  user_id: string;
  email: string;
  first_name: string;
  last_name: string;
  role: string;
  membership_status: MembershipStatus;
  dog_count: number;
  created_at: string | null;
}

export interface MembersResponse {
  roles: string[];
  members: MemberRow[];
}
