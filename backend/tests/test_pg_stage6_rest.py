"""Stage 6 (PostgreSQL): Explore + reviews, guide tools, contact, waiting list, notifications — and that an account
purge removes every one of those rows through ON DELETE CASCADE."""
import asyncio
import os
import subprocess
import sys
import uuid
from datetime import timedelta
from pathlib import Path

import pytest

BACKEND = Path(__file__).resolve().parent.parent
TEST_URL = os.environ.get("TEST_MEMBERS_DATABASE_URL", "postgresql+asyncpg://wildhound:wildhound@localhost:5432/wildhound_test_members")
os.environ["DATABASE_URL"] = TEST_URL
sys.path.insert(0, str(BACKEND))


@pytest.fixture(scope="module", autouse=True)
def schema():
    env = {**os.environ, "DATABASE_URL": TEST_URL}
    for args in (["-m", "alembic", "upgrade", "head"], ["seed.py"]):
        out = subprocess.run([sys.executable, *args], cwd=BACKEND, env=env, capture_output=True, text=True)
        assert out.returncode == 0, out.stderr[-1500:]


def run(coro_fn):
    from lib.pg import database_url, engine
    assert database_url() == TEST_URL

    async def wrapper():
        try:
            return await coro_fn()
        finally:
            await engine.dispose()
    return asyncio.run(wrapper())


async def _member(tag: str) -> str:
    from lib import members
    uid = f"user_t6{tag}_{uuid.uuid4().hex[:10]}"
    await members.provision_user(uid, {"role": "member", "email": f"{uid}@example.com", "first_name": "Ann", "last_name": "T"})
    return uid


def test_waitlist_upsert_and_rate_limit():
    from sqlalchemy import insert
    from lib import ops_repo
    from lib.pg import session_scope
    from orm import WaitlistAttempt
    from orm.base import utcnow

    async def body():
        email = f"wl_{uuid.uuid4().hex[:8]}@example.com"
        results = await asyncio.gather(*[ops_repo.join_waitlist(email, {"name": f"N{i}"}) for i in range(4)])
        assert [c for _, c in results].count(True) == 1 and len({e["id"] for e, _ in results}) == 1
        entry, created = await ops_repo.join_waitlist(email, {"name": "Later", "postcode": "CA12"})
        assert not created and entry["name"] == "Later"
        assert await ops_repo.remove_waitlist_entry(entry["id"])
        again, created = await ops_repo.join_waitlist(email, {"name": "Back"})
        assert created and again["id"] != entry["id"]  # removed rows are kept; a new live entry is allowed
        ip = f"ip-{uuid.uuid4().hex[:6]}"
        async with session_scope() as s:  # an old attempt from yesterday is cleared, not counted
            await s.execute(insert(WaitlistAttempt).values(ip=ip, at=utcnow() - timedelta(hours=30)))
        assert [await ops_repo.record_attempt(ip, 3) for _ in range(4)] == [True, True, True, False]
    run(body)


def test_reviews_and_ratings():
    from lib import explore_repo

    async def body():
        a, b = await _member("a"), await _member("b")
        adv = (await explore_repo.adventures(active_only=True))[0]["id"]
        await explore_repo.save_review(adv, a, {"rating": 4, "text": "x", "status": "pending"})
        await explore_repo.save_review(adv, a, {"rating": 2, "text": "edited", "status": "pending"})  # one review per member
        mine = await explore_repo.my_review(adv, a)
        assert mine["rating"] == 2 and mine["author_name"] == "Ann" and mine["dog_name"] == ""
        assert all(r["user_id"] != a for r in await explore_repo.reviews(adventure_id=adv, visible_to=b))  # pending: hidden
        await explore_repo.save_review(adv, b, {"rating": 5, "status": "pending"})
        for uid in (a, b):
            r = await explore_repo.my_review(adv, uid)
            assert (await explore_repo.decide_review(r["id"], "approved", ""))["status"] == "approved"
        assert (await explore_repo.rating_summary([adv]))[adv][1] >= 2
        assert await explore_repo.approved_count(a) == 1
        assert await explore_repo.decide_review(str(uuid.uuid4()), "approved", "") is None
    run(body)


def test_purge_cascades_stage6_rows():
    from sqlalchemy import func, select
    from lib import explore_repo, members, notifications, ops_repo
    from lib.pg import session_scope
    from orm import (AdventureFavourite, AdventureReview, ContactMessage, EmergencyPlan, MedicalCard, Notification,
                     PackingChecklist)

    async def body():
        uid = await _member("p")
        dog = str(uuid.uuid4())
        from orm.base import utcnow
        assert await members.create_dog(dog, uid, "Fell", "Collie", None, utcnow(), 5)
        adv = (await explore_repo.adventures(active_only=True))[0]["id"]
        await explore_repo.add_favourite(uid, adv)
        await explore_repo.add_favourite(uid, adv)  # idempotent
        await explore_repo.save_review(adv, uid, {"rating": 3, "dog_id": dog, "status": "pending"})
        assert (await explore_repo.my_review(adv, uid))["dog_name"] == "Fell"
        await ops_repo.save_emergency_plan(uid, {"vet_name": "V", "ice_name": "I"})
        await ops_repo.save_emergency_plan(uid, {"vet_name": "V2"})
        plan = await ops_repo.emergency_plan(uid)
        assert plan["vet_name"] == "V2" and plan["ice_name"] == "I"  # partial upsert keeps the other fields
        await ops_repo.save_medical_card(dog, uid, {"microchip": "123"})
        await ops_repo.save_checklist(uid, ["dog.a", "dog.b"])
        assert await ops_repo.checklist(uid) == ["dog.a", "dog.b"]
        await ops_repo.add_contact({"id": str(uuid.uuid4()), "user_id": uid, "name": "A", "email": "a@example.com", "message": "hi"})
        assert await ops_repo.contact_count_since(uid, (await ops_repo.emergency_plan(uid))["updated_at"] - timedelta(hours=1)) == 1
        await notifications.notify(uid, "hello", "/x")
        assert (await notifications.latest(uid))[0]["text"] == "hello"
        await members.purge_user(uid)
        async with session_scope() as s:
            for model in (AdventureFavourite, AdventureReview, ContactMessage, EmergencyPlan, MedicalCard, Notification, PackingChecklist):
                n = (await s.execute(select(func.count()).select_from(model).where(model.user_id == uid))).scalar_one()
                assert n == 0, model.__tablename__
    run(body)
