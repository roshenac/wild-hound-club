"""Skills catalogue, milestones and app settings (PostgreSQL). Rows come back as Mongo-shaped dicts."""
import json  # noqa: F401
from datetime import date, datetime
from typing import Any, Optional

from sqlalchemy import bindparam, select, update
from sqlalchemy.dialects.postgresql import JSONB, insert

from lib.pg import session_scope
from orm import AppConfig, Milestone, Skill
from orm.base import utcnow

_SKILL_COLS = [c.key for c in Skill.__table__.columns]
_MILESTONE_COLS = [c.key for c in Milestone.__table__.columns]


def _row(obj: Any, cols: list[str]) -> dict:
    return {k: getattr(obj, k) for k in cols}


def _jsonable(v: Any) -> Any:
    return v.isoformat() if isinstance(v, (datetime, date)) else v


# ---------- settings (app_config "main") ----------
async def get_config() -> dict:
    async with session_scope() as s:
        value = (await s.execute(select(AppConfig.value).where(AppConfig.key == "main"))).scalar_one_or_none()
    return {"key": "main", **(value or {})}


async def set_config(**changes: Any) -> None:
    """Merge keys into the settings document atomically (value = value || patch)."""
    patch = bindparam("patch", value={k: _jsonable(v) for k, v in changes.items()}, type_=JSONB)
    async with session_scope() as s:
        await s.execute(insert(AppConfig).values(key="main", value={}, updated_at=utcnow())
                        .on_conflict_do_nothing(index_elements=[AppConfig.key]))
        await s.execute(update(AppConfig).where(AppConfig.key == "main")
                        .values(value=AppConfig.value.op("||")(patch), updated_at=utcnow()))


# ---------- skills ----------
async def list_skills(active_only: bool = True) -> list[dict]:
    q = select(Skill).order_by(Skill.order)
    if active_only:
        q = q.where(Skill.active.is_(True))
    async with session_scope() as s:
        return [_row(x, _SKILL_COLS) for x in (await s.execute(q)).scalars()]


async def get_skill(slug: Optional[str], active_only: bool = False) -> Optional[dict]:
    if not slug:
        return None
    q = select(Skill).where(Skill.slug == slug)
    if active_only:
        q = q.where(Skill.active.is_(True))
    async with session_scope() as s:
        x = (await s.execute(q)).scalar_one_or_none()
        return _row(x, _SKILL_COLS) if x else None


async def skill_names() -> dict[str, str]:
    async with session_scope() as s:
        return dict((await s.execute(select(Skill.slug, Skill.name))).all())


async def update_skill(slug: str, **changes: Any) -> None:
    async with session_scope() as s:
        await s.execute(update(Skill).where(Skill.slug == slug).values(**changes))


# ---------- milestones ----------
async def list_milestones(active_only: bool = True, kind: Optional[str] = None, by_threshold: bool = False) -> list[dict]:
    q = select(Milestone).order_by(Milestone.threshold if by_threshold else Milestone.order)
    if active_only:
        q = q.where(Milestone.active.is_(True))
    if kind:
        q = q.where(Milestone.kind == kind)
    async with session_scope() as s:
        return [_row(x, _MILESTONE_COLS) for x in (await s.execute(q)).scalars()]


async def get_milestone(key: str, active_only: bool = False) -> Optional[dict]:
    q = select(Milestone).where(Milestone.key == key)
    if active_only:
        q = q.where(Milestone.active.is_(True))
    async with session_scope() as s:
        x = (await s.execute(q)).scalar_one_or_none()
        return _row(x, _MILESTONE_COLS) if x else None


async def update_milestone(key: str, **changes: Any) -> None:
    async with session_scope() as s:
        await s.execute(update(Milestone).where(Milestone.key == key).values(**changes))
