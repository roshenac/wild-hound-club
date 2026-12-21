from datetime import datetime, timedelta, timezone
from typing import Literal

import uuid

import requests
from fastapi import APIRouter, Depends, File, HTTPException, Response, UploadFile
from starlette.concurrency import run_in_threadpool
from pydantic import BaseModel

from lib.auth import IN_ENV, current_member, effective_role
from lib.db import db
from models.core import Dog, Profile, ProfileUpdate
from routers.dogs import MAX_PHOTO_BYTES, _sniff_image
from storage import APP_NAME, IMAGE_TYPES, get_object, put_object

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


@router.post("/me/photo", response_model=Profile)
async def upload_my_photo(file: UploadFile = File(...), member: dict = Depends(current_member)):
    data = await file.read()
    if len(data) > MAX_PHOTO_BYTES:
        raise HTTPException(413, "Photo is too large (max 15 MB)")
    ext = _sniff_image(data)
    if ext not in IMAGE_TYPES:
        raise HTTPException(415, "Please upload a JPG, PNG, WEBP or HEIC photo")
    path = f"{APP_NAME}/users/{member['user_id']}/{uuid.uuid4()}.{ext}"
    try:
        result = await run_in_threadpool(put_object, path, data, IMAGE_TYPES[ext])
    except requests.HTTPError:
        raise HTTPException(502, "Photo upload failed — please try again shortly")
    await db.users.update_one({"user_id": member["user_id"]}, {"$set": {"photo_path": result["path"]}})
    return Profile(**{**member, "photo_path": result["path"]})


@router.get("/me/photo")
async def my_photo(member: dict = Depends(current_member)):
    if not member.get("photo_path"):
        raise HTTPException(404, "No photo")
    try:
        data, ctype = await run_in_threadpool(get_object, member["photo_path"])
    except requests.HTTPError:
        raise HTTPException(404, "Photo unavailable")
    return Response(content=data, media_type=ctype, headers={"Cache-Control": "private, no-cache"})


@router.delete("/me/photo", response_model=Profile)
async def remove_my_photo(member: dict = Depends(current_member)):
    await db.users.update_one({"user_id": member["user_id"]}, {"$unset": {"photo_path": ""}})
    return Profile(**{**member, "photo_path": None})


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
        **{name: await db[coll].find(q, {"_id": 0}).to_list(10000) for name, coll, q in (
            ("medical_cards", "medical_cards", {"dog_id": {"$in": dog_ids}}),
            ("emergency_plan", "emergency_plans", {"user_id": uid}),
            ("packing_checklist", "packing_checklists", {"user_id": uid}),
            ("walk_bookings", "walk_bookings", {"owner_id": uid}),
            ("assessment_bookings", "assessment_bookings", {"owner_id": uid}),
            ("shop_orders", "shop_orders", {"user_id": uid}),
            ("payments", "payment_transactions", {"user_id": uid}),
            ("reward_claims", "reward_claims", {"owner_id": uid}),
            ("training_logs", "training_logs", {"owner_id": uid, "is_deleted": {"$ne": True}}),
            ("stage_progress", "stage_progress", {"owner_id": uid}),
            ("skill_passes", "skill_passes", {"dog_id": {"$in": dog_ids}}),
            ("achievements", "achievements", {"user_id": uid}),
            ("pack_profile", "pack_profiles", {"user_id": uid}),
            ("pack_messages", "pack_messages", {"user_id": uid, "is_deleted": {"$ne": True}}),
            ("pack_walks_proposed", "pack_walks", {"created_by": uid}),
            ("pod_memberships", "pod_members", {"user_id": uid}),
            ("pod_checkins", "pod_checkins", {"user_id": uid}),
            ("pod_messages", "pod_messages", {"user_id": uid, "is_deleted": {"$ne": True}}),
            ("walk_reviews", "adventure_reviews", {"user_id": uid}),
            ("adventure_favourites", "adventure_favourites", {"user_id": uid}),
            ("notifications", "notifications", {"user_id": uid}),
        )},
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
