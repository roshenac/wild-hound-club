"""Points, rank and unlock state for a dog. Points come only from the idempotent
points_ledger (unique source_key), so the same event can never award twice."""

from lib.db import db


async def dog_points(dog_id: str) -> int:
    rows = await db.points_ledger.aggregate([
        {"$match": {"dog_id": dog_id}},
        {"$group": {"_id": None, "total": {"$sum": "$points"}}},
    ]).to_list(1)
    return int(rows[0]["total"]) if rows else 0


async def unlocked_slugs(dog_id: str, skills: list[dict]) -> set[str]:
    rows = await db.skill_unlocks.find({"dog_id": dog_id}, {"_id": 0, "skill_slug": 1}).to_list(100)
    return {r["skill_slug"] for r in rows} | {s["slug"] for s in skills if s.get("default_unlocked")}


async def active_skills() -> list[dict]:
    return await db.skills.find({"active": True}, {"_id": 0}).sort("order", 1).to_list(100)


async def rank_milestones() -> list[dict]:
    return await db.milestones.find({"active": True, "kind": "rank"}, {"_id": 0}).sort("threshold", 1).to_list(100)
