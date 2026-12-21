"""Training Pods: small accountability groups around one training objective.
Visibility: a pod's members, sessions, check-ins and chat are visible only to its active
members and admins (non-members get 404). Progress of a member who turned sharing off
is hidden from everyone but themselves and admins."""

import uuid
from datetime import date, datetime, timedelta, timezone

import requests
from fastapi import APIRouter, Depends, File, Form, HTTPException, Response, UploadFile
from pymongo.errors import DuplicateKeyError
from starlette.concurrency import run_in_threadpool

from lib.auth import current_member, require_role
from lib.certificate import render_certificate
from lib.dates import today_iso
from lib.db import db
from models.pods import (POD_CATEGORIES, AssignIn, CheckIn, CheckInIn, JoinIn, MessageIn, Notification,
                         PodDetail, PodIn, PodMemberDog, PodMemberView, PodMessage, PodSummary, Report,
                         ReportIn, ResolveIn, ShareIn, TrainingLog, TrainingLogIn)
from storage import APP_NAME, get_object, put_object

router = APIRouter()
MAX_VIDEO_BYTES = 50 * 1024 * 1024
MEDIA_TYPES = {"mp4": "video/mp4", "mov": "video/quicktime", "webm": "video/webm",
               "jpg": "image/jpeg", "jpeg": "image/jpeg", "png": "image/png", "webp": "image/webp"}


# ---------- helpers ----------
def _today() -> date:
    return date.fromisoformat(today_iso())


def _d(v) -> date:
    return v if isinstance(v, date) else date.fromisoformat(str(v)[:10])


