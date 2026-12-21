"""Training progress data (PostgreSQL): unlocks, level progress, skill passes, practice logs + media, points,
achievements and reward claims. Points come only from the points ledger (unique source_key), so the same event can
never award twice. Rows come back as Mongo-shaped dicts (log dates as ISO strings, log["media"] = [{id, content_type}])."""
from datetime import date
from typing import Any, Iterable, Optional

from sqlalchemy import delete, func, insert, select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert

from lib import catalogue
from lib.db import db  # walk bookings stay in MongoDB until stage 5
from lib.members import _is_uuid
from lib.pg import session_scope
from orm import Achievement, File, PointsEntry, RewardClaim, SkillPass, SkillUnlock, StageProgress, TrainingLog
from orm.base import utcnow

LOG_POINTS = 2  # "Log Training Session" — once per dog per day, so logging can't be farmed


def _cols(model) -> list[str]:
    return [c.key for c in model.__table__.columns]


def _row(obj: Any, cols: Optional[list[str]] = None) -> dict:
    return {k: getattr(obj, k) for k in (cols or _cols(type(obj)))}


def _day(v: Any) -> date:
    return v if isinstance(v, date) else date.fromisoformat(str(v))


def _ids(ids: Iterable[str]) -> list[str]:
    return [i for i in set(ids) if _is_uuid(i)]


# ---------- catalogue passthroughs ----------
async def active_skills() -> list[dict]:
    return await catalogue.list_skills()


async def rank_milestones() -> list[dict]:
    return await catalogue.list_milestones(kind="rank", by_threshold=True)


# ---------- points ----------
async def dog_points(dog_id: str) -> int:
    return (await points_by_dog([dog_id])).get(dog_id, 0)


async def points_by_dog(dog_ids: Iterable[str]) -> dict[str, int]:
    ids = _ids(dog_ids)
    if not ids:
        return {}
    async with session_scope() as s:
        rows = (await s.execute(select(PointsEntry.dog_id, func.sum(PointsEntry.points))
                                .where(PointsEntry.dog_id.in_(ids)).group_by(PointsEntry.dog_id))).all()
    return {d: int(n or 0) for d, n in rows}


async def points_entries(dog_ids: Iterable[str]) -> list[dict]:
    ids = _ids(dog_ids)
    if not ids:
        return []
    async with session_scope() as s:
        q = select(PointsEntry).where(PointsEntry.dog_id.in_(ids)).order_by(PointsEntry.created_at.desc())
        return [_row(x) for x in (await s.execute(q)).scalars()]


async def points_entry(key: str) -> Optional[dict]:
    async with session_scope() as s:
        x = (await s.execute(select(PointsEntry).where(PointsEntry.source_key == key))).scalar_one_or_none()
        return _row(x) if x else None


async def award(dog: dict, key: str, points: int, reason: str) -> bool:
    """Idempotent: a second award with the same key is ignored. Negative points are allowed (refund clawbacks)."""
    if points == 0:
        return False
    async with session_scope() as s:
        res = await s.execute(pg_insert(PointsEntry).values(
            source_key=key, dog_id=dog["id"], owner_id=dog["owner_id"], points=points, reason=reason)
            .on_conflict_do_nothing(index_elements=[PointsEntry.source_key]).returning(PointsEntry.id))
        return res.first() is not None


async def revoke_points(key: str) -> None:
    async with session_scope() as s:
        await s.execute(delete(PointsEntry).where(PointsEntry.source_key == key))


async def sync_log_points(dog_id: str, day: Any) -> None:
    """Keep the daily logging award in step with the dog's sessions on that day (added on log, removed on delete)."""
    d = _day(day)
    key = f"log:{dog_id}:{d.isoformat()}"
    async with session_scope() as s:
        has_log = (await s.execute(select(TrainingLog.id).where(
            TrainingLog.dog_id == dog_id, TrainingLog.date == d, TrainingLog.is_deleted.is_(False)).limit(1))).first()
        if has_log:
            owner = (await s.execute(select(TrainingLog.owner_id).where(TrainingLog.id == has_log[0]))).scalar_one()
            await s.execute(pg_insert(PointsEntry).values(source_key=key, dog_id=dog_id, owner_id=owner, points=LOG_POINTS,
                                                          reason="Logged a training session")
                            .on_conflict_do_nothing(index_elements=[PointsEntry.source_key]))
        else:
            await s.execute(delete(PointsEntry).where(PointsEntry.source_key == key))


