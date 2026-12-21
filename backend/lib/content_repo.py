"""Admin file library and editable site content (About page) on PostgreSQL."""
from typing import Any, Optional

from sqlalchemy import insert, select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert

from lib.members import _is_uuid
from lib.rows import all_rows, execute, first_row, values
from orm import AdminFile, SiteContent
from orm.base import utcnow


async def get_file(file_id: Optional[str], image_only: bool = False) -> Optional[dict]:
    if not file_id or not _is_uuid(file_id):
        return None
    q = select(AdminFile).where(AdminFile.id == file_id, AdminFile.is_deleted.is_(False))
    if image_only:
        q = q.where(AdminFile.content_type.like("image/%"))
    return await first_row(q)


async def list_files() -> list[dict]:
    return await all_rows(select(AdminFile).where(AdminFile.is_deleted.is_(False)).order_by(AdminFile.created_at.desc()).limit(500))


async def add_file(doc: dict) -> None:
    await execute(insert(AdminFile).values(**values(AdminFile, doc)))


async def delete_file(file_id: str) -> bool:
    if not _is_uuid(file_id):
        return False
    return bool(await execute(update(AdminFile).where(AdminFile.id == file_id, AdminFile.is_deleted.is_(False)).values(is_deleted=True)))


async def get_content(key: str) -> Optional[dict]:
    """Returns {**data, "updated_at": ...} or None."""
    d = await first_row(select(SiteContent).where(SiteContent.key == key))
    return {**d["data"], "updated_at": d["updated_at"]} if d else None


async def set_content(key: str, data: dict[str, Any]) -> None:
    now = utcnow()
    await execute(pg_insert(SiteContent).values(key=key, data=data, updated_at=now)
                  .on_conflict_do_update(index_elements=["key"], set_={"data": data, "updated_at": now}))
