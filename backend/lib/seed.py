"""Default catalogue taken from the supplied mock-up. Inserted only when missing (by key),
so admin edits are never overwritten. Stage content is an editable placeholder until supplied."""

import json
import uuid
from datetime import datetime, timezone
from pathlib import Path

from lib.db import db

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
    "membership_price_gbp": 35.0,
    "skill_unlock_price_gbp": 4.99,
    "walk_price_gbp": 25.0,
    "assessment_price_gbp": 40.0,
    "unlock_skill_points": 10,
    "membership_points": 20,
    "walk_booking_points": 12,
    "monthly_skill_slug": "emergency-stop-check-in",
    "reward_delivery_note": "Physical rewards are currently available to UK residents only. Non-UK members receive certificates as digital email versions.",
}


WALKS_FILE = Path(__file__).resolve().parent.parent / "assets" / "uk_walks.json"


async def seed_walks() -> None:
    """30 starter UK dog walks with real footpath routes (built by scripts/build_walks.py). Inserted once each,
    keyed by seed_key — so walks an admin edits or deletes are never re-added or overwritten."""
    if not WALKS_FILE.exists():
        return
    now = datetime.now(timezone.utc)
    for w in json.loads(WALKS_FILE.read_text()):
        await db.adventures.update_one({"seed_key": w["seed_key"]}, {"$setOnInsert": {
            **w, "id": str(uuid.uuid4()), "image_file_id": None, "active": True, "created_at": now}}, upsert=True)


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


async def fill_skill_content() -> None:
    """Fill stage content from the Wild Hound skill guide (assets/skill_content.json). Only fields still holding the
    placeholder (or an empty exercise list) are filled, so anything an admin has written is never overwritten."""
    content = json.loads((Path(__file__).parent.parent / "assets" / "skill_content.json").read_text())
    async for sk in db.skills.find({"slug": {"$in": list(content)}}, {"_id": 0, "slug": 1, "stages": 1}):
        c, changed = content[sk["slug"]], False
        for st in sk["stages"]:
            n = st["number"]
            text = c["stretch"] if n == 5 else c["levels"].get(str(n), "")
            if not text:
                continue
            for field, value in {"objectives": LEVEL_FOCUS.get(n, ""), "instructions": "", "guidance": ""}.items():
                if st.get(field, "") == PLACEHOLDER:
                    st[field], changed = value, True
            if not [e for e in st.get("exercises", []) if e.strip()]:
                st["exercises"], changed = _sentences(text), True
        if changed:
            await db.skills.update_one({"slug": sk["slug"]}, {"$set": {"stages": sk["stages"]}})


async def seed_defaults() -> None:
    now = datetime.now(timezone.utc)
    await seed_walks()
    for order, (slug, name, desc) in enumerate(SKILLS, start=1):
        await db.skills.update_one({"slug": slug}, {"$setOnInsert": {
            "slug": slug, "order": order, "name": name, "description": desc,
            "default_unlocked": slug == "loose-lead-legends",
            "requires_all_previous": slug == "trail-etiquette-pro",
            "active": True,
            "stages": [{"number": n, "title": t, "points": p, "optional": o, "objectives": PLACEHOLDER,
                        "instructions": PLACEHOLDER, "exercises": [], "guidance": PLACEHOLDER}
                       for n, t, p, o in STAGES],
            "created_at": now,
        }}, upsert=True)
    # one-off migration: skills still on the original stage names move to the level structure
    async for sk in db.skills.find({"stages.title": "Teaching Basics"}, {"_id": 0, "slug": 1, "stages": 1}):
        stages = sk["stages"]
        if [st["title"] for st in stages] == OLD_TITLES:
            for st, (n, t, p, o) in zip(stages, STAGES):
                st.update({"title": t, "optional": o})
            await db.skills.update_one({"slug": sk["slug"]}, {"$set": {"stages": stages}})
    await fill_skill_content()
    from lib.progress import backfill_log_points
    await backfill_log_points()
    for key, order, title, threshold, reward, kind in MILESTONES:
        await db.milestones.update_one({"key": key}, {"$setOnInsert": {
            "key": key, "order": order, "title": title, "threshold": threshold,
            "reward": reward, "kind": kind, "active": True, "created_at": now,
        }}, upsert=True)
    await db.app_config.update_one({"key": "main"}, {"$setOnInsert": CONFIG}, upsert=True)
