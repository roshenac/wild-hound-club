"""Small shared helpers for the Postgres repositories: ORM object -> plain dict, and dict -> column values."""
from typing import Any

from lib.pg import session_scope


def row(obj: Any) -> dict:
    return {c.key: getattr(obj, c.key) for c in type(obj).__table__.columns}


def values(model, doc: dict) -> dict:
    cols = {c.key for c in model.__table__.columns}
    return {k: v for k, v in doc.items() if k in cols}


async def all_rows(q) -> list[dict]:
    async with session_scope() as s:
        return [row(x) for x in (await s.execute(q)).scalars()]


async def first_row(q):
    rows = await all_rows(q.limit(1))
    return rows[0] if rows else None


async def scalar(q):
    async with session_scope() as s:
        return (await s.execute(q)).scalar_one()


async def execute(q) -> int:
    """Run one write statement in its own transaction; returns rows changed."""
    async with session_scope() as s:
        return (await s.execute(q)).rowcount
