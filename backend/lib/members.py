"""Members + dogs data access (PostgreSQL).

Rows come back as plain dicts shaped like the old Mongo documents (dates of birth as ISO strings, a member's
favourite skills as a list), so routers that still keep their own data in MongoDB can use them unchanged while the
migration is in progress. Each function runs in its own short transaction unless a session is passed in."""
import os
import uuid
from datetime import date, datetime, timezone
from typing import Any, Iterable, Optional

from sqlalchemy import ColumnElement, delete, func, insert, or_, select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert

from lib.pg import session_scope
from orm import DeletionLog, Dog, File, User, UserFavouriteSkill
from orm.base import utcnow

# Which Clerk instance this server talks to; members created on the other instance are hidden (see lib.auth).
ENV = "live" if os.environ.get("CLERK_PUBLISHABLE_KEY", "").startswith("pk_live_") else "preview"

_USER_COLS = [c.key for c in User.__table__.columns]
_DOG_COLS = [c.key for c in Dog.__table__.columns]


def in_env() -> ColumnElement[bool]:
    return or_(User.env == ENV, User.env.is_(None))


def _user(u: User, favourites: Optional[list[str]] = None) -> dict[str, Any]:
    d = {k: getattr(u, k) for k in _USER_COLS}
    if favourites is not None:
        d["favourite_skills"] = favourites
    return d


def _dog(d: Dog) -> dict[str, Any]:
    out = {k: getattr(d, k) for k in _DOG_COLS}
    out["date_of_birth"] = d.date_of_birth.isoformat() if d.date_of_birth else None
    return out


def _dob(v: Any) -> Optional[date]:
    if v is None or isinstance(v, date):
        return v
    return date.fromisoformat(str(v))


# ---------- users ----------
async def get_user(uid: str) -> Optional[dict]:
    async with session_scope() as s:
        u = await s.get(User, uid)
        if u is None:
            return None
        favs = (await s.execute(select(UserFavouriteSkill.skill_slug).where(UserFavouriteSkill.user_id == uid)
                                .order_by(UserFavouriteSkill.created_at))).scalars().all()
        return _user(u, list(favs))


async def get_users(ids: Iterable[str]) -> dict[str, dict]:
    ids = [i for i in set(ids) if i]
    if not ids:
        return {}
    async with session_scope() as s:
        return {u.user_id: _user(u) for u in (await s.execute(select(User).where(User.user_id.in_(ids)))).scalars()}


async def find_users(*where: ColumnElement[bool], env_only: bool = True, newest_first: bool = False) -> list[dict]:
    q = select(User).where(*where)
    if env_only:
        q = q.where(in_env())
    q = q.order_by(User.created_at.desc() if newest_first else User.created_at)
    async with session_scope() as s:
        return [_user(u) for u in (await s.execute(q)).scalars()]


async def count_users(*where: ColumnElement[bool], env_only: bool = True) -> int:
    q = select(func.count()).select_from(User).where(*where)
    if env_only:
        q = q.where(in_env())
    async with session_scope() as s:
        return (await s.execute(q)).scalar_one()


async def update_user(uid: str, **changes: Any) -> None:
    if changes:
        async with session_scope() as s:
            await s.execute(update(User).where(User.user_id == uid).values(**changes))


async def update_users(*where: ColumnElement[bool], **changes: Any) -> int:
    async with session_scope() as s:
        return (await s.execute(update(User).where(*where).values(**changes))).rowcount


async def provision_user(uid: str, facts: dict) -> dict:
    """First sign-in: create the member (or fill a missing role) without ever overwriting an existing account."""
    async with session_scope() as s:
        await s.execute(update(User).where(User.user_id == uid, or_(User.role.is_(None), User.role == ""))
                        .values(role=facts["role"]))
        await s.execute(pg_insert(User).values(
            user_id=uid, role=facts["role"], email=facts["email"], first_name=facts["first_name"],
            last_name=facts["last_name"], phone="", country="United Kingdom", membership_status="none",
            created_at=utcnow()).on_conflict_do_nothing(index_elements=[User.user_id]))
    return await get_user(uid)  # type: ignore[return-value]


async def claim_welcome(uid: str) -> Optional[dict]:
    """Atomically flip welcome_sent so concurrent first requests never double-send."""
    async with session_scope() as s:
        u = (await s.execute(update(User).where(User.user_id == uid, User.welcome_sent.is_(False))
                             .values(welcome_sent=True).returning(User))).scalar_one_or_none()
        return _user(u) if u else None


async def set_favourite(uid: str, slug: str, on: bool) -> None:
    async with session_scope() as s:
        if on:
            await s.execute(pg_insert(UserFavouriteSkill).values(user_id=uid, skill_slug=slug).on_conflict_do_nothing())
        else:
            await s.execute(delete(UserFavouriteSkill).where(UserFavouriteSkill.user_id == uid,
                                                             UserFavouriteSkill.skill_slug == slug))


