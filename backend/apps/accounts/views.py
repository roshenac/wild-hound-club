"""Member account, dog and admin endpoints.

Files a member removes are erased from storage rather than only hidden."""
from datetime import timedelta
from typing import Literal

from django.db import transaction
from django.db.models import Count
from django.http import HttpResponse
from django.utils import timezone
from pydantic import BaseModel

from apps.accounts import members as m
from apps.accounts.billing_guard import require_settled
from apps.accounts.member_admin import manage_member, deletion_path
from apps.accounts.archive import archive_response
from apps.accounts.export import build_export
from apps.core.access import ROLES, effective_role, require_recent_login, change_role
from apps.core.admin_email import send_admin_email
from apps.core.api import ApiError, api_path, endpoint, jsonable, row
from apps.core.storage import IMAGE_TYPES, StorageError, get_object
from apps.data.models import AuthentikIdentity, Dog as DogRow, File, PodMember, User
from models.core import Dog, DogIn, MembersResponse, Profile, ProfileUpdate, RoleIn

GRACE_DAYS = 30
RANK = {r: len(ROLES) - i for i, r in enumerate(ROLES)}


class DeletionIn(BaseModel):
    confirm: Literal[True]
    include_club_login: bool = False


def _photo(path: str) -> HttpResponse:
    try:
        data, ctype = get_object(path)
    except StorageError:
        raise ApiError(404, "Photo unavailable")
    resp = HttpResponse(data, content_type=ctype)
    # no-cache: a phone must never show the previous photo from its HTTP cache after the owner changes it
    resp["Cache-Control"] = "private, no-cache"
    return resp


# ---------- My Account ----------
@endpoint("GET", access="member", response=Profile)
def get_me(request):
    return Profile(**request.member)


@endpoint("PATCH", access="member", body=ProfileUpdate, response=Profile)
def update_me(request):
    changes = {k: v.strip() for k, v in request.payload.model_dump().items()}
    User.objects.filter(user_id=request.member["user_id"]).update(**changes)
    return Profile(**{**request.member, **changes})


@endpoint("POST", access="member", response=Profile, file="file")
def upload_my_photo(request):
    member = request.member
    data, ext = m.read_photo(request)
    result = m.store_photo("users", member["user_id"], data, ext, "Photo upload failed — please try again shortly")
    User.objects.filter(user_id=member["user_id"]).update(photo_path=result["path"])
    m.remove_objects([member.get("photo_path")])  # the replaced photo is erased, not kept
    return Profile(**{**member, "photo_path": result["path"]})


@endpoint("GET", access="member")
def my_photo(request):
    if not request.member.get("photo_path"):
        raise ApiError(404, "No photo")
    return _photo(request.member["photo_path"])


@endpoint("DELETE", access="member", response=Profile)
def remove_my_photo(request):
    member = request.member
    User.objects.filter(user_id=member["user_id"]).update(photo_path=None)
    m.remove_objects([member.get("photo_path")])
    return Profile(**{**member, "photo_path": None})


@endpoint("GET", access="member")
def export_my_data(request):
    """GDPR: a copy of everything the app stores about this member (allowed while deletion is pending)."""
    require_recent_login(request)
    return jsonable(build_export(request.member))


@endpoint("GET", access="member")
def export_my_data_archive(request):
    """The export as a ZIP with the profile and dog photos (allowed while deletion is pending)."""
    require_recent_login(request)
    return archive_response(request.member)


