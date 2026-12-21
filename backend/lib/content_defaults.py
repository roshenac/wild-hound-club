"""About page defaults and admin-file upload rules (pure data, shared by FastAPI and Django)."""

MAX_FILE_BYTES = 20 * 1024 * 1024
FILE_TYPES = {"image/jpeg": "jpg", "image/png": "png", "image/webp": "webp", "application/pdf": "pdf"}

DEFAULT_SECTIONS = [
    {"id": "what", "title": "What Wild Hound Is", "body": "PLACEHOLDER — content to be supplied by Wild Hound Club."},
    {"id": "how", "title": "How It Works", "body": "PLACEHOLDER — content to be supplied by Wild Hound Club."},
    {"id": "progression", "title": "How Progression Works",
     "body": "Every skill has four formal levels: Level 1 – Foundation, Level 2 – Developing, Level 3 – Advanced and Level 4 – Mastery. "
             "You complete Levels 1–3 by ticking each checklist; Mastery is reviewed and approved by the Wild Hound team. "
             "Completing all four earns the Skill Master badge. Each skill also has an optional Stretch Goal for a special badge — it never blocks progression."},
    {"id": "points", "title": "Points",
     "body": "Unlock a skill: +10 pts. Buy membership: +20 pts. Book a walk: +12 pts. Plus level points as you progress."},
    {"id": "rewards", "title": "Rewards",
     "body": "Trail ranks start at Trail Dog Starter (75 pts) and run to Trail Dog Master (1250 pts), with digital badges, app titles, stickers and physical milestone rewards."},
    {"id": "packing", "title": "Free Trail Packing Guide", "body": "PLACEHOLDER — an admin can attach the downloadable guide here."},
    {"id": "contact", "title": "Contact", "body": "PLACEHOLDER — content to be supplied by Wild Hound Club."},
]
