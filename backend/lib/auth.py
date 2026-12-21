"""Roles + the signed-in member. Roles are read from the database on every request,
never from the token or the request body."""
import asyncio

import os
from datetime import datetime, timezone

import requests
from fastapi import Depends, HTTPException, Request
from pymongo import ReturnDocument
from pymongo.errors import DuplicateKeyError
from starlette.concurrency import run_in_threadpool

from clerk_auth import require_user
from lib.db import db

# Highest first; keep `admin`.
ROLES = ["admin", "member"]
DEFAULT_ROLE = "member"
RETIRED_ROLES: dict[str, str] = {}
RANK = {r: len(ROLES) - i for i, r in enumerate(ROLES)}

ENV = "live" if os.environ.get("CLERK_PUBLISHABLE_KEY", "").startswith("pk_live_") else "preview"
IN_ENV = {"env": {"$in": [ENV, None]}}


def effective_role(role) -> str:
    role = RETIRED_ROLES.get(role, role)
    return role if role in ROLES else DEFAULT_ROLE


def _clerk_user(user_id: str) -> dict:
    """One Clerk lookup on first sign-in, never per request."""
    r = requests.get(f"https://api.clerk.com/v1/users/{user_id}", timeout=10,
                     headers={"Authorization": f"Bearer {os.environ['CLERK_SECRET_KEY']}", "User-Agent": "emergent-app"})
    r.raise_for_status()
    return r.json()


def _first_sign_in_facts(user_id: str) -> dict:
    data = _clerk_user(user_id)
    admins = {e.strip().lower() for e in os.environ.get("ADMIN_EMAIL", "").split(",") if e.strip()}
    verified = [e["email_address"].lower() for e in data.get("email_addresses", [])
                if (e.get("verification") or {}).get("status") == "verified"]
    primary_id = data.get("primary_email_address_id")
    primary = next((e["email_address"] for e in data.get("email_addresses", []) if e.get("id") == primary_id), None)
    return {
        "role": "admin" if any(e in admins for e in verified) else DEFAULT_ROLE,
        "email": primary or (verified[0] if verified else ""),
        "first_name": data.get("first_name") or "",
        "last_name": data.get("last_name") or "",
    }


# While a deletion request is pending the account is hidden: only these stay reachable.
PENDING_DELETION_ALLOWED = {("GET", "/api/me"), ("POST", "/api/me/restore"), ("GET", "/api/me/export")}


_bg: set = set()  # keep background tasks referenced until done


async def signups_open() -> bool:
    cfg = await db.app_config.find_one({"key": "main"}, {"_id": 0, "signups_open": 1}) or {}
    return cfg.get("signups_open", True) is not False


async def current_member(request: Request, user: dict = Depends(require_user)) -> dict:
    uid = user["user_id"]
    member = await db.users.find_one({"user_id": uid}, {"_id": 0})
    if member is None or not member.get("role"):
        facts = await run_in_threadpool(_first_sign_in_facts, uid)
        role = facts["role"]
        # while sign-ups are closed, no new member accounts are created (admins can always get in)
        if member is None and effective_role(role) != "admin" and not await signups_open():
            raise HTTPException(status_code=403, detail="signups_closed")
        await db.users.update_one({"user_id": uid, "role": {"$in": [None, ""]}}, {"$set": {"role": role}})
        try:
            member = await db.users.find_one_and_update(
                {"user_id": uid},
                {"$setOnInsert": {
                    "user_id": uid, "role": role, "email": facts["email"],
                    "first_name": facts["first_name"], "last_name": facts["last_name"],
                    "phone": "", "country": "United Kingdom",
                    "membership_status": "none", "membership_renews_at": None,
                    "created_at": datetime.now(timezone.utc),
                }},
                upsert=True, projection={"_id": 0}, return_document=ReturnDocument.AFTER)
        except DuplicateKeyError:
            member = await db.users.find_one({"user_id": uid}, {"_id": 0})
        from lib.welcome import send_welcome  # new member: one friendly welcome email, in the background
        _bg.add(t := asyncio.create_task(send_welcome(uid)))
        t.add_done_callback(_bg.discard)
    if member.get("deletion_scheduled_for") and (request.method, request.url.path.rstrip("/")) not in PENDING_DELETION_ALLOWED:
        raise HTTPException(status_code=403, detail="This account is scheduled for deletion. Restore it from My Account to continue.")
    if member.get("env") != ENV:
        await db.users.update_one({"user_id": uid}, {"$set": {"env": ENV}})
    return {**member, "env": ENV, "role": effective_role(member["role"])}


def require_role(*roles: str):
    async def check(member: dict = Depends(current_member)) -> dict:
        if member["role"] not in roles:
            raise HTTPException(status_code=403, detail="Not allowed")
        return member
    return check
