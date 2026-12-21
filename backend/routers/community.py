"""Explore adventures (browse-only) and Find Your Pack: opt-in profiles, monthly DRAFT matching
reviewed by admins, approved packs with chat. Admins see only messages members report."""
import asyncio
import math
import logging
import re
import uuid
from datetime import datetime, timedelta, timezone
from typing import Optional

import httpx
from fastapi import APIRouter, Depends, File, Form, HTTPException, Response, UploadFile
from starlette.concurrency import run_in_threadpool

from lib.auth import IN_ENV, current_member, require_role
from lib.db import db
from storage import APP_NAME, get_object, put_object
from models.community import (Adventure, AdventureIn, Pack, PackDog, PackMember, PackMessage, PackMessageIn,
                              PackProfile, PackProfileIn, PackWalk, PackWalkIn, ReportIn, RespondIn, RunOut, WalkReply)

router = APIRouter()
logger = logging.getLogger(__name__)
MAX_PACK, MIN_PACK = 5, 2
LABEL = {"weekday_mornings": "weekday mornings", "weekday_evenings": "weekday evenings", "weekends": "weekends",
         "hill_walks": "hill walks", "woodland": "woodland", "beaches": "beaches", "mantrailing": "mantrailing",
         "training": "training", "social": "social walks"}


def now() -> datetime:
    return datetime.now(timezone.utc)


def month_key(d: datetime | None = None) -> str:
    return (d or now()).strftime("%Y-%m")


def area_of(postcode: str) -> str:
    m = re.match(r"^([A-Z]{1,2})", postcode or "")
    return m.group(1) if m else ""


def district_of(postcode: str) -> str:
    return (postcode or "").split(" ")[0][:4]


# ---------- adventures ----------
@router.get("/adventures", response_model=list[Adventure])
async def list_adventures(me: dict = Depends(current_member)):
    docs = await db.adventures.find({"active": True, "is_deleted": {"$ne": True}}, {"_id": 0}).sort("created_at", -1).to_list(300)
    favs = {f["adventure_id"] for f in await db.adventure_favourites.find({"user_id": me["user_id"]}, {"_id": 0}).to_list(500)}
    from routers.reviews import rating_summary
    ratings = await rating_summary([d["id"] for d in docs])
    return [Adventure(**d, is_favourite=d["id"] in favs, rating_avg=ratings.get(d["id"], (None, 0))[0],
                      rating_count=ratings.get(d["id"], (None, 0))[1]) for d in docs]


@router.put("/adventures/{adv_id}/favourite", status_code=204)
async def add_favourite(adv_id: str, me: dict = Depends(current_member)):
    if not await db.adventures.find_one({"id": adv_id, "active": True, "is_deleted": {"$ne": True}}):
        raise HTTPException(404, "Adventure not found")
    await db.adventure_favourites.update_one({"user_id": me["user_id"], "adventure_id": adv_id},
                                             {"$setOnInsert": {"created_at": now()}}, upsert=True)


@router.delete("/adventures/{adv_id}/favourite", status_code=204)
async def remove_favourite(adv_id: str, me: dict = Depends(current_member)):
    await db.adventure_favourites.delete_one({"user_id": me["user_id"], "adventure_id": adv_id})


@router.get("/admin/adventures", response_model=list[Adventure])
async def admin_adventures(_: dict = Depends(require_role("admin"))):
    docs = await db.adventures.find({"is_deleted": {"$ne": True}}, {"_id": 0}).sort("created_at", -1).to_list(500)
    return [Adventure(**d) for d in docs]


@router.post("/admin/adventures", response_model=Adventure, status_code=201)
async def create_adventure(body: AdventureIn, _: dict = Depends(require_role("admin"))):
    doc = {"id": str(uuid.uuid4()), **body.model_dump(), "created_at": now()}
    await db.adventures.insert_one(doc.copy())
    return Adventure(**doc)


@router.put("/admin/adventures/{adv_id}", response_model=Adventure)
async def update_adventure(adv_id: str, body: AdventureIn, _: dict = Depends(require_role("admin"))):
    res = await db.adventures.update_one({"id": adv_id, "is_deleted": {"$ne": True}}, {"$set": body.model_dump()})
    if not res.matched_count:
        raise HTTPException(404, "Adventure not found")
    return Adventure(**await db.adventures.find_one({"id": adv_id}, {"_id": 0}))


