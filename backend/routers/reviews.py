"""Walk reviews. Any signed-in member can review an adventure (one review each, editable).
New and edited reviews wait for admin approval; only approved reviews are shown to others and counted in ratings."""
from fastapi import APIRouter, Depends, HTTPException, Query

from lib.auth import current_member, require_role
from lib import members
from lib import progress
from lib import explore_repo
from models.reviews import AdminReview, Review, ReviewDecision, ReviewIn
from routers.payments import notify

router = APIRouter()
CRITIC_REVIEWS = 3


async def award_trail_critic(user_id: str) -> None:
    """Three approved reviews earn the Trail Critic badge for each of the member's dogs (once; kept if a review is later hidden)."""
    if await explore_repo.approved_count(user_id) < CRITIC_REVIEWS:
        return
    new = 0
    for dog in await members.dogs_of(user_id):
        new += await progress.achieve(user_id, dog["id"], f"trail-critic:{dog['id']}", "trail-critic", "Trail Critic",
                                      f"{CRITIC_REVIEWS} walk reviews approved")
    if new:
        await notify(user_id, "You earned the Trail Critic badge for sharing three walk reviews. Thank you!", "/progress/passport")


def _out(d: dict, uid: str = "") -> Review:
    return Review(**{k: v for k, v in d.items() if k in Review.model_fields and k != "mine"}, mine=d["user_id"] == uid)


async def _adventure(adv_id: str) -> dict:
    adv = await explore_repo.get_adventure(adv_id, active_only=True)
    if not adv:
        raise HTTPException(404, "Adventure not found")
    return adv


@router.get("/adventures/{adv_id}/reviews", response_model=list[Review])
async def list_reviews(adv_id: str, me: dict = Depends(current_member)):
    await _adventure(adv_id)
    docs = await explore_repo.reviews(adventure_id=adv_id, visible_to=me["user_id"])
    return [_out(d, me["user_id"]) for d in docs]


@router.put("/adventures/{adv_id}/reviews/mine", response_model=Review)
async def save_review(adv_id: str, body: ReviewIn, me: dict = Depends(current_member)):
    await _adventure(adv_id)
    if body.dog_id and not await members.get_dog(body.dog_id, owner_id=me["user_id"]):
        raise HTTPException(404, "Dog not found")
    await explore_repo.save_review(adv_id, me["user_id"], {
        "rating": body.rating, "text": body.text, "tip": body.tip, "dog_id": body.dog_id or None,
        "status": "pending", "admin_note": ""})  # every edit goes back for approval
    return _out(await explore_repo.my_review(adv_id, me["user_id"]), me["user_id"])


@router.delete("/adventures/{adv_id}/reviews/mine", status_code=204)
async def delete_review(adv_id: str, me: dict = Depends(current_member)):
    await explore_repo.delete_review(adv_id, me["user_id"])


@router.get("/admin/reviews", response_model=list[AdminReview])
async def admin_reviews(status: str = Query("pending", pattern="^(pending|approved|rejected|all)$"),
                        _: dict = Depends(require_role("admin"))):
    docs = await explore_repo.reviews(status=None if status == "all" else status, order_by_updated=True)
    advs = await explore_repo.titles(d["adventure_id"] for d in docs)
    users = {uid: u.get("email", "") for uid, u in (await members.get_users(d["user_id"] for d in docs)).items()}
    return [AdminReview(**_out(d).model_dump(), adventure_title=advs.get(d["adventure_id"], "Removed adventure"),
                        author_email=users.get(d["user_id"], "")) for d in docs]


@router.post("/admin/reviews/{review_id}/decision", response_model=Review)
async def decide_review(review_id: str, body: ReviewDecision, _: dict = Depends(require_role("admin"))):
    doc = await explore_repo.decide_review(review_id, body.status, body.note.strip())
    if not doc:
        raise HTTPException(404, "Review not found")
    title = (await explore_repo.titles([doc["adventure_id"]])).get(doc["adventure_id"], "the walk")
    if body.status == "approved":
        await notify(doc["user_id"], f"Your review of “{title}” is now live. Thanks for sharing!", "/explore")
        await award_trail_critic(doc["user_id"])
    else:
        await notify(doc["user_id"], f"Your review of “{title}” wasn't published." + (f" {body.note.strip()}" if body.note.strip() else ""), "/explore")
    return _out(doc)
