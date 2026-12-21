"""Seed the PostgreSQL database (idempotent). Usage: cd /app/backend && alembic upgrade head && python seed.py"""
import asyncio

from lib.pg import engine, session_scope
from lib.seed_pg import seed_all, table_counts


async def main() -> None:
    async with session_scope() as s:
        inserted = await seed_all(s)
    async with session_scope() as s:
        totals = await table_counts(s)
    await engine.dispose()
    print("inserted:", inserted)
    print("totals:  ", totals)


if __name__ == "__main__":
    asyncio.run(main())