@router.delete("/admin/adventures/{adv_id}", status_code=204)
async def delete_adventure(adv_id: str, _: dict = Depends(require_role("admin"))):
    await db.adventures.update_one({"id": adv_id}, {"$set": {"is_deleted": True, "active": False}})


# ---------- pack profile ----------
@router.get("/pack/profile", response_model=PackProfile)
async def get_profile(me: dict = Depends(current_member)):
    doc = await db.pack_profiles.find_one({"user_id": me["user_id"]}, {"_id": 0})
    return PackProfile(**doc) if doc else PackProfile()


@router.put("/pack/profile", response_model=PackProfile)
async def save_profile(body: PackProfileIn, me: dict = Depends(current_member)):
    if body.opted_in and (not area_of(body.postcode) or not body.availability or not body.interests):
        raise HTTPException(422, "Add your postcode, when you can walk and what you enjoy to join matching")
    if body.opted_in and me.get("membership_status") != "active":
        raise HTTPException(403, "Find your pack is for full members. Become a member to join pack matching.")
    if body.opted_in and not await db.dogs.count_documents({"owner_id": me["user_id"]}):
        raise HTTPException(422, "Add a dog before joining pack matching")
    doc = {**body.model_dump(), "user_id": me["user_id"], "updated_at": now()}
    await db.pack_profiles.update_one({"user_id": me["user_id"]}, {"$set": doc}, upsert=True)
    return PackProfile(**doc)


# ---------- views ----------
async def _members(pack: dict, viewer: dict) -> list[PackMember]:
    admin = viewer["role"] == "admin"
    out = []
    for uid in pack["member_ids"]:
        u = await db.users.find_one({"user_id": uid}, {"_id": 0}) or {}
        p = await db.pack_profiles.find_one({"user_id": uid}, {"_id": 0}) or {}
        dogs = await db.dogs.find({"owner_id": uid}, {"_id": 0, "name": 1, "breed": 1}).to_list(10)
        show = admin or p.get("share_behaviour") or uid == viewer["user_id"]
        out.append(PackMember(user_id=uid, first_name=u.get("first_name") or "Member", area=district_of(p.get("postcode", "")),
                              bio=p.get("bio", ""), dogs=[PackDog(**d) for d in dogs],
                              temperament=p.get("temperament") if show else None,
                              behaviour_notes=p.get("behaviour_notes", "") if show else "", is_me=uid == viewer["user_id"]))
    return out


MEET_ADVENTURE_KM = 12  # prefer a listed adventure this close to the middle of the pack


async def _place_name(lat: float, lng: float) -> str:
    try:
        async with httpx.AsyncClient(timeout=8) as client:
            r = await client.get("https://api.postcodes.io/postcodes", params={"lon": lng, "lat": lat, "limit": 1, "radius": 2000})
        res = (r.json().get("result") or [None])[0] if r.status_code == 200 else None
    except (httpx.HTTPError, ValueError):
        res = None
    if not res:
        return "the middle of your pack's area"
    local = res.get("parish") or res.get("admin_ward") or ""
    local = "" if local.endswith("unparished area") else local
    return ", ".join(x for x in (local, res.get("admin_district")) if x) or res.get("postcode", "")


async def meeting_point(pack: dict) -> Optional[dict]:
    """Halfway spot for a pack's first walk: the nearest listed adventure to the middle of everyone's postcodes,
    otherwise the named area at the middle. Cached on the pack until its members change."""
    sig = ",".join(sorted(pack["member_ids"]))
    if pack.get("meeting_point_sig") == sig:
        return pack.get("meeting_point")
    pts = []
    for uid in pack["member_ids"]:
        prof = await db.pack_profiles.find_one({"user_id": uid}, {"_id": 0, "postcode": 1}) or {}
        if (pt := await postcode_point(prof.get("postcode", ""))):
            pts.append(pt)
    mp = None
    if len(pts) >= 2:
        mid = (sum(p[0] for p in pts) / len(pts), sum(p[1] for p in pts) / len(pts))
        advs = await db.adventures.find({"active": True, "is_deleted": {"$ne": True}, "lat": {"$ne": None}},
                                        {"_id": 0, "id": 1, "title": 1, "lat": 1, "lng": 1}).to_list(2000)
        best = min(advs, key=lambda a: _km(mid, (a["lat"], a["lng"])), default=None)
        if best and _km(mid, (best["lat"], best["lng"])) <= MEET_ADVENTURE_KM:
            spot = (best["lat"], best["lng"])
            mp = {"kind": "adventure", "name": best["title"], "adventure_id": best["id"]}
        else:
            spot = (round(mid[0], 4), round(mid[1], 4))
            mp = {"kind": "area", "name": await _place_name(*spot), "adventure_id": None}
        mp |= {"lat": spot[0], "lng": spot[1], "max_km": round(max(_km(spot, p) for p in pts), 1)}
    await db.packs.update_one({"id": pack["id"]}, {"$set": {"meeting_point": mp, "meeting_point_sig": sig}})
    return mp


