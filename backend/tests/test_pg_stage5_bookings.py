"""Stage 5a (PostgreSQL): event bookings — no overselling under concurrency, one live booking per dog per event,
checkout holds expire after HOLD, guarded status changes, and the booking counts used by rewards."""
import asyncio
import os
import subprocess
import sys
import uuid
from datetime import datetime, timedelta, timezone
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


def test_capacity_holds_and_guards():
    from sqlalchemy import update
    from lib import bookings_repo, members
    from lib.pg import session_scope
    from orm import EventBooking

    async def body():
        people = []
        for _ in range(4):
            uid = f"user_t5_{uuid.uuid4().hex[:10]}"
            await members.provision_user(uid, {"role": "member", "email": f"{uid}@example.com", "first_name": "T", "last_name": "5"})
            dog = str(uuid.uuid4())
            await members.create_dog(dog, uid, "Dog", "", None, datetime.now(timezone.utc), 10)
            people.append((uid, dog))
        ev = str(uuid.uuid4())
        await bookings_repo.create_event({"id": ev, "kind": "walk", "title": "T5", "start_at": datetime.now(timezone.utc) + timedelta(days=3),
                                          "duration_min": 60, "capacity": 2})
        tries = [bookings_repo.book(ev, "walk", d, u, str(uuid.uuid4()), 0) for u, d in people]
        tries += [bookings_repo.book(ev, "walk", people[0][1], people[0][0], str(uuid.uuid4()), 0)]  # same dog again
        results = await asyncio.gather(*tries)
        assert results.count("ok") == 2 and await bookings_repo.taken(ev) == 2
        holders = await bookings_repo.find_bookings(event_id=ev, statuses=["pending_payment"])
        # an abandoned checkout stops holding its place after HOLD
        async with session_scope() as s:
            await s.execute(update(EventBooking).where(EventBooking.id == holders[0]["id"])
                            .values(created_at=datetime.now(timezone.utc) - bookings_repo.HOLD - timedelta(minutes=1)))
        assert await bookings_repo.taken(ev) == 1
        free = next((u, d) for u, d in people if d not in {h["dog_id"] for h in holders})
        assert await bookings_repo.book(ev, "walk", free[1], free[0], str(uuid.uuid4()), 0) == "ok"
        b = holders[1]
        assert await bookings_repo.set_booking(b["id"], only_if={"status": "pending_payment"}, status="confirmed") == 1
        assert await bookings_repo.set_booking(b["id"], only_if={"status": "pending_payment"}, status="cancelled") == 0
        await bookings_repo.set_booking(b["id"], attended=True)
        assert await bookings_repo.count_bookings(b["dog_id"], "walk", attended=True) == 1
        assert await bookings_repo.get_booking(b["id"], kind="assessment") is None
        for u, _ in people:
            await members.purge_user(u)
        assert await bookings_repo.find_bookings(event_id=ev) == []  # bookings go with the member's dogs
    run(body)
