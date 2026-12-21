"""Stripe payment records on PostgreSQL (`payment_transactions`, session_id unique = idempotency key).

Transaction dicts keep the old shape: a shop checkout's cart snapshot is stored in meta["lines"] and returned as
tx["lines"]. The fulfilment claim is one guarded UPDATE ... RETURNING, so only one worker hands over a purchase."""
from datetime import datetime, timedelta
from typing import Any, Iterable, Optional

from sqlalchemy import insert, or_, select, update

from lib.rows import all_rows, execute, first_row, row, values
from lib.pg import session_scope
from orm import PaymentTransaction as T
from orm.base import utcnow


def _tx(d: dict) -> dict:
    return {**d, "lines": (d.get("meta") or {}).get("lines", [])}


async def create(doc: dict) -> None:
    data = {**doc}
    if "lines" in data:
        data["meta"] = {**(data.get("meta") or {}), "lines": data.pop("lines")}
    await execute(insert(T).values(**values(T, {"updated_at": utcnow(), **data})))


async def get(session_id: str) -> Optional[dict]:
    d = await first_row(select(T).where(T.session_id == session_id))
    return _tx(d) if d else None


async def set_tx(session_id: str, only_if_status_in: Optional[Iterable[str]] = None,
                 only_if_status_not: Optional[str] = None, **changes: Any) -> int:
    """Update by session id; optional guards on payment_status. Returns rows changed."""
    q = update(T).where(T.session_id == session_id)
    if only_if_status_in is not None:
        q = q.where(T.payment_status.in_(list(only_if_status_in)))
    if only_if_status_not is not None:
        q = q.where(T.payment_status != only_if_status_not)
    return await execute(q.values(**values(T, {**changes, "updated_at": utcnow()})))


async def claim_fulfilment(session_id: str, minutes: int) -> Optional[dict]:
    """Atomically claim a paid, unfulfilled payment (a stale claim from a crashed attempt expires)."""
    now = utcnow()
    async with session_scope() as s:
        obj = (await s.execute(update(T).where(
            T.session_id == session_id, T.payment_status == "paid", T.fulfilled.is_(False),
            or_(T.fulfil_claimed_until.is_(None), T.fulfil_claimed_until < now))
            .values(fulfil_claimed_until=now + timedelta(minutes=minutes), fulfil_attempts=T.fulfil_attempts + 1)
            .returning(T))).scalar()
        return _tx(row(obj)) if obj else None


async def unfulfilled(older_than: Optional[datetime] = None, max_attempts: Optional[int] = None, limit: int = 200) -> list[dict]:
    q = select(T).where(T.payment_status == "paid", T.fulfilled.is_(False)).order_by(T.updated_at.desc()).limit(limit)
    if older_than is not None:
        q = q.where(T.updated_at < older_than)
    if max_attempts is not None:
        q = q.where(T.fulfil_attempts < max_attempts)
    return [_tx(d) for d in await all_rows(q)]


async def set_subscription_status(subscription_id: str, status: Optional[str]) -> None:
    await execute(update(T).where(T.stripe_subscription_id == subscription_id)
                  .values(subscription_status=status, updated_at=utcnow()))


async def mark_refund(payment_intent: Optional[str], state: str, refunded_pence: Optional[int]) -> Optional[dict]:
    if not payment_intent:
        return None
    async with session_scope() as s:
        obj = (await s.execute(update(T).where(T.stripe_payment_intent_id == payment_intent).values(
            status=state, payment_status=state, refunded=state == "refunded", refunded_pence=refunded_pence,
            refunded_at=utcnow(), updated_at=utcnow()).returning(T))).scalars().first()
        return _tx(row(obj)) if obj else None


async def for_users(user_ids: Iterable[str], paid_only: bool = False) -> list[dict]:
    ids = list(user_ids)
    if not ids:
        return []
    q = select(T).where(T.user_id.in_(ids)).order_by(T.created_at.desc())
    if paid_only:
        q = q.where(T.payment_status == "paid")
    return [_tx(d) for d in await all_rows(q)]
