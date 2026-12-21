"""Alembic environment (async). DATABASE_URL comes from the environment or backend/.env — never from alembic.ini."""
import asyncio
from logging.config import fileConfig

from alembic import context
from sqlalchemy import pool
from sqlalchemy.engine import Connection
from sqlalchemy.ext.asyncio import create_async_engine

from lib.pg import database_url
from orm import Base

config = context.config
if config.config_file_name is not None:
    fileConfig(config.config_file_name, disable_existing_loggers=False)

target_metadata = Base.metadata


def include_object(obj, name, type_, reflected, compare_to):
    """During the Django migration both tools share the database: ignore Django's own tables."""
    if type_ == "table" and (name.startswith(("django_", "auth_"))):
        return False
    return True


def run_migrations_offline() -> None:
    """Emit SQL to stdout (`alembic upgrade head --sql`) for DBAs who apply migrations by hand."""
    context.configure(url=database_url(), target_metadata=target_metadata, include_object=include_object, literal_binds=True,
                      dialect_opts={"paramstyle": "named"}, compare_type=True)
    with context.begin_transaction():
        context.run_migrations()


def do_run_migrations(connection: Connection) -> None:
    context.configure(connection=connection, target_metadata=target_metadata, compare_type=True,
                      include_object=include_object)
    with context.begin_transaction():
        context.run_migrations()


async def run_async_migrations() -> None:
    engine = create_async_engine(database_url(), poolclass=pool.NullPool)
    async with engine.connect() as connection:
        await connection.run_sync(do_run_migrations)
    await engine.dispose()


if context.is_offline_mode():
    run_migrations_offline()
else:
    asyncio.run(run_async_migrations())
