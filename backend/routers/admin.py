from fastapi import APIRouter, Depends, HTTPException

from lib.auth import IN_ENV, RANK, ROLES, effective_role, require_role
from lib.db import db
from models.core import Dog, MemberRow, MembersResponse, RoleIn

router = APIRouter(prefix="/admin")


@router.get("/members", response_model=MembersResponse)
async def list_members(admin: dict = Depends(require_role("admin"))):
    people = await db.users.find(IN_ENV, {"_id": 0}).sort("created_at", -1).to_list(5000)
    counts = {r["_id"]: r["n"] for r in await db.dogs.aggregate(
        [{"$group": {"_id": "$owner_id", "n": {"$sum": 1}}}]).to_list(5000)}
    return MembersResponse(
        roles=[r for r in ROLES if RANK[r] <= RANK[admin["role"]]],
        members=[MemberRow(**{**p, "role": effective_role(p.get("role")),
                              "dog_count": counts.get(p["user_id"], 0)}) for p in people],
    )


@router.get("/members/{user_id}/dogs", response_model=list[Dog])
async def member_dogs(user_id: str, _: dict = Depends(require_role("admin"))):
    docs = await db.dogs.find({"owner_id": user_id}, {"_id": 0}).sort("created_at", 1).to_list(100)
    return [Dog(**{**d, "has_photo": bool(d.get("photo_path"))}) for d in docs]


@router.patch("/members/{user_id}/role")
async def set_role(user_id: str, body: RoleIn, admin: dict = Depends(require_role("admin"))):
    if body.role not in ROLES or RANK[body.role] > RANK[admin["role"]]:
        raise HTTPException(403, "Not allowed")
    target = await db.users.find_one({"user_id": user_id, **IN_ENV}, {"_id": 0})
    if target is None:
        raise HTTPException(404, "Not found")
    if (effective_role(target.get("role")) == "admin" and body.role != "admin"
            and await db.users.count_documents({"role": "admin", **IN_ENV}) <= 1):
        raise HTTPException(409, "Keep at least one admin")
    await db.users.update_one({"user_id": user_id}, {"$set": {"role": body.role}})
    return {"user_id": user_id, "role": body.role}