async def _pack_out(pack: dict, viewer: dict) -> Pack:
    return Pack(**{k: pack[k] for k in ("id", "name", "month", "status", "created_at")}, reasons=pack.get("reasons", []),
                members=await _members(pack, viewer), meeting_point=await meeting_point(pack))


@router.get("/pack/mine", response_model=list[Pack])
async def my_packs(me: dict = Depends(current_member)):
    docs = await db.packs.find({"member_ids": me["user_id"], "status": "approved"}, {"_id": 0}).sort("created_at", -1).to_list(24)
    return [await _pack_out(d, me) for d in docs]


async def _member_pack(pack_id: str, me: dict) -> dict:
    p = await db.packs.find_one({"id": pack_id, "status": "approved", "member_ids": me["user_id"]}, {"_id": 0})
    if not p:
        raise HTTPException(404, "Pack not found")
    return p


@router.get("/packs/{pack_id}/messages", response_model=list[PackMessage])
async def pack_messages(pack_id: str, me: dict = Depends(current_member)):
    await _member_pack(pack_id, me)
    docs = await db.pack_messages.find({"pack_id": pack_id, "is_deleted": False}, {"_id": 0}).sort("created_at", -1).to_list(200)
    names = {}
    for d in docs:
        if d["user_id"] not in names:
            u = await db.users.find_one({"user_id": d["user_id"]}, {"_id": 0, "first_name": 1}) or {}
            names[d["user_id"]] = u.get("first_name") or "Member"
    return [PackMessage(**{k: v for k, v in d.items() if k != "photos"}, photo_ids=[p["id"] for p in d.get("photos", [])],
                        author_name=names[d["user_id"]], is_me=d["user_id"] == me["user_id"]) for d in reversed(docs)]


@router.post("/packs/{pack_id}/messages", response_model=PackMessage, status_code=201)
async def post_pack_message(pack_id: str, body: PackMessageIn, me: dict = Depends(current_member)):
    await _member_pack(pack_id, me)
    doc = {"id": str(uuid.uuid4()), "pack_id": pack_id, "user_id": me["user_id"], "text": body.text.strip(),
           "is_deleted": False, "created_at": now()}
    await db.pack_messages.insert_one(doc.copy())
    return PackMessage(**doc, author_name=me.get("first_name") or "Member", is_me=True)


@router.post("/packs/{pack_id}/messages/{message_id}/report", status_code=201)
async def report_pack_message(pack_id: str, message_id: str, body: ReportIn, me: dict = Depends(current_member)):
    await _member_pack(pack_id, me)
    if not await db.pack_messages.find_one({"id": message_id, "pack_id": pack_id}):
        raise HTTPException(404, "Message not found")
    await db.reports.insert_one({"id": str(uuid.uuid4()), "kind": "pack_message", "target_id": message_id, "pod_id": pack_id,
                                 "reporter_id": me["user_id"], "reason": body.reason.strip(), "status": "open", "created_at": now()})
    return {"ok": True}


# ---------- matching ----------
MATCH_RADIUS_KM = 20  # everyone in a pack lives within this distance of each other


def _km(a: tuple, b: tuple) -> float:
    la1, lo1, la2, lo2 = map(math.radians, (a[0], a[1], b[0], b[1]))
    h = math.sin((la2 - la1) / 2) ** 2 + math.cos(la1) * math.cos(la2) * math.sin((lo2 - lo1) / 2) ** 2
    return 6371 * 2 * math.asin(math.sqrt(h))