# ---------- unlocks + passes ----------
async def unlocked_slugs(dog_id: str, skills: list[dict]) -> set[str]:
    rows = await unlocks_for([dog_id])
    return {r["skill_slug"] for r in rows} | {s["slug"] for s in skills if s.get("default_unlocked")}


async def unlocks_for(dog_ids: Iterable[str]) -> list[dict]:
    ids = _ids(dog_ids)
    if not ids:
        return []
    async with session_scope() as s:
        return [_row(x) for x in (await s.execute(select(SkillUnlock).where(SkillUnlock.dog_id.in_(ids)))).scalars()]


async def unlock(dog: dict, slug: str, source: str, granted_by: Optional[str] = None) -> bool:
    async with session_scope() as s:
        res = await s.execute(pg_insert(SkillUnlock).values(dog_id=dog["id"], owner_id=dog["owner_id"], skill_slug=slug,
                                                            source=source, granted_by=granted_by)
                              .on_conflict_do_nothing(index_elements=[SkillUnlock.dog_id, SkillUnlock.skill_slug])
                              .returning(SkillUnlock.id))
        return res.first() is not None


async def passes_for(dog_ids: Iterable[str]) -> list[dict]:
    ids = _ids(dog_ids)
    if not ids:
        return []
    async with session_scope() as s:
        return [_row(x) for x in (await s.execute(select(SkillPass).where(SkillPass.dog_id.in_(ids)))).scalars()]


async def get_pass(dog_id: str, slug: str) -> Optional[dict]:
    if not _is_uuid(dog_id):
        return None
    async with session_scope() as s:
        x = (await s.execute(select(SkillPass).where(SkillPass.dog_id == dog_id, SkillPass.skill_slug == slug))).scalar_one_or_none()
        return _row(x) if x else None


async def add_pass(dog_id: str, slug: str, source: str) -> bool:
    async with session_scope() as s:
        res = await s.execute(pg_insert(SkillPass).values(dog_id=dog_id, skill_slug=slug, source=source)
                              .on_conflict_do_nothing(index_elements=[SkillPass.dog_id, SkillPass.skill_slug]).returning(SkillPass.id))
        return res.first() is not None


# ---------- achievements ----------
async def achieve(user_id: str, dog_id: Optional[str], key: str, badge: str, title: str, detail: str) -> bool:
    async with session_scope() as s:
        res = await s.execute(pg_insert(Achievement).values(key=key, badge=badge, title=title, detail=detail,
                                                            user_id=user_id, dog_id=dog_id)
                              .on_conflict_do_nothing(index_elements=[Achievement.key]).returning(Achievement.id))
        return res.first() is not None


async def get_achievement(key: str) -> Optional[dict]:
    async with session_scope() as s:
        x = (await s.execute(select(Achievement).where(Achievement.key == key))).scalar_one_or_none()
        return _row(x) if x else None


async def revoke_achievement(key: str) -> None:
    async with session_scope() as s:
        await s.execute(delete(Achievement).where(Achievement.key == key))


async def achievements_of(dog_id: Optional[str] = None, user_id: Optional[str] = None) -> list[dict]:
    q = select(Achievement).order_by(Achievement.created_at.desc())
    if dog_id is not None:
        if not _is_uuid(dog_id):
            return []
        q = q.where(Achievement.dog_id == dog_id)
    if user_id is not None:
        q = q.where(Achievement.user_id == user_id)
    async with session_scope() as s:
        return [_row(x) for x in (await s.execute(q)).scalars()]


# ---------- level progress ----------
async def stage_rows(dog_id: str, slug: str) -> dict[int, dict]:
    async with session_scope() as s:
        q = select(StageProgress).where(StageProgress.dog_id == dog_id, StageProgress.skill_slug == slug)
        return {x.stage: _row(x) for x in (await s.execute(q)).scalars()}


async def save_checks(dog_id: str, owner_id: str, slug: str, n: int, checked: list[int], status: str) -> None:
    values = dict(checked=checked, status=status, owner_id=owner_id, updated_at=utcnow())
    async with session_scope() as s:
        await s.execute(pg_insert(StageProgress).values(dog_id=dog_id, skill_slug=slug, stage=n, **values)
                        .on_conflict_do_update(index_elements=[StageProgress.dog_id, StageProgress.skill_slug, StageProgress.stage],
                                               set_=values))


