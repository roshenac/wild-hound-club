"""Phase 2 – training progression and practice logs.

Rules (agreed with the owner):
- A skill's levels open in order: Level n needs Level n-1 completed; Stretch Goal (5) needs Level 4.
- Members complete Levels 1-3 and the Stretch Goal by ticking every checklist item.
- Level 4 – Mastery goes to an admin for approval; approval passes the skill (Skill Master).
- Points come only from points_ledger with a unique source_key, so each level pays out once.
"""

import uuid
from datetime import date, datetime, timezone
from typing import Optional

import requests
from fastapi import APIRouter, Depends, File, HTTPException, Query, Response, UploadFile
from pydantic import BaseModel, Field
from starlette.concurrency import run_in_threadpool

from lib.auth import current_member, require_role
from lib import members
from lib import catalogue
from lib.db import db
from lib import progress
from lib.progress import sync_log_points, unlocked_slugs
from models.core import FavouriteIn, SkillDetail, Stage, UTCDateTime
from models.pods import LogMedia, PracticeLogIn, TrainingLog
from routers.pods import MEDIA_TYPES, MAX_VIDEO_BYTES, _first_name, notify
from storage import APP_NAME, get_object, put_object

router = APIRouter()
STRETCH = 5
MASTERY = 4
FALLBACK_CHECK = "I've worked through this level's objectives"


# ---------- models ----------
class StageState(BaseModel):
    number: int
    accessible: bool
    status: str  # locked | available | in_progress | pending_approval | completed
    checked: list[int] = []
    checklist: list[str]
    feedback: str = ""
    completed_at: Optional[UTCDateTime] = None


class SkillProgress(BaseModel):
    skill: SkillDetail
    unlocked: bool
    passed: bool
    stages: list[StageState]


class ChecksIn(BaseModel):
    checked: list[int]


class Approval(BaseModel):
    id: str
    dog_id: str
    dog_name: str
    owner_name: str
    owner_email: str
    skill_slug: str
    skill_name: str
    submitted_at: Optional[UTCDateTime] = None
    practice_logs: int


class DecisionIn(BaseModel):
    approve: bool
    feedback: str = Field("", max_length=1000)


class StageEdit(BaseModel):
    number: int
    points: int = Field(ge=0, le=500)
    objectives: str = Field("", max_length=4000)
    instructions: str = Field("", max_length=6000)
    exercises: list[str] = Field(default_factory=list, max_length=20)
    guidance: str = Field("", max_length=4000)


class SkillEdit(BaseModel):
    name: str = Field(min_length=2, max_length=80)
    description: str = Field(min_length=2, max_length=300)
    stages: list[StageEdit]


class BulkIds(BaseModel):
    ids: list[str] = Field(max_length=200)


# ---------- helpers ----------
async def _own_dog(dog_id: str, me: dict) -> dict:
    dog = await members.get_dog(dog_id, owner_id=None if me["role"] == "admin" else me["user_id"])
    if not dog:
        raise HTTPException(404, "Dog not found")
    return dog


async def _skill(slug: str) -> dict:
    s = await catalogue.get_skill(slug, active_only=True)
    if not s:
        raise HTTPException(404, "Skill not found")
    return s


def _checklist(stage: dict) -> list[str]:
    return [e for e in stage.get("exercises", []) if e.strip()] or [FALLBACK_CHECK]


async def _award(dog: dict, key: str, points: int, reason: str) -> None:
    if points <= 0:
        return
    await progress.award(dog, key, points, reason)  # idempotent — never twice


async def _achieve(dog: dict, key: str, badge: str, title: str, detail: str) -> None:
    await progress.achieve(dog["owner_id"], dog["id"], key, badge, title, detail)


