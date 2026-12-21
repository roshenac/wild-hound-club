"""Member-requested account deletion: removed for good 30 days after the request.

This is the only hard delete in the app and it is narrowly scoped to the one member
who asked for it (their own records). Uploaded objects are flagged deleted."""
import asyncio
import logging
import os
from datetime import datetime, timezone

import requests
from starlette.concurrency import run_in_threadpool

from lib.db import db

logger = logging.getLogger(__name__)
CHECK_EVERY_S = 6 * 3600


def _delete_clerk_user(user_id: str) -> None:
    key = os.environ.get("CLERK_SECRET_KEY")
    if not key:
        return
    r = requests.delete(f"https://api.clerk.com/v1/users/{user_id}", timeout=15,
                        headers={"Authorization": f"Bearer {key}", "User-Agent": "emergent-app"})
    if r.status_code not in (200, 404):
        r.raise_for_status()


async def purge_member(uid: str) -> None:
    dog_ids = [d["id"] for d in await db.dogs.find({"owner_id": uid}, {"_id": 0, "id": 1}).to_list(100)]
    by_dog = {"dog_id": {"$in": dog_ids}}
    for coll in ("skill_unlocks", "points_ledger", "stage_progress", "skill_passes", "achievements",
                 "reward_claims", "walk_bookings", "assessment_bookings"):
        await db[coll].delete_many(by_dog)
    for coll, field in (("training_logs", "owner_id"), ("pod_members", "user_id"), ("pod_checkins", "user_id"),
                        ("notifications", "user_id"), ("pod_messages", "user_id"), ("reports", "reporter_id"),
                        ("pack_messages", "user_id"), ("pack_profiles", "user_id"), ("adventure_favourites", "user_id"), ("adventure_reviews", "user_id"), ("contact_messages", "user_id"),
                        ("pack_walks", "created_by"), ("packing_checklists", "user_id"), ("emergency_plans", "user_id"), ("medical_cards", "user_id")):
        await db[coll].delete_many({field: uid})
    await db.files.update_many({"owner_id": uid}, {"$set": {"is_deleted": True, "purged": True}})
    await db.dogs.delete_many({"owner_id": uid})
    try:
        await run_in_threadpool(_delete_clerk_user, uid)
    except Exception as exc:  # keep the app-side purge; log so the sign-in account can be removed by hand
        logger.error("purge: Clerk delete failed for %s: %s", uid, exc)
    await db.users.delete_one({"user_id": uid})
    await db.deletion_log.insert_one({"purged_at": datetime.now(timezone.utc), "dogs": len(dog_ids)})


async def purge_due() -> int:
    due = await db.users.find({"deletion_scheduled_for": {"$lte": datetime.now(timezone.utc)}},
                              {"_id": 0, "user_id": 1}).to_list(500)
    for u in due:
        await purge_member(u["user_id"])
    return len(due)


async def purge_loop() -> None:
    while True:
        try:
            n = await purge_due()
            if n:
                logger.info("purge: removed %d account(s)", n)
        except Exception as exc:
            logger.error("purge_loop: %s", exc)
        await asyncio.sleep(CHECK_EVERY_S)
