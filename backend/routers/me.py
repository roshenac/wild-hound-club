from datetime import datetime, timedelta, timezone
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from lib.auth import IN_ENV, current_member, effective_role
from lib.db import db
from models.core import Dog, Profile, ProfileUpdate

GRACE_DAYS = 30


class DeletionIn(BaseModel):
    confirm: Literal[True]

router = APIRouter()


@router.get("/me", response_model=Profile)
async def get_me(member: dict = Depends(current_member)):
    return Profile(**member)


@router.patch("/me", response_model=Profile)
async def update_me(body: ProfileUpdate, member: dict = Depends(current_member)):
    changes = {k: v.strip() for k, v in body.model_dump().items()}
    await db.users.update_one({"user_id": member["user_id"]}, {"$set": changes})
    return Profile(**{**member, **changes})


@router.get("/me/export")
async def export_my_data(member: dict = Depends(current_member)):
    """GDPR: a copy of everything the app stores about this member."""
    uid = member["user_id"]
    dogs = await db.dogs.find({"owner_id": uid}, {"_id": 0}).to_list(100)
    dog_ids = [d["id"] for d in dogs]
    return {
        "profile": Profile(**member).model_dump(mode="json"),
        "dogs": [Dog(**d).model_dump(mode="json") for d in dogs],
        "skill_unlocks": await db.skill_unlocks.find({"dog_id": {"$in": dog_ids}}, {"_id": 0}).to_list(1000),
        "points_ledger": await db.points_ledger.find({"dog_id": {"$in": dog_ids}}, {"_id": 0}).to_list(5000),
    }


@router.post("/me/delete-request", response_model=Profile)
async def request_deletion(_: DeletionIn, member: dict = Depends(current_member)):
    """Hides the account now; lib/purge.py removes it for good after the grace period."""
    if member["role"] == "admin":
        others = await db.users.count_documents({"role": "admin", "user_id": {"$ne": member["user_id"]},
                                                 "deletion_scheduled_for": None, **IN_ENV})
        if others == 0:
            raise HTTPException(409, "You're the only admin. Make someone else an admin before deleting your account.")
    now = datetime.now(timezone.utc)
    changes = {"deletion_requested_at": now, "deletion_scheduled_for": now + timedelta(days=GRACE_DAYS)}
    await db.users.update_one({"user_id": member["user_id"]}, {"$set": changes})
    await db.pod_members.update_many({"user_id": member["user_id"], "status": "active"},
                                     {"$set": {"status": "left", "left_at": now, "left_reason": "account_deletion"}})
    return Profile(**{**member, **changes, "role": effective_role(member["role"])})


@router.post("/me/restore", response_model=Profile)
async def restore_account(member: dict = Depends(current_member)):
    if not member.get("deletion_scheduled_for"):
        raise HTTPException(409, "This account isn't scheduled for deletion")
    await db.users.update_one({"user_id": member["user_id"]},
                              {"$set": {"deletion_requested_at": None, "deletion_scheduled_for": None}})
    return Profile(**{**member, "deletion_requested_at": None, "deletion_scheduled_for": None})