async def _progress(dog: dict, skill: dict) -> SkillProgress:
    skills = await catalogue.list_skills()
    unlocked = skill["slug"] in await unlocked_slugs(dog["id"], skills)
    rows = await progress.stage_rows(dog["id"], skill["slug"])
    states, prev_done = [], True
    for st in sorted(skill["stages"], key=lambda s: s["number"]):
        n = st["number"]
        row = rows.get(n, {})
        accessible = unlocked and (prev_done if n != STRETCH else rows.get(MASTERY, {}).get("status") == "completed")
        status = row.get("status") or ("available" if accessible else "locked")
        if not accessible and status != "completed":
            status = "locked"
        states.append(StageState(number=n, accessible=accessible, status=status, checked=row.get("checked", []),
                                 checklist=_checklist(st), feedback=row.get("feedback", ""),
                                 completed_at=row.get("completed_at")))
        if n != STRETCH:
            prev_done = status == "completed"
    passed = bool(await progress.get_pass(dog["id"], skill["slug"]))
    return SkillProgress(skill=SkillDetail(**skill), unlocked=unlocked, passed=passed, stages=states)


def _state(p: SkillProgress, n: int) -> StageState:
    s = next((x for x in p.stages if x.number == n), None)
    if not s:
        raise HTTPException(404, "Level not found")
    if not s.accessible:
        raise HTTPException(403, "Complete the previous level first" if p.unlocked else "Unlock this skill first")
    return s


# ---------- progression ----------
@router.get("/dogs/{dog_id}/skills/{slug}/progress", response_model=SkillProgress)
async def skill_progress(dog_id: str, slug: str, me: dict = Depends(current_member)):
    return await _progress(await _own_dog(dog_id, me), await _skill(slug))


@router.put("/dogs/{dog_id}/skills/{slug}/stages/{n}/checks", response_model=SkillProgress)
async def set_checks(dog_id: str, slug: str, n: int, body: ChecksIn, me: dict = Depends(current_member)):
    dog, skill = await _own_dog(dog_id, {**me, "role": "member"}), await _skill(slug)
    s = _state(await _progress(dog, skill), n)
    if s.status in ("completed", "pending_approval"):
        raise HTTPException(409, "This level is already submitted")
    checked = sorted({i for i in body.checked if 0 <= i < len(s.checklist)})
    await progress.save_checks(dog_id, dog["owner_id"], slug, n, checked, "in_progress" if checked else "available")
    return await _progress(dog, skill)


@router.post("/dogs/{dog_id}/skills/{slug}/stages/{n}/complete", response_model=SkillProgress)
async def complete_stage(dog_id: str, slug: str, n: int, me: dict = Depends(current_member)):
    dog, skill = await _own_dog(dog_id, {**me, "role": "member"}), await _skill(slug)
    s = _state(await _progress(dog, skill), n)
    if s.status in ("completed", "pending_approval"):
        raise HTTPException(409, "This level is already submitted")
    if len(s.checked) < len(s.checklist):
        raise HTTPException(400, "Tick every item on the checklist first")
    stage = next(x for x in skill["stages"] if x["number"] == n)
    now = datetime.now(timezone.utc)
    if n == MASTERY:
        await progress.set_stage(dog_id, slug, n, status="pending_approval", submitted_at=now, feedback="")
        return await _progress(dog, skill)
    await progress.set_stage(dog_id, slug, n, status="completed", completed_at=now)
    await _award(dog, f"stage:{dog_id}:{slug}:{n}", stage["points"], f"{skill['name']} – {stage['title']}")
    if n == STRETCH:
        await _achieve(dog, f"stretch:{dog_id}:{slug}", "stretch-star", "Stretch Star", skill["name"])
    return await _progress(dog, skill)


@router.post("/dogs/{dog_id}/skills/{slug}/stages/{n}/undo", response_model=SkillProgress)
async def undo_stage(dog_id: str, slug: str, n: int, me: dict = Depends(current_member)):
    """Undo an accidental 'Complete level' (or withdraw a Mastery submission). Only the latest step can be undone:
    the next level must not be completed or submitted yet. Approved Mastery can only be changed by a trainer."""
    dog, skill = await _own_dog(dog_id, {**me, "role": "member"}), await _skill(slug)
    p = await _progress(dog, skill)
    s = _state(p, n)
    if n == MASTERY and s.status == "completed":
        raise HTTPException(409, "Mastery has been approved by a trainer — contact the Wild Hound team to change it")
    if s.status not in ("completed", "pending_approval"):
        raise HTTPException(409, "This level isn't completed")
    if n != STRETCH:
        later = [x for x in p.stages if x.number > n and x.number != STRETCH and x.status in ("completed", "pending_approval")]
        if later:
            raise HTTPException(409, "Undo the later level first")
    await progress.set_stage(dog_id, slug, n, status="in_progress", completed_at=None, submitted_at=None)
    await progress.revoke_points(f"stage:{dog_id}:{slug}:{n}")
    if n == STRETCH:
        await progress.revoke_achievement(f"stretch:{dog_id}:{slug}")
    return await _progress(dog, skill)


