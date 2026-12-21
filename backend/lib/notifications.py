"""In-app notifications (the bell) on PostgreSQL."""
from sqlalchemy import insert, select, update

from lib.rows import all_rows, execute
from orm import Notification


async def notify(user_id: str, text: str, link: str = "") -> None:
    if user_id:
        await execute(insert(Notification).values(user_id=user_id, text=text, link=link))


async def latest(user_id: str, limit: int = 30) -> list[dict]:
    return await all_rows(select(Notification).where(Notification.user_id == user_id)
                          .order_by(Notification.created_at.desc()).limit(limit))


async def read_all(user_id: str) -> None:
    await execute(update(Notification).where(Notification.user_id == user_id, Notification.read.is_(False)).values(read=True))
