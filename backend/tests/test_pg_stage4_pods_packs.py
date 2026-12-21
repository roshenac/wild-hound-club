"""Stage 4 (PostgreSQL): pods + packs repositories on the shared scratch database.

One membership row per pod + member (rejoin reuses it), one check-in per week, ordered pack members kept in step with
edits, walk replies upserted, photos only reachable through their own pack, and the member-delete cascade."""
import asyncio
import os
import subprocess
import sys
import uuid
from datetime import date, datetime, timedelta, timezone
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


async def _people(n: int) -> list[tuple[str, str]]:
    from lib import members
    out = []
    for _ in range(n):
        uid = f"user_t4_{uuid.uuid4().hex[:10]}"
        await members.provision_user(uid, {"role": "member", "email": f"{uid}@example.com", "first_name": "T", "last_name": "4"})
        dog = str(uuid.uuid4())
        await members.create_dog(dog, uid, "Dog", "", None, datetime.now(timezone.utc), 10)
        out.append((uid, dog))
    return out


def test_pod_membership_checkins_chat_and_cascade():
    from lib import members, pods_repo

    async def body():
        (u1, d1), (u2, d2) = await _people(2)
        pod_id = str(uuid.uuid4())
        await pods_repo.create_pod({"id": pod_id, "name": "T4 pod", "objective": "x", "category": "Recall", "skill_slug": None,
                                    "start_date": date.today().isoformat(), "duration_weeks": 2, "capacity": 4, "weekly_target_sessions": 2})
        await pods_repo.join(pod_id, u1, d1)
        await pods_repo.join(pod_id, u2, d2)
        assert await pods_repo.shares_pod(u1, d2) and not await pods_repo.shares_pod(u1, str(uuid.uuid4()))
        assert await pods_repo.set_membership(pod_id, u2, status="left") == 1
        await pods_repo.join(pod_id, u2, d2)  # rejoin reuses the row
        rows = await pods_repo.active_members(pod_id)
        assert sorted(r["user_id"] for r in rows) == sorted([u1, u2])
        doc = {"pod_id": pod_id, "user_id": u1, "dog_id": d1, "week": 1, "sessions_done": 2, "confidence": 4}
        results = await asyncio.gather(*[pods_repo.add_checkin(dict(doc)) for _ in range(5)])
        assert sum(results) == 1 and await pods_repo.count_checkins(pod_id, [u1, u2]) == 1
        for t in ("one", "two"):
            await pods_repo.add_message({"id": str(uuid.uuid4()), "pod_id": pod_id, "user_id": u1, "text": t})
        assert [m["text"] for m in await pods_repo.messages(pod_id)] == ["one", "two"]
        assert (await pods_repo.get_pod(pod_id))["start_date"] == date.today()
        await members.purge_user(u2)  # membership + check-ins + messages of a purged member go with them
        assert [r["user_id"] for r in await pods_repo.active_members(pod_id)] == [u1]
        await members.purge_user(u1)
        assert await pods_repo.messages(pod_id) == []
    run(body)


def test_pack_members_walk_replies_and_photos():
    from lib import members, packs_repo

    async def body():
        (u1, _), (u2, _), (u3, _) = await _people(3)
        pack_id, other = str(uuid.uuid4()), str(uuid.uuid4())
        await packs_repo.create_pack({"id": pack_id, "name": "T4 Pack", "month": "2099-01", "status": "draft", "member_ids": [u2, u1], "reasons": ["r"]})
        await packs_repo.create_pack({"id": other, "name": "T4 Other", "month": "2099-01", "status": "draft", "member_ids": [u3, u1]})
        assert (await packs_repo.get_pack(pack_id))["member_ids"] == [u2, u1]  # order kept
        await packs_repo.pull_from_other_drafts("2099-01", u1, pack_id)
        assert (await packs_repo.get_pack(other))["member_ids"] == [u3]
        await packs_repo.update_pack(pack_id, member_ids=[u2, u1, u3], status="approved")
        assert [p["id"] for p in await packs_repo.find_packs(status=["approved"], member=u3)] == [pack_id]
        assert await packs_repo.get_pack(pack_id, status="approved", member="nobody") is None
        walk_id = str(uuid.uuid4())
        await packs_repo.add_walk({"id": walk_id, "pack_id": pack_id, "title": "Hill", "created_by": u1,
                                   "start_at": datetime.now(timezone.utc) + timedelta(days=1), "responses": {u1: "in"}})
        await packs_repo.respond(walk_id, pack_id, u2, "maybe")
        w = await packs_repo.respond(walk_id, pack_id, u2, "out")
        assert w["responses"] == {u1: "in", u2: "out"}
        assert await packs_repo.respond(walk_id, other, u2, "in") is None  # wrong pack
        assert not await packs_repo.cancel_walk(walk_id, pack_id, u2) and await packs_repo.cancel_walk(walk_id, pack_id, u1)
        msg_id, photo_id = str(uuid.uuid4()), str(uuid.uuid4())
        await packs_repo.add_message({"id": msg_id, "pack_id": pack_id, "user_id": u2, "text": "pic",
                                      "photos": [{"id": photo_id, "path": "p/1.png", "content_type": "image/png"}]})
        assert (await packs_repo.get_photo(pack_id, photo_id))["path"] == "p/1.png"
        assert await packs_repo.get_photo(other, photo_id) is None
        await packs_repo.hide_message(msg_id)
        assert await packs_repo.get_photo(pack_id, photo_id) is None
        await packs_repo.geo_put("pc:T4", None, None)
        assert (await packs_repo.geo_get("pc:T4"))["lat"] is None  # negative cache
        for u in (u1, u2, u3):
            await members.purge_user(u)
        assert (await packs_repo.get_pack(pack_id))["member_ids"] == []
    run(body)