# ---------- admin: Mastery approvals + skill content ----------
@router.get("/admin/approvals", response_model=list[Approval])
async def approvals(_: dict = Depends(require_role("admin"))):
    rows = await progress.stage_rows_for(stage=MASTERY, status="pending_approval")
    out = []
    for r in rows:
        dog = await members.get_dog(r["dog_id"])
        if not dog:
            continue
        owner = await members.get_user(dog["owner_id"]) or {}
        skill = await catalogue.get_skill(r["skill_slug"]) or {}
        out.append(Approval(id=r["id"], dog_id=dog["id"], dog_name=dog["name"], owner_name=_first_name(owner),
                            owner_email=owner.get("email", ""), skill_slug=r["skill_slug"], skill_name=skill.get("name", r["skill_slug"]),
                            submitted_at=r.get("submitted_at"),
                            practice_logs=await progress.count_logs(dog_id=dog["id"], skill_slug=r["skill_slug"])))
    return out


@router.post("/admin/approvals/{approval_id}", status_code=204)
async def decide(approval_id: str, body: DecisionIn, admin: dict = Depends(require_role("admin"))):
    r = await progress.get_stage(approval_id, status="pending_approval")
    if not r:
        raise HTTPException(404, "Nothing waiting for approval")
    dog = await members.get_dog(r["dog_id"])
    skill = await catalogue.get_skill(r["skill_slug"])
    if not dog or not skill:
        raise HTTPException(404, "Dog or skill no longer exists")
    now = datetime.now(timezone.utc)
    if not body.approve:
        await progress.set_stage_by_id(approval_id, status="in_progress", feedback=body.feedback.strip())
        await notify(dog["owner_id"], f"{skill['name']} Mastery for {dog['name']} needs a little more work. See the trainer's feedback.", f"/skills/{skill['slug']}")
        return Response(status_code=204)
    await progress.set_stage_by_id(approval_id, status="completed", completed_at=now, approved_by=admin["user_id"],
                                   feedback=body.feedback.strip())
    stage = next(x for x in skill["stages"] if x["number"] == MASTERY)
    await _award(dog, f"stage:{dog['id']}:{skill['slug']}:{MASTERY}", stage["points"], f"{skill['name']} – {stage['title']}")
    await progress.add_pass(dog["id"], skill["slug"], "mastery_approval")
    await _achieve(dog, f"skill-master:{dog['id']}:{skill['slug']}", "skill-master", "Skill Master", skill["name"])
    await notify(dog["owner_id"], f"{dog['name']} passed {skill['name']}! Skill Master earned.", f"/skills/{skill['slug']}")
    return Response(status_code=204)


@router.put("/admin/skills/{slug}", response_model=SkillDetail)
async def edit_skill(slug: str, body: SkillEdit, _: dict = Depends(require_role("admin"))):
    skill = await _skill(slug)
    edits = {s.number: s for s in body.stages}
    stages = []
    for st in skill["stages"]:
        e = edits.get(st["number"])
        stages.append({**st, **(e.model_dump(exclude={"number"}) if e else {})})
    await catalogue.update_skill(slug, name=body.name.strip(), description=body.description.strip(), stages=stages)
    return SkillDetail(**{**skill, "name": body.name.strip(), "description": body.description.strip(), "stages": [Stage(**s) for s in stages]})


# ---------- practice logs ----------
@router.put("/skills/{slug}/favourite", status_code=204)
async def favourite_skill(slug: str, body: FavouriteIn, me: dict = Depends(current_member)):
    """Favourite skills are per member (shared across all their dogs) and are listed first."""
    if not await catalogue.get_skill(slug, active_only=True):
        raise HTTPException(404, "Skill not found")
    await members.set_favourite(me["user_id"], slug, body.favourite)
    return Response(status_code=204)


