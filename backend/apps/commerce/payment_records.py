"""Persistence and concurrency helpers for Stripe payment transactions."""
from datetime import datetime, timedelta, timezone
from typing import Optional

from django.db.models import F, Q

from apps.core.api import row
from apps.data.models import PaymentTransaction

T = PaymentTransaction
COLS = {field.column: field.attname for field in T._meta.concrete_fields}


def now() -> datetime:
    return datetime.now(timezone.utc)


def _tx(document: dict) -> dict:
    return {**document, "lines": (document.get("meta") or {}).get("lines", [])}


def _vals(document: dict) -> dict:
    return {COLS[key]: value for key, value in document.items() if key in COLS}


def tx_create(document: dict) -> None:
    data = {**document}
    if "lines" in data:
        data["meta"] = {**(data.get("meta") or {}), "lines": data.pop("lines")}
    T.objects.create(**_vals({"updated_at": now(), **data}))


def tx_get(session_id: str) -> Optional[dict]:
    record = T.objects.filter(session_id=session_id).first()
    return _tx(row(record)) if record else None


def set_tx(session_id: str, only_if_status_in=None, only_if_status_not=None, **changes) -> int:
    query = T.objects.filter(session_id=session_id)
    if only_if_status_in is not None:
        query = query.filter(payment_status__in=list(only_if_status_in))
    if only_if_status_not is not None:
        query = query.exclude(payment_status=only_if_status_not)
    return query.update(**_vals({**changes, "updated_at": now()}))


def claim_fulfilment(session_id: str, minutes: int) -> Optional[dict]:
    """Atomically claim a paid, unfulfilled payment; stale claims expire after a crash."""
    current = now()
    updated = (T.objects.filter(Q(fulfil_claimed_until__isnull=True) | Q(fulfil_claimed_until__lt=current),
                                session_id=session_id, payment_status="paid", fulfilled=False)
               .update(fulfil_claimed_until=current + timedelta(minutes=minutes),
                       fulfil_attempts=F("fulfil_attempts") + 1))
    return tx_get(session_id) if updated else None


def unfulfilled(older_than=None, max_attempts=None, limit: int = 200) -> list[dict]:
    query = T.objects.filter(payment_status="paid", fulfilled=False)
    if older_than is not None:
        query = query.filter(updated_at__lt=older_than)
    if max_attempts is not None:
        query = query.filter(fulfil_attempts__lt=max_attempts)
    return [_tx(row(record)) for record in query.order_by("-updated_at")[:limit]]
