"""Declarative base + column helpers shared by every table module."""
import uuid
from datetime import datetime, timezone

from sqlalchemy import Boolean, DateTime, MetaData, Text, false, func, text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

# Stable constraint names so Alembic autogenerate produces deterministic, reviewable migrations.
NAMING = {
    "ix": "ix_%(table_name)s_%(column_0_N_name)s",
    "uq": "uq_%(table_name)s_%(column_0_N_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}


class Base(DeclarativeBase):
    metadata = MetaData(naming_convention=NAMING)
    # every datetime column is timestamptz: asyncpg hands back aware UTC datetimes (no naive-vs-aware TypeErrors)
    type_annotation_map = {datetime: DateTime(timezone=True)}


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


# UUIDs travel as plain strings in Python (as_uuid=False) so API payloads and route params need no conversion.
UUIDStr = UUID(as_uuid=False)


def uuid_pk() -> Mapped[str]:
    return mapped_column(UUIDStr, primary_key=True, default=lambda: str(uuid.uuid4()),
                         server_default=text("gen_random_uuid()"))


def created_at() -> Mapped[datetime]:
    return mapped_column(DateTime(timezone=True), nullable=False, default=utcnow, server_default=func.now())


def ts(nullable: bool = True) -> Mapped[datetime | None]:
    return mapped_column(DateTime(timezone=True), nullable=nullable)


def flag(default: bool = False) -> Mapped[bool]:
    return mapped_column(Boolean, nullable=False, default=default, server_default=text("true") if default else false())


def txt(default: str = "") -> Mapped[str]:
    """Non-null text with an empty-string default (mirrors the Mongo documents' "" defaults)."""
    return mapped_column(Text, nullable=False, default=default, server_default=text(f"'{default}'"))
