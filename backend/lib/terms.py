"""Terms acceptance: every checkout and booking must carry the current Terms version; we record it on the member."""
from datetime import datetime, timezone

from fastapi import HTTPException

from lib.db import db

TERMS_VERSION = "2026-12-21"  # keep in sync with frontend/src/pages/Legal.tsx


async def require_terms(me: dict, version: str) -> None:
    if version != TERMS_VERSION:
        raise HTTPException(400, "Please accept the Terms & Conditions to continue")
    if me.get("terms_version") != TERMS_VERSION:
        await db.users.update_one({"user_id": me["user_id"]},
                                  {"$set": {"terms_version": TERMS_VERSION, "terms_accepted_at": datetime.now(timezone.utc)}})
