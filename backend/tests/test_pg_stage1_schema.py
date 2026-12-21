"""Stage 1 (PostgreSQL): migrations apply to an empty database, the seed is idempotent, and the schema enforces the
integrity rules the Mongo version relied on (idempotency keys, cascades, stock floor, one live waitlist entry per email).

Runs against a separate database (TEST_DATABASE_URL, default .../wildhound_test) that it rebuilds from scratch."""
import asyncio
import os
import subprocess
import sys
import uuid
from datetime import date
from pathlib import Path

import pytest
from sqlalchemy import func, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import create_async_engine
from sqlalchemy.pool import NullPool

BACKEND = Path(__file__).resolve().parent.parent
TEST_URL = os.environ.get("TEST_DATABASE_URL", "postgresql+asyncpg://wildhound:wildhound@localhost:5432/wildhound_test")
ENV = {**os.environ, "DATABASE_URL": TEST_URL}


def _run(*args: str) -> str:
    out = subprocess.run([sys.executable, *args], cwd=BACKEND, env=ENV, capture_output=True, text=True, timeout=120)
    assert out.returncode == 0, out.stderr[-2000:]
    return out.stdout + out.stderr


@pytest.fixture(scope="module")
def fresh_db():
    _run("-m", "alembic", "downgrade", "base")
    up = _run("-m", "alembic", "upgrade", "head")
    assert "Running upgrade  -> 0001" in up
    return TEST_URL


def _engine():
    return create_async_engine(TEST_URL, poolclass=NullPool)


async def _scalar(sql: str, **params):
    eng = _engine()
    async with eng.connect() as c:
        v = (await c.execute(text(sql), params)).scalar_one()
    await eng.dispose()
    return v


def test_schema_has_every_table(fresh_db):
    n = asyncio.run(_scalar("SELECT count(*) FROM information_schema.tables WHERE table_schema='public' AND table_name <> 'alembic_version'"))
    assert n == 48
    assert "No new upgrade operations detected" in _run("-m", "alembic", "check")


def test_seed_is_idempotent(fresh_db):
    first = _run("seed.py")
    assert "'skills': 14" in first and "'milestones': 10" in first and "'adventures': 30" in first and "'shop_products': 22" in first
    second = _run("seed.py")
    assert "inserted: {'skills': 0, 'milestones': 0, 'app_config': 0, 'adventures': 0, 'shop_products': 0}" in second
    assert asyncio.run(_scalar("SELECT count(*) FROM shop_product_sizes WHERE product_id='whc-hoodie'")) == 6
    assert asyncio.run(_scalar("SELECT value->>'membership_price_gbp' FROM app_config WHERE key='main'")) == "35.0"
    filled = asyncio.run(_scalar("SELECT jsonb_array_length(stages->0->'exercises') FROM skills WHERE slug='reliable-recalls'"))
    assert filled > 0  # level content filled from the skill guide


async def _integrity_checks():
    from orm import Dog, File, PointsEntry, ShopProduct, User, WaitlistEntry
    eng = _engine()
    uid = f"user_test_{uuid.uuid4().hex[:8]}"
    async with eng.begin() as c:
        await c.execute(User.__table__.insert().values(user_id=uid, role="member", email="t@example.com"))
        dog_id = (await c.execute(Dog.__table__.insert().values(owner_id=uid, name="Bramble", date_of_birth=date(2022, 1, 1))
                                  .returning(Dog.id))).scalar_one()
        await c.execute(PointsEntry.__table__.insert().values(source_key=f"unlock:{dog_id}:recall", dog_id=dog_id, owner_id=uid, points=10))
        await c.execute(File.__table__.insert().values(owner_id=uid, dog_id=dog_id, storage_path="x/y.jpg", content_type="image/jpeg"))
        created = (await c.execute(select(User.created_at).where(User.user_id == uid))).scalar_one()
        assert created.tzinfo is not None  # timestamptz -> aware datetimes
        assert len(dog_id) == 36  # UUIDs travel as strings

    # idempotency key: the same award can never be stored twice
    async with eng.connect() as c:
        with pytest.raises(IntegrityError):
            await c.execute(PointsEntry.__table__.insert().values(source_key=f"unlock:{dog_id}:recall", dog_id=dog_id, owner_id=uid, points=10))
        await c.rollback()
        # stock can never go below zero
        with pytest.raises(IntegrityError):
            await c.execute(ShopProduct.__table__.update().where(ShopProduct.id == "whc-mug").values(stock=-1))
        await c.rollback()
        # foreign keys: a dog needs a real owner
        with pytest.raises(IntegrityError):
            await c.execute(Dog.__table__.insert().values(owner_id="nobody", name="Ghost"))
        await c.rollback()

    # one live waitlist entry per email; a removed entry does not block re-joining
    async with eng.begin() as c:
        await c.execute(WaitlistEntry.__table__.insert().values(name="A", email=f"{uid}@ex.com", removed=True))
        await c.execute(WaitlistEntry.__table__.insert().values(name="A", email=f"{uid}@ex.com"))
    async with eng.connect() as c:
        with pytest.raises(IntegrityError):
            await c.execute(WaitlistEntry.__table__.insert().values(name="A", email=f"{uid}@ex.com"))
        await c.rollback()

    # purge: deleting the member cascades their dogs + points; file rows survive (owner NULL) for storage clean-up
    async with eng.begin() as c:
        await c.execute(User.__table__.delete().where(User.user_id == uid))
        dogs = (await c.execute(select(func.count()).select_from(Dog).where(Dog.id == dog_id))).scalar_one()
        pts = (await c.execute(select(func.count()).select_from(PointsEntry).where(PointsEntry.dog_id == dog_id))).scalar_one()
        orphan = (await c.execute(select(File.owner_id, File.dog_id).where(File.storage_path == "x/y.jpg"))).one()
        await c.execute(File.__table__.delete().where(File.storage_path == "x/y.jpg"))
        await c.execute(WaitlistEntry.__table__.delete().where(WaitlistEntry.email == f"{uid}@ex.com"))
    await eng.dispose()
    assert dogs == 0 and pts == 0 and orphan == (None, None)


def test_integrity_rules(fresh_db):
    sys.path.insert(0, str(BACKEND))
    asyncio.run(_integrity_checks())
