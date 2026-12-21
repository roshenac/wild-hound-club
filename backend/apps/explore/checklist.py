"""The Trail-Ready Dog Starter Guide's packing list (pages 3, 4 and 6), copied verbatim from FastAPI's routers/guide.py."""
import re
from pathlib import Path

from models.guide import ChecklistGroup, ChecklistItem, ChecklistSection

GUIDE_PDF = Path(__file__).resolve().parents[2] / "assets" / "trail-ready-dog-starter-guide.pdf"

# Lists from the Trail-Ready Dog Starter Guide (pages 3, 4 and 6).
_RAW: list[tuple[str, str, list[tuple[str, list[str]]]]] = [
    ("dog", "Dog kit", [
        ("ID & Safety", ["ID tag with phone number", "GPS tracker (e.g. Tractive / Garmin)", "Collar light & whistle"]),
        ("Walking & Control", ["Collar + backup fixed-length lead", "Short lead, flexi lead & long line", "Harness or dog backpack",
                               "Head collar & traffic handle"]),
        ("Essentials", ["Poo bags (+ spare) or Doo-Kee", "Water bottle + collapsible bowl", "High-value treats / food", "Treat pouch"]),
        ("Health & Protection", ["Muzzle (if needed)", "Towel or drying coat", "Paw care (balm / booties)",
                                 "Mini first aid kit (tick tool, wipes)"]),
        ("Optional Extras", ["Barb wire cover", "Raincoat / cooling jacket", "Trekking belt"]),
    ]),
    ("human", "Human kit", [
        ("Navigation & Safety", ["Map / GPX + fully charged phone", "Power bank & cable", "Compass", "Head torch + spare batteries",
                                 "Whistle", "Penknife", "Emergency blanket / survival bag", "First aid kit (plasters, blister pads)"]),
        ("Clothing", ["Raincoat", "Waterproof trousers", "Warm gloves & windproof gloves", "Woolly hat & sun hat", "Buff",
                      "Sunglasses", "Waterproof + warm layer"]),
        ("Footwear", ["Sturdy footwear", "Gaiters (optional)"]),
        ("Food & Hydration", ["Water bottle", "Food, snacks & lunch"]),
        ("Extras", ["Cash / card & ID", "Sun protection (SPF)"]),
    ]),
    ("checks", "Pre-walk checks", [
        ("ID & Fit", ["Collar or harness secure and comfortable", "ID tag with up-to-date phone number",
                      "Lead, long line or backup lead ready"]),
        ("Health", ["Dog fit for the planned distance and terrain", "Nails trimmed, paws free of cuts or cracks",
                    "Any medication packed if needed"]),
        ("Weather & Daylight", ["Check forecast, temperature and wind", "Be aware of sunrise / sunset times",
                                "Adjust kit for heat, cold or wet conditions"]),
        ("Route & Parking", ["Map or GPX file loaded and tested", "Plan A and backup Plan B ready",
                             "Identify water points for you and your dog"]),
        ("Livestock & Wildlife", ["Lead on when required", "Avoid disturbing ground-nesting birds",
                                  "Watch for deer or other wildlife crossings"]),
        ("Communication & Safety", ["Share your route and ETA with someone", "Phone fully charged, power bank packed",
                                    "Emergency contact details accessible"]),
    ]),
]


def _slug(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")[:40]


SECTIONS = [
    ChecklistSection(key=key, title=title, groups=[
        ChecklistGroup(title=g, items=[ChecklistItem(id=f"{key}.{_slug(g)}.{_slug(i)}", label=i) for i in items]) for g, items in groups
    ])
    for key, title, groups in _RAW
]
VALID_IDS = {i.id for s in SECTIONS for g in s.groups for i in g.items}
