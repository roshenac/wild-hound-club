"""Stage 2 (PostgreSQL): members + dogs repository (lib/members.py) against a scratch database.

Covers first-sign-in provisioning (idempotent, never overwrites), the one-time welcome claim, the dog cap under
concurrency, malformed ids, favourites, and the account purge (dogs cascade, files kept + flagged, deletion log)."""
import asyncio
import os
import subprocess
import sys
import uuid
from datetime import datetime, timezone
from pathlib import Path

import pytest

BACKEND = Path(__file__).resolve().parent.parent
# own scratch database: the stage-1 suite drops/rebuilds wildhound_test in parallel
TEST_URL = os.environ.get("TEST_MEMBERS_DATABASE_URL", "postgresql+asyncpg://wildhound:wildhound@localhost:5432/wildhound_test_members")
os.environ["DATABASE_URL"] = TEST_URL  # before lib.pg is imported: this module must never touch the app database
sys.path.insert(0, str(BACKEND))


@pytest.fixture(scope="module", autouse=True)
def schema():
    env = {**os.environ, "DATABASE_URL": TEST_URL}
    out = subprocess.run([sys.executable, "-m", "alembic", "upgrade", "head"], cwd=BACKEND, env=env, capture_output=True, text=True)
    assert out.returncode == 0, out.stderr[-1500:]
    out = subprocess.run([sys.executable, "seed.py"], cwd=BACKEND, env=env, capture_output=True, text=True)
    assert out.returncode == 0, out.stderr[-1500:]


def run(coro_fn):
    """One event loop per test; the pooled engine is disposed so no connection outlives its loop."""
    from lib.pg import engine, database_url
    assert database_url() == TEST_URL

    async def wrapper():
        try:
            return await coro_fn()
        finally:
            await engine.dispose()
    return asyncio.run(wrapper())


FACTS = {"role": "member", "email": "pg2@example.com", "first_name": "Pip", "last_name": "Green"}


def _uid() -> str:
    return f"user_t2_{uuid.uuid4().hex[:10]}"


def test_provision_is_idempotent_and_never_overwrites():
    from lib import members

    async def body():
        uid = _uid()
        a = await members.provision_user(uid, FACTS)
        assert a["role"] == "member" and a["country"] == "United Kingdom" and a["favourite_skills"] == []
        assert a["created_at"].tzinfo is not None
        await members.update_user(uid, first_name="Changed", role="admin")
        b = await members.provision_user(uid, {**FACTS, "first_name": "Pip"})  # e.g. a retried first request
        assert b["first_name"] == "Changed" and b["role"] == "admin"
        await members.update_user(uid, role=None)  # a row with a missing role gets one filled in
        c = await members.provision_user(uid, FACTS)
        assert c["role"] == "member"
        assert (await members.claim_welcome(uid))["email"] == FACTS["email"]
        assert await members.claim_welcome(uid) is None  # welcome is claimed exactly once
        await members.purge_user(uid)
    run(body)


def test_dog_cap_holds_under_concurrency_and_bad_ids_are_not_found():
    from lib import members

    async def body():
        uid = _uid()
        await members.provision_user(uid, FACTS)
        now = datetime.now(timezone.utc)
        results = await asyncio.gather(*[members.create_dog(str(uuid.uuid4()), uid, f"D{i}", "", "2021-05-01", now, 3)
                                         for i in range(8)])
        assert sum(results) == 3 and await members.count_dogs(uid) == 3
        dogs = await members.dogs_of(uid)
        assert dogs[0]["date_of_birth"] == "2021-05-01"
        assert await members.get_dog("not-a-uuid") is None
        assert await members.get_dog(dogs[0]["id"], owner_id="someone_else") is None
        assert (await members.get_dog(dogs[0]["id"], owner_id=uid))["name"].startswith("D")
        assert set(await members.get_dogs([d["id"] for d in dogs] + ["junk"])) == {d["id"] for d in dogs}
        await members.purge_user(uid)
    run(body)


def test_favourites_and_purge_cascade():
    from sqlalchemy import func, select
    from lib import members
    from lib.pg import session_scope
    from orm import DeletionLog, File

    async def body():
        uid = _uid()
        await members.provision_user(uid, FACTS)
        dog_id = str(uuid.uuid4())
        assert await members.create_dog(dog_id, uid, "Moss", "Lab", None, datetime.now(timezone.utc), 10)
        await members.replace_dog_photo(dog_id, uid, "whc/dogs/x/1.jpg", "1.jpg", "image/jpeg", 10)
        await members.replace_dog_photo(dog_id, uid, "whc/dogs/x/2.jpg", "2.jpg", "image/jpeg", 10)
        assert (await members.get_dog(dog_id))["photo_path"] == "whc/dogs/x/2.jpg"
        await members.set_favourite(uid, "reliable-recalls", True)
        await members.set_favourite(uid, "reliable-recalls", True)  # no duplicate
        assert (await members.get_user(uid))["favourite_skills"] == ["reliable-recalls"]
        await members.set_favourite(uid, "reliable-recalls", False)
        assert (await members.get_user(uid))["favourite_skills"] == []
        async with session_scope() as s:
            before = (await s.execute(select(func.count()).select_from(DeletionLog))).scalar_one()
            live = (await s.execute(select(func.count()).select_from(File).where(File.dog_id == dog_id, File.is_deleted.is_(False)))).scalar_one()
        assert live == 1  # the replaced photo is flagged deleted
        await members.update_user(uid, deletion_scheduled_for=datetime(2000, 1, 1, tzinfo=timezone.utc))
        assert uid in await members.due_for_purge()
        assert await members.purge_user(uid) == 1
        assert await members.get_user(uid) is None and await members.get_dog(dog_id) is None
        async with session_scope() as s:
            files = (await s.execute(select(File.owner_id, File.purged).where(File.storage_path.like("whc/dogs/x/%")))).all()
            after = (await s.execute(select(func.count()).select_from(DeletionLog))).scalar_one()
            await s.execute(File.__table__.delete().where(File.storage_path.like("whc/dogs/x/%")))
        assert files and all(o is None and p for o, p in files)  # kept for storage clean-up, owner cleared
        assert after == before + 1
    run(body)
