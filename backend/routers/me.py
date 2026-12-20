from fastapi import APIRouter, Depends

from lib.auth import current_member
from lib.db import db
from models.core import Dog, Profile, ProfileUpdate

router = APIRouter()


@router.get("/me", response_model=Profile)
async def get_me(member: dict = Depends(current_member)):
    return Profile(**member)


@router.patch("/me", response_model=Profile)
async def update_me(body: ProfileUpdate, member: dict = Depends(current_member)):
    changes = {k: v.strip() for k, v in body.model_dump().items()}
    await db.users.update_one({"user_id": member["user_id"]}, {"$set": changes})
    return Profile(**{**member, **changes})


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
    }
