"""Explore adventures (browse-only for members, managed by admins) and favourites. Same contract as the
adventures section of FastAPI's routers/community.py; reviews and guide follow in their own modules."""
import uuid
from datetime import datetime, timezone

from django.db.models import Avg, Count

from apps.content.views import _is_uuid, get_file_row
from apps.core.api import ApiError, api_path, endpoint, row
from apps.data.models import Adventure as AdventureRow, AdventureFavourite, AdventureReview
from models.community import Adventure, AdventureIn


def adventures(active_only: bool = False, with_pin: bool = False) -> list[dict]:
    qs = AdventureRow.objects.filter(is_deleted=False)
    if active_only:
        qs = qs.filter(active=True)
    if with_pin:
        qs = qs.filter(lat__isnull=False, lng__isnull=False)
    return [row(a) for a in qs.order_by("-created_at")[:2000]]


def get_adventure(adv_id, active_only: bool = False) -> dict | None:
    if not adv_id or not _is_uuid(adv_id):
        return None
    qs = AdventureRow.objects.filter(id=adv_id, is_deleted=False)
    if active_only:
        qs = qs.filter(active=True)
    a = qs.first()
    return row(a) if a else None


def favourite_ids(user_id: str) -> set[str]:
    return {str(i) for i in AdventureFavourite.objects.filter(user_id=user_id).values_list("adventure_id", flat=True)}


def rating_summary(ids: list[str] | None = None) -> dict[str, tuple[float, int]]:
    qs = AdventureReview.objects.filter(status="approved")
    if ids is not None:
        ids = [i for i in ids if _is_uuid(i)]
        if not ids:
            return {}
        qs = qs.filter(adventure_id__in=ids)
    out = qs.values("adventure_id").annotate(avg=Avg("rating"), n=Count("id"))
    return {str(r["adventure_id"]): (round(float(r["avg"]), 1), r["n"]) for r in out}


def _check_image(file_id):
    if file_id and not get_file_row(file_id, image_only=True):
        raise ApiError(422, "Choose an image from the file library")


@endpoint("GET", access="member", response=list[Adventure])
def list_adventures(request):
    docs = adventures(active_only=True)
    favs = favourite_ids(request.member["user_id"])
    ratings = rating_summary([d["id"] for d in docs])
    return [Adventure(**d, is_favourite=d["id"] in favs, rating_avg=ratings.get(d["id"], (None, 0))[0],
                      rating_count=ratings.get(d["id"], (None, 0))[1]) for d in docs]


@endpoint("PUT", access="member", status=204)
def add_favourite(request, adv_id: str):
    if not get_adventure(adv_id, active_only=True):
        raise ApiError(404, "Adventure not found")
    AdventureFavourite.objects.get_or_create(user_id=request.member["user_id"], adventure_id=adv_id)


@endpoint("DELETE", access="member", status=204)
def remove_favourite(request, adv_id: str):
    if _is_uuid(adv_id):
        AdventureFavourite.objects.filter(user_id=request.member["user_id"], adventure_id=adv_id).delete()


@endpoint("GET", access="admin", response=list[Adventure])
def admin_adventures(request):
    return [Adventure(**d) for d in adventures()]


@endpoint("POST", access="admin", body=AdventureIn, response=Adventure, status=201)
def create_adventure(request):
    body = request.payload
    _check_image(body.image_file_id)
    doc = {"id": str(uuid.uuid4()), **body.model_dump(), "created_at": datetime.now(timezone.utc)}
    AdventureRow.objects.create(**doc)
    return Adventure(**doc)


@endpoint("PUT", access="admin", body=AdventureIn, response=Adventure)
def update_adventure(request, adv_id: str):
    body = request.payload
    _check_image(body.image_file_id)
    if not _is_uuid(adv_id) or not AdventureRow.objects.filter(id=adv_id, is_deleted=False).update(**body.model_dump()):
        raise ApiError(404, "Adventure not found")
    return Adventure(**get_adventure(adv_id))


@endpoint("DELETE", access="admin", status=204)
def delete_adventure(request, adv_id: str):
    if _is_uuid(adv_id):
        AdventureRow.objects.filter(id=adv_id).update(is_deleted=True, active=False)


urlpatterns = [
    api_path("adventures", list_adventures),
    api_path("adventures/<str:adv_id>/favourite", add_favourite, remove_favourite),
    api_path("admin/adventures", admin_adventures, create_adventure),
    api_path("admin/adventures/<str:adv_id>", update_adventure, delete_adventure),
]