@endpoint("POST", access="member", body=DeletionIn, response=Profile)
def request_deletion(request):
    """Hides the account now; the purge job (apps/accounts/purge.py) removes it for good after the grace period."""
    require_recent_login(request)
    uid = request.member["user_id"]
    with transaction.atomic():
        if request.member["role"] == "admin":
            admins = list(User.objects.select_for_update().filter(m.in_env(), role="admin", access_state="active",
                          deletion_scheduled_for=None).order_by("pk").values_list("pk", flat=True))
            if not any(pk != uid for pk in admins):
                raise ApiError(409, "You're the only admin. Make someone else an admin before deleting your account.")
        user = User.objects.select_for_update().filter(pk=uid, access_state="active", deletion_scheduled_for=None).first()
        if not user or user.role != request.member["role"]:
            raise ApiError(409, "Account changed. Refresh before continuing.")
        require_settled(user)
        linked = user.role == "member" and AuthentikIdentity.objects.filter(user__username=uid).exists()
        if linked:
            if not request.payload.include_club_login:
                raise ApiError(409, "Refresh My Account to confirm deletion of your club login.")
            deletion_path(user)
        now = timezone.now()
        changes = {"deletion_requested_at": now, "deletion_scheduled_for": now + timedelta(days=GRACE_DAYS),
                   "delete_club_identity": linked}
        User.objects.filter(pk=uid).update(**changes)
        PodMember.objects.filter(user_id=uid, status="active").update(status="left", left_at=now,
                                                                      left_reason="account_deletion")
    return Profile(**{**request.member, **changes})


@endpoint("POST", access="member", response=Profile)
def restore_account(request):
    member = request.member
    if not member.get("deletion_scheduled_for"):
        raise ApiError(409, "This account isn't scheduled for deletion")
    if not User.objects.filter(pk=member["user_id"], access_state="active", deletion_scheduled_for__isnull=False).update(
            deletion_requested_at=None, deletion_scheduled_for=None, delete_club_identity=False):
        raise ApiError(409, "Deletion has already started.")
    return Profile(**{**member, "deletion_requested_at": None, "deletion_scheduled_for": None})


# ---------- dogs ----------
def _scope(member: dict):
    """Members reach only their own dogs; admins reach every dog. Returns the owner filter (None = any owner)."""
    return None if member["role"] == "admin" else member["user_id"]


def _get_dog(dog_id: str, member: dict) -> dict:
    doc = m.get_dog(dog_id, owner_id=_scope(member))
    if not doc:
        raise ApiError(404, "Dog not found")
    return doc


@endpoint("GET", access="member", response=list[Dog])
def list_dogs(request):
    return [m.dog_out(d) for d in m.dogs_of(request.member["user_id"], limit=m.MAX_DOGS)]


@endpoint("POST", access="member", body=DogIn, response=Dog, status=201)
def create_dog(request):
    member, body = request.member, request.payload
    dog = Dog(owner_id=member["user_id"], name=body.name, breed=body.breed, date_of_birth=body.date_of_birth)
    with transaction.atomic():  # the owner row lock stops double-clicks going past the limit
        list(User.objects.select_for_update().filter(user_id=member["user_id"]).values_list("user_id"))
        if DogRow.objects.filter(owner_id=member["user_id"]).count() >= m.MAX_DOGS:
            raise ApiError(400, f"You can add up to {m.MAX_DOGS} dogs")
        DogRow.objects.create(id=dog.id, owner_id=member["user_id"], name=dog.name, breed=dog.breed,
                              date_of_birth=dog.date_of_birth, created_at=dog.created_at)
    if member.get("membership_status") == "active":
        from apps.training.progress import grant_membership  # members' new dogs get every skill too
        grant_membership({**dog.model_dump(), "owner_id": member["user_id"]})
    owner_name = " ".join(part for part in ((member.get("first_name") or "").strip(),
                                              (member.get("last_name") or "").strip()) if part)
    send_admin_email(
        "A dog was added to Wild Hound Club",
        "A member has added a dog to their account.\n\n"
        f"Dog: {dog.name}\n"
        f"Breed: {dog.breed or 'Not provided'}\n"
        f"Owner: {owner_name or 'Not provided'}\n"
        f"Email: {member.get('email') or 'Not provided'}\n",
    )
    return dog


@endpoint("PUT", access="member", body=DogIn, response=Dog)
def update_dog(request, dog_id: str):
    doc = _get_dog(dog_id, request.member)
    data = request.payload.model_dump()
    DogRow.objects.filter(id=dog_id).update(**data)
    return m.dog_out({**doc, **data})


