import uuid
from datetime import datetime, timezone

import requests
from fastapi import APIRouter, Depends, File, HTTPException, Response, UploadFile
from starlette.concurrency import run_in_threadpool

from lib.auth import current_member
from lib.db import db
from lib.progress import active_skills, dog_points, master_requirements, rank_milestones, unlocked_slugs
from models.core import (Activity, Dog, DogIn, NextRank, Overview, RankInfo, SkillCard, SkillRef)
from storage import APP_NAME, IMAGE_TYPES, get_object, put_object

router = APIRouter()
MAX_PHOTO_BYTES = 15 * 1024 * 1024


def _sniff_image(data: bytes) -> str:
    if data[:3] == b"\xff\xd8\xff":
        return "jpg"
    if data[:8] == b"\x89PNG\r\n\x1a\n":
        return "png"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "webp"
    if data[4:8] == b"ftyp" and data[8:12] in (b"heic", b"heix", b"mif1", b"msf1", b"hevc", b"heim", b"heis"):
        return "heic"
    return ""
MAX_DOGS = 10


def _scope(member: dict) -> dict:
    """Members reach only their own dogs; admins reach every dog."""
    return {} if member["role"] == "admin" else {"owner_id": member["user_id"]}


def _to_db(body: DogIn) -> dict:
    data = body.model_dump()
    data["date_of_birth"] = data["date_of_birth"].isoformat() if data["date_of_birth"] else None
    return data


def _dog(doc: dict) -> Dog:
    return Dog(**{**doc, "has_photo": bool(doc.get("photo_path"))})


async def _get_dog(dog_id: str, member: dict) -> dict:
    doc = await db.dogs.find_one({"id": dog_id, **_scope(member)}, {"_id": 0})
    if not doc:
        raise HTTPException(404, "Dog not found")
    return doc


@router.get("/dogs", response_model=list[Dog])
async def list_dogs(member: dict = Depends(current_member)):
    docs = await db.dogs.find({"owner_id": member["user_id"]}, {"_id": 0}).sort("created_at", 1).to_list(MAX_DOGS)
    return [_dog(d) for d in docs]


@router.post("/dogs", response_model=Dog, status_code=201)
async def create_dog(body: DogIn, member: dict = Depends(current_member)):
    if await db.dogs.count_documents({"owner_id": member["user_id"]}) >= MAX_DOGS:
        raise HTTPException(400, f"You can add up to {MAX_DOGS} dogs")
    dog = Dog(owner_id=member["user_id"], name=body.name, breed=body.breed, date_of_birth=body.date_of_birth)
    await db.dogs.insert_one({**dog.model_dump(), **_to_db(body), "photo_path": None})
    if member.get("membership_status") == "active":
        from routers.payments import grant_membership  # members' new dogs get every skill too
        await grant_membership({**dog.model_dump(), "owner_id": member["user_id"]})
    return dog


@router.put("/dogs/{dog_id}", response_model=Dog)
async def update_dog(dog_id: str, body: DogIn, member: dict = Depends(current_member)):
    doc = await _get_dog(dog_id, member)
    await db.dogs.update_one({"id": dog_id}, {"$set": _to_db(body)})
    return _dog({**doc, **_to_db(body)})


@router.delete("/dogs/{dog_id}", status_code=204)
async def delete_dog(dog_id: str, member: dict = Depends(current_member)):
    await _get_dog(dog_id, {**member, "role": "member"})  # only the owner deletes
    await db.dogs.delete_one({"id": dog_id})
    await db.skill_unlocks.delete_many({"dog_id": dog_id})
    await db.points_ledger.delete_many({"dog_id": dog_id})
    await db.medical_cards.delete_many({"dog_id": dog_id})
    await db.files.update_many({"dog_id": dog_id}, {"$set": {"is_deleted": True}})
    return Response(status_code=204)


@router.post("/dogs/{dog_id}/photo", response_model=Dog)
async def upload_photo(dog_id: str, file: UploadFile = File(...), member: dict = Depends(current_member)):
    doc = await _get_dog(dog_id, {**member, "role": "member"})
    data = await file.read()
    if len(data) > MAX_PHOTO_BYTES:
        raise HTTPException(413, "Photo is too large (max 15 MB)")
    # Phones often send names without an extension (or "image.HEIC"), so trust the file's own bytes first.
    ext = _sniff_image(data)  # only real image bytes are accepted, whatever the filename says
    if ext not in IMAGE_TYPES:
        raise HTTPException(415, "Please upload a JPG, PNG, WEBP or HEIC photo")
    path = f"{APP_NAME}/dogs/{member['user_id']}/{uuid.uuid4()}.{ext}"
    try:
        result = await run_in_threadpool(put_object, path, data, IMAGE_TYPES[ext])
    except requests.HTTPError as exc:
        code = exc.response.status_code if exc.response is not None else 0
        msg = "Photo storage is temporarily unavailable. Please try again shortly." if code in (402, 439, 503) else "Photo upload failed"
        raise HTTPException(502, msg)
    await db.files.update_many({"dog_id": dog_id}, {"$set": {"is_deleted": True}})
    await db.files.insert_one({
        "id": str(uuid.uuid4()), "owner_id": member["user_id"], "dog_id": dog_id,
        "storage_path": result["path"], "original_filename": file.filename,
        "content_type": IMAGE_TYPES[ext], "size": result.get("size", len(data)),
        "is_deleted": False, "created_at": datetime.now(timezone.utc),
    })
    await db.dogs.update_one({"id": dog_id}, {"$set": {"photo_path": result["path"]}})
    return _dog({**doc, "photo_path": result["path"]})


