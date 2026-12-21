"""Training pods (PostgreSQL): pods, memberships, weekly check-ins, pod chat + media, and moderation reports.
Rows come back as plain dicts (column names = the old Mongo fields)."""
from datetime import date
from typing import Any, Iterable, Optional

from sqlalchemy import func, insert, select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert

from lib.members import _is_uuid
from lib.pg import session_scope
from orm import File, Pod, PodCheckin, PodMember, PodMessage, Report
from orm.base import utcnow


def _row(obj: Any) -> dict:
    return {c.key: getattr(obj, c.key) for c in type(obj).__table__.columns}


def _values(model, doc: dict) -> dict:
    cols = {c.key for c in model.__table__.columns}
    return {k: v for k, v in doc.items() if k in cols}


def _day(v: Any) -> date:
    return v if isinstance(v, date) else date.fromisoformat(str(v)[:10])


async def _all(q) -> list[dict]:
    async with session_scope() as s:
        return [_row(x) for x in (await s.execute(q)).scalars()]


async def _one(q) -> Optional[dict]:
    async with session_scope() as s:
        x = (await s.execute(q)).scalar_one_or_none()
        return _row(x) if x else None


async def _count(q) -> int:
    async with session_scope() as s:
        return (await s.execute(q)).scalar_one()


async def _exec(q) -> int:
    async with session_scope() as s:
        return (await s.execute(q)).rowcount


LIVE = Pod.is_deleted.is_(False)


# ---------- pods ----------
async def get_pod(pod_id: str, include_deleted: bool = False) -> Optional[dict]:
    if not _is_uuid(pod_id):
        return None
    q = select(Pod).where(Pod.id == pod_id)
    return await _one(q if include_deleted else q.where(LIVE))


async def pods_for_listing(my_ids: Iterable[str]) -> list[dict]:
    """My pods plus every pod that is not cancelled (newest start last)."""
    ids = [i for i in my_ids if _is_uuid(i)]
    return await _all(select(Pod).where(LIVE, Pod.id.in_(ids) | Pod.cancelled.is_(False)).order_by(Pod.start_date))


async def all_pods() -> list[dict]:
    return await _all(select(Pod).where(LIVE).order_by(Pod.start_date.desc()).limit(500))


async def skill_pods(slug: str, exclude: str = "") -> list[dict]:
    q = select(Pod).where(LIVE, Pod.cancelled.is_(False), Pod.skill_slug == slug).order_by(Pod.start_date)
    if _is_uuid(exclude):
        q = q.where(Pod.id != exclude)
    return await _all(q)


async def pods_starting(lo: date, hi: date) -> list[dict]:
    """Pods due their minimum-size check: starting between lo and hi, not yet checked."""
    return await _all(select(Pod).where(LIVE, Pod.cancelled.is_(False), Pod.min_checked.is_(False),
                                        Pod.start_date >= lo, Pod.start_date <= hi))


async def create_pod(doc: dict) -> None:
    v = _values(Pod, doc)
    v["start_date"] = _day(v["start_date"])
    async with session_scope() as s:
        await s.execute(insert(Pod).values(**v))


async def update_pod(pod_id: str, **changes: Any) -> None:
    if "start_date" in changes:
        changes["start_date"] = _day(changes["start_date"])
    await _exec(update(Pod).where(Pod.id == pod_id).values(**_values(Pod, changes)))


# ---------- memberships ----------
async def active_members(pod_id: str) -> list[dict]:
    if not _is_uuid(pod_id):
        return []
    return await _all(select(PodMember).where(PodMember.pod_id == pod_id, PodMember.status == "active")
                      .order_by(PodMember.joined_at).limit(10))


async def memberships(user_id: Optional[str] = None, dog_id: Optional[str] = None, unfinished: bool = False) -> list[dict]:
    q = select(PodMember).where(PodMember.status == "active")
    if user_id is not None:
        q = q.where(PodMember.user_id == user_id)
    if dog_id is not None:
        if not _is_uuid(dog_id):
            return []
        q = q.where(PodMember.dog_id == dog_id)
    if unfinished:
        q = q.where(PodMember.completed_at.is_(None))
    return await _all(q)


async def get_membership(pod_id: str, user_id: str, active_only: bool = True) -> Optional[dict]:
    if not _is_uuid(pod_id):
        return None
    q = select(PodMember).where(PodMember.pod_id == pod_id, PodMember.user_id == user_id)
    return await _one(q.where(PodMember.status == "active") if active_only else q)


async def shares_pod(user_id: str, dog_id: str) -> bool:
    """True when user_id is an active member of a pod that dog_id is also active in."""
    if not _is_uuid(dog_id):
        return False
    theirs = select(PodMember.pod_id).where(PodMember.dog_id == dog_id, PodMember.status == "active")
    q = select(func.count()).select_from(PodMember).where(PodMember.pod_id.in_(theirs), PodMember.user_id == user_id,
                                                           PodMember.status == "active")
    return await _count(q) > 0