@endpoint("DELETE", access="member", status=204, bare_204=True)
def delete_dog(request, dog_id: str):
    _get_dog(dog_id, {**request.member, "role": "member"})  # only the owner deletes
    file_ids = list(File.objects.filter(dog_id=dog_id).values_list("id", flat=True))
    m.erase_files(file_ids)  # the dog's photos are erased; its rows (medical card, logs, ...) cascade
    DogRow.objects.filter(id=dog_id).delete()


@endpoint("POST", access="member", response=Dog, file="file")
def upload_dog_photo(request, dog_id: str):
    member = request.member
    doc = _get_dog(dog_id, {**member, "role": "member"})
    data, ext = m.read_photo(request)
    result = m.store_photo("dogs", member["user_id"], data, ext, "Photo upload failed",
                           busy="Photo storage is temporarily unavailable. Please try again shortly.")
    with transaction.atomic():
        old = list(File.objects.filter(dog_id=dog_id).values_list("id", flat=True))
        File.objects.filter(dog_id=dog_id).update(is_deleted=True)
        File.objects.create(owner_id=member["user_id"], dog_id=dog_id, storage_path=result["path"],
                            original_filename=request.FILES["file"].name or "", content_type=IMAGE_TYPES[ext],
                            size=result.get("size", len(data)))
        DogRow.objects.filter(id=dog_id).update(photo_path=result["path"])
    m.erase_files(old)  # the previous photo is erased, not kept
    return m.dog_out({**doc, "photo_path": result["path"]})


@endpoint("GET", access="member")
def get_dog_photo(request, dog_id: str):
    member = request.member
    doc = m.get_dog(dog_id, owner_id=_scope(member))
    if not doc and m.shares_pod(member["user_id"], dog_id):
        doc = m.get_dog(dog_id)  # pod co-members may see each other's dog photos (and nothing else)
    if not doc:
        raise ApiError(404, "Dog not found")
    if not doc.get("photo_path"):
        raise ApiError(404, "No photo")
    return _photo(doc["photo_path"])


# ---------- admin: members and roles ----------
@endpoint("GET", access="admin", response=MembersResponse)
def list_members(request):
    counts = {r["owner_id"]: r["n"] for r in DogRow.objects.values("owner_id").annotate(n=Count("id")).order_by()}
    people = User.objects.filter(m.in_env()).order_by("-created_at")
    return MembersResponse(
        roles=[r for r in ROLES if RANK[r] <= RANK[request.member["role"]]],
        members=[{**row(p), "role": effective_role(p.role), "dog_count": counts.get(p.user_id, 0)} for p in people],
    )


@endpoint("GET", access="admin", response=list[Dog])
def member_dogs(request, user_id: str):
    return [m.dog_out(d) for d in m.dogs_of(user_id)]


@endpoint("PATCH", access="admin", body=RoleIn)
def set_role(request, user_id: str):
    role = request.payload.role
    if role not in ROLES or RANK[role] > RANK[request.member["role"]]:
        raise ApiError(403, "Not allowed")
    change_role(request, user_id, role)
    return {"user_id": user_id, "role": role}


urlpatterns = [
    api_path("me", get_me, update_me),
    api_path("me/photo", upload_my_photo, my_photo, remove_my_photo),
    api_path("me/export", export_my_data),
    api_path("me/export/archive", export_my_data_archive),
    api_path("me/delete-request", request_deletion),
    api_path("me/restore", restore_account),
    api_path("dogs", list_dogs, create_dog),
    api_path("dogs/<str:dog_id>", update_dog, delete_dog),
    api_path("dogs/<str:dog_id>/photo", upload_dog_photo, get_dog_photo),
    api_path("admin/members", list_members),
    api_path("admin/members/<str:user_id>/manage", manage_member),
    api_path("admin/members/<str:user_id>/dogs", member_dogs),
    api_path("admin/members/<str:user_id>/role", set_role),
]
