"""Find Your Pack (PostgreSQL): profiles, packs + members, pack chat + photos, pack walks + replies, and the
postcode/place and weather caches. Rows keep the old document shapes: pack["member_ids"] (ordered list),
message["photos"] ([{id, path, content_type}]), walk["responses"] ({user_id: in|maybe|out})."""
from datetime import datetime
from typing import Any, Iterable, Optional

from sqlalchemy import delete, insert, select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert

from lib.members import _is_uuid
from lib.pg import session_scope
from orm import GeoCache, Pack, PackMember, PackMessage, PackMessagePhoto, PackProfile, PackWalk, PackWalkResponse, WeatherCache
from orm.base import utcnow


def _row(obj: Any) -> dict:
    return {c.key: getattr(obj, c.key) for c in type(obj).__table__.columns}


def _values(model, doc: dict) -> dict:
    cols = {c.key for c in model.__table__.columns}
    return {k: v for k, v in doc.items() if k in cols}


# ---------- profiles ----------
async def get_profile(uid: str) -> Optional[dict]:
    async with session_scope() as s:
        x = await s.get(PackProfile, uid)
        return _row(x) if x else None


async def profiles(uids: Iterable[str]) -> dict[str, dict]:
    async with session_scope() as s:
        return {x.user_id: _row(x) for x in (await s.execute(select(PackProfile).where(PackProfile.user_id.in_(list(uids))))).scalars()}


async def opted_in_profiles() -> list[dict]:
    async with session_scope() as s:
        return [_row(x) for x in (await s.execute(select(PackProfile).where(PackProfile.opted_in.is_(True)))).scalars()]


async def save_profile(uid: str, doc: dict) -> None:
    v = _values(PackProfile, {**doc, "updated_at": utcnow()})
    v.pop("user_id", None)
    async with session_scope() as s:
        await s.execute(pg_insert(PackProfile).values(user_id=uid, **v).on_conflict_do_update(index_elements=[PackProfile.user_id], set_=v))


# ---------- packs ----------
async def _with_members(s, packs: list[Pack]) -> list[dict]:
    out = [{**_row(p), "member_ids": []} for p in packs]
    if out:
        by_id = {p["id"]: p for p in out}
        rows = await s.execute(select(PackMember.pack_id, PackMember.user_id).where(PackMember.pack_id.in_(list(by_id)))
                               .order_by(PackMember.position))
        for pack_id, uid in rows.all():
            by_id[pack_id]["member_ids"].append(uid)
    return out


async def find_packs(status: Optional[Iterable[str]] = None, month: Optional[str] = None, member: Optional[str] = None,
                     since: Optional[datetime] = None, limit: int = 5000) -> list[dict]:
    q = select(Pack).order_by(Pack.created_at.desc()).limit(limit)
    if status is not None:
        q = q.where(Pack.status.in_(list(status)))
    if month is not None:
        q = q.where(Pack.month == month)
    if since is not None:
        q = q.where(Pack.created_at >= since)
    if member is not None:
        q = q.where(Pack.id.in_(select(PackMember.pack_id).where(PackMember.user_id == member)))
    async with session_scope() as s:
        return await _with_members(s, list((await s.execute(q)).scalars()))


async def get_pack(pack_id: str, status: Optional[str] = None, member: Optional[str] = None) -> Optional[dict]:
    if not _is_uuid(pack_id):
        return None
    q = select(Pack).where(Pack.id == pack_id)
    if status is not None:
        q = q.where(Pack.status == status)
    if member is not None:
        q = q.where(Pack.id.in_(select(PackMember.pack_id).where(PackMember.user_id == member)))
    async with session_scope() as s:
        x = (await s.execute(q)).scalar_one_or_none()
        return (await _with_members(s, [x]))[0] if x else None


async def create_pack(doc: dict) -> None:
    async with session_scope() as s:
        await s.execute(insert(Pack).values(**_values(Pack, doc)))
        await _write_members(s, doc["id"], doc.get("member_ids", []))


async def _write_members(s, pack_id: str, ids: list[str]) -> None:
    await s.execute(delete(PackMember).where(PackMember.pack_id == pack_id))
    if ids:
        await s.execute(insert(PackMember).values([{"pack_id": pack_id, "user_id": u, "position": i} for i, u in enumerate(ids)]))


async def update_pack(pack_id: str, member_ids: Optional[list[str]] = None, **changes: Any) -> None:
    async with session_scope() as s:
        if changes:
            await s.execute(update(Pack).where(Pack.id == pack_id).values(**_values(Pack, changes)))
        if member_ids is not None:
            await _write_members(s, pack_id, member_ids)


async def supersede_drafts(month: str) -> None:
    async with session_scope() as s:
        await s.execute(update(Pack).where(Pack.month == month, Pack.status == "draft").values(status="superseded"))


async def pull_from_other_drafts(month: str, uid: str, keep_pack: str) -> None:
    drafts = select(Pack.id).where(Pack.month == month, Pack.status == "draft", Pack.id != keep_pack)
    async with session_scope() as s:
        await s.execute(delete(PackMember).where(PackMember.user_id == uid, PackMember.pack_id.in_(drafts)))


# ---------- pack chat + photos ----------
async def _with_photos(s, msgs: list[PackMessage]) -> list[dict]:
    out = [{**_row(m), "photos": []} for m in msgs]
    if out:
        by_id = {m["id"]: m for m in out}
        rows = await s.execute(select(PackMessagePhoto).where(PackMessagePhoto.message_id.in_(list(by_id))).order_by(PackMessagePhoto.position))
        for p in rows.scalars():
            by_id[p.message_id]["photos"].append({"id": p.id, "path": p.path, "content_type": p.content_type})
    return out