async def postcode_point(postcode: str) -> Optional[tuple]:
    """Centre of the UK postcode (or its district, e.g. BB7) via postcodes.io, cached."""
    pc = re.sub(r"\s+", "", (postcode or "").upper())
    if len(pc) < 2:
        return None
    key = f"pc:{pc}"
    cached = await db.geo_cache.find_one({"q": key}, {"_id": 0})
    if cached:
        return (cached["lat"], cached["lng"]) if cached.get("lat") is not None else None
    point = None
    try:
        async with httpx.AsyncClient(timeout=8) as client:
            for url in (f"https://api.postcodes.io/postcodes/{pc}", f"https://api.postcodes.io/outcodes/{district_of(postcode).upper()}"):
                r = await client.get(url)
                if r.status_code == 200 and (res := r.json().get("result")) and res.get("latitude") is not None:
                    point = (res["latitude"], res["longitude"])
                    break
    except httpx.HTTPError as e:
        logger.warning("postcode lookup failed: %s", e)
        return None  # don't cache network failures
    await db.geo_cache.update_one({"q": key}, {"$set": {"q": key, "lat": point and point[0], "lng": point and point[1]}}, upsert=True)
    return point


async def _candidates() -> list[dict]:
    # only full (paying) members are matched; lapsed members drop out until they rejoin
    users = {u["user_id"]: u for u in await db.users.find({**IN_ENV, "deletion_scheduled_for": None, "membership_status": "active"},
                                                          {"_id": 0}).to_list(20000)}
    out = []
    for p in await db.pack_profiles.find({"opted_in": True}, {"_id": 0}).to_list(20000):
        if p["user_id"] in users and area_of(p.get("postcode", "")) and await db.dogs.count_documents({"owner_id": p["user_id"]}):
            out.append({**p, "area": area_of(p["postcode"]), "avail": set(p.get("availability", [])), "ints": set(p.get("interests", [])),
                        "pt": await postcode_point(p["postcode"])})
    return sorted(out, key=lambda c: (c["area"], district_of(c["postcode"]), c["user_id"]))


async def _recent_pairs() -> set[frozenset]:
    pairs = set()
    for p in await db.packs.find({"status": "approved", "created_at": {"$gte": now() - timedelta(days=90)}}, {"_id": 0, "member_ids": 1}).to_list(5000):
        ids = p["member_ids"]
        pairs |= {frozenset((a, b)) for i, a in enumerate(ids) for b in ids[i + 1:]}
    return pairs


def _safe_together(a: dict, b: dict) -> bool:
    """Dog safety first: reactive dogs only join calm, dog-friendly dogs; never two reactive dogs."""
    def easy(x):
        return x.get("temperament") == "calm" and x.get("good_with_dogs", True)
    if "reactive" in (a.get("temperament"), b.get("temperament")):
        return easy(a) or easy(b) if a.get("temperament") != b.get("temperament") else False
    if not a.get("good_with_dogs", True) and not b.get("good_with_dogs", True):
        return False
    return True


def _near(a: dict, b: dict) -> bool:
    if a["pt"] and b["pt"]:
        return _km(a["pt"], b["pt"]) <= MATCH_RADIUS_KM
    return district_of(a["postcode"]) == district_of(b["postcode"])  # no coordinates: same postcode district only


def _fits(c: dict, group: list[dict], recent: set) -> bool:
    """Location first (everyone near each other), then dog safety and a shared time to walk. Interests are a tie-breaker."""
    return all(_near(c, g) and c["avail"] & g["avail"] and _safe_together(c, g)
               and frozenset((c["user_id"], g["user_id"])) not in recent for g in group)


def _closeness(c: dict, group: list[dict]) -> tuple:
    dist = max((_km(c["pt"], g["pt"]) for g in group if c["pt"] and g["pt"]), default=MATCH_RADIUS_KM)
    shared = sum(len(c["ints"] & g["ints"]) for g in group)
    return (round(dist, 1), -shared)