async def set_stage(dog_id: str, slug: str, n: int, **changes: Any) -> None:
    async with session_scope() as s:
        await s.execute(update(StageProgress).where(StageProgress.dog_id == dog_id, StageProgress.skill_slug == slug,
                                                    StageProgress.stage == n).values(updated_at=utcnow(), **changes))


async def get_stage(stage_id: str, status: Optional[str] = None) -> Optional[dict]:
    if not _is_uuid(stage_id):
        return None
    q = select(StageProgress).where(StageProgress.id == stage_id)
    if status:
        q = q.where(StageProgress.status == status)
    async with session_scope() as s:
        x = (await s.execute(q)).scalar_one_or_none()
        return _row(x) if x else None


async def set_stage_by_id(stage_id: str, **changes: Any) -> None:
    async with session_scope() as s:
        await s.execute(update(StageProgress).where(StageProgress.id == stage_id).values(updated_at=utcnow(), **changes))


async def stage_rows_for(dog_ids: Optional[Iterable[str]] = None, status: Optional[str] = None,
                         stage: Optional[int] = None, max_stage: Optional[int] = None) -> list[dict]:
    q = select(StageProgress).order_by(StageProgress.submitted_at.nulls_last(), StageProgress.updated_at)
    if dog_ids is not None:
        ids = _ids(dog_ids)
        if not ids:
            return []
        q = q.where(StageProgress.dog_id.in_(ids))
    if status:
        q = q.where(StageProgress.status == status)
    if stage is not None:
        q = q.where(StageProgress.stage == stage)
    if max_stage is not None:
        q = q.where(StageProgress.stage <= max_stage)
    async with session_scope() as s:
        return [_row(x) for x in (await s.execute(q)).scalars()]


# ---------- practice logs ----------
_LOG_COLS = _cols(TrainingLog)


async def _with_media(s, logs: list[TrainingLog]) -> list[dict]:
    out = [{**_row(x, _LOG_COLS), "date": x.date.isoformat(), "media": []} for x in logs]
    if out:
        by_id = {d["id"]: d for d in out}
        files = await s.execute(select(File.id, File.log_id, File.content_type).where(
            File.log_id.in_(list(by_id)), File.is_deleted.is_(False)).order_by(File.created_at))
        for fid, log_id, ctype in files.all():
            by_id[log_id]["media"].append({"id": fid, "content_type": ctype})
    return out


def _log_filter(q, owner_id=None, owner_ids=None, dog_id=None, skill_slug=None, pod_id=None, date_from=None, date_to=None,
                include_deleted=False):
    if not include_deleted:
        q = q.where(TrainingLog.is_deleted.is_(False))
    if owner_id is not None:
        q = q.where(TrainingLog.owner_id == owner_id)
    if owner_ids is not None:
        q = q.where(TrainingLog.owner_id.in_(list(owner_ids)))
    if dog_id is not None:
        q = q.where(TrainingLog.dog_id == dog_id)
    if skill_slug is not None:
        q = q.where(TrainingLog.skill_slug == skill_slug)
    if pod_id is not None:
        q = q.where(TrainingLog.pod_id == pod_id)
    if date_from is not None:
        q = q.where(TrainingLog.date >= _day(date_from))
    if date_to is not None:
        q = q.where(TrainingLog.date <= _day(date_to))
    return q


async def list_logs(limit: int = 2000, **filters: Any) -> list[dict]:
    if filters.get("dog_id") is not None and not _is_uuid(filters["dog_id"]):
        return []
    q = _log_filter(select(TrainingLog), **filters).order_by(TrainingLog.date.desc(), TrainingLog.created_at.desc()).limit(limit)
    async with session_scope() as s:
        return await _with_media(s, list((await s.execute(q)).scalars()))


async def count_logs(**filters: Any) -> int:
    async with session_scope() as s:
        return (await s.execute(_log_filter(select(func.count()).select_from(TrainingLog), **filters))).scalar_one()


async def get_log(log_id: str, owner_id: Optional[str] = None) -> Optional[dict]:
    if not _is_uuid(log_id):
        return None
    async with session_scope() as s:
        q = _log_filter(select(TrainingLog).where(TrainingLog.id == log_id), owner_id=owner_id)
        x = (await s.execute(q)).scalar_one_or_none()
        return (await _with_media(s, [x]))[0] if x else None