@router.get("/dogs/{dog_id}/photo")
async def get_photo(dog_id: str, member: dict = Depends(current_member)):
    doc = await db.dogs.find_one({"id": dog_id, **_scope(member)}, {"_id": 0})
    if not doc:
        # pod co-members may see each other's dog photos (name/photo only; nothing else is exposed)
        theirs = await db.pod_members.find({"dog_id": dog_id, "status": "active"}, {"_id": 0, "pod_id": 1}).to_list(50)
        shared = await db.pod_members.find_one({"pod_id": {"$in": [t["pod_id"] for t in theirs]},
                                                "user_id": member["user_id"], "status": "active"})
        doc = await db.dogs.find_one({"id": dog_id}, {"_id": 0}) if shared else None
    if not doc:
        raise HTTPException(404, "Dog not found")
    if not doc.get("photo_path"):
        raise HTTPException(404, "No photo")
    try:
        data, ctype = await run_in_threadpool(get_object, doc["photo_path"])
    except requests.HTTPError:
        raise HTTPException(404, "Photo unavailable")
    # no-cache: a phone must never show the previous photo from its HTTP cache after the owner changes it
    return Response(content=data, media_type=ctype, headers={"Cache-Control": "private, no-cache"})


@router.get("/dogs/{dog_id}/skills", response_model=list[SkillCard])
async def dog_skills(dog_id: str, member: dict = Depends(current_member)):
    await _get_dog(dog_id, member)
    skills = await active_skills()
    unlocked = await unlocked_slugs(dog_id, skills)
    passed = {p["skill_slug"] for p in await db.skill_passes.find({"dog_id": dog_id}, {"_id": 0, "skill_slug": 1}).to_list(100)}
    started = {p["skill_slug"] for p in await db.stage_progress.find(
        {"dog_id": dog_id, "status": {"$in": ["in_progress", "completed", "pending_approval"]}}, {"_id": 0, "skill_slug": 1}).to_list(500)}

    def status(slug: str) -> str:
        if slug in passed:
            return "passed"
        if slug not in unlocked:
            return "locked"
        return "in_progress" if slug in started else "not_started"

    favs = set(member.get("favourite_skills") or [])
    return [SkillCard(slug=s["slug"], order=s["order"], name=s["name"], description=s["description"],
                      requires_all_previous=s.get("requires_all_previous", False), status=status(s["slug"]),
                      is_favourite=s["slug"] in favs) for s in skills]


@router.get("/dogs/{dog_id}/overview", response_model=Overview)
async def dog_overview(dog_id: str, member: dict = Depends(current_member)):
    await _get_dog(dog_id, member)
    skills = await active_skills()
    unlocked = await unlocked_slugs(dog_id, skills)
    points = await dog_points(dog_id)
    ranks = await rank_milestones()
    master_ok = (await master_requirements(dog_id))[0]
    reached = [r for r in ranks if r["threshold"] is not None and points >= r["threshold"] and (r["key"] != "trail-dog-master" or master_ok)]
    upcoming = [r for r in ranks if r["threshold"] is not None and r not in reached]
    current = reached[-1] if reached else None
    base = current["threshold"] if current else 0
    nxt = upcoming[0] if upcoming else None
    pct = 100 if not nxt else int(100 * (points - base) / max(1, nxt["threshold"] - base))
    cfg = await db.app_config.find_one({"key": "main"}, {"_id": 0}) or {}
    monthly = next((s for s in skills if s["slug"] == cfg.get("monthly_skill_slug")), None)
    return Overview(
        dog_id=dog_id, points=points,
        rank=RankInfo(title=current["title"], threshold=base) if current else RankInfo(),
        next_rank=NextRank(title=nxt["title"], threshold=nxt["threshold"], points_to_go=max(0, nxt["threshold"] - points)) if nxt else None,
        progress_pct=max(0, min(100, pct)),
        skills_unlocked=len([s for s in skills if s["slug"] in unlocked]),
        skills_total=len(skills),
        unlocked_skills=[SkillRef(slug=s["slug"], name=s["name"]) for s in skills if s["slug"] in unlocked],
        monthly_skill=SkillRef(slug=monthly["slug"], name=monthly["name"], description=monthly["description"]) if monthly else None,
        activity=Activity(
            assessments_booked=await db.assessment_bookings.count_documents({"dog_id": dog_id, "status": "confirmed"}),
            walks_booked=await db.walk_bookings.count_documents({"dog_id": dog_id, "status": "confirmed"}),
            walks_attended=await db.walk_bookings.count_documents({"dog_id": dog_id, "attended": True}),
            skills_passed=await db.skill_passes.count_documents({"dog_id": dog_id}),
        ),
    )


@router.get("/dogs/{dog_id}/achievements")
async def dog_achievements(dog_id: str, member: dict = Depends(current_member)):
    await _get_dog(dog_id, member)
    docs = await db.achievements.find({"dog_id": dog_id}, {"_id": 0, "user_id": 0}).sort("created_at", -1).to_list(200)
    for d in docs:
        if d.get("created_at") and d["created_at"].tzinfo is None:
            d["created_at"] = d["created_at"].replace(tzinfo=timezone.utc)
    return docs