def _timing(pod: dict) -> tuple[str, int, date]:
    start = _d(pod["start_date"])
    end = start + timedelta(days=7 * pod["duration_weeks"] - 1)
    today = _today()
    if pod.get("cancelled"):
        status = "cancelled"
    elif today < start:
        status = "open"
    elif today <= end:
        status = "active"
    else:
        status = "completed"
    week = 0 if today < start else min(pod["duration_weeks"], (today - start).days // 7 + 1)
    return status, week, end


async def notify(user_id: str, text: str, link: str = "") -> None:
    await db.notifications.insert_one({"id": str(uuid.uuid4()), "user_id": user_id, "text": text, "link": link,
                                       "read": False, "created_at": datetime.now(timezone.utc)})


async def _members(pod_id: str) -> list[dict]:
    return await db.pod_members.find({"pod_id": pod_id, "status": "active"}, {"_id": 0}).to_list(10)


async def _participation(pod: dict, members: list[dict], week: int) -> int:
    if not members or week == 0:
        return 0
    done = await db.pod_checkins.count_documents({"pod_id": pod["id"], "user_id": {"$in": [m["user_id"] for m in members]}})
    return min(100, int(100 * done / (len(members) * week)))


async def _unlocked_by_dog(user_id: str) -> dict[str, set[str]]:
    from lib.progress import active_skills, unlocked_slugs
    skills = await active_skills()
    return {d["id"]: await unlocked_slugs(d["id"], skills)
            for d in await db.dogs.find({"owner_id": user_id}, {"_id": 0, "id": 1}).to_list(50)}


def _eligible(pod: dict, unlocked: dict[str, set[str]]) -> list[str]:
    """Dogs that may join: the pod's skill must be unlocked for that dog (pods without a skill are open to every dog)."""
    return [d for d, slugs in unlocked.items() if not pod.get("skill_slug") or pod["skill_slug"] in slugs]


async def _summary(pod: dict, me: dict, members: list[dict] | None = None, unlocked: dict[str, set[str]] | None = None) -> PodSummary:
    members = members if members is not None else await _members(pod["id"])
    unlocked = unlocked if unlocked is not None else await _unlocked_by_dog(me["user_id"])
    status, week, end = _timing(pod)
    mine = next((m for m in members if m["user_id"] == me["user_id"]), None)
    return PodSummary(
        id=pod["id"], name=pod["name"], objective=pod["objective"], category=pod["category"],
        skill_slug=pod.get("skill_slug"), start_date=_d(pod["start_date"]), end_date=end,
        duration_weeks=pod["duration_weeks"], capacity=pod["capacity"],
        weekly_target_sessions=pod.get("weekly_target_sessions", 3), status=status, current_week=week,
        member_count=len(members), participation_pct=await _participation(pod, members, week),
        is_member=bool(mine), my_dog_id=mine["dog_id"] if mine else None,
        my_completed=bool(mine and mine.get("completed_at")),
        eligible_dog_ids=_eligible(pod, unlocked),
    )


async def _pod_for_member(pod_id: str, me: dict) -> tuple[dict, list[dict]]:
    """The pod if the caller is an active member (or admin); 404 otherwise."""
    pod = await db.pods.find_one({"id": pod_id, "is_deleted": {"$ne": True}}, {"_id": 0})
    if not pod:
        raise HTTPException(404, "Pod not found")
    members = await _members(pod_id)
    if me["role"] != "admin" and not any(m["user_id"] == me["user_id"] for m in members):
        raise HTTPException(404, "Pod not found")
    return pod, members


def _first_name(u: dict | None) -> str:
    if not u:
        return "Member"
    return u.get("first_name") or (u.get("email", "").split("@")[0] or "Member")


async def _dog_busy(dog_id: str, exclude_pod: str | None = None) -> bool:
    """A dog may be in only one unfinished pod at a time."""
    for m in await db.pod_members.find({"dog_id": dog_id, "status": "active", "completed_at": None}, {"_id": 0}).to_list(20):
        if m["pod_id"] == exclude_pod:
            continue
        pod = await db.pods.find_one({"id": m["pod_id"], "is_deleted": {"$ne": True}}, {"_id": 0})
        if pod and _timing(pod)[0] in ("open", "active"):
            return True
    return False


async def _add_member(pod: dict, user_id: str, dog_id: str) -> None:
    status, week, _ = _timing(pod)
    if status not in ("open", "active") or week > 1:
        raise HTTPException(400, "This pod is no longer taking new members")
    members = await _members(pod["id"])
    if any(m["user_id"] == user_id for m in members):
        raise HTTPException(409, "Already in this pod")
    if len(members) >= pod["capacity"]:
        raise HTTPException(409, "This pod is full")
    if not await db.dogs.find_one({"id": dog_id, "owner_id": user_id}):
        raise HTTPException(404, "Dog not found")
    if await _dog_busy(dog_id):
        raise HTTPException(409, "This dog is already in an active pod. Finish that challenge first.")
    await db.pod_members.update_one(
        {"pod_id": pod["id"], "user_id": user_id},
        {"$set": {"pod_id": pod["id"], "user_id": user_id, "dog_id": dog_id, "status": "active",
                  "share_progress": True, "completed_at": None, "joined_at": datetime.now(timezone.utc)},
         "$setOnInsert": {"id": str(uuid.uuid4())}},
        upsert=True)


# ---------- member routes ----------
@router.get("/pods/categories")
async def pod_categories():
    return POD_CATEGORIES


@router.get("/pods", response_model=list[PodSummary])
async def list_pods(me: dict = Depends(current_member)):
    """My pods plus pods still open to join."""
    my_ids = [m["pod_id"] for m in await db.pod_members.find({"user_id": me["user_id"], "status": "active"}, {"_id": 0}).to_list(100)]
    pods = await db.pods.find({"is_deleted": {"$ne": True}, "$or": [{"id": {"$in": my_ids}}, {"cancelled": {"$ne": True}}]}, {"_id": 0}).sort("start_date", 1).to_list(200)
    out = []
    unlocked = await _unlocked_by_dog(me["user_id"])
    for p in pods:
        s = await _summary(p, me, unlocked=unlocked)
        # pods to join are only shown for skills one of your dogs has unlocked; your own pods always show
        if s.is_member or (s.eligible_dog_ids and s.status in ("open", "active") and s.current_week <= 1 and s.member_count < s.capacity):
            out.append(s)
    return out


@router.get("/pods/{pod_id}", response_model=PodDetail)
async def get_pod(pod_id: str, me: dict = Depends(current_member)):
    pod, members = await _pod_for_member(pod_id, me)
    summary = await _summary(pod, me, members)
    users = {u["user_id"]: u for u in await db.users.find({"user_id": {"$in": [m["user_id"] for m in members]}}, {"_id": 0}).to_list(10)}
    dogs = {d["id"]: d for d in await db.dogs.find({"id": {"$in": [m["dog_id"] for m in members]}}, {"_id": 0}).to_list(10)}
    views = []
    for m in members:
        is_me = m["user_id"] == me["user_id"]
        visible = is_me or m.get("share_progress", True) or me["role"] == "admin"
        d = dogs.get(m["dog_id"])
        views.append(PodMemberView(
            user_id=m["user_id"], first_name=_first_name(users.get(m["user_id"])), is_me=is_me,
            dog=PodMemberDog(id=d["id"], name=d["name"], breed=d.get("breed", ""), has_photo=bool(d.get("photo_path"))) if d else None,
            share_progress=m.get("share_progress", True), progress_visible=visible,
            checkins_done=await db.pod_checkins.count_documents({"pod_id": pod_id, "user_id": m["user_id"]}) if visible else None,
            sessions_logged=await db.training_logs.count_documents({"pod_id": pod_id, "owner_id": m["user_id"], "is_deleted": {"$ne": True}}) if visible else None,
            completed=bool(m.get("completed_at")) if visible else None,
        ))
    mine = next((m for m in members if m["user_id"] == me["user_id"]), None)
    my_checkins = await db.pod_checkins.find({"pod_id": pod_id, "user_id": me["user_id"]}, {"_id": 0}).sort("week", 1).to_list(20)
    return PodDetail(**summary.model_dump(), members=views,
                     my_share_progress=mine.get("share_progress", True) if mine else True,
                     my_checkins=[CheckIn(**c) for c in my_checkins],
                     current_week_checked_in=any(c["week"] == summary.current_week for c in my_checkins))


@router.post("/pods/{pod_id}/join", response_model=PodSummary)
async def join_pod(pod_id: str, body: JoinIn, me: dict = Depends(current_member)):
    pod = await db.pods.find_one({"id": pod_id, "is_deleted": {"$ne": True}}, {"_id": 0})
    if not pod:
        raise HTTPException(404, "Pod not found")
    if body.dog_id not in _eligible(pod, await _unlocked_by_dog(me["user_id"])):
        raise HTTPException(403, "Unlock this pod's skill for that dog before joining")
    await _add_member(pod, me["user_id"], body.dog_id)
    return await _summary(pod, me)


@router.post("/pods/{pod_id}/leave", status_code=204)
async def leave_pod(pod_id: str, me: dict = Depends(current_member)):
    res = await db.pod_members.update_one({"pod_id": pod_id, "user_id": me["user_id"], "status": "active"},
                                          {"$set": {"status": "left", "left_at": datetime.now(timezone.utc)}})
    if res.matched_count == 0:
        raise HTTPException(404, "You are not in this pod")
    return Response(status_code=204)


@router.patch("/pods/{pod_id}/me", status_code=204)
async def set_share(pod_id: str, body: ShareIn, me: dict = Depends(current_member)):
    res = await db.pod_members.update_one({"pod_id": pod_id, "user_id": me["user_id"], "status": "active"},
                                          {"$set": {"share_progress": body.share_progress}})
    if res.matched_count == 0:
        raise HTTPException(404, "You are not in this pod")
    return Response(status_code=204)


async def _require_my_membership(pod_id: str, me: dict) -> tuple[dict, dict]:
    pod = await db.pods.find_one({"id": pod_id, "is_deleted": {"$ne": True}}, {"_id": 0})
    mine = await db.pod_members.find_one({"pod_id": pod_id, "user_id": me["user_id"], "status": "active"}, {"_id": 0})
    if not pod or not mine:
        raise HTTPException(404, "Pod not found")
    return pod, mine


@router.post("/pods/{pod_id}/checkins", response_model=CheckIn, status_code=201)
async def check_in(pod_id: str, body: CheckInIn, me: dict = Depends(current_member)):
    pod, mine = await _require_my_membership(pod_id, me)
    status, week, _ = _timing(pod)
    if status != "active":
        raise HTTPException(400, "Check-ins open once the challenge has started")
    doc = {"id": str(uuid.uuid4()), "pod_id": pod_id, "user_id": me["user_id"], "dog_id": mine["dog_id"],
           "week": week, **body.model_dump(), "created_at": datetime.now(timezone.utc)}
    try:
        await db.pod_checkins.insert_one(doc.copy())
    except DuplicateKeyError:
        raise HTTPException(409, f"You've already checked in for week {week}")
    done = await db.pod_checkins.count_documents({"pod_id": pod_id, "user_id": me["user_id"]})
    if done >= pod["duration_weeks"] and not mine.get("completed_at"):
        await db.pod_members.update_one({"id": mine["id"]}, {"$set": {"completed_at": datetime.now(timezone.utc)}})
        try:  # completion recognition, once per dog per pod (feeds the Adventure Passport later)
            await db.achievements.insert_one({"id": str(uuid.uuid4()), "key": f"pod-graduate:{pod_id}:{mine['dog_id']}",
                                              "badge": "wild-hound-graduate", "title": "Wild Hound Graduate",
                                              "detail": pod["name"], "user_id": me["user_id"], "dog_id": mine["dog_id"],
                                              "created_at": datetime.now(timezone.utc)})
        except DuplicateKeyError:
            pass
        await notify(me["user_id"], f"Challenge complete! You finished “{pod['name']}”.", f"/connect/pods/{pod_id}")
    return CheckIn(**doc)


@router.get("/pods/{pod_id}/sessions", response_model=list[TrainingLog])
async def pod_sessions(pod_id: str, me: dict = Depends(current_member)):
    _, members = await _pod_for_member(pod_id, me)
    visible = [m["user_id"] for m in members
               if m["user_id"] == me["user_id"] or m.get("share_progress", True) or me["role"] == "admin"]
    docs = await db.training_logs.find({"pod_id": pod_id, "owner_id": {"$in": visible}, "is_deleted": {"$ne": True}}, {"_id": 0}).sort("date", -1).to_list(500)
    return [TrainingLog(**d) for d in docs]


@router.post("/pods/{pod_id}/sessions", response_model=TrainingLog, status_code=201)
async def log_pod_session(pod_id: str, body: TrainingLogIn, me: dict = Depends(current_member)):
    pod, mine = await _require_my_membership(pod_id, me)
    if _timing(pod)[0] != "active":
        raise HTTPException(400, "Sessions can be logged once the challenge has started")
    dog = await db.dogs.find_one({"id": mine["dog_id"]}, {"_id": 0})
    log = TrainingLog(owner_id=me["user_id"], owner_name=_first_name(me), dog_id=mine["dog_id"],
                      dog_name=dog["name"] if dog else "", pod_id=pod_id, skill_slug=pod.get("skill_slug"), **body.model_dump())
    await db.training_logs.insert_one({**log.model_dump(), "date": body.date.isoformat()})
    from lib.progress import sync_log_points
    await sync_log_points(log.dog_id, body.date.isoformat())
    if await db.training_logs.count_documents({"dog_id": mine["dog_id"], "is_deleted": {"$ne": True}}) >= 10:
        try:
            await db.achievements.insert_one({"id": str(uuid.uuid4()), "key": f"consistency-club:{mine['dog_id']}",
                                              "badge": "consistency-club", "title": "Consistency Club",
                                              "detail": "10 training sessions logged", "user_id": me["user_id"],
                                              "dog_id": mine["dog_id"], "created_at": datetime.now(timezone.utc)})
            await notify(me["user_id"], f"{log.dog_name} joined the Consistency Club — 10 sessions logged!", "/progress/passport")
        except DuplicateKeyError:
            pass
    return log


@router.get("/pods/{pod_id}/certificate")
async def pod_certificate(pod_id: str, me: dict = Depends(current_member)):
    """Graduation certificate for the caller's own completed membership of this pod."""
    pod = await db.pods.find_one({"id": pod_id}, {"_id": 0})
    mine = await db.pod_members.find_one({"pod_id": pod_id, "user_id": me["user_id"]}, {"_id": 0})
    if not pod or not mine:
        raise HTTPException(404, "Pod not found")
    if not mine.get("completed_at"):
        raise HTTPException(403, "The certificate unlocks once you've completed every weekly check-in")
    dog = await db.dogs.find_one({"id": mine["dog_id"]}, {"_id": 0})
    if not dog:
        raise HTTPException(404, "This dog's profile has been removed")
    ach = await db.achievements.find_one({"key": f"pod-graduate:{pod_id}:{mine['dog_id']}"}, {"_id": 0}) or {}
    owner = " ".join(x for x in [me.get("first_name"), me.get("last_name")] if x) or _first_name(me)
    pdf = await run_in_threadpool(
        render_certificate, dog_name=dog["name"], owner_name=owner, pod_name=pod["name"], category=pod["category"],
        weeks=pod["duration_weeks"], completed_at=mine["completed_at"], certificate_id=ach.get("id", mine.get("id", pod_id)))
    safe = "".join(ch for ch in dog["name"] if ch.isalnum() or ch in "-_") or "dog"
    return Response(content=pdf, media_type="application/pdf",
                    headers={"Content-Disposition": f'attachment; filename="wild-hound-certificate-{safe}.pdf"'})


# ---------- discussion ----------
async def _message_view(docs: list[dict], me: dict) -> list[PodMessage]:
    users = {u["user_id"]: u for u in await db.users.find({"user_id": {"$in": list({d["user_id"] for d in docs})}}, {"_id": 0}).to_list(50)}
    return [PodMessage(**d, author_name=_first_name(users.get(d["user_id"])), is_me=d["user_id"] == me["user_id"]) for d in docs]


@router.get("/pods/{pod_id}/messages", response_model=list[PodMessage])
async def list_messages(pod_id: str, me: dict = Depends(current_member)):
    await _pod_for_member(pod_id, me)
    docs = await db.pod_messages.find({"pod_id": pod_id, "is_deleted": False}, {"_id": 0}).sort("created_at", -1).to_list(200)
    return await _message_view(list(reversed(docs)), me)


@router.post("/pods/{pod_id}/messages", response_model=PodMessage, status_code=201)
async def post_message(pod_id: str, body: MessageIn, me: dict = Depends(current_member)):
    await _require_my_membership(pod_id, me)
    doc = {"id": str(uuid.uuid4()), "pod_id": pod_id, "user_id": me["user_id"], "text": body.text.strip(),
           "media_id": None, "media_type": None, "is_deleted": False, "created_at": datetime.now(timezone.utc)}
    await db.pod_messages.insert_one(doc.copy())
    return (await _message_view([doc], me))[0]


@router.post("/pods/{pod_id}/messages/media", response_model=PodMessage, status_code=201)
async def post_media(pod_id: str, file: UploadFile = File(...), text: str = Form(""), me: dict = Depends(current_member)):
    await _require_my_membership(pod_id, me)
    ext = file.filename.rsplit(".", 1)[-1].lower() if "." in (file.filename or "") else ""
    if ext not in MEDIA_TYPES:
        raise HTTPException(415, "Please share an MP4, MOV or WEBM video, or a JPG/PNG/WEBP photo")
    data = await file.read()
    if len(data) > MAX_VIDEO_BYTES:
        raise HTTPException(413, "That file is too large (max 50 MB). Try a shorter clip.")
    path = f"{APP_NAME}/pods/{pod_id}/{uuid.uuid4()}.{ext}"
    try:
        result = await run_in_threadpool(put_object, path, data, MEDIA_TYPES[ext])
    except requests.RequestException:
        raise HTTPException(502, "Upload failed. Please try again shortly.")
    file_id = str(uuid.uuid4())
    await db.files.insert_one({"id": file_id, "owner_id": me["user_id"], "pod_id": pod_id, "storage_path": result["path"],
                               "original_filename": file.filename, "content_type": MEDIA_TYPES[ext],
                               "size": result.get("size", len(data)), "is_deleted": False,
                               "created_at": datetime.now(timezone.utc)})
    doc = {"id": str(uuid.uuid4()), "pod_id": pod_id, "user_id": me["user_id"], "text": text.strip()[:2000],
           "media_id": file_id, "media_type": MEDIA_TYPES[ext], "is_deleted": False, "created_at": datetime.now(timezone.utc)}
    await db.pod_messages.insert_one(doc.copy())
    return (await _message_view([doc], me))[0]


@router.get("/pods/{pod_id}/media/{file_id}")
async def get_media(pod_id: str, file_id: str, me: dict = Depends(current_member)):
    await _pod_for_member(pod_id, me)
    rec = await db.files.find_one({"id": file_id, "pod_id": pod_id, "is_deleted": False}, {"_id": 0})
    if not rec:
        raise HTTPException(404, "File not found")
    try:
        data, _ = await run_in_threadpool(get_object, rec["storage_path"])
    except requests.RequestException:
        raise HTTPException(404, "File unavailable")
    return Response(content=data, media_type=rec["content_type"], headers={"Cache-Control": "private, max-age=3600"})


@router.post("/pods/{pod_id}/messages/{message_id}/report", status_code=201)
async def report_message(pod_id: str, message_id: str, body: ReportIn, me: dict = Depends(current_member)):
    pod, _ = await _pod_for_member(pod_id, me)
    msg = await db.pod_messages.find_one({"id": message_id, "pod_id": pod_id, "is_deleted": False}, {"_id": 0})
    if not msg:
        raise HTTPException(404, "Message not found")
    await db.reports.insert_one({"id": str(uuid.uuid4()), "kind": "pod_message", "target_id": message_id, "pod_id": pod_id,
                                 "reporter_id": me["user_id"], "reason": body.reason.strip(), "status": "open",
                                 "created_at": datetime.now(timezone.utc)})
    return {"ok": True}


# ---------- notifications ----------
@router.get("/notifications", response_model=list[Notification])
async def list_notifications(me: dict = Depends(current_member)):
    docs = await db.notifications.find({"user_id": me["user_id"]}, {"_id": 0}).sort("created_at", -1).to_list(30)
    return [Notification(**d) for d in docs]


@router.post("/notifications/read-all", status_code=204)
async def read_all(me: dict = Depends(current_member)):
    await db.notifications.update_many({"user_id": me["user_id"], "read": False}, {"$set": {"read": True}})
    return Response(status_code=204)


# ---------- admin ----------
@router.get("/admin/pods", response_model=list[PodDetail])
async def admin_pods(admin: dict = Depends(require_role("admin"))):
    pods = await db.pods.find({"is_deleted": {"$ne": True}}, {"_id": 0}).sort("start_date", -1).to_list(500)
    return [await get_pod(p["id"], admin) for p in pods]


@router.post("/admin/pods", response_model=PodSummary, status_code=201)
async def create_pod(body: PodIn, admin: dict = Depends(require_role("admin"))):
    if body.skill_slug and not await db.skills.find_one({"slug": body.skill_slug}):
        raise HTTPException(404, "Skill not found")
    doc = {"id": str(uuid.uuid4()), **body.model_dump(), "start_date": body.start_date.isoformat(),
           "cancelled": False, "created_by": admin["user_id"], "created_at": datetime.now(timezone.utc)}
    await db.pods.insert_one(doc.copy())
    return await _summary(doc, admin, [])


@router.put("/admin/pods/{pod_id}", response_model=PodSummary)
async def update_pod(pod_id: str, body: PodIn, admin: dict = Depends(require_role("admin"))):
    pod = await db.pods.find_one({"id": pod_id, "is_deleted": {"$ne": True}}, {"_id": 0})
    if not pod:
        raise HTTPException(404, "Pod not found")
    if body.capacity < len(await _members(pod_id)):
        raise HTTPException(400, "Capacity can't be below the current number of members")
    changes = {**body.model_dump(), "start_date": body.start_date.isoformat()}
    await db.pods.update_one({"id": pod_id}, {"$set": changes})
    return await _summary({**pod, **changes}, admin)


@router.post("/admin/pods/{pod_id}/cancel", status_code=204)
async def cancel_pod(pod_id: str, _: dict = Depends(require_role("admin"))):
    pod = await db.pods.find_one({"id": pod_id, "is_deleted": {"$ne": True}}, {"_id": 0})
    if not pod:
        raise HTTPException(404, "Pod not found")
    await db.pods.update_one({"id": pod_id}, {"$set": {"cancelled": True}})
    for m in await _members(pod_id):
        await notify(m["user_id"], f"The training pod “{pod['name']}” has been cancelled.", "/connect")
    return Response(status_code=204)


@router.delete("/admin/pods/{pod_id}", status_code=204)
async def delete_pod(pod_id: str, _: dict = Depends(require_role("admin"))):
    """Remove a pod that isn't running (upcoming, cancelled or finished). Graduates keep their certificates."""
    pod = await db.pods.find_one({"id": pod_id, "is_deleted": {"$ne": True}}, {"_id": 0})
    if not pod:
        raise HTTPException(404, "Pod not found")
    status, _w, _e = _timing(pod)
    if status == "active" and not pod.get("cancelled"):
        raise HTTPException(409, "This pod is running — cancel it first, then delete it")
    for m in await _members(pod_id):
        if status != "completed":
            await notify(m["user_id"], f"The training pod “{pod['name']}” has been removed.", "/connect")
    await db.pod_members.update_many({"pod_id": pod_id, "status": "active", "completed_at": None}, {"$set": {"status": "removed"}})
    await db.pods.update_one({"id": pod_id}, {"$set": {"is_deleted": True, "deleted_at": datetime.now(timezone.utc)}})
    return Response(status_code=204)


@router.post("/admin/pods/{pod_id}/members", status_code=201)
async def assign_member(pod_id: str, body: AssignIn, _: dict = Depends(require_role("admin"))):
    pod = await db.pods.find_one({"id": pod_id, "is_deleted": {"$ne": True}}, {"_id": 0})
    if not pod:
        raise HTTPException(404, "Pod not found")
    await _add_member(pod, body.user_id, body.dog_id)
    await notify(body.user_id, f"You've been added to the training pod “{pod['name']}”.", f"/connect/pods/{pod_id}")
    return {"ok": True}


@router.delete("/admin/pods/{pod_id}/members/{user_id}", status_code=204)
async def remove_member(pod_id: str, user_id: str, _: dict = Depends(require_role("admin"))):
    res = await db.pod_members.update_one({"pod_id": pod_id, "user_id": user_id, "status": "active"},
                                          {"$set": {"status": "removed", "left_at": datetime.now(timezone.utc)}})
    if res.matched_count == 0:
        raise HTTPException(404, "Member not in pod")
    return Response(status_code=204)


@router.get("/admin/reports", response_model=list[Report])
async def list_reports(_: dict = Depends(require_role("admin"))):
    docs = await db.reports.find({}, {"_id": 0}).sort("created_at", -1).to_list(500)
    out = []
    for d in docs:
        pack = d.get("kind") == "pack_message"
        msg = await db[("pack_messages" if pack else "pod_messages")].find_one({"id": d["target_id"]}, {"_id": 0}) or {}
        pod = await db[("packs" if pack else "pods")].find_one({"id": d["pod_id"]}, {"_id": 0}) or {}
        rep = await db.users.find_one({"user_id": d["reporter_id"]}, {"_id": 0}) or {}
        author = await db.users.find_one({"user_id": msg.get("user_id")}, {"_id": 0}) if msg else None
        out.append(Report(**d, pod_name=pod.get("name", ""), reporter_email=rep.get("email", ""),
                          message_text=msg.get("text", "") or ("[media]" if msg.get("media_id") else ""),
                          message_author=_first_name(author) if author else ""))
    return out


@router.post("/admin/reports/{report_id}/resolve", status_code=204)
async def resolve_report(report_id: str, body: ResolveIn, _: dict = Depends(require_role("admin"))):
    rep = await db.reports.find_one({"id": report_id}, {"_id": 0})
    if not rep:
        raise HTTPException(404, "Report not found")
    if body.action == "remove_message":
        coll = "pack_messages" if rep.get("kind") == "pack_message" else "pod_messages"
        await db[coll].update_one({"id": rep["target_id"]}, {"$set": {"is_deleted": True}})
    await db.reports.update_one({"id": report_id}, {"$set": {"status": "removed" if body.action == "remove_message" else "dismissed"}})
    return Response(status_code=204)


# ---------- housekeeping: minimum size + at least one open pod per skill ----------
MIN_POD = 2
AUTO_WEEKS, AUTO_CAPACITY, AUTO_TARGET = 4, 5, 3
SKILL_CATEGORY = {
    "loose-lead-legends": "Loose Lead Walking", "close-and-behind": "Loose Lead Walking",
    "reliable-recalls": "Recall", "emergency-stop-check-in": "Recall",
    "livestock-calm": "Calm Around Distractions", "polite-passes-dogs": "Calm Around Distractions",
    "polite-passes-people": "Calm Around Distractions", "food-manners": "Calm Around Distractions",
    "settle-and-wait": "Confidence Building", "crate-or-car-calm": "Confidence Building",
    "handling-and-vet-confidence": "Confidence Building", "muzzle-training": "Confidence Building",
}


def _next_start(after: date) -> date:
    """The first Monday at least a week after `after`, so people have time to join."""
    d = after + timedelta(days=7)
    return d + timedelta(days=(7 - d.weekday()) % 7)


async def _open_pod_for(skill: dict, exclude: str = "") -> dict:
    """An upcoming pod for this skill with a free place; creates one if needed."""
    today = _today()
    for pod in await db.pods.find({"skill_slug": skill["slug"], "cancelled": {"$ne": True}, "is_deleted": {"$ne": True},
                                   "id": {"$ne": exclude}}, {"_id": 0}).sort("start_date", 1).to_list(50):
        if _d(pod["start_date"]) > today and len(await _members(pod["id"])) < pod["capacity"]:
            return pod
    starts = [_d(p["start_date"]) for p in await db.pods.find(
        {"skill_slug": skill["slug"], "cancelled": {"$ne": True}, "is_deleted": {"$ne": True}}, {"_id": 0, "start_date": 1}).to_list(50)]
    start = _next_start(max([today, *[s for s in starts if s > today]]))
    doc = {"id": str(uuid.uuid4()), "name": f"{skill['name']} Pod — {start.strftime('%-d %b')}",
           "objective": f"Work through {skill['name']} together: {skill.get('description', '')}".strip()[:600],
           "category": SKILL_CATEGORY.get(skill["slug"], "Outdoor Adventure Skills"), "skill_slug": skill["slug"],
           "start_date": start.isoformat(), "duration_weeks": AUTO_WEEKS, "capacity": AUTO_CAPACITY,
           "weekly_target_sessions": AUTO_TARGET, "cancelled": False, "auto_created": True,
           "created_by": "system", "created_at": datetime.now(timezone.utc)}
    await db.pods.insert_one(doc.copy())
    return doc


async def pod_housekeeping() -> None:
    today = _today()
    skills = {s["slug"]: s for s in await db.skills.find({"active": {"$ne": False}}, {"_id": 0}).to_list(50)}
    # 1) pods that have reached their start date with fewer than 2 members: move everyone to the next pod for that skill
    for pod in await db.pods.find({"cancelled": {"$ne": True}, "is_deleted": {"$ne": True}, "min_checked": {"$ne": True},
                                   # only pods starting now (today, or yesterday if a run was missed) — pods already under way keep running
                                   "start_date": {"$lte": today.isoformat(), "$gte": (today - timedelta(days=1)).isoformat()}},
                                  {"_id": 0}).to_list(500):
        members = await _members(pod["id"])
        if len(members) >= MIN_POD or pod.get("skill_slug") not in skills:
            await db.pods.update_one({"id": pod["id"]}, {"$set": {"min_checked": True}})
            continue
        await db.pods.update_one({"id": pod["id"]}, {"$set": {"cancelled": True, "min_checked": True, "cancel_reason": "not_enough_members"}})
        for m in members:
            await db.pod_members.update_one({"pod_id": pod["id"], "user_id": m["user_id"]}, {"$set": {"status": "moved"}})
            target = await _open_pod_for(skills[pod["skill_slug"]], exclude=pod["id"])
            try:
                await _add_member(target, m["user_id"], m["dog_id"])
                msg = (f"Not enough members joined “{pod['name']}”, so we've moved you to “{target['name']}”, "
                       f"starting {_d(target['start_date']).strftime('%-d %B')}.")
            except HTTPException:
                msg = f"Not enough members joined “{pod['name']}”, so it won't run. Join another pod from Connect."
            await notify(m["user_id"], msg, f"/connect/pods/{target['id']}")
    # 2) every skill always has at least one upcoming pod open to join
    for skill in skills.values():
        await _open_pod_for(skill)


async def housekeeping_loop() -> None:
    import asyncio
    import logging
    while True:
        try:
            await pod_housekeeping()
        except Exception as exc:  # keep the loop alive
            logging.getLogger(__name__).error("pod housekeeping: %s", exc)
        await asyncio.sleep(3600)
