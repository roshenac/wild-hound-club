"""Hill walks + assessment days and their bookings (PostgreSQL). Both booking kinds live in `event_bookings`.

Places are held by confirmed bookings and by checkouts started within HOLD. `book()` locks the event row
(SELECT ... FOR UPDATE) while it checks for a duplicate and counts places, so concurrent bookings can never overfill
an event or double-book a dog. Rows come back as plain dicts."""
from datetime import datetime, timedelta
from typing import Any, Iterable, Optional

from sqlalchemy import and_, func, insert, or_, select, update

from lib.members import _is_uuid
from lib.pg import session_scope
from orm import Event, EventBooking
from orm.base import utcnow

HOLD = timedelta(minutes=35)


def _row(obj: Any) -> dict:
    return {c.key: getattr(obj, c.key) for c in type(obj).__table__.columns}


def _values(model, doc: dict) -> dict:
    cols = {c.key for c in model.__table__.columns}
    return {k: v for k, v in doc.items() if k in cols}


def _live():
    return or_(EventBooking.status == "confirmed",
               and_(EventBooking.status == "pending_payment", EventBooking.created_at >= utcnow() - HOLD))


async def _all(q) -> list[dict]:
    async with session_scope() as s:
        return [_row(x) for x in (await s.execute(q)).scalars()]


async def _count(q) -> int:
    async with session_scope() as s:
        return (await s.execute(q)).scalar_one()


# ---------- events ----------
async def get_event(event_id: str) -> Optional[dict]:
    if not _is_uuid(event_id):
        return None
    async with session_scope() as s:
        x = await s.get(Event, event_id)
        return _row(x) if x else None


async def events_from(start: datetime, end: Optional[datetime] = None, open_only: bool = False) -> list[dict]:
    q = select(Event).where(Event.start_at >= start).order_by(Event.start_at).limit(500)
    if end is not None:
        q = q.where(Event.start_at <= end)
    if open_only:
        q = q.where(Event.cancelled.is_(False))
    return await _all(q)


async def create_event(doc: dict) -> None:
    async with session_scope() as s:
        await s.execute(insert(Event).values(**_values(Event, doc)))


async def update_event(event_id: str, **changes: Any) -> None:
    async with session_scope() as s:
        await s.execute(update(Event).where(Event.id == event_id).values(**_values(Event, changes)))


# ---------- places ----------
async def taken(event_id: str) -> int:
    return await _count(select(func.count()).select_from(EventBooking).where(EventBooking.event_id == event_id, _live()))


async def my_live_dogs(event_id: str, owner_id: str) -> list[str]:
    async with session_scope() as s:
        return list((await s.execute(select(EventBooking.dog_id).where(
            EventBooking.event_id == event_id, EventBooking.owner_id == owner_id, _live()))).scalars())


async def book(event_id: str, kind: str, dog_id: str, owner_id: str, booking_id: str, amount_pence: int) -> str:
    """Hold a place. Returns "ok", "duplicate" (this dog already holds a place) or "full"."""
    async with session_scope() as s:
        ev = (await s.execute(select(Event).where(Event.id == event_id).with_for_update())).scalar_one()
        dup = (await s.execute(select(EventBooking.id).where(EventBooking.event_id == event_id,
                                                             EventBooking.dog_id == dog_id, _live()).limit(1))).first()
        if dup:
            return "duplicate"
        n = (await s.execute(select(func.count()).select_from(EventBooking).where(EventBooking.event_id == event_id, _live()))).scalar_one()
        if n >= ev.capacity:
            return "full"
        await s.execute(insert(EventBooking).values(id=booking_id, kind=kind, event_id=event_id, dog_id=dog_id, owner_id=owner_id,
                                                    status="pending_payment", amount_pence=amount_pence))
        return "ok"


# ---------- bookings ----------
async def get_booking(booking_id: str, kind: Optional[str] = None, owner_id: Optional[str] = None,
                      status: Optional[str] = None) -> Optional[dict]:
    if not _is_uuid(booking_id):
        return None
    q = select(EventBooking).where(EventBooking.id == booking_id)
    for col, v in ((EventBooking.kind, kind), (EventBooking.owner_id, owner_id), (EventBooking.status, status)):
        if v is not None:
            q = q.where(col == v)
    rows = await _all(q)
    return rows[0] if rows else None


async def set_booking(booking_id: str, only_if: Optional[dict] = None, **changes: Any) -> int:
    """Update one booking; `only_if` adds equality guards (e.g. {"status": "pending_payment"}). Returns rows changed."""
    q = update(EventBooking).where(EventBooking.id == booking_id)
    for k, v in (only_if or {}).items():
        q = q.where(getattr(EventBooking, k) == v)
    async with session_scope() as s:
        return (await s.execute(q.values(**_values(EventBooking, changes)))).rowcount


async def find_bookings(owner_id: Optional[str] = None, event_id: Optional[str] = None, dog_ids: Optional[Iterable[str]] = None,
                        kind: Optional[str] = None, statuses: Optional[Iterable[str]] = None,
                        attended: Optional[bool] = None, reminder_pending: bool = False) -> list[dict]:
    q = select(EventBooking).order_by(EventBooking.created_at).limit(10000)
    if owner_id is not None:
        q = q.where(EventBooking.owner_id == owner_id)
    if event_id is not None:
        q = q.where(EventBooking.event_id == event_id)
    if dog_ids is not None:
        ids = [d for d in dog_ids if _is_uuid(d)]
        if not ids:
            return []
        q = q.where(EventBooking.dog_id.in_(ids))
    if kind is not None:
        q = q.where(EventBooking.kind == kind)
    if statuses is not None:
        q = q.where(EventBooking.status.in_(list(statuses)))
    if attended is not None:
        q = q.where(EventBooking.attended.is_(attended))
    if reminder_pending:
        q = q.where(EventBooking.reminder_sent.is_(False))
    return await _all(q)


async def count_bookings(dog_id: str, kind: str, status: Optional[str] = None, attended: Optional[bool] = None) -> int:
    if not _is_uuid(dog_id):
        return 0
    q = select(func.count()).select_from(EventBooking).where(EventBooking.dog_id == dog_id, EventBooking.kind == kind)
    if status is not None:
        q = q.where(EventBooking.status == status)
    if attended is not None:
        q = q.where(EventBooking.attended.is_(attended))
    return await _count(q)