async def run_matching(month: str) -> RunOut:
    await db.packs.update_many({"month": month, "status": "draft"}, {"$set": {"status": "superseded"}})
    already = {uid for p in await db.packs.find({"month": month, "status": "approved"}, {"_id": 0, "member_ids": 1}).to_list(5000)
               for uid in p["member_ids"]}
    pool = [c for c in await _candidates() if c["user_id"] not in already]
    waiting = {u["user_id"]: u["pack_waiting_since"] for u in await db.users.find(
        {"pack_waiting_since": {"$ne": None}}, {"_id": 0, "user_id": 1, "pack_waiting_since": 1}).to_list(20000)}
    # members who missed out last time go first, so they seed (and are placed in) the first packs
    pool.sort(key=lambda c: (c["user_id"] not in waiting, waiting.get(c["user_id"], "")))
    recent = await _recent_pairs()
    used: set[str] = set()
    drafts = matched = 0
    for seed in pool:
        if seed["user_id"] in used:
            continue
        group = [seed]
        while len(group) < MAX_PACK:
            options = [c for c in pool if c["user_id"] not in used and c not in group and _fits(c, group, recent)]
            if not options:
                break
            group.append(min(options, key=lambda c: _closeness(c, group)))  # nearest first
        if len(group) < MIN_PACK:
            continue
        used |= {g["user_id"] for g in group}
        avail = set.intersection(*[g["avail"] for g in group])
        ints = set.intersection(*[g["ints"] for g in group])
        pts = [g["pt"] for g in group if g["pt"]]
        span = max((_km(a, b) for i, a in enumerate(pts) for b in pts[i + 1:]), default=0)
        reasons = [f"Everyone lives within {max(1, round(span))} km of each other" if len(pts) == len(group)
                   else f"All in the {district_of(seed['postcode'])} postcode district",
                   "Can all walk " + (", ".join(LABEL[a] for a in sorted(avail)) or "at overlapping times"),
                   "Shared interests: " + (", ".join(LABEL[i] for i in sorted(ints)) or "mixed — a chance to try something new")]
        if any(g.get("temperament") != "calm" for g in group):
            reasons.append("Includes a dog that needs space — paired only with calm, dog-friendly dogs")
        drafts += 1
        matched += len(group)
        await db.packs.insert_one({"id": str(uuid.uuid4()), "name": f"{seed['area']} Pack {drafts}", "month": month,
                                   "status": "draft", "member_ids": [g["user_id"] for g in group], "reasons": reasons,
                                   "created_at": now()})
    for c in pool:
        if c["user_id"] in used:
            continue
        u = await db.users.find_one({"user_id": c["user_id"]}, {"_id": 0, "pack_waiting_notified": 1}) or {}
        await db.users.update_one({"user_id": c["user_id"], "pack_waiting_since": None}, {"$set": {"pack_waiting_since": month}})
        if u.get("pack_waiting_notified") != month:  # tell them once per month
            await db.users.update_one({"user_id": c["user_id"]}, {"$set": {"pack_waiting_notified": month}})
            await db.notifications.insert_one({
                "id": str(uuid.uuid4()), "user_id": c["user_id"], "read": False, "created_at": now(), "link": "/connect/pack",
                "text": "We couldn't find enough members near you for a pack this month. You'll be first in line next month, "
                        "and the Wild Hound team may place you by hand before then."})
    await db.app_config.update_one({"key": "main"}, {"$set": {"last_pack_run": month}})
    return RunOut(month=month, drafts=drafts, matched=matched, unmatched=len(pool) - matched)


async def matching_loop() -> None:
    """Drafts packs automatically on the 1st of each month (admins still approve before anyone is told)."""
    while True:
        try:
            cfg = await db.app_config.find_one({"key": "main"}, {"_id": 0}) or {}
            if now().day == 1 and cfg.get("last_pack_run") != month_key():
                r = await run_matching(month_key())
                logger.info("pack matching: %s", r)
        except Exception as exc:
            logger.error("matching_loop: %s", exc)
        await asyncio.sleep(3 * 3600)


# ---------- admin review ----------
@router.post("/admin/packs/run", response_model=RunOut)
async def admin_run(_: dict = Depends(require_role("admin"))):
    return await run_matching(month_key())


@router.get("/admin/packs", response_model=list[Pack])
async def admin_packs(admin: dict = Depends(require_role("admin"))):
    docs = await db.packs.find({"status": {"$in": ["draft", "approved", "rejected"]}}, {"_id": 0}).sort("created_at", -1).to_list(300)
    return [await _pack_out(d, admin) for d in docs]


@router.post("/admin/packs/{pack_id}/remove/{user_id}", response_model=Pack)
async def admin_remove_member(pack_id: str, user_id: str, admin: dict = Depends(require_role("admin"))):
    p = await db.packs.find_one({"id": pack_id, "status": "draft"}, {"_id": 0})
    if not p or user_id not in p["member_ids"]:
        raise HTTPException(404, "Draft pack or member not found")
    ids = [u for u in p["member_ids"] if u != user_id]
    await db.packs.update_one({"id": pack_id}, {"$set": {"member_ids": ids}})
    return await _pack_out({**p, "member_ids": ids}, admin)


