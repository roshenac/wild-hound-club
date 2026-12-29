"""Default catalogue data taken from the supplied mock-up (skills, levels, milestones, config, starter walks file).
lib/seed_pg.py inserts it into PostgreSQL only when missing (by key), so admin edits are never overwritten."""
from pathlib import Path


PLACEHOLDER = "PLACEHOLDER: content to be supplied by Wild Hound Club."

# Four formal levels + an optional Stretch Goal (never blocks completion or certificates).
# Points carried over from the mock-up's five stages (5/5/5/20, stretch 8).
STAGES = [
    (1, "Level 1 – Foundation", 5, False),
    (2, "Level 2 – Developing", 5, False),
    (3, "Level 3 – Advanced", 5, False),
    (4, "Level 4 – Mastery", 20, False),
    (5, "Stretch Goal", 8, True),
]
OLD_TITLES = ["Teaching Basics", "Building Reliability", "Real-World Practice", "Pass Criteria", "Stretch Goal"]

# (slug, name, description) — names and descriptions exactly as in the mock-up's Skills Overview.
SKILLS = [
    ("loose-lead-legends", "Loose-Lead Legends", "Confident loose-lead skills across trail conditions."),
    ("reliable-recalls", "Reliable Recalls", "First-cue recall around real-world distractions."),
    ("downstay-masters", "Downstay Masters", "Calm and steady down-stays in active environments."),
    ("close-and-behind", "Close & Behind", "Precise position control for narrow trail sections."),
    ("livestock-calm", "Livestock Calm", "Safe, calm behavior around visible livestock."),
    ("polite-passes-dogs", "Polite Passes: Dogs", "Neutral dog-to-dog passing at close distances."),
    ("polite-passes-people", "Polite Passes: People", "Calm passing behavior around all people types."),
    ("food-manners", "Food Manners", "Ignore dropped and visible food temptations."),
    ("settle-and-wait", "Settle & Wait", "Switch off and settle during trail breaks."),
    ("emergency-stop-check-in", "Emergency Stop / Check-In", "Rapid stop/check-in response at distance."),
    ("crate-or-car-calm", "Crate or Car Calm", "Calm loading and waiting in crate/car."),
    ("handling-and-vet-confidence", "Handling & Vet Confidence", "Confident handling for checks and care."),
    ("muzzle-training", "Muzzle Training", "Comfortable, stress-free muzzle wear."),
    ("trail-etiquette-pro", "Trail Etiquette Pro", "Reliable cue response and path manners."),
]

# (key, order, title, threshold or None, reward, kind) — from the mock-up's Milestone Rewards.
MILESTONES = [
    ("trail-dog-starter", 1, "Trail Dog Starter", 75, "Digital Badge + App Title", "rank"),
    ("trail-dog-rookie", 2, "Trail Dog Rookie", 150, "Digital Badge + Sticker", "rank"),
    ("trail-dog-explorer", 3, "Trail Dog Explorer", 300, "Digital Badge + Mug", "rank"),
    ("trail-dog-advanced", 4, "Trail Dog Advanced", 500, "Digital Badge + Wild Hound Club Dog Bandana", "rank"),
    ("trail-dog-pathfinder", 5, "Trail Dog Pathfinder", 700, "Digital Badge + Wild Hound Club Beanie + Certificate", "rank"),
    ("trail-dog-expert", 6, "Trail Dog Expert", 950, "Digital Badge + Wild Hound Club Hoodie + Certificate", "rank"),
    ("trail-dog-master", 7, "Trail Dog Master", 1250, "Digital Badge + £100 Training Voucher + Certificate", "rank"),
    ("membership-active", 8, "Membership Active", None, "Wild Hound Skills Book", "special"),
    ("attend-10-walks", 9, "Attend 10 Walks", None, "Digital Badge + Priority Booking Window", "special"),
    ("all-14-skills-passed", 10, "All 14 Skills Passed", None, "Digital Badge + Champion Rosette + Priority Booking Window", "special"),
]

CONFIG = {
    "key": "main",
    "membership_price_gbp": 15.0,
    "skill_unlock_price_gbp": 0.99,
    "walk_price_gbp": 10.0,
    "assessment_price_gbp": 40.0,
    "unlock_skill_points": 10,
    "membership_points": 20,
    "walk_booking_points": 12,
    "rewards_visible": False,
    "ad_banner_label": "advertisement",
    "reward_delivery_note": "Physical rewards are currently available to UK residents only. Non-UK members receive certificates as digital email versions.",
}


WALKS_FILE = Path(__file__).resolve().parents[3] / "assets" / "uk_walks.json"


LEVEL_FOCUS = {
    1: "Teaching basics: introduce the skill somewhere calm and easy, in short sessions that end on a win.",
    2: "Building reliability: make it dependable with a little more distance, duration or distraction.",
    3: "Real-world practice: use the skill on real walks and routes.",
    4: "Pass criteria: show this reliably, then submit it for a Wild Hound trainer to confirm.",
    5: "Optional extra challenge beyond Mastery. Never required to complete the skill or earn the certificate.",
}


def _sentences(text: str) -> list[str]:
    import re
    return [s.strip() for s in re.split(r"(?<=[.!?])\s+(?=[A-Z\"])", text) if s.strip()]
