"""Member tools and public forms on PostgreSQL: emergency plan, dog medical cards, packing checklist,
contact messages and the sign-up waiting list (+ its per-IP rate-limit log)."""
from datetime import timedelta
from typing import Any, Optional

from sqlalchemy import delete, func, insert, literal_column, select, text, update
from sqlalchemy.dialects.postgresql import insert as pg_insert

from lib.members import _is_uuid
from lib.pg import session_scope
from lib.rows import all_rows, execute, first_row, row, scalar, values
from orm import ContactMessage, EmergencyPlan, MedicalCard, PackingChecklist, WaitlistAttempt, WaitlistEntry
from orm.base import utcnow


async def _upsert(model, keys: dict, data: dict) -> None:
    data = {**values(model, data), "updated_at": utcnow()}
    await execute(pg_insert(model).values(**keys, **data).on_conflict_do_update(index_elements=list(keys), set_=data))


# ---------- guide tools ----------
async def emergency_plan(user_id: str) -> Optional[dict]:
    return await first_row(select(EmergencyPlan).where(EmergencyPlan.user_id == user_id))


async def save_emergency_plan(user_id: str, data: dict) -> None:
    await _upsert(EmergencyPlan, {"user_id": user_id}, data)


async def medical_card(dog_id: str, user_id: str) -> Optional[dict]:
    return await first_row(select(MedicalCard).where(MedicalCard.dog_id == dog_id, MedicalCard.user_id == user_id))


async def save_medical_card(dog_id: str, user_id: str, data: dict) -> None:
    await _upsert(MedicalCard, {"dog_id": dog_id}, {**data, "user_id": user_id})


async def checklist(user_id: str) -> list[str]:
    d = await first_row(select(PackingChecklist).where(PackingChecklist.user_id == user_id))
    return list(d["checked"]) if d else []


async def save_checklist(user_id: str, checked: list[str]) -> None:
    await _upsert(PackingChecklist, {"user_id": user_id}, {"checked": checked})


# ---------- contact ----------
async def contact_count_since(user_id: str, since) -> int:
    return await scalar(select(func.count()).select_from(ContactMessage)
                        .where(ContactMessage.user_id == user_id, ContactMessage.created_at >= since))


async def add_contact(doc: dict) -> None:
    await execute(insert(ContactMessage).values(**values(ContactMessage, doc)))


async def mark_contact_sent(message_id: str) -> None:
    await execute(update(ContactMessage).where(ContactMessage.id == message_id).values(sent=True))


# ---------- waiting list ----------
async def record_attempt(ip: str, per_hour: int) -> bool:
    """Log one waiting-list attempt for this IP. False (nothing logged) once the hourly limit is reached.
    Rows older than 24h are cleared here (the Mongo TTL index's job)."""
    now = utcnow()
    async with session_scope() as s:
        await s.execute(delete(WaitlistAttempt).where(WaitlistAttempt.at < now - timedelta(hours=24)))
        n = (await s.execute(select(func.count()).select_from(WaitlistAttempt)
                             .where(WaitlistAttempt.ip == ip, WaitlistAttempt.at >= now - timedelta(hours=1)))).scalar_one()
        if n >= per_hour:
            return False
        await s.execute(insert(WaitlistAttempt).values(ip=ip, at=now))
        return True


async def join_waitlist(email: str, fields: dict[str, Any]) -> tuple[dict, bool]:
    """Upsert the live entry for this email. Returns (entry, created)."""
    data = {**values(WaitlistEntry, fields), "email": email, "updated_at": utcnow()}
    async with session_scope() as s:
        obj, created = (await s.execute(
            pg_insert(WaitlistEntry).values(**data)
            .on_conflict_do_update(index_elements=["email"], index_where=text("NOT removed"), set_=data)
            .returning(WaitlistEntry, literal_column("(xmax = 0)")))).one()
        return row(obj), bool(created)


async def waitlist() -> list[dict]:
    return await all_rows(select(WaitlistEntry).where(WaitlistEntry.removed.is_(False)).order_by(WaitlistEntry.created_at).limit(5000))


async def remove_waitlist_entry(entry_id: str) -> bool:
    if not _is_uuid(entry_id):
        return False
    return bool(await execute(update(WaitlistEntry).where(WaitlistEntry.id == entry_id)
                              .values(removed=True, removed_at=utcnow())))


async def mark_welcome_sent(entry_id: str) -> None:
    await execute(update(WaitlistEntry).where(WaitlistEntry.id == entry_id).values(welcome_sent_at=utcnow()))
