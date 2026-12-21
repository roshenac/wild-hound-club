"""Phase 3 – reward claims, fulfilment tracking, rank badges and points history.
A dog may claim each milestone once (unique dog_id+milestone_key). Eligibility is checked on the server."""

import uuid
from datetime import datetime, timezone
from typing import Literal, Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from pymongo.errors import DuplicateKeyError

from lib.auth import current_member, require_role
from lib import members
from lib.db import db
from lib.progress import dog_points, master_requirements
from models.core import UTCDateTime
from routers.pods import _first_name, notify
from routers.training import _achieve, _own_dog

router = APIRouter()
DIGITAL_PARTS = {"digital badge", "app title"}
ClaimStatus = Literal["requested", "processing", "dispatched", "fulfilled", "cancelled"]


class Address(BaseModel):
    name: str = Field(min_length=2, max_length=80)
    line1: str = Field(min_length=2, max_length=120)
    line2: str = Field("", max_length=120)
    city: str = Field(min_length=2, max_length=60)
    postcode: str = Field(min_length=4, max_length=10)


class ClaimIn(BaseModel):
    address: Optional[Address] = None


class RewardState(BaseModel):
    key: str
    order: int
    title: str
    threshold: Optional[int] = None
    reward: str
    kind: str
    physical: bool
    eligible: bool
    progress_note: str = ""
    claim_status: Optional[ClaimStatus] = None
    claimed_at: Optional[UTCDateTime] = None


class Claim(BaseModel):
    id: str
    dog_id: str
    dog_name: str = ""
    owner_id: str
    owner_name: str = ""
    owner_email: str = ""
    milestone_key: str
    title: str
    reward: str
    physical: bool
    address: Optional[Address] = None
    status: ClaimStatus
    note: str = ""
    created_at: UTCDateTime
    updated_at: Optional[UTCDateTime] = None


class LedgerRow(BaseModel):
    id: str
    points: int
    reason: str
    created_at: UTCDateTime


class ClaimUpdate(BaseModel):
    status: ClaimStatus
    note: str = Field("", max_length=500)


class MilestoneEdit(BaseModel):
    title: str = Field(min_length=2, max_length=80)
    threshold: Optional[int] = Field(None, ge=1, le=100000)
    reward: str = Field(min_length=2, max_length=200)


def _physical(reward: str) -> bool:
    return any(p.strip().lower() not in DIGITAL_PARTS for p in reward.split("+"))


async def _eligibility(m: dict, dog: dict, points: int) -> tuple[bool, str]:
    if m.get("threshold") is not None:
        note = f"{min(points, m['threshold'])}/{m['threshold']} pts"
        if m["key"] == "trail-dog-master":
            ready, extra = await master_requirements(dog["id"])
            return points >= m["threshold"] and ready, f"{note} · {extra}"
        return points >= m["threshold"], note
    if m["key"] == "membership-active":
        owner = await members.get_user(dog["owner_id"]) or {}
        return owner.get("membership_status") == "active", "Needs an active membership"
    if m["key"] == "attend-10-walks":
        n = await db.walk_bookings.count_documents({"dog_id": dog["id"], "attended": True})
        return n >= 10, f"{min(n, 10)}/10 walks attended"
    if m["key"] == "all-14-skills-passed":
        n = await db.skill_passes.count_documents({"dog_id": dog["id"]})
        return n >= 14, f"{min(n, 14)}/14 skills passed"
    return False, ""


@router.get("/dogs/{dog_id}/rewards", response_model=list[RewardState])
async def dog_rewards(dog_id: str, me: dict = Depends(current_member)):
    dog = await _own_dog(dog_id, me)
    points = await dog_points(dog_id)
    claims = {c["milestone_key"]: c for c in await db.reward_claims.find({"dog_id": dog_id}, {"_id": 0}).to_list(100)}
    out = []
    for m in await db.milestones.find({"active": True}, {"_id": 0}).sort("order", 1).to_list(100):
        ok, note = await _eligibility(m, dog, points)
        c = claims.get(m["key"])
        out.append(RewardState(**m, physical=_physical(m["reward"]), eligible=ok, progress_note=note,
                               claim_status=c["status"] if c else None, claimed_at=c["created_at"] if c else None))
    return out