@router.delete("/training-logs/{log_id}", status_code=204)
async def delete_log(log_id: str, me: dict = Depends(current_member)):
    done = await progress.soft_delete_logs(me["user_id"], [log_id])
    if not done:
        raise HTTPException(404, "Session not found")
    await sync_log_points(*done[0])
    return Response(status_code=204)


@router.get("/training-logs", response_model=list[TrainingLog])
async def list_logs(dog_id: Optional[str] = None, skill_slug: Optional[str] = None,
                    date_from: Optional[date] = Query(None, alias="from"), date_to: Optional[date] = Query(None, alias="to"),
                    me: dict = Depends(current_member)):
    docs = await progress.list_logs(owner_id=me["user_id"], dog_id=dog_id or None, skill_slug=skill_slug or None,
                                    date_from=date_from, date_to=date_to)
    return [TrainingLog(**d) for d in docs]


async def _validate_log(body: PracticeLogIn, me: dict) -> dict:
    dog = await _own_dog(body.dog_id, {**me, "role": "member"})
    if body.skill_slug:
        skill = await _skill(body.skill_slug)
        if body.stage and body.stage not in {s["number"] for s in skill["stages"]}:
            raise HTTPException(400, "Unknown level")
    elif body.stage:
        raise HTTPException(400, "Choose a skill for this level")
    return dog


@router.post("/training-logs", response_model=TrainingLog, status_code=201)
async def create_log(body: PracticeLogIn, me: dict = Depends(current_member)):
    dog = await _validate_log(body, me)
    log = TrainingLog(owner_id=me["user_id"], owner_name=_first_name(me), dog_name=dog["name"], **body.model_dump())
    await progress.create_log(log.model_dump())
    await sync_log_points(dog["id"], body.date.isoformat())
    return log


@router.put("/training-logs/{log_id}", response_model=TrainingLog)
async def update_log(log_id: str, body: PracticeLogIn, me: dict = Depends(current_member)):
    doc = await progress.get_log(log_id, owner_id=me["user_id"])
    if not doc:
        raise HTTPException(404, "Log not found")
    dog = await _validate_log(body, me)
    changes = {**body.model_dump(), "date": body.date.isoformat(), "dog_name": dog["name"]}
    if doc.get("pod_id"):
        changes["dog_id"] = doc["dog_id"]  # pod sessions stay with the pod's dog
        changes["dog_name"] = doc.get("dog_name", "")
    await progress.update_log(log_id, **changes)
    for dog_id, day in {(doc["dog_id"], doc["date"]), (changes["dog_id"] if "dog_id" in changes else dog["id"], changes["date"])}:
        await sync_log_points(dog_id, day)
    return TrainingLog(**{**doc, **changes})


@router.post("/training-logs/bulk-delete", status_code=204)
async def bulk_delete(body: BulkIds, me: dict = Depends(current_member)):
    for dog_id, day in set(await progress.soft_delete_logs(me["user_id"], body.ids)):
        await sync_log_points(dog_id, day)
    return Response(status_code=204)


@router.post("/training-logs/{log_id}/media", response_model=TrainingLog)
async def add_log_media(log_id: str, file: UploadFile = File(...), me: dict = Depends(current_member)):
    doc = await progress.get_log(log_id, owner_id=me["user_id"])
    if not doc:
        raise HTTPException(404, "Log not found")
    if len(doc.get("media", [])) >= 6:
        raise HTTPException(400, "Up to 6 photos or videos per log")
    ext = file.filename.rsplit(".", 1)[-1].lower() if "." in (file.filename or "") else ""
    if ext not in MEDIA_TYPES:
        raise HTTPException(415, "Please add an MP4, MOV or WEBM video, or a JPG/PNG/WEBP photo")
    data = await file.read()
    if len(data) > MAX_VIDEO_BYTES:
        raise HTTPException(413, "That file is too large (max 50 MB)")
    try:
        result = await run_in_threadpool(put_object, f"{APP_NAME}/logs/{me['user_id']}/{uuid.uuid4()}.{ext}", data, MEDIA_TYPES[ext])
    except requests.RequestException:
        raise HTTPException(502, "Upload failed. Please try again shortly.")
    fid = await progress.add_log_media(log_id, me["user_id"], result["path"], file.filename or "", MEDIA_TYPES[ext],
                                       result.get("size", len(data)))
    media = doc.get("media", []) + [LogMedia(id=fid, content_type=MEDIA_TYPES[ext]).model_dump()]
    return TrainingLog(**{**doc, "media": media})


