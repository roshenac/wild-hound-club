from datetime import datetime, timedelta, timezone
from typing import Literal

import uuid

import requests
from sqlalchemy import select
from fastapi import APIRouter, Depends, File, HTTPException, Response, UploadFile
from starlette.concurrency import run_in_threadpool
from pydantic import BaseModel

from lib import members
from lib.auth import current_member, effective_role
from lib import progress
from lib import pods_repo
from lib import bookings_repo
from lib import payments_repo, shop_repo
from lib.pg import session_scope
from lib.rows import row
from orm import (AdventureFavourite, AdventureReview, EmergencyPlan, MedicalCard, Notification, PackMessage, PackProfile,
                 PackWalk, PackingChecklist, PodCheckin, PodMember, PodMessage)
from lib.members import User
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
    await members.update_user(member["user_id"], **changes)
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
    await members.update_user(member["user_id"], photo_path=result["path"])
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
    await members.update_user(member["user_id"], photo_path=None)
    return Profile(**{**member, "photo_path": None})


@router.get("/me/export")
async def export_my_data(member: dict = Depends(current_member)):
    """GDPR: a copy of everything the app stores about this member."""
    uid = member["user_id"]
    dogs = await members.dogs_of(uid)
    dog_ids = [d["id"] for d in dogs]
    return {
        "profile": Profile(**member).model_dump(mode="json"),
        "dogs": [Dog(**{**d, "has_photo": bool(d.get("photo_path"))}).model_dump(mode="json") for d in dogs],
        "event_bookings": await bookings_repo.find_bookings(owner_id=uid),
        "skill_unlocks": await progress.unlocks_for(dog_ids),
        "points_ledger": await progress.points_entries(dog_ids),
        "reward_claims": await progress.claims(dog_ids),
        "training_logs": await progress.list_logs(owner_id=uid, limit=100000),
        "stage_progress": await progress.stage_rows_for(dog_ids),
        "skill_passes": await progress.passes_for(dog_ids),
        "achievements": await progress.achievements_of(user_id=uid),
        "shop_orders": await shop_repo.orders(user_id=uid, limit=10000),
        "payments": [{k: v for k, v in t.items() if not k.startswith("fulfil_")} for t in await payments_repo.for_users([uid])],
        **await _owned_rows(uid),
    }


async def _owned_rows(uid: str) -> dict[str, list[dict]]:
    sections = (
        ("medical_cards", MedicalCard, MedicalCard.user_id == uid),
        ("emergency_plan", EmergencyPlan, EmergencyPlan.user_id == uid),
        ("packing_checklist", PackingChecklist, PackingChecklist.user_id == uid),
        ("pack_profile", PackProfile, PackProfile.user_id == uid),
        ("pack_messages", PackMessage, (PackMessage.user_id == uid) & PackMessage.is_deleted.is_(False)),
        ("pack_walks_proposed", PackWalk, PackWalk.created_by == uid),
        ("pod_memberships", PodMember, PodMember.user_id == uid),
        ("pod_checkins", PodCheckin, PodCheckin.user_id == uid),
        ("pod_messages", PodMessage, (PodMessage.user_id == uid) & PodMessage.is_deleted.is_(False)),
        ("walk_reviews", AdventureReview, AdventureReview.user_id == uid),
        ("adventure_favourites", AdventureFavourite, AdventureFavourite.user_id == uid),
        ("notifications", Notification, Notification.user_id == uid),
    )
    async with session_scope() as s:
        return {name: [row(x) for x in (await s.execute(select(model).where(cond).limit(10000))).scalars()]
                for name, model, cond in sections}


@router.post("/me/delete-request", response_model=Profile)
async def request_deletion(_: DeletionIn, member: dict = Depends(current_member)):
    """Hides the account now; lib/purge.py removes it for good after the grace period."""
    if member["role"] == "admin":
        others = await members.count_users(User.role == "admin", User.user_id != member["user_id"],
                                           User.deletion_scheduled_for.is_(None))
        if others == 0:
            raise HTTPException(409, "You're the only admin. Make someone else an admin before deleting your account.")
    now = datetime.now(timezone.utc)
    changes = {"deletion_requested_at": now, "deletion_scheduled_for": now + timedelta(days=GRACE_DAYS)}
    await members.update_user(member["user_id"], **changes)
    await pods_repo.leave_all(member["user_id"], status="left", left_at=now, left_reason="account_deletion")
    return Profile(**{**member, **changes, "role": effective_role(member["role"])})


@router.post("/me/restore", response_model=Profile)
async def restore_account(member: dict = Depends(current_member)):
    if not member.get("deletion_scheduled_for"):
        raise HTTPException(409, "This account isn't scheduled for deletion")
    await members.update_user(member["user_id"], deletion_requested_at=None, deletion_scheduled_for=None)
    return Profile(**{**member, "deletion_requested_at": None, "deletion_scheduled_for": None})