@router.post("/dogs/{dog_id}/rewards/{key}/claim", response_model=RewardState)
async def claim_reward(dog_id: str, key: str, body: ClaimIn, me: dict = Depends(current_member)):
    dog = await _own_dog(dog_id, {**me, "role": "member"})
    m = await db.milestones.find_one({"key": key, "active": True}, {"_id": 0})
    if not m:
        raise HTTPException(404, "Reward not found")
    ok, _ = await _eligibility(m, dog, await dog_points(dog_id))
    if not ok:
        raise HTTPException(403, "This reward isn't unlocked yet")
    physical = _physical(m["reward"])
    if physical and not body.address:
        raise HTTPException(400, "Please add a UK delivery address for this reward")
    now = datetime.now(timezone.utc)
    doc = {"id": str(uuid.uuid4()), "dog_id": dog_id, "owner_id": dog["owner_id"], "milestone_key": key,
           "title": m["title"], "reward": m["reward"], "physical": physical,
           "address": body.address.model_dump() if physical and body.address else None,
           "status": "requested" if physical else "fulfilled", "note": "", "created_at": now, "updated_at": now}
    try:
        await db.reward_claims.insert_one(doc.copy())
    except DuplicateKeyError:
        raise HTTPException(409, "Already claimed")
    await _achieve(dog, f"reward:{dog_id}:{key}", f"reward-{key}", m["title"], m["reward"])
    return RewardState(**m, physical=physical, eligible=True, claim_status=doc["status"], claimed_at=now)


@router.get("/dogs/{dog_id}/points-history", response_model=list[LedgerRow])
async def points_history(dog_id: str, me: dict = Depends(current_member)):
    await _own_dog(dog_id, me)
    docs = await db.points_ledger.find({"dog_id": dog_id}, {"_id": 0}).sort("created_at", -1).to_list(1000)
    return [LedgerRow(id=d.get("id") or d["source_key"], points=d["points"], reason=d.get("reason", ""), created_at=d["created_at"]) for d in docs]


# ---------- admin ----------
@router.get("/admin/reward-claims", response_model=list[Claim])
async def admin_claims(_: dict = Depends(require_role("admin"))):
    out = []
    claims = await db.reward_claims.find({}, {"_id": 0}).sort("created_at", -1).to_list(2000)
    dogs, owners = await members.get_dogs(c["dog_id"] for c in claims), await members.get_users(c["owner_id"] for c in claims)
    for c in claims:
        dog, owner = dogs.get(c["dog_id"], {}), owners.get(c["owner_id"], {})
        out.append(Claim(**c, dog_name=dog.get("name", "(removed)"), owner_name=_first_name(owner), owner_email=owner.get("email", "")))
    return out


@router.patch("/admin/reward-claims/{claim_id}", status_code=204)
async def update_claim(claim_id: str, body: ClaimUpdate, _: dict = Depends(require_role("admin"))):
    c = await db.reward_claims.find_one({"id": claim_id}, {"_id": 0})
    if not c:
        raise HTTPException(404, "Claim not found")
    await db.reward_claims.update_one({"id": claim_id}, {"$set": {"status": body.status, "note": body.note.strip(),
                                                                 "updated_at": datetime.now(timezone.utc)}})
    if body.status in ("dispatched", "fulfilled") and body.status != c["status"]:
        await notify(c["owner_id"], f"Your “{c['title']}” reward is {body.status}.", "/rewards")
    return None


@router.put("/admin/milestones/{key}", status_code=204)
async def edit_milestone(key: str, body: MilestoneEdit, _: dict = Depends(require_role("admin"))):
    m = await db.milestones.find_one({"key": key}, {"_id": 0})
    if not m:
        raise HTTPException(404, "Milestone not found")
    if m["kind"] == "rank" and body.threshold is None:
        raise HTTPException(400, "Rank milestones need a points threshold")
    await db.milestones.update_one({"key": key}, {"$set": {"title": body.title.strip(), "reward": body.reward.strip(),
                                                          "threshold": body.threshold if m["kind"] == "rank" else None}})
    return None
