"""Admins can close new sign-ups; while closed, people join an interest waiting list instead (public, no account)."""
import uuid
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Request

from lib.auth import require_role, signups_open
from lib.db import db
from models.waitlist import SignupAdmin, SignupStatus, WaitlistArea, WaitlistEntry, WaitlistIn, WaitlistMap, WaitlistOut

router = APIRouter()
PER_IP_PER_HOUR = 10
_bg: set = set()  # keep background email tasks referenced until done


def now() -> datetime:
    return datetime.now(timezone.utc)


@router.get("/signup-status", response_model=SignupStatus)
async def signup_status():
    return SignupStatus(open=await signups_open())


@router.post("/waitlist", response_model=WaitlistOut)
async def join_waitlist(body: WaitlistIn, request: Request):
    ip = (request.headers.get("x-forwarded-for") or (request.client.host if request.client else "")).split(",")[0].strip()
    if await db.waitlist_attempts.count_documents({"ip": ip, "at": {"$gte": now() - timedelta(hours=1)}}) >= PER_IP_PER_HOUR:
        raise HTTPException(429, "Too many requests — please try again later")
    await db.waitlist_attempts.insert_one({"ip": ip, "at": now()})
    email = body.email.lower()
    res = await db.waitlist.update_one(
        {"email": email, "removed": {"$ne": True}},
        {"$set": {**body.model_dump(exclude={"email"}), "email": email, "updated_at": now()},
         "$setOnInsert": {"id": str(uuid.uuid4()), "created_at": now()}}, upsert=True)
    if res.upserted_id is not None:  # brand-new entry: friendly "you're on the list" email, in the background
        import asyncio
        from lib.mailers import send_waitlist_welcome
        entry = await db.waitlist.find_one({"_id": res.upserted_id}, {"_id": 0})
        _bg.add(t := asyncio.create_task(send_waitlist_welcome(entry)))
        t.add_done_callback(_bg.discard)
    return WaitlistOut(ok=True, already=res.upserted_id is None)


PACK_RADIUS_KM = 15


@router.get("/admin/waitlist/map", response_model=WaitlistMap)
async def waitlist_map(_: dict = Depends(require_role("admin"))):
    """Waiting-list people grouped by postcode district, with how many are close enough to form a pack."""
    from routers.community import MIN_PACK, _km as km, postcode_point

    def district_of(pc: str) -> str:  # "S10 2TN" / "s102tn" / "S10" -> "S10"
        p = "".join(pc.split()).upper()
        return p[:-3] if len(p) >= 5 else p
    docs = await db.waitlist.find({"removed": {"$ne": True}}, {"_id": 0, "name": 1, "postcode": 1}).to_list(5000)
    groups: dict[str, list[str]] = {}
    unplaced = 0
    for d in docs:
        dist = district_of(d.get("postcode", "")) if d.get("postcode") else ""
        if dist:
            groups.setdefault(dist, []).append(d["name"])
        else:
            unplaced += 1
    pts = {}
    for dist, names in groups.items():
        p = await postcode_point(dist)
        if p:
            pts[dist] = p
        else:
            unplaced += len(names)
    areas = []
    for dist, (lat, lng) in pts.items():
        nearby = sum(len(groups[o]) for o, q in pts.items() if km((lat, lng), q) <= PACK_RADIUS_KM)
        areas.append(WaitlistArea(district=dist, lat=lat, lng=lng, count=len(groups[dist]), nearby=nearby,
                                  pack_ready=nearby >= MIN_PACK, names=groups[dist][:20]))
    return WaitlistMap(areas=sorted(areas, key=lambda a: -a.nearby), unplaced=unplaced, radius_km=PACK_RADIUS_KM, min_pack=MIN_PACK)


@router.get("/admin/signups", response_model=SignupAdmin)
async def admin_signups(_: dict = Depends(require_role("admin"))):
    cfg = await db.app_config.find_one({"key": "main"}, {"_id": 0, "signups_closed_at": 1}) or {}
    docs = await db.waitlist.find({"removed": {"$ne": True}}, {"_id": 0}).sort("created_at", 1).to_list(5000)
    emails = {u["email"].lower() for u in await db.users.find(
        {"email": {"$in": [d["email"] for d in docs]}}, {"_id": 0, "email": 1}).to_list(5000) if u.get("email")}
    return SignupAdmin(open=await signups_open(), closed_since=cfg.get("signups_closed_at"),
                       waitlist=[WaitlistEntry(**{k: v for k, v in d.items() if k in WaitlistEntry.model_fields},
                                               has_account=d["email"] in emails) for d in docs])


@router.put("/admin/signups", response_model=SignupStatus)
async def set_signups(body: SignupStatus, _: dict = Depends(require_role("admin"))):
    await db.app_config.update_one({"key": "main"}, {"$set": {"signups_open": body.open, "signups_closed_at": None if body.open else now()}})
    return SignupStatus(open=body.open)


@router.delete("/admin/waitlist/{entry_id}", status_code=204)
async def remove_entry(entry_id: str, _: dict = Depends(require_role("admin"))):
    res = await db.waitlist.update_one({"id": entry_id}, {"$set": {"removed": True, "removed_at": now()}})
    if not res.matched_count:
        raise HTTPException(404, "Not found")
