"""Who is calling: the signed-in member, created on first sign-in, with roles read from the database on every
request (never from the token or body). Same rules as the FastAPI app (lib/auth.py)."""
import logging

from django.db import transaction
from django.db.models import Q
from django.utils import timezone

from apps.core.api import ApiError, row
from apps.data.models import User, UserFavouriteSkill

logger = logging.getLogger(__name__)
ROLES = ["admin", "member"]  # highest first
DEFAULT_ROLE = "member"
RETIRED_ROLES: dict[str, str] = {}
# While a deletion request is pending the account is hidden: only these stay reachable.
PENDING_DELETION_ALLOWED = {("GET", "/api/me"), ("POST", "/api/me/restore"), ("GET", "/api/me/export"),
                            ("GET", "/api/me/export/archive")}


def env_name() -> str:
    """Local accounts belong to this self-hosted installation."""
    return "selfhosted"


def effective_role(role) -> str:
    role = RETIRED_ROLES.get(role, role)
    return role if role in ROLES else DEFAULT_ROLE


def member_dict(uid: str):
    u = User.objects.filter(user_id=uid).first()
    if u is None:
        return None
    d = row(u)
    d["favourite_skills"] = list(UserFavouriteSkill.objects.filter(user_id=uid).order_by("created_at")
                                 .values_list("skill_slug_id", flat=True))
    return d


def signups_open() -> bool:
    from apps.training.catalogue import get_config
    return get_config().get("signups_open", True) is not False


def provision_user(uid: str, facts: dict) -> dict:
    """First sign-in: create the member (or fill a missing role) without ever overwriting an existing account."""
    with transaction.atomic():
        User.objects.filter(Q(role__isnull=True) | Q(role=""), user_id=uid).update(role=facts["role"])
        User.objects.bulk_create([User(
            user_id=uid, role=facts["role"], email=facts["email"], first_name=facts["first_name"],
            last_name=facts["last_name"], phone="", country="United Kingdom", membership_status="none",
            created_at=timezone.now())], ignore_conflicts=True)
    return member_dict(uid)


def current_member(request) -> dict:
    if not getattr(request, "user", None) or not request.user.is_authenticated:
        raise ApiError(401, "Not signed in")
    uid = request.user.username
    member = member_dict(uid)
    if member is None or not member.get("role"):
        raise ApiError(403, "Account setup is incomplete")
    if member.get("access_state") != "active":
        raise ApiError(403, "Account access is suspended")
    if member.get("deletion_scheduled_for") and (request.method, request.path.rstrip("/")) not in PENDING_DELETION_ALLOWED:
        raise ApiError(403, "This account is scheduled for deletion. Restore it from My Account to continue.")
    env = env_name()
    if member.get("env") != env:
        User.objects.filter(user_id=uid).update(env=env)
    return {**member, "env": env, "role": effective_role(member["role"])}


def require_recent_login(request):
    stamp = request.session.get("whc_verified_at")
    if type(stamp) not in (int, float) or not -30 <= timezone.now().timestamp() - stamp <= 600:
        raise ApiError(428, "Confirm your identity with Authentik and try again.")


@transaction.atomic
def change_role(request, user_id, role):
    from django.contrib.auth import get_user_model
    require_recent_login(request)
    if role not in ROLES:
        raise ApiError(403, "Not allowed")
    # Lock admins in a consistent order, including the actor, before changing privileges.
    admins = list(User.objects.select_for_update().filter(env=env_name(), role="admin", access_state="active",
                  deletion_scheduled_for=None).order_by("pk").values_list("pk", flat=True))
    if request.user.username not in admins:
        raise ApiError(403, "Not allowed")
    target = User.objects.select_for_update().filter(pk=user_id, env=env_name()).first()
    if not target:
        raise ApiError(404, "Not found")
    if target.access_state != "active" or target.deletion_scheduled_for:
        raise ApiError(409, "Restore account access before changing roles.")
    if target.role == role:
        return
    if user_id in admins and len(admins) == 1:
        raise ApiError(409, "Keep at least one admin")
    auth = get_user_model().objects.select_for_update().filter(username=user_id, is_active=True).first()
    if not auth:
        raise ApiError(409, "Check the linked sign-in account before changing roles.")
    target.role = role
    target.save(update_fields=["role"])
    # Rotate the session hash on both promotion and demotion. Staff flags are
    # granted separately when a newly signed-in admin opens Django admin.
    auth.set_unusable_password()
    auth.is_staff = auth.is_superuser = False
    auth.save(update_fields=["password", "is_staff", "is_superuser"])


def resolve_access(request, access: str):
    if access == "public":
        return None
    if access == "session":
        if not getattr(request, "user", None) or not request.user.is_authenticated:
            raise ApiError(401, "Not signed in")
        return {"user_id": request.user.username}
    member = current_member(request)
    if access == "member":
        return member
    if access == "admin":
        if member["role"] not in ("admin",):
            raise ApiError(403, "Not allowed")
        path = request.path.rstrip("/")
        if request.method != "GET" and (path.startswith("/api/admin/registration-requests/")
                                         or path.startswith("/api/admin/members/")):
            require_recent_login(request)
        return member
    raise ValueError(f"unknown access level {access!r}")
