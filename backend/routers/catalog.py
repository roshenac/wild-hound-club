from fastapi import APIRouter, Depends, HTTPException

from lib.auth import current_member, require_role
from lib.db import db
from models.core import AppConfig, Milestone, MonthlySkillIn, SkillDetail, SkillRef

router = APIRouter()


@router.get("/config", response_model=AppConfig)
async def get_config():
    cfg = await db.app_config.find_one({"key": "main"}, {"_id": 0})
    if not cfg:
        raise HTTPException(503, "Configuration not ready")
    return AppConfig(**cfg)


@router.get("/milestones", response_model=list[Milestone])
async def list_milestones(_: dict = Depends(current_member)):
    docs = await db.milestones.find({"active": True}, {"_id": 0}).sort("order", 1).to_list(100)
    return [Milestone(**d) for d in docs]


@router.get("/skills", response_model=list[SkillRef])
async def list_skills(_: dict = Depends(current_member)):
    docs = await db.skills.find({"active": True}, {"_id": 0}).sort("order", 1).to_list(100)
    return [SkillRef(slug=d["slug"], name=d["name"], description=d["description"]) for d in docs]


@router.get("/skills/{slug}", response_model=SkillDetail)
async def get_skill(slug: str, _: dict = Depends(current_member)):
    doc = await db.skills.find_one({"slug": slug, "active": True}, {"_id": 0})
    if not doc:
        raise HTTPException(404, "Skill not found")
    return SkillDetail(**doc)


@router.put("/admin/config/monthly-skill", response_model=AppConfig)
async def set_monthly_skill(body: MonthlySkillIn, _: dict = Depends(require_role("admin"))):
    if not await db.skills.find_one({"slug": body.slug, "active": True}):
        raise HTTPException(404, "Skill not found")
    await db.app_config.update_one({"key": "main"}, {"$set": {"monthly_skill_slug": body.slug}})
    return AppConfig(**(await db.app_config.find_one({"key": "main"}, {"_id": 0})))