async def join(pod_id: str, user_id: str, dog_id: str) -> None:
    """(Re)activate the membership; one row per pod + member (rejoining reuses it)."""
    fresh = dict(dog_id=dog_id, status="active", share_progress=True, completed_at=None, joined_at=utcnow(),
                 left_at=None, left_reason="")
    async with session_scope() as s:
        await s.execute(pg_insert(PodMember).values(pod_id=pod_id, user_id=user_id, **fresh)
                        .on_conflict_do_update(index_elements=[PodMember.pod_id, PodMember.user_id], set_=fresh))


async def set_membership(pod_id: str, user_id: str, active_only: bool = True, **changes: Any) -> int:
    if not _is_uuid(pod_id):
        return 0
    q = update(PodMember).where(PodMember.pod_id == pod_id, PodMember.user_id == user_id)
    if active_only:
        q = q.where(PodMember.status == "active")
    return await _exec(q.values(**changes))


async def set_membership_by_id(member_id: str, **changes: Any) -> None:
    await _exec(update(PodMember).where(PodMember.id == member_id).values(**changes))


async def leave_all(user_id: str, **changes: Any) -> None:
    await _exec(update(PodMember).where(PodMember.user_id == user_id, PodMember.status == "active").values(**changes))


async def remove_unfinished(pod_id: str) -> None:
    await _exec(update(PodMember).where(PodMember.pod_id == pod_id, PodMember.status == "active",
                                        PodMember.completed_at.is_(None)).values(status="removed"))


# ---------- check-ins ----------
async def count_checkins(pod_id: str, user_ids: Iterable[str]) -> int:
    ids = list(user_ids)
    if not ids or not _is_uuid(pod_id):
        return 0
    return await _count(select(func.count()).select_from(PodCheckin).where(PodCheckin.pod_id == pod_id,
                                                                           PodCheckin.user_id.in_(ids)))


async def checkins(pod_id: str, user_id: str) -> list[dict]:
    return await _all(select(PodCheckin).where(PodCheckin.pod_id == pod_id, PodCheckin.user_id == user_id).order_by(PodCheckin.week))


async def add_checkin(doc: dict) -> bool:
    """False when this member already checked in for that week."""
    async with session_scope() as s:
        res = await s.execute(pg_insert(PodCheckin).values(**_values(PodCheckin, doc)).on_conflict_do_nothing(
            index_elements=[PodCheckin.pod_id, PodCheckin.user_id, PodCheckin.week]).returning(PodCheckin.id))
        return res.first() is not None


# ---------- chat + media ----------
async def messages(pod_id: str, limit: int = 200) -> list[dict]:
    """Newest `limit` live messages, oldest first."""
    rows = await _all(select(PodMessage).where(PodMessage.pod_id == pod_id, PodMessage.is_deleted.is_(False))
                      .order_by(PodMessage.created_at.desc()).limit(limit))
    return list(reversed(rows))


async def add_message(doc: dict) -> None:
    async with session_scope() as s:
        await s.execute(insert(PodMessage).values(**_values(PodMessage, doc)))


async def get_message(message_id: str, pod_id: Optional[str] = None, live_only: bool = True) -> Optional[dict]:
    if not _is_uuid(message_id):
        return None
    q = select(PodMessage).where(PodMessage.id == message_id)
    if pod_id is not None:
        q = q.where(PodMessage.pod_id == pod_id)
    return await _one(q.where(PodMessage.is_deleted.is_(False)) if live_only else q)


async def hide_message(message_id: str) -> None:
    await _exec(update(PodMessage).where(PodMessage.id == message_id).values(is_deleted=True))


async def add_media(pod_id: str, owner_id: str, path: str, filename: str, content_type: str, size: int) -> str:
    async with session_scope() as s:
        return (await s.execute(insert(File).values(owner_id=owner_id, pod_id=pod_id, storage_path=path,
                                                    original_filename=filename or "", content_type=content_type, size=size)
                                .returning(File.id))).scalar_one()


async def get_media(pod_id: str, file_id: str) -> Optional[dict]:
    if not (_is_uuid(pod_id) and _is_uuid(file_id)):
        return None
    return await _one(select(File).where(File.id == file_id, File.pod_id == pod_id, File.is_deleted.is_(False)))


# ---------- moderation reports (pod + pack chat) ----------
async def add_report(kind: str, target_id: str, group_id: str, reporter_id: str, reason: str) -> None:
    async with session_scope() as s:
        await s.execute(insert(Report).values(kind=kind, target_id=target_id, pod_id=group_id, reporter_id=reporter_id,
                                              reason=reason, status="open"))


async def reports() -> list[dict]:
    return await _all(select(Report).order_by(Report.created_at.desc()).limit(500))


async def get_report(report_id: str) -> Optional[dict]:
    if not _is_uuid(report_id):
        return None
    return await _one(select(Report).where(Report.id == report_id))


async def set_report_status(report_id: str, status: str) -> None:
    await _exec(update(Report).where(Report.id == report_id).values(status=status))
