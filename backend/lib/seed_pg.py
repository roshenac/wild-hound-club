"""Seed data for PostgreSQL: skills (with level content), milestones, app config, starter UK walks and shop products.

Idempotent: every row is inserted only when missing (INSERT ... ON CONFLICT DO NOTHING), so admin edits are never
overwritten and deleted products/walks are never revived. Run with `cd backend && python seed.py`.
"""
import json
from datetime import timedelta
from pathlib import Path

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from lib.seed import CONFIG, LEVEL_FOCUS, MILESTONES, PLACEHOLDER, SKILLS, STAGES, WALKS_FILE, _sentences
from orm import Adventure, AppConfig, Milestone, ShopProduct, ShopProductSize, Skill
from orm.base import utcnow

SKILL_CONTENT = Path(__file__).resolve().parent.parent / "assets" / "skill_content.json"
SIZE_ORDER = ("XS", "S", "M", "L", "XL", "XXL")


def skill_stages(slug: str, content: dict) -> list[dict]:
    """Level structure for a new skill, filled from the Wild Hound skill guide where available."""
    c = content.get(slug)
    stages = []
    for n, title, points, optional in STAGES:
        st = {"number": n, "title": title, "points": points, "optional": optional, "objectives": PLACEHOLDER,
              "instructions": PLACEHOLDER, "exercises": [], "guidance": PLACEHOLDER}
        text = (c["stretch"] if n == 5 else c["levels"].get(str(n), "")) if c else ""
        if text:
            st.update(objectives=LEVEL_FOCUS.get(n, ""), instructions="", guidance="", exercises=_sentences(text))
        stages.append(st)
    return stages


async def _insert_missing(session: AsyncSession, model, rows: list[dict], key: str) -> int:
    if not rows:
        return 0
    res = await session.execute(insert(model).values(rows).on_conflict_do_nothing(index_elements=[key]).returning(getattr(model, key)))
    return len(res.all())


async def seed_catalogue(session: AsyncSession) -> dict[str, int]:
    now = utcnow()
    content = json.loads(SKILL_CONTENT.read_text()) if SKILL_CONTENT.exists() else {}
    counts = {"skills": await _insert_missing(session, Skill, [
        {"slug": slug, "order": order, "name": name, "description": desc, "default_unlocked": slug == "loose-lead-legends",
         "requires_all_previous": slug == "trail-etiquette-pro", "active": True, "stages": skill_stages(slug, content),
         "created_at": now}
        for order, (slug, name, desc) in enumerate(SKILLS, start=1)], "slug")}
    counts["milestones"] = await _insert_missing(session, Milestone, [
        {"key": key, "order": order, "title": title, "threshold": threshold, "reward": reward, "kind": kind,
         "active": True, "created_at": now}
        for key, order, title, threshold, reward, kind in MILESTONES], "key")
    # log_points_backfilled: a fresh database has no legacy logs to backfill
    counts["app_config"] = await _insert_missing(session, AppConfig, [
        {"key": "main", "value": {k: v for k, v in CONFIG.items() if k != "key"} | {"log_points_backfilled": True},
         "updated_at": now}], "key")
    return counts


async def seed_walks(session: AsyncSession) -> int:
    if not WALKS_FILE.exists():
        return 0
    now = utcnow()
    walks = json.loads(WALKS_FILE.read_text())
    return await _insert_missing(session, Adventure, [
        {**w, "image_file_id": None, "active": True, "created_at": now} for w in walks], "seed_key")


async def seed_shop(session: AsyncSession) -> int:
    """Sew-on patch per skill + the merch range. (The legacy 3 placeholder products are never created once
    patches exist, which is always the case on a fresh database, so they are not seeded here.)"""
    from routers.shop import MERCH_V2, PATCH_PENCE, PATCH_STOCK  # constants only
    now = utcnow()
    skills = (await session.execute(select(Skill.slug, Skill.name, Skill.order).order_by(Skill.order))).all()
    rows = [{"id": f"whc-patch-{slug}", "name": f"{name} Patch",
             "description": f"Embroidered sew-on patch of the {name} skill badge. Unlocks when one of your dogs passes {name}.",
             "price_pence": PATCH_PENCE, "stock": PATCH_STOCK, "members_only": False, "requires_skill": slug,
             "active": True, "sort_order": 100 + order, "created_at": now + timedelta(microseconds=100 + order)}
            for slug, name, order in skills]
    rows += [{"id": pid, "name": name, "description": desc, "price_pence": pence, "stock": stock,
              "members_only": members_only, "requires_skill": None, "active": True, "sort_order": i,
              "created_at": now + timedelta(microseconds=i)}
             for i, (pid, name, desc, pence, stock, _sizes, members_only) in enumerate(MERCH_V2)]
    inserted = set((await session.execute(
        insert(ShopProduct).values(rows).on_conflict_do_nothing(index_elements=["id"]).returning(ShopProduct.id))).scalars())
    sizes = [{"product_id": pid, "size": size, "stock": n, "position": SIZE_ORDER.index(size)}
             for pid, *_rest, sz, _mo in MERCH_V2 if pid in inserted for size, n in sz.items()]
    if sizes:
        await session.execute(insert(ShopProductSize).values(sizes).on_conflict_do_nothing())
    return len(inserted)


async def seed_all(session: AsyncSession) -> dict[str, int]:
    counts = await seed_catalogue(session)
    await session.flush()
    counts["adventures"] = await seed_walks(session)
    counts["shop_products"] = await seed_shop(session)
    return counts


async def table_counts(session: AsyncSession) -> dict[str, int]:
    out = {}
    for model in (Skill, Milestone, AppConfig, Adventure, ShopProduct, ShopProductSize):
        out[model.__tablename__] = (await session.execute(select(func.count()).select_from(model))).scalar_one()
    return out
