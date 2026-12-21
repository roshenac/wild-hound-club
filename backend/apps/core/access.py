"""Who is calling: the signed-in member, created on first sign-in, with roles read from the database on every
request (never from the token or body). Same rules as the FastAPI app (lib/auth.py)."""
import logging
import os

from django.db import transaction
from django.db.models import Q
from django.utils import timezone

from apps.core.api import ApiError, row
from apps.core.clerk import clerk_user, publishable_key, require_user
from apps.data.models import User, UserFavouriteSkill

logger = logging.getLogger(__name__)
ROLES = ["admin", "member"]  # highest first
DEFAULT_ROLE = "member"
RETIRED_ROLES: dict[str, str] = {}
# While a deletion request is pending the account is hidden: only these stay reachable.
PENDING_DELETION_ALLOWED = {("GET", "/api/me"), ("POST", "/api/me/restore"), ("GET", "/api/me/export"),
                            ("GET", "/api/me/export/archive")}


def env_name() -> str:
    """Members are kept apart per Clerk instance: "live" for pk_live_ keys, otherwise "preview"."""
    return "live" if publishable_key().startswith("pk_live_") else "preview"


def effective_role(role) -> str:
    role = RETIRED_ROLES.get(role, role)
    return role if role in ROLES else DEFAULT_ROLE


def first_sign_in_facts(user_id: str) -> dict:
    data = clerk_user(user_id)
    admins = {e.strip().lower() for e in os.environ.get("ADMIN_EMAIL", "").split(",") if e.strip()}
    verified = [e["email_address"].lower() for e in data.get("email_addresses", [])
                if (e.get("verification") or {}).get("status") == "verified"]
    primary = next((e["email_address"] for e in data.get("email_addresses", [])
                    if e.get("id") == data.get("primary_email_address_id")), None)
    return {"role": "admin" if any(e in admins for e in verified) else DEFAULT_ROLE,
            "email": primary or (verified[0] if verified else ""),
            "first_name": data.get("first_name") or "", "last_name": data.get("last_name") or ""}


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
    uid = require_user(request)["user_id"]
    member = member_dict(uid)
    if member is None or not member.get("role"):
        facts = first_sign_in_facts(uid)
        if member is None and effective_role(facts["role"]) != "admin" and not signups_open():
            raise ApiError(403, "signups_closed")  # sign-ups closed: no new accounts (admins can always get in)
        member = provision_user(uid, facts)
        from apps.accounts.welcome import queue_welcome
        queue_welcome(uid)  # one friendly welcome email, after the request
    if member.get("deletion_scheduled_for") and (request.method, request.path.rstrip("/")) not in PENDING_DELETION_ALLOWED:
        raise ApiError(403, "This account is scheduled for deletion. Restore it from My Account to continue.")
    env = env_name()
    if member.get("env") != env:
        User.objects.filter(user_id=uid).update(env=env)
    return {**member, "env": env, "role": effective_role(member["role"])}


def resolve_access(request, access: str):
    if access == "public":
        return None
    if access == "clerk":
        return require_user(request)
    member = current_member(request)
    if access == "member":
        return member
    if access == "admin":
        if member["role"] not in ("admin",):
            raise ApiError(403, "Not allowed")
        return member
    raise ValueError(f"unknown access level {access!r}")