@router.get("/training-logs/{log_id}/media/{file_id}")
async def get_log_media(log_id: str, file_id: str, me: dict = Depends(current_member)):
    if not await progress.get_log(log_id, owner_id=None if me["role"] == "admin" else me["user_id"]):
        raise HTTPException(404, "Log not found")
    rec = await progress.get_log_file(log_id, file_id)
    if not rec:
        raise HTTPException(404, "File not found")
    try:
        data, _ = await run_in_threadpool(get_object, rec["storage_path"])
    except requests.RequestException:
        raise HTTPException(404, "File unavailable")
    return Response(content=data, media_type=rec["content_type"], headers={"Cache-Control": "private, max-age=3600"})


class UnlockIn(BaseModel):
    skill_slug: str


@router.post("/admin/dogs/{dog_id}/unlocks", status_code=201)
async def admin_unlock(dog_id: str, body: UnlockIn, admin: dict = Depends(require_role("admin"))):
    """Manual unlock (e.g. hill-walk freebie or goodwill). Awards the unlock points once."""
    dog = await members.get_dog(dog_id)
    skill = await _skill(body.skill_slug)
    if not dog:
        raise HTTPException(404, "Dog not found")
    if skill.get("default_unlocked"):
        raise HTTPException(409, "This skill is already open to every dog")
    if not await progress.unlock(dog, skill["slug"], "admin", granted_by=admin["user_id"]):
        raise HTTPException(409, "Already unlocked for this dog")
    cfg = await catalogue.get_config()
    await _award(dog, f"unlock:{dog_id}:{skill['slug']}", int(cfg.get("unlock_skill_points", 10)), f"Unlocked {skill['name']}")
    await notify(dog["owner_id"], f"{skill['name']} is now unlocked for {dog['name']}.", f"/skills/{skill['slug']}")
    return {"ok": True}


@router.get("/dogs/{dog_id}/skills/{slug}/certificate")
async def skill_certificate(dog_id: str, slug: str, me: dict = Depends(current_member)):
    """Skill Master certificate for the caller's own dog once all four formal levels are complete."""
    from lib.certificate import render_certificate
    dog = await _own_dog(dog_id, me)
    skill = await catalogue.get_skill(slug)
    passed = await progress.get_pass(dog_id, slug)
    if not skill:
        raise HTTPException(404, "Skill not found")
    if not passed:
        raise HTTPException(403, "The certificate unlocks once all four levels of this skill are complete")
    owner_doc = me if dog["owner_id"] == me["user_id"] else (await members.get_user(dog["owner_id"]) or {})
    owner = " ".join(x for x in [owner_doc.get("first_name"), owner_doc.get("last_name")] if x) or "their owner"
    done = passed.get("created_at") or passed.get("passed_at") or datetime.now(timezone.utc)
    pdf = await run_in_threadpool(
        render_certificate, dog_name=dog["name"], owner_name=owner, pod_name=skill["name"],
        category="Level 1 Foundation · Level 2 Developing · Level 3 Advanced · Level 4 Mastery", weeks=0,
        completed_at=done, certificate_id=passed.get("id", f"{dog_id}{slug}"),
        line=f"trained by {owner}, has mastered all four levels of the skill", badge="SKILL MASTER")
    safe = "".join(ch for ch in dog["name"] if ch.isalnum() or ch in "-_") or "dog"
    return Response(content=pdf, media_type="application/pdf",
                    headers={"Content-Disposition": f'attachment; filename="wild-hound-{slug}-{safe}.pdf"'})