@router.get("/admin/packs/available", response_model=list[PackMember])
async def admin_available(admin: dict = Depends(require_role("admin"))):
    """Opted-in members not in any draft or approved pack this month (for adding to a draft)."""
    taken = {uid for p in await db.packs.find({"month": month_key(), "status": {"$in": ["draft", "approved"]}},
                                              {"_id": 0, "member_ids": 1}).to_list(5000) for uid in p["member_ids"]}
    free = [c for c in await _candidates() if c["user_id"] not in taken]
    waiting = {u["user_id"]: u["pack_waiting_since"] for u in await db.users.find(
        {"user_id": {"$in": [c["user_id"] for c in free]}, "pack_waiting_since": {"$ne": None}},
        {"_id": 0, "user_id": 1, "pack_waiting_since": 1}).to_list(5000)}
    out = [m.model_copy(update={"waiting_since": waiting.get(m.user_id)})
           for m in await _members({"member_ids": [c["user_id"] for c in free]}, admin)]
    return sorted(out, key=lambda m: (m.waiting_since is None, m.waiting_since or ""))


@router.post("/admin/packs/{pack_id}/add/{user_id}", response_model=Pack)
async def admin_add_member(pack_id: str, user_id: str, admin: dict = Depends(require_role("admin"))):
    """Adds a member to a draft pack; if they're in another draft this month they are moved."""
    p = await db.packs.find_one({"id": pack_id, "status": "draft"}, {"_id": 0})
    if not p:
        raise HTTPException(404, "Draft pack not found")
    if user_id in p["member_ids"]:
        raise HTTPException(409, "Already in this pack")
    if len(p["member_ids"]) >= MAX_PACK:
        raise HTTPException(409, f"Packs have at most {MAX_PACK} members")
    cand = next((c for c in await _candidates() if c["user_id"] == user_id), None)
    if not cand:
        raise HTTPException(409, "This member isn't opted in to pack matching")
    if await db.packs.find_one({"month": p["month"], "status": "approved", "member_ids": user_id}):
        raise HTTPException(409, "This member is already in an approved pack this month")
    others = {c["user_id"]: c for c in await _candidates() if c["user_id"] in p["member_ids"]}
    for uid, o in others.items():
        if not _safe_together(cand, o):
            u = await db.users.find_one({"user_id": uid}, {"_id": 0, "first_name": 1}) or {}
            raise HTTPException(409, f"Not a safe dog match with {u.get('first_name') or 'a member'}'s dog (reactivity)")
    await db.packs.update_many({"month": p["month"], "status": "draft", "id": {"$ne": pack_id}}, {"$pull": {"member_ids": user_id}})
    ids = [*p["member_ids"], user_id]
    note = "Edited by the Wild Hound team"
    reasons = p.get("reasons", []) + ([note] if note not in p.get("reasons", []) else [])
    await db.packs.update_one({"id": pack_id}, {"$set": {"member_ids": ids, "reasons": reasons}})
    return await _pack_out({**p, "member_ids": ids, "reasons": reasons}, admin)


@router.post("/admin/packs/{pack_id}/{decision}", response_model=Pack)
async def admin_decide(pack_id: str, decision: str, admin: dict = Depends(require_role("admin"))):
    if decision not in ("approve", "reject"):
        raise HTTPException(404, "Unknown action")
    p = await db.packs.find_one({"id": pack_id, "status": "draft"}, {"_id": 0})
    if not p:
        raise HTTPException(404, "Draft pack not found")
    if decision == "approve" and len(p["member_ids"]) < MIN_PACK:
        raise HTTPException(409, "A pack needs at least 2 members")
    status = "approved" if decision == "approve" else "rejected"
    await db.packs.update_one({"id": pack_id}, {"$set": {"status": status, "decided_by": admin["user_id"], "decided_at": now()}})
    if status == "approved":
        await db.users.update_many({"user_id": {"$in": p["member_ids"]}}, {"$set": {"pack_waiting_since": None}})
        for uid in p["member_ids"]:
            await db.notifications.insert_one({"id": str(uuid.uuid4()), "user_id": uid, "read": False, "created_at": now(),
                                               "text": f"You've been matched with {p['name']}! Say hello in your pack chat.",
                                               "link": "/connect/pack"})
            for dog in await db.dogs.find({"owner_id": uid}, {"_id": 0}).to_list(10):
                try:
                    await db.achievements.insert_one({"id": str(uuid.uuid4()), "key": f"pack-starter:{dog['id']}", "badge": "pack-starter",
                                                      "title": "Pack Starter", "detail": p["name"], "user_id": uid,
                                                      "dog_id": dog["id"], "created_at": now()})
                except Exception:
                    pass
    return await _pack_out({**p, "status": status}, admin)


