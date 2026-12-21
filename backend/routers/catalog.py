from fastapi import APIRouter, Depends, HTTPException

from lib.auth import current_member, require_role
from lib import catalogue
from lib.db import db
from models.core import AppConfig, Milestone, MonthlySkillIn, SkillDetail, SkillRef

router = APIRouter()


@router.get("/config", response_model=AppConfig)
async def get_config():
    cfg = await catalogue.get_config()
    if len(cfg) <= 1:  # only {"key": "main"}: the seed has not run
        raise HTTPException(503, "Configuration not ready")
    return AppConfig(**cfg)


@router.get("/milestones", response_model=list[Milestone])
async def list_milestones(_: dict = Depends(current_member)):
    docs = await catalogue.list_milestones()
    return [Milestone(**d) for d in docs]


@router.get("/skills", response_model=list[SkillRef])
async def list_skills(_: dict = Depends(current_member)):
    docs = await catalogue.list_skills()
    return [SkillRef(slug=d["slug"], name=d["name"], description=d["description"]) for d in docs]


@router.get("/skills/{slug}", response_model=SkillDetail)
async def get_skill(slug: str, _: dict = Depends(current_member)):
    doc = await catalogue.get_skill(slug, active_only=True)
    if not doc:
        raise HTTPException(404, "Skill not found")
    return SkillDetail(**doc)


@router.put("/admin/config/monthly-skill", response_model=AppConfig)
async def set_monthly_skill(body: MonthlySkillIn, _: dict = Depends(require_role("admin"))):
    if not await catalogue.get_skill(body.slug, active_only=True):
        raise HTTPException(404, "Skill not found")
    await catalogue.set_config(**{"monthly_skill_slug": body.slug})
    return AppConfig(**await catalogue.get_config())