async def create_log(values: dict) -> None:
    v = {k: values[k] for k in _LOG_COLS if k in values}
    v["date"] = _day(v["date"])
    async with session_scope() as s:
        await s.execute(insert(TrainingLog).values(**v))


async def update_log(log_id: str, **changes: Any) -> None:
    v = {k: changes[k] for k in _LOG_COLS if k in changes and k != "id"}
    if "date" in v:
        v["date"] = _day(v["date"])
    async with session_scope() as s:
        await s.execute(update(TrainingLog).where(TrainingLog.id == log_id).values(**v))


async def soft_delete_logs(owner_id: str, ids: Iterable[str]) -> list[tuple[str, str]]:
    """Soft-delete the caller's own logs; returns the (dog_id, day) pairs whose daily points need re-syncing."""
    ids = _ids(ids)
    if not ids:
        return []
    async with session_scope() as s:
        rows = (await s.execute(update(TrainingLog).where(TrainingLog.id.in_(ids), TrainingLog.owner_id == owner_id,
                                                          TrainingLog.is_deleted.is_(False))
                                .values(is_deleted=True).returning(TrainingLog.dog_id, TrainingLog.date))).all()
    return [(d, day.isoformat()) for d, day in rows]


async def add_log_media(log_id: str, owner_id: str, path: str, filename: str, content_type: str, size: int) -> str:
    async with session_scope() as s:
        return (await s.execute(insert(File).values(owner_id=owner_id, log_id=log_id, storage_path=path,
                                                    original_filename=filename or "", content_type=content_type, size=size)
                                .returning(File.id))).scalar_one()


async def get_log_file(log_id: str, file_id: str) -> Optional[dict]:
    if not (_is_uuid(log_id) and _is_uuid(file_id)):
        return None
    async with session_scope() as s:
        x = (await s.execute(select(File).where(File.id == file_id, File.log_id == log_id, File.is_deleted.is_(False)))).scalar_one_or_none()
        return _row(x) if x else None


# ---------- reward claims ----------
async def claims(dog_ids: Optional[Iterable[str]] = None) -> list[dict]:
    q = select(RewardClaim).order_by(RewardClaim.created_at.desc())
    if dog_ids is not None:
        ids = _ids(dog_ids)
        if not ids:
            return []
        q = q.where(RewardClaim.dog_id.in_(ids))
    async with session_scope() as s:
        return [_row(x) for x in (await s.execute(q)).scalars()]


async def get_claim(claim_id: str) -> Optional[dict]:
    if not _is_uuid(claim_id):
        return None
    async with session_scope() as s:
        x = await s.get(RewardClaim, claim_id)
        return _row(x) if x else None


async def create_claim(values: dict) -> bool:
    """False when this dog already claimed this milestone (unique dog + milestone)."""
    v = {k: values[k] for k in _cols(RewardClaim) if k in values}
    async with session_scope() as s:
        res = await s.execute(pg_insert(RewardClaim).values(**v).on_conflict_do_nothing(
            index_elements=[RewardClaim.dog_id, RewardClaim.milestone_key]).returning(RewardClaim.id))
        return res.first() is not None


async def update_claim(claim_id: str, **changes: Any) -> None:
    async with session_scope() as s:
        await s.execute(update(RewardClaim).where(RewardClaim.id == claim_id).values(updated_at=utcnow(), **changes))


# ---------- requirements ----------
async def master_requirements(dog_id: str) -> tuple[bool, str]:
    """Trail Dog Master also needs every skill unlocked and 5 Wild Hound walks attended (Wild Hound points rules)."""
    skills = await active_skills()
    unlocked = len([s for s in skills if s["slug"] in await unlocked_slugs(dog_id, skills)])
    walks = await db.walk_bookings.count_documents({"dog_id": dog_id, "attended": True})
    ok = unlocked >= len(skills) and walks >= 5
    return ok, f"{unlocked}/{len(skills)} skills unlocked · {min(walks, 5)}/5 walks attended"


async def backfill_log_points() -> None:
    """Legacy Mongo catch-up; a Postgres database starts with the flag set, so there is nothing to backfill."""
    return None