# ---------- pack walk planner ----------
async def _walk_out(w: dict, me: dict) -> PackWalk:
    ids = list({w["created_by"], *w.get("responses", {}).keys()})
    names = {u["user_id"]: u.get("first_name") or "Member"
             for u in await db.users.find({"user_id": {"$in": ids}}, {"_id": 0, "user_id": 1, "first_name": 1}).to_list(20)}
    adv = await db.adventures.find_one({"id": w.get("adventure_id")}, {"_id": 0, "title": 1, "lat": 1, "lng": 1}) if w.get("adventure_id") else None
    resp = w.get("responses", {})
    return PackWalk(**{k: w[k] for k in ("id", "pack_id", "title", "start_at", "meeting_point", "adventure_id", "note", "created_by", "cancelled")},
                    adventure_title=(adv or {}).get("title", ""), adventure_lat=(adv or {}).get("lat"), adventure_lng=(adv or {}).get("lng"), created_by_name=names.get(w["created_by"], "Member"),
                    is_mine=w["created_by"] == me["user_id"], my_response=resp.get(me["user_id"]),
                    replies=[WalkReply(user_id=u, first_name=names.get(u, "Member"), response=r) for u, r in resp.items()])


@router.get("/packs/{pack_id}/walks", response_model=list[PackWalk])
async def pack_walks(pack_id: str, me: dict = Depends(current_member)):
    await _member_pack(pack_id, me)
    docs = await db.pack_walks.find({"pack_id": pack_id, "cancelled": False, "start_at": {"$gte": now() - timedelta(hours=6)}},
                                    {"_id": 0}).sort("start_at", 1).to_list(50)
    return [await _walk_out(d, me) for d in docs]


@router.post("/packs/{pack_id}/walks", response_model=PackWalk, status_code=201)
async def propose_walk(pack_id: str, body: PackWalkIn, me: dict = Depends(current_member)):
    pack = await _member_pack(pack_id, me)
    if body.start_at <= now():
        raise HTTPException(422, "Pick a time in the future")
    if body.adventure_id and not await db.adventures.find_one({"id": body.adventure_id, "active": True, "is_deleted": {"$ne": True}}):
        raise HTTPException(422, "That adventure isn't available")
    doc = {"id": str(uuid.uuid4()), "pack_id": pack_id, **body.model_dump(), "title": body.title.strip(),
           "meeting_point": body.meeting_point.strip(), "note": body.note.strip(), "created_by": me["user_id"],
           "responses": {me["user_id"]: "in"}, "cancelled": False, "created_at": now()}
    await db.pack_walks.insert_one(doc.copy())
    when = body.start_at.strftime("%a %d %b, %H:%M")
    for uid in pack["member_ids"]:
        if uid != me["user_id"]:
            await db.notifications.insert_one({"id": str(uuid.uuid4()), "user_id": uid, "read": False, "created_at": now(),
                                               "text": f"{me.get('first_name') or 'A pack member'} suggested a walk: {doc['title']} ({when}). Are you in?",
                                               "link": "/connect/pack"})
    return await _walk_out(doc, me)


@router.post("/packs/{pack_id}/walks/{walk_id}/respond", response_model=PackWalk)
async def respond_walk(pack_id: str, walk_id: str, body: RespondIn, me: dict = Depends(current_member)):
    await _member_pack(pack_id, me)
    w = await db.pack_walks.find_one_and_update({"id": walk_id, "pack_id": pack_id, "cancelled": False},
                                                {"$set": {f"responses.{me['user_id']}": body.response}},
                                                projection={"_id": 0}, return_document=True)
    if not w:
        raise HTTPException(404, "Walk not found")
    return await _walk_out(w, me)


@router.post("/packs/{pack_id}/walks/{walk_id}/cancel", status_code=204)
async def cancel_walk(pack_id: str, walk_id: str, me: dict = Depends(current_member)):
    await _member_pack(pack_id, me)
    res = await db.pack_walks.update_one({"id": walk_id, "pack_id": pack_id, "created_by": me["user_id"]}, {"$set": {"cancelled": True}})
    if not res.matched_count:
        raise HTTPException(404, "Walk not found")


# ---------- pack walk photos + calendar ----------
PHOTO_TYPES = {"image/jpeg": "jpg", "image/png": "png", "image/webp": "webp", "image/heic": "heic"}
MAX_PHOTO = 10 * 1024 * 1024


