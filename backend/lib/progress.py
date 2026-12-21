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


LOG_POINTS = 2  # "Log Training Session" — once per dog per day, so logging can't be farmed


async def sync_log_points(dog_id: str, day: str) -> None:
    """Keep the daily logging award in step with the dog's sessions on that day (added on log, removed on delete)."""
    import uuid
    from datetime import datetime, timezone
    key = f"log:{dog_id}:{day}"
    has_log = await db.training_logs.count_documents({"dog_id": dog_id, "date": day, "is_deleted": {"$ne": True}}, limit=1)
    if has_log:
        await db.points_ledger.update_one({"source_key": key}, {"$setOnInsert": {
            "id": str(uuid.uuid4()), "source_key": key, "dog_id": dog_id, "points": LOG_POINTS,
            "reason": "Logged a training session", "created_at": datetime.now(timezone.utc)}}, upsert=True)
    else:
        await db.points_ledger.delete_one({"source_key": key})


async def master_requirements(dog_id: str) -> tuple[bool, str]:
    """Trail Dog Master also needs every skill unlocked and 5 Wild Hound walks attended (Wild Hound points rules)."""
    skills = await active_skills()
    unlocked = len([s for s in skills if s["slug"] in await unlocked_slugs(dog_id, skills)])
    walks = await db.walk_bookings.count_documents({"dog_id": dog_id, "attended": True})
    ok = unlocked >= len(skills) and walks >= 5
    return ok, f"{unlocked}/{len(skills)} skills unlocked · {min(walks, 5)}/5 walks attended"


async def backfill_log_points() -> None:
    """One-off catch-up so sessions logged before the logging award existed earn it too (idempotent)."""
    if await db.app_config.find_one({"key": "main", "log_points_backfilled": True}):
        return
    days = await db.training_logs.aggregate([
        {"$match": {"is_deleted": {"$ne": True}}}, {"$group": {"_id": {"dog": "$dog_id", "date": "$date"}}}]).to_list(200000)
    for d in days:
        await sync_log_points(d["_id"]["dog"], d["_id"]["date"])
    await db.app_config.update_one({"key": "main"}, {"$set": {"log_points_backfilled": True}})
