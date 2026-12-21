"""Members-only Trail-Ready Dog Starter Guide: PDF download and a per-member tickable packing list."""

import re
from datetime import datetime, timezone
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import FileResponse

from lib.auth import current_member
from lib import members
from lib.db import db
from models.guide import ChecklistGroup, ChecklistIn, ChecklistItem, ChecklistSection, EmergencyPlan, EmergencyPlanOut, MedicalCard, MedicalCardIn, MedicalCardOut, PackingChecklist

router = APIRouter(prefix="/guide", tags=["guide"])

GUIDE_PDF = Path(__file__).resolve().parent.parent / "assets" / "trail-ready-dog-starter-guide.pdf"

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


def is_member(me: dict) -> bool:
    return me.get("membership_status") in ("active", "past_due") or me.get("role") == "admin"


async def require_guide_member(me: dict = Depends(current_member)) -> dict:
    if not is_member(me):
        raise HTTPException(403, "The Trail-Ready guide and packing list are for Wild Hound Club members")
    return me


@router.get("/checklist", response_model=PackingChecklist)
async def get_checklist(me: dict = Depends(require_guide_member)):
    doc = await db.packing_checklists.find_one({"user_id": me["user_id"]}, {"_id": 0}) or {}
    return PackingChecklist(sections=SECTIONS, checked=[i for i in doc.get("checked", []) if i in VALID_IDS])


@router.put("/checklist", response_model=PackingChecklist)
async def save_checklist(body: ChecklistIn, me: dict = Depends(require_guide_member)):
    checked = sorted({i for i in body.checked if i in VALID_IDS})
    await db.packing_checklists.update_one(
        {"user_id": me["user_id"]},
        {"$set": {"checked": checked, "updated_at": datetime.now(timezone.utc)}, "$setOnInsert": {"user_id": me["user_id"]}},
        upsert=True,
    )
    return PackingChecklist(sections=SECTIONS, checked=checked)


@router.get("/download")
async def download_guide(me: dict = Depends(require_guide_member)):
    if not GUIDE_PDF.exists():
        raise HTTPException(503, "The guide isn't available right now")
    return FileResponse(GUIDE_PDF, media_type="application/pdf", filename="Wild-Hound-Club-Trail-Ready-Dog-Starter-Guide.pdf",
                        headers={"Cache-Control": "private, no-store"})


PLAN_FIELDS = list(EmergencyPlan.model_fields)


@router.get("/emergency-plan", response_model=EmergencyPlanOut)
async def get_plan(me: dict = Depends(current_member)):
    doc = await db.emergency_plans.find_one({"user_id": me["user_id"]}, {"_id": 0}) or {}
    ts = doc.get("updated_at")
    return EmergencyPlanOut(**{k: doc.get(k, "") for k in PLAN_FIELDS}, updated_at=ts.isoformat() if ts else None)


@router.put("/emergency-plan", response_model=EmergencyPlanOut)
async def save_plan(body: EmergencyPlan, me: dict = Depends(current_member)):
    data = {k: v.strip() for k, v in body.model_dump().items()}
    ts = datetime.now(timezone.utc)
    await db.emergency_plans.update_one({"user_id": me["user_id"]},
                                        {"$set": {**data, "updated_at": ts}, "$setOnInsert": {"user_id": me["user_id"]}}, upsert=True)
    return EmergencyPlanOut(**data, updated_at=ts.isoformat())


CARD_FIELDS = list(MedicalCard.model_fields)


async def _own_dog(dog_id: str, me: dict) -> dict:
    dog = await members.get_dog(dog_id, owner_id=me["user_id"])
    if dog and dog.get("is_deleted"):
        dog = None
    if not dog:
        raise HTTPException(404, "Dog not found")
    return dog


async def _card_out(dog: dict, me: dict) -> MedicalCardOut:
    doc = await db.medical_cards.find_one({"dog_id": dog["id"], "user_id": me["user_id"]}, {"_id": 0}) or {}
    plan = await db.emergency_plans.find_one({"user_id": me["user_id"]}, {"_id": 0, "vet_name": 1, "vet_phone": 1}) or {}
    dob = dog.get("date_of_birth")
    return MedicalCardOut(**{k: doc.get(k, "") for k in CARD_FIELDS}, dog_id=dog["id"], dog_name=dog["name"], breed=dog.get("breed", ""),
                          date_of_birth=str(dob)[:10] if dob else None, vet_name=plan.get("vet_name", ""), vet_phone=plan.get("vet_phone", ""))


@router.get("/medical-card/{dog_id}", response_model=MedicalCardOut)
async def get_card(dog_id: str, me: dict = Depends(current_member)):
    return await _card_out(await _own_dog(dog_id, me), me)


@router.put("/medical-card/{dog_id}", response_model=MedicalCardOut)
async def save_card(dog_id: str, body: MedicalCardIn, me: dict = Depends(current_member)):
    dog = await _own_dog(dog_id, me)
    raw = body.model_dump()
    vet = {k: raw.pop(k).strip() for k in ("vet_name", "vet_phone") if raw.get(k) is not None}
    if vet:
        await db.emergency_plans.update_one({"user_id": me["user_id"]}, {"$set": {**vet, "updated_at": datetime.now(timezone.utc)},
                                            "$setOnInsert": {"user_id": me["user_id"]}}, upsert=True)
    data = {k: v.strip() for k, v in raw.items()}
    await db.medical_cards.update_one({"dog_id": dog["id"], "user_id": me["user_id"]},
                                      {"$set": {**data, "updated_at": datetime.now(timezone.utc)},
                                       "$setOnInsert": {"dog_id": dog["id"], "user_id": me["user_id"]}}, upsert=True)
    return await _card_out(dog, me)
