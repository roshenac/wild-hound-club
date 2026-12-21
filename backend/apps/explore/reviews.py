"""Walk reviews: one editable review per member per adventure; every new or edited review waits for admin approval and
only approved ones are shown to others or counted in ratings. Same contract as FastAPI's routers/reviews.py."""
from datetime import datetime, timezone

from django.db import IntegrityError, transaction
from django.db.models import Q
from django.db.models.functions import Coalesce
from pydantic import BaseModel, Field

from apps.accounts import members as m
from apps.content.views import _is_uuid
from apps.core.api import ApiError, api_path, endpoint, row
from apps.core.notify import notify
from apps.data.models import Adventure as AdventureRow, AdventureReview, User
from apps.explore.adventures import get_adventure
from apps.training.stages import achieve
from models.reviews import AdminReview, Review, ReviewDecision, ReviewIn

CRITIC_REVIEWS = 3


class ReviewQuery(BaseModel):
    status: str = Field("pending", pattern="^(pending|approved|rejected|all)$")


def _rows(qs) -> list[dict]:
    qs = qs.select_related("user", "dog")
    return [{**row(r), "author_name": r.user.first_name or "Member", "dog_name": r.dog.name if r.dog_id else ""} for r in qs]


def titles(ids) -> dict[str, str]:
    ids = [i for i in set(ids) if _is_uuid(i)]
    return {str(i): t for i, t in AdventureRow.objects.filter(id__in=ids).values_list("id", "title")} if ids else {}


def _out(d: dict, uid: str = "") -> Review:
    return Review(**{k: v for k, v in d.items() if k in Review.model_fields and k != "mine"}, mine=d["user_id"] == uid)


def _adventure(adv_id: str) -> dict:
    adv = get_adventure(adv_id, active_only=True)
    if not adv:
        raise ApiError(404, "Adventure not found")
    return adv


def award_trail_critic(user_id: str) -> None:
    """Three approved reviews earn the Trail Critic badge for each of the member's dogs (once; kept if a review is later hidden)."""
    if AdventureReview.objects.filter(user_id=user_id, status="approved").count() < CRITIC_REVIEWS:
        return
    new = 0
    for dog in m.dogs_of(user_id):
        new += achieve(user_id, dog["id"], f"trail-critic:{dog['id']}", "trail-critic", "Trail Critic",
                       f"{CRITIC_REVIEWS} walk reviews approved")
    if new:
        notify(user_id, "You earned the Trail Critic badge for sharing three walk reviews. Thank you!", "/progress/passport")


@endpoint("GET", access="member", response=list[Review])
def list_reviews(request, adv_id: str):
    _adventure(adv_id)
    uid = request.member["user_id"]
    qs = AdventureReview.objects.filter(Q(status="approved") | Q(user_id=uid), adventure_id=adv_id).order_by("-created_at")[:300]
    return [_out(d, uid) for d in _rows(qs)]


@endpoint("PUT", access="member", body=ReviewIn, response=Review)
def save_review(request, adv_id: str):
    body, uid = request.payload, request.member["user_id"]
    _adventure(adv_id)
    if body.dog_id and not m.get_dog(body.dog_id, owner_id=uid):
        raise ApiError(404, "Dog not found")
    fields = {"rating": body.rating, "text": body.text, "tip": body.tip, "dog_id": body.dog_id or None,
              "status": "pending", "admin_note": "", "updated_at": datetime.now(timezone.utc)}  # every edit goes back for approval
    for _ in range(2):
        try:
            with transaction.atomic():
                if not AdventureReview.objects.filter(adventure_id=adv_id, user_id=uid).update(**fields):
                    AdventureReview.objects.create(adventure_id=adv_id, user_id=uid, **fields)
            break
        except IntegrityError:  # a simultaneous first save: the second becomes an update
            continue
    return _out(_rows(AdventureReview.objects.filter(adventure_id=adv_id, user_id=uid))[0], uid)


@endpoint("DELETE", access="member", status=204)
def delete_review(request, adv_id: str):
    if _is_uuid(adv_id):
        AdventureReview.objects.filter(adventure_id=adv_id, user_id=request.member["user_id"]).delete()


@endpoint("GET", access="admin", response=list[AdminReview], query=ReviewQuery)
def admin_reviews(request):
    status = request.params.status
    qs = AdventureReview.objects.all() if status == "all" else AdventureReview.objects.filter(status=status)
    docs = _rows(qs.order_by(Coalesce("updated_at", "created_at").desc())[:300])
    advs = titles(d["adventure_id"] for d in docs)
    emails = dict(User.objects.filter(user_id__in={d["user_id"] for d in docs}).values_list("user_id", "email"))
    return [AdminReview(**_out(d).model_dump(), adventure_title=advs.get(d["adventure_id"], "Removed adventure"),
                        author_email=emails.get(d["user_id"], "") or "") for d in docs]


@endpoint("POST", access="admin", body=ReviewDecision, response=Review)
def decide_review(request, review_id: str):
    doc = decide(review_id, request.payload.status, request.payload.note)
    if not doc:
        raise ApiError(404, "Review not found")
    return _out(doc)


def decide(review_id: str, status: str, note: str = "") -> dict | None:
    """Approve or reject a review and tell its author (also used by Django Admin's review actions)."""
    note = note.strip()
    if not _is_uuid(review_id) or not AdventureReview.objects.filter(id=review_id).update(status=status, admin_note=note):
        return None
    doc = _rows(AdventureReview.objects.filter(id=review_id))[0]
    title = titles([doc["adventure_id"]]).get(doc["adventure_id"], "the walk")
    if status == "approved":
        notify(doc["user_id"], f"Your review of “{title}” is now live. Thanks for sharing!", "/explore")
        award_trail_critic(doc["user_id"])
    else:
        notify(doc["user_id"], f"Your review of “{title}” wasn't published." + (f" {note}" if note else ""), "/explore")
    return doc


urlpatterns = [
    api_path("adventures/<str:adv_id>/reviews", list_reviews),
    api_path("adventures/<str:adv_id>/reviews/mine", save_review, delete_review),
    api_path("admin/reviews", admin_reviews),
    api_path("admin/reviews/<str:review_id>/decision", decide_review),
]
