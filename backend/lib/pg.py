"""PostgreSQL engine + sessions (SQLAlchemy 2.0 async, asyncpg driver).

- Routes:      `session: AsyncSession = Depends(get_session)` — one session per request, committed on success,
               rolled back on any exception.
- Background:  `async with session_scope() as s: ...` — same commit/rollback rules for loops, seeding and scripts.
"""
import os
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

from dotenv import load_dotenv
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

load_dotenv(Path(__file__).parent.parent / ".env")


def database_url() -> str:
    url = os.environ["DATABASE_URL"]
    # accept the common postgres:// / postgresql:// forms and pin the async driver
    for prefix in ("postgres://", "postgresql://"):
        if url.startswith(prefix):
            return "postgresql+asyncpg://" + url[len(prefix):]
    return url


engine = create_async_engine(
    database_url(),
    pool_pre_ping=True,  # survive a database restart without failing the first request
    pool_size=int(os.environ.get("DB_POOL_SIZE", "10")),
    max_overflow=int(os.environ.get("DB_MAX_OVERFLOW", "20")),
    pool_recycle=1800,
)
SessionLocal = async_sessionmaker(engine, expire_on_commit=False, autoflush=False)


@asynccontextmanager
async def session_scope() -> AsyncIterator[AsyncSession]:
    async with SessionLocal() as session:
        try:
            yield session
            await session.commit()
        except BaseException:
            await session.rollback()
            raise


async def get_session() -> AsyncIterator[AsyncSession]:
    async with session_scope() as session:
        yield session


def _upgrade_head() -> None:
    from alembic import command
    from alembic.config import Config
    root = Path(__file__).parent.parent
    cfg = Config(str(root / "alembic.ini"))
    cfg.set_main_option("script_location", str(root / "alembic"))
    command.upgrade(cfg, "head")


async def migrate_and_seed() -> None:
    """Startup: apply pending Alembic migrations, then the idempotent seed. Disable with DB_AUTO_MIGRATE=false
    if you prefer to run `alembic upgrade head && python seed.py` yourself during deploys."""
    import asyncio
    if os.environ.get("DB_AUTO_MIGRATE", "true").lower() not in ("0", "false", "no"):
        await asyncio.to_thread(_upgrade_head)  # alembic's env runs its own event loop, so keep it off this one
    from lib.seed_pg import seed_all
    async with session_scope() as s:
        await seed_all(s)
