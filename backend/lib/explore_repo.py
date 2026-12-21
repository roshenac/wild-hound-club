"""Explore adventures, favourites and walk reviews on PostgreSQL.

Review dicts keep the API shape: author_name (the member's first name) and dog_name are read live through joins
instead of being copied into each review."""
from typing import Any, Iterable, Optional

from sqlalchemy import delete, func, insert, select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert

from lib.members import _is_uuid
from lib.pg import session_scope
from lib.rows import all_rows, execute, first_row, row, scalar, values
from orm import Adventure, AdventureFavourite, AdventureReview, Dog, User
from orm.base import utcnow


# ---------- adventures ----------
def _live():
    return (Adventure.is_deleted.is_(False),)


async def adventures(active_only: bool = False, with_pin: bool = False) -> list[dict]:
    q = select(Adventure).where(*_live()).order_by(Adventure.created_at.desc()).limit(2000)
    if active_only:
        q = q.where(Adventure.active.is_(True))
    if with_pin:
        q = q.where(Adventure.lat.is_not(None), Adventure.lng.is_not(None))
    return await all_rows(q)


async def get_adventure(adv_id: Optional[str], active_only: bool = False) -> Optional[dict]:
    if not adv_id or not _is_uuid(adv_id):
        return None
    q = select(Adventure).where(Adventure.id == adv_id, *_live())
    if active_only:
        q = q.where(Adventure.active.is_(True))
    return await first_row(q)


async def titles(ids: Iterable[str]) -> dict[str, str]:
    ids = [i for i in set(ids) if _is_uuid(i)]
    if not ids:
        return {}
    async with session_scope() as s:
        return {i: t for i, t in (await s.execute(select(Adventure.id, Adventure.title).where(Adventure.id.in_(ids)))).all()}


async def create_adventure(doc: dict) -> None:
    await execute(insert(Adventure).values(**values(Adventure, doc)))


async def update_adventure(adv_id: str, changes: dict[str, Any]) -> bool:
    if not _is_uuid(adv_id):
        return False
    return bool(await execute(update(Adventure).where(Adventure.id == adv_id, *_live()).values(**values(Adventure, changes))))


async def delete_adventure(adv_id: str) -> None:
    if _is_uuid(adv_id):
        await execute(update(Adventure).where(Adventure.id == adv_id).values(is_deleted=True, active=False))


# ---------- favourites ----------
async def favourite_ids(user_id: str) -> set[str]:
    async with session_scope() as s:
        return set((await s.execute(select(AdventureFavourite.adventure_id).where(AdventureFavourite.user_id == user_id))).scalars())


async def add_favourite(user_id: str, adv_id: str) -> None:
    await execute(pg_insert(AdventureFavourite).values(user_id=user_id, adventure_id=adv_id).on_conflict_do_nothing())


async def remove_favourite(user_id: str, adv_id: str) -> None:
    if _is_uuid(adv_id):
        await execute(delete(AdventureFavourite).where(AdventureFavourite.user_id == user_id, AdventureFavourite.adventure_id == adv_id))


# ---------- reviews ----------
def _review_q():
    return (select(AdventureReview, User.first_name, Dog.name)
            .join(User, User.user_id == AdventureReview.user_id)
            .outerjoin(Dog, Dog.id == AdventureReview.dog_id))


async def _reviews(q) -> list[dict]:
    async with session_scope() as s:
        return [{**row(r), "author_name": first or "Member", "dog_name": dog or ""} for r, first, dog in (await s.execute(q)).all()]


async def reviews(adventure_id: Optional[str] = None, visible_to: Optional[str] = None, status: Optional[str] = None,
                  order_by_updated: bool = False, limit: int = 300) -> list[dict]:
    q = _review_q()
    if adventure_id is not None:
        q = q.where(AdventureReview.adventure_id == adventure_id)
    if visible_to is not None:  # approved reviews plus the member's own
        q = q.where((AdventureReview.status == "approved") | (AdventureReview.user_id == visible_to))
    if status is not None:
        q = q.where(AdventureReview.status == status)
    order = func.coalesce(AdventureReview.updated_at, AdventureReview.created_at) if order_by_updated else AdventureReview.created_at
    return await _reviews(q.order_by(order.desc()).limit(limit))


async def my_review(adventure_id: str, user_id: str) -> Optional[dict]:
    rows = await _reviews(_review_q().where(AdventureReview.adventure_id == adventure_id, AdventureReview.user_id == user_id))
    return rows[0] if rows else None


async def save_review(adventure_id: str, user_id: str, fields: dict) -> None:
    data = {**values(AdventureReview, fields), "updated_at": utcnow()}
    await execute(pg_insert(AdventureReview).values(adventure_id=adventure_id, user_id=user_id, **data)
                  .on_conflict_do_update(index_elements=["adventure_id", "user_id"], set_=data))


async def delete_review(adventure_id: str, user_id: str) -> None:
    if _is_uuid(adventure_id):
        await execute(delete(AdventureReview).where(AdventureReview.adventure_id == adventure_id, AdventureReview.user_id == user_id))


async def decide_review(review_id: str, status: str, note: str) -> Optional[dict]:
    if not _is_uuid(review_id):
        return None
    if not await execute(update(AdventureReview).where(AdventureReview.id == review_id).values(status=status, admin_note=note)):
        return None
    rows = await _reviews(_review_q().where(AdventureReview.id == review_id))
    return rows[0] if rows else None


async def approved_count(user_id: str) -> int:
    return await scalar(select(func.count()).select_from(AdventureReview)
                        .where(AdventureReview.user_id == user_id, AdventureReview.status == "approved"))


async def rating_summary(ids: Optional[list[str]] = None) -> dict[str, tuple[float, int]]:
    q = (select(AdventureReview.adventure_id, func.avg(AdventureReview.rating), func.count())
         .where(AdventureReview.status == "approved").group_by(AdventureReview.adventure_id))
    if ids is not None:
        ids = [i for i in ids if _is_uuid(i)]
        if not ids:
            return {}
        q = q.where(AdventureReview.adventure_id.in_(ids))
    async with session_scope() as s:
        return {a: (round(float(avg), 1), n) for a, avg, n in (await s.execute(q)).all()}