async def messages(pack_id: str, limit: int = 200) -> list[dict]:
    """Newest `limit` live messages, oldest first."""
    q = (select(PackMessage).where(PackMessage.pack_id == pack_id, PackMessage.is_deleted.is_(False))
         .order_by(PackMessage.created_at.desc()).limit(limit))
    async with session_scope() as s:
        return list(reversed(await _with_photos(s, list((await s.execute(q)).scalars()))))


async def add_message(doc: dict) -> None:
    async with session_scope() as s:
        await s.execute(insert(PackMessage).values(**_values(PackMessage, doc)))
        photos = doc.get("photos") or []
        if photos:
            await s.execute(insert(PackMessagePhoto).values([{"id": p["id"], "message_id": doc["id"], "path": p["path"],
                                                              "content_type": p["content_type"], "position": i}
                                                             for i, p in enumerate(photos)]))


async def get_message(message_id: str, pack_id: Optional[str] = None) -> Optional[dict]:
    if not _is_uuid(message_id):
        return None
    q = select(PackMessage).where(PackMessage.id == message_id)
    if pack_id is not None:
        q = q.where(PackMessage.pack_id == pack_id)
    async with session_scope() as s:
        x = (await s.execute(q)).scalar_one_or_none()
        return (await _with_photos(s, [x]))[0] if x else None


async def hide_message(message_id: str) -> None:
    async with session_scope() as s:
        await s.execute(update(PackMessage).where(PackMessage.id == message_id).values(is_deleted=True))


async def get_photo(pack_id: str, photo_id: str) -> Optional[dict]:
    if not (_is_uuid(pack_id) and _is_uuid(photo_id)):
        return None
    q = (select(PackMessagePhoto).join(PackMessage, PackMessage.id == PackMessagePhoto.message_id)
         .where(PackMessagePhoto.id == photo_id, PackMessage.pack_id == pack_id, PackMessage.is_deleted.is_(False)))
    async with session_scope() as s:
        x = (await s.execute(q)).scalar_one_or_none()
        return {"id": x.id, "path": x.path, "content_type": x.content_type} if x else None


# ---------- pack walks ----------
async def _with_responses(s, walks: list[PackWalk]) -> list[dict]:
    out = [{**_row(w), "responses": {}} for w in walks]
    if out:
        by_id = {w["id"]: w for w in out}
        rows = await s.execute(select(PackWalkResponse).where(PackWalkResponse.walk_id.in_(list(by_id))).order_by(PackWalkResponse.updated_at))
        for r in rows.scalars():
            by_id[r.walk_id]["responses"][r.user_id] = r.response
    return out


async def walks(pack_id: str, since: datetime) -> list[dict]:
    q = (select(PackWalk).where(PackWalk.pack_id == pack_id, PackWalk.cancelled.is_(False), PackWalk.start_at >= since)
         .order_by(PackWalk.start_at).limit(50))
    async with session_scope() as s:
        return await _with_responses(s, list((await s.execute(q)).scalars()))


async def get_walk(walk_id: str, pack_id: str) -> Optional[dict]:
    if not _is_uuid(walk_id):
        return None
    q = select(PackWalk).where(PackWalk.id == walk_id, PackWalk.pack_id == pack_id, PackWalk.cancelled.is_(False))
    async with session_scope() as s:
        x = (await s.execute(q)).scalar_one_or_none()
        return (await _with_responses(s, [x]))[0] if x else None


async def add_walk(doc: dict) -> None:
    async with session_scope() as s:
        await s.execute(insert(PackWalk).values(**_values(PackWalk, doc)))
        for uid, resp in (doc.get("responses") or {}).items():
            await s.execute(insert(PackWalkResponse).values(walk_id=doc["id"], user_id=uid, response=resp))


async def respond(walk_id: str, pack_id: str, uid: str, response: str) -> Optional[dict]:
    if not await get_walk(walk_id, pack_id):
        return None
    async with session_scope() as s:
        await s.execute(pg_insert(PackWalkResponse).values(walk_id=walk_id, user_id=uid, response=response)
                        .on_conflict_do_update(index_elements=[PackWalkResponse.walk_id, PackWalkResponse.user_id],
                                               set_={"response": response, "updated_at": utcnow()}))
    return await get_walk(walk_id, pack_id)


async def cancel_walk(walk_id: str, pack_id: str, uid: str) -> bool:
    if not _is_uuid(walk_id):
        return False
    async with session_scope() as s:
        res = await s.execute(update(PackWalk).where(PackWalk.id == walk_id, PackWalk.pack_id == pack_id,
                                                     PackWalk.created_by == uid).values(cancelled=True))
        return res.rowcount > 0


# ---------- caches ----------
async def geo_get(q: str) -> Optional[dict]:
    async with session_scope() as s:
        x = await s.get(GeoCache, q)
        return _row(x) if x else None


async def geo_put(q: str, lat: Optional[float], lng: Optional[float], name: str = "") -> None:
    v = {"lat": lat, "lng": lng, "name": name or "", "updated_at": utcnow()}
    async with session_scope() as s:
        await s.execute(pg_insert(GeoCache).values(q=q, **v).on_conflict_do_update(index_elements=[GeoCache.q], set_=v))


async def weather_get(key: str) -> Optional[dict]:
    async with session_scope() as s:
        x = await s.get(WeatherCache, key)
        return _row(x) if x else None


async def weather_put(key: str, data: dict) -> None:
    v = {"data": data, "fetched_at": utcnow()}
    async with session_scope() as s:
        await s.execute(pg_insert(WeatherCache).values(key=key, **v).on_conflict_do_update(index_elements=[WeatherCache.key], set_=v))