async def emails_with_accounts(emails: Iterable[str]) -> set[str]:
    emails = list({e for e in emails if e})
    if not emails:
        return set()
    async with session_scope() as s:
        found = (await s.execute(select(User.email).where(User.email.in_(emails)))).scalars()
        return {e.lower() for e in found if e}


# ---------- dogs ----------
async def get_dog(dog_id: str, owner_id: Optional[str] = None) -> Optional[dict]:
    if not _is_uuid(dog_id):  # a malformed id is simply "not found" (Postgres would reject it as a uuid)
        return None
    q = select(Dog).where(Dog.id == dog_id)
    if owner_id is not None:
        q = q.where(Dog.owner_id == owner_id)
    async with session_scope() as s:
        d = (await s.execute(q)).scalar_one_or_none()
        return _dog(d) if d else None


async def get_dogs(ids: Iterable[str]) -> dict[str, dict]:
    ids = [i for i in set(ids) if _is_uuid(i)]
    if not ids:
        return {}
    async with session_scope() as s:
        return {d.id: _dog(d) for d in (await s.execute(select(Dog).where(Dog.id.in_(ids)))).scalars()}


async def dogs_of(owner_id: str, limit: Optional[int] = None) -> list[dict]:
    return await dogs_of_many([owner_id], limit=limit)


async def dogs_of_many(owner_ids: Iterable[str], limit: Optional[int] = None) -> list[dict]:
    owner_ids = list(set(owner_ids))
    if not owner_ids:
        return []
    q = select(Dog).where(Dog.owner_id.in_(owner_ids)).order_by(Dog.created_at).limit(limit)
    async with session_scope() as s:
        return [_dog(d) for d in (await s.execute(q)).scalars()]


async def count_dogs(owner_id: str) -> int:
    async with session_scope() as s:
        return (await s.execute(select(func.count()).select_from(Dog).where(Dog.owner_id == owner_id))).scalar_one()


async def dog_counts() -> dict[str, int]:
    async with session_scope() as s:
        rows = (await s.execute(select(Dog.owner_id, func.count()).group_by(Dog.owner_id))).all()
        return {owner: n for owner, n in rows}


async def create_dog(dog_id: str, owner_id: str, name: str, breed: str, date_of_birth: Any, created_at: datetime,
                     max_dogs: int) -> bool:
    """Insert unless the owner already has max_dogs (checked under a row lock on the owner, so double-clicks can't exceed it)."""
    async with session_scope() as s:
        await s.execute(select(User.user_id).where(User.user_id == owner_id).with_for_update())
        n = (await s.execute(select(func.count()).select_from(Dog).where(Dog.owner_id == owner_id))).scalar_one()
        if n >= max_dogs:
            return False
        await s.execute(insert(Dog).values(id=dog_id, owner_id=owner_id, name=name, breed=breed,
                                           date_of_birth=_dob(date_of_birth), created_at=created_at))
        return True


async def update_dog(dog_id: str, **changes: Any) -> None:
    if "date_of_birth" in changes:
        changes["date_of_birth"] = _dob(changes["date_of_birth"])
    async with session_scope() as s:
        await s.execute(update(Dog).where(Dog.id == dog_id).values(**changes))


async def delete_dog(dog_id: str) -> None:
    async with session_scope() as s:
        await s.execute(update(File).where(File.dog_id == dog_id).values(is_deleted=True))
        await s.execute(delete(Dog).where(Dog.id == dog_id))


async def replace_dog_photo(dog_id: str, owner_id: str, storage_path: str, filename: str, content_type: str, size: int) -> None:
    async with session_scope() as s:
        await s.execute(update(File).where(File.dog_id == dog_id).values(is_deleted=True))
        await s.execute(insert(File).values(owner_id=owner_id, dog_id=dog_id, storage_path=storage_path,
                                            original_filename=filename or "", content_type=content_type, size=size))
        await s.execute(update(Dog).where(Dog.id == dog_id).values(photo_path=storage_path))


# ---------- account purge ----------
async def due_for_purge(now: Optional[datetime] = None) -> list[str]:
    async with session_scope() as s:
        return list((await s.execute(select(User.user_id).where(
            User.deletion_scheduled_for <= (now or datetime.now(timezone.utc))).limit(500))).scalars())


async def purge_user(uid: str) -> int:
    """Hard-delete the member: their dogs (and every Postgres row that hangs off them) go via ON DELETE CASCADE;
    uploaded files are flagged purged and kept (owner NULL) so the stored objects can still be found."""
    async with session_scope() as s:
        await s.execute(update(File).where(File.owner_id == uid).values(is_deleted=True, purged=True))
        n = (await s.execute(delete(Dog).where(Dog.owner_id == uid).returning(Dog.id))).all()
        await s.execute(delete(User).where(User.user_id == uid))
        await s.execute(insert(DeletionLog).values(dogs=len(n)))
        return len(n)


def _is_uuid(v: Any) -> bool:
    try:
        uuid.UUID(str(v))
        return True
    except ValueError:
        return False
