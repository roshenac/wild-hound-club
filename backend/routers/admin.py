from fastapi import APIRouter, Depends, HTTPException

from lib import members
from lib.auth import RANK, ROLES, effective_role, require_role
from lib.members import User
from models.core import Dog, MemberRow, MembersResponse, RoleIn

router = APIRouter(prefix="/admin")


@router.get("/members", response_model=MembersResponse)
async def list_members(admin: dict = Depends(require_role("admin"))):
    people = await members.find_users(newest_first=True)
    counts = await members.dog_counts()
    return MembersResponse(
        roles=[r for r in ROLES if RANK[r] <= RANK[admin["role"]]],
        members=[MemberRow(**{**p, "role": effective_role(p.get("role")),
                              "dog_count": counts.get(p["user_id"], 0)}) for p in people],
    )


@router.get("/members/{user_id}/dogs", response_model=list[Dog])
async def member_dogs(user_id: str, _: dict = Depends(require_role("admin"))):
    docs = await members.dogs_of(user_id)
    return [Dog(**{**d, "has_photo": bool(d.get("photo_path"))}) for d in docs]


@router.patch("/members/{user_id}/role")
async def set_role(user_id: str, body: RoleIn, admin: dict = Depends(require_role("admin"))):
    if body.role not in ROLES or RANK[body.role] > RANK[admin["role"]]:
        raise HTTPException(403, "Not allowed")
    target = (await members.find_users(User.user_id == user_id) or [None])[0]
    if target is None:
        raise HTTPException(404, "Not found")
    if (effective_role(target.get("role")) == "admin" and body.role != "admin"
            and await members.count_users(User.role == "admin") <= 1):
        raise HTTPException(409, "Keep at least one admin")
    await members.update_user(user_id, role=body.role)
    return {"user_id": user_id, "role": body.role}
