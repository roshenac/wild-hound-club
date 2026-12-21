"""Walk reviews. Any signed-in member can review an adventure (one review each, editable).
New and edited reviews wait for admin approval; only approved reviews are shown to others and counted in ratings."""
import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Query

from lib.auth import current_member, require_role
from lib.db import db
from models.reviews import AdminReview, Review, ReviewDecision, ReviewIn
from routers.payments import notify

router = APIRouter()
CRITIC_REVIEWS = 3


async def award_trail_critic(user_id: str) -> None:
    """Three approved reviews earn the Trail Critic badge for each of the member's dogs (once; kept if a review is later hidden)."""
    if await db.adventure_reviews.count_documents({"user_id": user_id, "status": "approved"}) < CRITIC_REVIEWS:
        return
    new = 0
    for dog in await db.dogs.find({"owner_id": user_id}, {"_id": 0, "id": 1}).to_list(100):
        res = await db.achievements.update_one(
            {"key": f"trail-critic:{dog['id']}"},
            {"$setOnInsert": {"id": str(uuid.uuid4()), "badge": "trail-critic", "title": "Trail Critic",
                              "detail": f"{CRITIC_REVIEWS} walk reviews approved", "user_id": user_id, "dog_id": dog["id"], "created_at": now()}},
            upsert=True)
        new += bool(res.upserted_id)
    if new:
        await notify(user_id, "You earned the Trail Critic badge for sharing three walk reviews. Thank you!", "/progress/passport")


def now() -> datetime:
    return datetime.now(timezone.utc)


async def rating_summary(ids: list[str] | None = None) -> dict[str, tuple[float, int]]:
    match: dict = {"status": "approved"}
    if ids is not None:
        match["adventure_id"] = {"$in": ids}
    rows = await db.adventure_reviews.aggregate([
        {"$match": match},
        {"$group": {"_id": "$adventure_id", "avg": {"$avg": "$rating"}, "n": {"$sum": 1}}},
    ]).to_list(1000)
    return {r["_id"]: (round(r["avg"], 1), r["n"]) for r in rows}


def _out(d: dict, uid: str = "") -> Review:
    return Review(**{k: v for k, v in d.items() if k in Review.model_fields and k != "mine"}, mine=d["user_id"] == uid)


async def _adventure(adv_id: str) -> dict:
    adv = await db.adventures.find_one({"id": adv_id, "active": True, "is_deleted": {"$ne": True}}, {"_id": 0})
    if not adv:
        raise HTTPException(404, "Adventure not found")
    return adv


@router.get("/adventures/{adv_id}/reviews", response_model=list[Review])
async def list_reviews(adv_id: str, me: dict = Depends(current_member)):
    await _adventure(adv_id)
    docs = await db.adventure_reviews.find(
        {"adventure_id": adv_id, "$or": [{"status": "approved"}, {"user_id": me["user_id"]}]}, {"_id": 0}
    ).sort("created_at", -1).to_list(300)
    return [_out(d, me["user_id"]) for d in docs]


@router.put("/adventures/{adv_id}/reviews/mine", response_model=Review)
async def save_review(adv_id: str, body: ReviewIn, me: dict = Depends(current_member)):
    await _adventure(adv_id)
    dog_name = ""
    if body.dog_id:
        dog = await db.dogs.find_one({"id": body.dog_id, "owner_id": me["user_id"]}, {"_id": 0, "name": 1})
        if not dog:
            raise HTTPException(404, "Dog not found")
        dog_name = dog["name"]
    fields = {"rating": body.rating, "text": body.text, "tip": body.tip, "dog_name": dog_name,
              "author_name": me.get("first_name") or "Member", "status": "pending", "admin_note": "", "updated_at": now()}
    await db.adventure_reviews.update_one(
        {"adventure_id": adv_id, "user_id": me["user_id"]},
        {"$set": fields, "$setOnInsert": {"id": str(uuid.uuid4()), "created_at": now()}}, upsert=True)
    doc = await db.adventure_reviews.find_one({"adventure_id": adv_id, "user_id": me["user_id"]}, {"_id": 0})
    return _out(doc, me["user_id"])


@router.delete("/adventures/{adv_id}/reviews/mine", status_code=204)
async def delete_review(adv_id: str, me: dict = Depends(current_member)):
    await db.adventure_reviews.delete_one({"adventure_id": adv_id, "user_id": me["user_id"]})


@router.get("/admin/reviews", response_model=list[AdminReview])
async def admin_reviews(status: str = Query("pending", pattern="^(pending|approved|rejected|all)$"),
                        _: dict = Depends(require_role("admin"))):
    q = {} if status == "all" else {"status": status}
    docs = await db.adventure_reviews.find(q, {"_id": 0}).sort("updated_at", -1).to_list(300)
    advs = {a["id"]: a["title"] for a in await db.adventures.find(
        {"id": {"$in": list({d["adventure_id"] for d in docs})}}, {"_id": 0, "id": 1, "title": 1}).to_list(500)}
    users = {u["user_id"]: u.get("email", "") for u in await db.users.find(
        {"user_id": {"$in": list({d["user_id"] for d in docs})}}, {"_id": 0, "user_id": 1, "email": 1}).to_list(500)}
    return [AdminReview(**_out(d).model_dump(), adventure_title=advs.get(d["adventure_id"], "Removed adventure"),
                        author_email=users.get(d["user_id"], "")) for d in docs]


@router.post("/admin/reviews/{review_id}/decision", response_model=Review)
async def decide_review(review_id: str, body: ReviewDecision, _: dict = Depends(require_role("admin"))):
    doc = await db.adventure_reviews.find_one_and_update(
        {"id": review_id}, {"$set": {"status": body.status, "admin_note": body.note.strip(), "decided_at": now()}},
        projection={"_id": 0}, return_document=True)
    if not doc:
        raise HTTPException(404, "Review not found")
    adv = await db.adventures.find_one({"id": doc["adventure_id"]}, {"_id": 0, "title": 1}) or {}
    title = adv.get("title", "the walk")
    if body.status == "approved":
        await notify(doc["user_id"], f"Your review of “{title}” is now live. Thanks for sharing!", "/explore")
        await award_trail_critic(doc["user_id"])
    else:
        await notify(doc["user_id"], f"Your review of “{title}” wasn't published." + (f" {body.note.strip()}" if body.note.strip() else ""), "/explore")
    return _out(doc)
