"""Shared Mongo handle — import `client`/`db` from here (server.py, routers, seed.py)."""

import logging
import os
from pathlib import Path

from dotenv import load_dotenv
from motor.motor_asyncio import AsyncIOMotorClient
from pymongo import ASCENDING, DESCENDING, IndexModel

load_dotenv(Path(__file__).parent.parent / ".env")

mongo_url = os.environ["MONGO_URL"]
client = AsyncIOMotorClient(mongo_url)
db = client[os.environ["DB_NAME"]]

logger = logging.getLogger(__name__)

# One entry per collection: every field a route filters, sorts, or dedupes on. Applied by ensure_indexes() at startup.
INDEXES: dict[str, list[IndexModel]] = {
    "users": [IndexModel([("user_id", ASCENDING)], name="user_id", unique=True),
              IndexModel([("deletion_scheduled_for", ASCENDING)], name="deletion_due", sparse=True),
              IndexModel([("stripe_subscription_id", ASCENDING)], name="subscription", sparse=True),
              IndexModel([("env", ASCENDING), ("created_at", DESCENDING)], name="env_created")],
    "dogs": [IndexModel([("id", ASCENDING)], name="id", unique=True),
             IndexModel([("owner_id", ASCENDING), ("created_at", ASCENDING)], name="owner_created")],
    "skills": [IndexModel([("slug", ASCENDING)], name="slug", unique=True),
               IndexModel([("active", ASCENDING), ("order", ASCENDING)], name="active_order")],
    "milestones": [IndexModel([("key", ASCENDING)], name="key", unique=True)],
    "app_config": [IndexModel([("key", ASCENDING)], name="key", unique=True)],
    "skill_unlocks": [IndexModel([("dog_id", ASCENDING), ("skill_slug", ASCENDING)], name="dog_skill", unique=True)],
    # source_key is the idempotency key for every award (e.g. "unlock:<dog>:<skill>") — no double points.
    "points_ledger": [IndexModel([("source_key", ASCENDING)], name="source_key", unique=True),
                      IndexModel([("dog_id", ASCENDING), ("created_at", DESCENDING)], name="dog_created")],
    "files": [IndexModel([("dog_id", ASCENDING)], name="dog_id"),
              IndexModel([("storage_path", ASCENDING)], name="storage_path")],
    "walk_bookings": [IndexModel([("dog_id", ASCENDING), ("status", ASCENDING)], name="dog_status"),
                      IndexModel([("event_id", ASCENDING), ("status", ASCENDING)], name="event_status"),
                      IndexModel([("owner_id", ASCENDING)], name="owner")],
    "assessment_bookings": [IndexModel([("dog_id", ASCENDING), ("status", ASCENDING)], name="dog_status"),
                            IndexModel([("event_id", ASCENDING), ("status", ASCENDING)], name="event_status"),
                            IndexModel([("owner_id", ASCENDING)], name="owner")],
    "waitlist": [IndexModel([("email", ASCENDING)], name="email"), IndexModel([("id", ASCENDING)], name="id", unique=True)],
    "waitlist_attempts": [IndexModel([("at", ASCENDING)], name="ttl", expireAfterSeconds=86400)],
    "adventure_reviews": [IndexModel([("adventure_id", ASCENDING), ("user_id", ASCENDING)], name="adv_user", unique=True),
                          IndexModel([("id", ASCENDING)], name="id", unique=True)],
    "adventure_favourites": [IndexModel([("user_id", ASCENDING), ("adventure_id", ASCENDING)], name="user_adv", unique=True)],
    "pack_walks": [IndexModel([("id", ASCENDING)], name="id", unique=True),
                   IndexModel([("pack_id", ASCENDING), ("start_at", ASCENDING)], name="pack_start")],
    "geo_cache": [IndexModel([("q", ASCENDING)], name="q", unique=True)],
    "weather_cache": [IndexModel([("key", ASCENDING)], name="key", unique=True)],
    "adventures": [IndexModel([("id", ASCENDING)], name="id", unique=True)],
    "pack_profiles": [IndexModel([("user_id", ASCENDING)], name="user_id", unique=True)],
    "packs": [IndexModel([("id", ASCENDING)], name="id", unique=True),
              IndexModel([("member_ids", ASCENDING), ("status", ASCENDING)], name="member_status"),
              IndexModel([("month", ASCENDING), ("status", ASCENDING)], name="month_status")],
    "pack_messages": [IndexModel([("pack_id", ASCENDING), ("is_deleted", ASCENDING), ("created_at", DESCENDING)], name="pack_created")],
    "events": [IndexModel([("id", ASCENDING)], name="id", unique=True),
               IndexModel([("start_at", ASCENDING)], name="start_at")],
    "skill_passes": [IndexModel([("dog_id", ASCENDING)], name="dog_id"),
                     IndexModel([("dog_id", ASCENDING), ("skill_slug", ASCENDING)], name="dog_skill", unique=True)],
    "stage_progress": [IndexModel([("dog_id", ASCENDING), ("skill_slug", ASCENDING), ("stage", ASCENDING)], name="dog_skill_stage", unique=True),
                       IndexModel([("id", ASCENDING)], name="id"),
                       IndexModel([("stage", ASCENDING), ("status", ASCENDING)], name="stage_status")],
    "pods": [IndexModel([("id", ASCENDING)], name="id", unique=True),
             IndexModel([("start_date", ASCENDING)], name="start_date")],
    "pod_members": [IndexModel([("pod_id", ASCENDING), ("user_id", ASCENDING)], name="pod_user", unique=True),
                    IndexModel([("user_id", ASCENDING), ("status", ASCENDING)], name="user_status"),
                    IndexModel([("dog_id", ASCENDING), ("status", ASCENDING)], name="dog_status")],
    "pod_checkins": [IndexModel([("pod_id", ASCENDING), ("user_id", ASCENDING), ("week", ASCENDING)], name="pod_user_week", unique=True)],
    "training_logs": [IndexModel([("owner_id", ASCENDING), ("date", DESCENDING)], name="owner_date"),
                      IndexModel([("pod_id", ASCENDING), ("owner_id", ASCENDING)], name="pod_owner")],
    "pod_messages": [IndexModel([("pod_id", ASCENDING), ("is_deleted", ASCENDING), ("created_at", DESCENDING)], name="pod_created")],
    "reports": [IndexModel([("created_at", DESCENDING)], name="created")],
    "achievements": [IndexModel([("key", ASCENDING)], name="key", unique=True),
                     IndexModel([("dog_id", ASCENDING)], name="dog_id")],
    "reward_claims": [IndexModel([("dog_id", ASCENDING), ("milestone_key", ASCENDING)], name="dog_milestone", unique=True),
                      IndexModel([("id", ASCENDING)], name="id"), IndexModel([("created_at", DESCENDING)], name="created")],
    "site_content": [IndexModel([("key", ASCENDING)], name="key", unique=True)],
    "admin_files": [IndexModel([("id", ASCENDING)], name="id", unique=True),
                    IndexModel([("is_deleted", ASCENDING), ("created_at", DESCENDING)], name="deleted_created")],
    "payment_transactions": [IndexModel([("session_id", ASCENDING)], name="session_id", unique=True),
                             IndexModel([("user_id", ASCENDING), ("created_at", DESCENDING)], name="user_created"),
                             IndexModel([("stripe_subscription_id", ASCENDING)], name="subscription", sparse=True),
                             IndexModel([("stripe_payment_intent_id", ASCENDING)], name="payment_intent", sparse=True)],
    "shop_products": [IndexModel([("id", ASCENDING)], name="id", unique=True)],
    "shop_orders": [IndexModel([("id", ASCENDING)], name="id", unique=True),
                    IndexModel([("session_id", ASCENDING)], name="session_id", unique=True),
                    IndexModel([("user_id", ASCENDING), ("created_at", DESCENDING)], name="user_created")],
    "notifications": [IndexModel([("user_id", ASCENDING), ("created_at", DESCENDING)], name="user_created")],
}


async def ensure_indexes() -> None:
    for collection, models in INDEXES.items():
        for model in models:  # one at a time so a bad spec skips only itself
            try:
                await db[collection].create_indexes([model])
            except Exception as exc:  # never block boot on an index; the log line names what to fix
                logger.error("ensure_indexes(%s.%s): %s", collection, model.document["name"], exc)