@router.post("/packs/{pack_id}/photos", response_model=PackMessage, status_code=201)
async def post_photos(pack_id: str, files: list[UploadFile] = File(...), text: str = Form("", max_length=1000),
                      walk_id: str = Form(""), me: dict = Depends(current_member)):
    await _member_pack(pack_id, me)
    if not 1 <= len(files) <= 4:
        raise HTTPException(422, "Share between 1 and 4 photos at a time")
    walk_title = ""
    if walk_id:
        w = await db.pack_walks.find_one({"id": walk_id, "pack_id": pack_id, "cancelled": False}, {"_id": 0})
        if not w:
            raise HTTPException(422, "That walk isn't in this pack")
        walk_title = w["title"]
    photos = []
    for f in files:
        ext = PHOTO_TYPES.get(f.content_type or "")
        if not ext:
            raise HTTPException(422, "Photos must be JPG, PNG, WebP or HEIC")
        data = await f.read(MAX_PHOTO + 1)
        if len(data) > MAX_PHOTO:
            raise HTTPException(413, "Each photo must be 10 MB or smaller")
        pid = str(uuid.uuid4())
        path = f"{APP_NAME}/packs/{pack_id}/{pid}.{ext}"
        try:
            await run_in_threadpool(put_object, path, data, f.content_type)
        except Exception:
            raise HTTPException(502, "Upload failed. Please try again.")
        photos.append({"id": pid, "path": path, "content_type": f.content_type})
    doc = {"id": str(uuid.uuid4()), "pack_id": pack_id, "user_id": me["user_id"], "text": text.strip(), "photos": photos,
           "walk_title": walk_title, "is_deleted": False, "created_at": now()}
    await db.pack_messages.insert_one(doc.copy())
    return PackMessage(**{k: v for k, v in doc.items() if k != "photos"}, photo_ids=[p["id"] for p in photos],
                       author_name=me.get("first_name") or "Member", is_me=True)


@router.get("/packs/{pack_id}/photos/{photo_id}")
async def get_photo(pack_id: str, photo_id: str, me: dict = Depends(current_member)):
    await _member_pack(pack_id, me)
    msg = await db.pack_messages.find_one({"pack_id": pack_id, "is_deleted": False, "photos.id": photo_id}, {"_id": 0, "photos": 1})
    photo = next((p for p in (msg or {}).get("photos", []) if p["id"] == photo_id), None)
    if not photo:
        raise HTTPException(404, "Photo not found")
    try:
        data, _ = await run_in_threadpool(get_object, photo["path"])
    except Exception:
        raise HTTPException(502, "Photo unavailable right now")
    return Response(content=data, media_type=photo["content_type"])


def _ics_text(v: str) -> str:
    return v.replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,").replace("\n", "\\n")


@router.get("/packs/{pack_id}/walks/{walk_id}/calendar.ics")
async def walk_calendar(pack_id: str, walk_id: str, me: dict = Depends(current_member)):
    pack = await _member_pack(pack_id, me)
    w = await db.pack_walks.find_one({"id": walk_id, "pack_id": pack_id, "cancelled": False}, {"_id": 0})
    if not w:
        raise HTTPException(404, "Walk not found")
    start = w["start_at"].replace(tzinfo=timezone.utc)
    fmt = "%Y%m%dT%H%M%SZ"
    desc = f"{pack['name']} pack walk via Wild Hound Club." + (f" {w['note']}" if w.get("note") else "")
    ics = "\r\n".join([
        "BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//Wild Hound Club//Pack walks//EN", "CALSCALE:GREGORIAN", "METHOD:PUBLISH",
        "BEGIN:VEVENT", f"UID:{w['id']}@wildhoundclub", f"DTSTAMP:{now().strftime(fmt)}",
        f"DTSTART:{start.strftime(fmt)}", f"DTEND:{(start + timedelta(hours=2)).strftime(fmt)}",
        f"SUMMARY:{_ics_text(w['title'])}", f"LOCATION:{_ics_text(w.get('meeting_point', ''))}",
        f"DESCRIPTION:{_ics_text(desc)}",
        "BEGIN:VALARM", "TRIGGER:-PT2H", "ACTION:DISPLAY", "DESCRIPTION:Pack walk in 2 hours", "END:VALARM",
        "END:VEVENT", "END:VCALENDAR", ""])
    return Response(content=ics, media_type="text/calendar; charset=utf-8",
                    headers={"Content-Disposition": 'attachment; filename="pack-walk.ics"'})
