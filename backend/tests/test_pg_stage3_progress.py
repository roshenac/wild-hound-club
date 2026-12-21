"""Stage 3 (PostgreSQL): progress repository (lib/progress.py) + settings (lib/catalogue.py) on a scratch database.

Idempotent points/unlocks/passes/achievements/claims, the once-a-day logging award kept in step with soft deletes,
log media, settings merge, and the dog-delete cascade over every progress table."""
import asyncio
import os
import subprocess
import sys
import uuid
from datetime import datetime, timezone
from pathlib import Path

import pytest

BACKEND = Path(__file__).resolve().parent.parent
# shares the stage-2 scratch database (neither suite drops it; rows are keyed by fresh ids)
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


async def _member_with_dog():
    from lib import members
    uid = f"user_t3_{uuid.uuid4().hex[:10]}"
    await members.provision_user(uid, {"role": "member", "email": "t3@example.com", "first_name": "T", "last_name": "3"})
    dog_id = str(uuid.uuid4())
    await members.create_dog(dog_id, uid, "Fern", "", None, datetime.now(timezone.utc), 10)
    return uid, {"id": dog_id, "owner_id": uid, "name": "Fern"}


def test_idempotent_awards_and_dog_cascade():
    from lib import members, progress

    async def body():
        uid, dog = await _member_with_dog()
        assert await progress.award(dog, f"unlock:{dog['id']}:x", 10, "Unlocked") is True
        assert await progress.award(dog, f"unlock:{dog['id']}:x", 10, "Unlocked") is False
        assert await progress.award(dog, f"booking-cancel:{dog['id']}", -4, "Cancelled") is True  # clawbacks allowed
        assert await progress.dog_points(dog["id"]) == 6
        assert await progress.unlock(dog, "reliable-recalls", "admin", granted_by=uid) is True
        assert await progress.unlock(dog, "reliable-recalls", "admin") is False
        assert "reliable-recalls" in await progress.unlocked_slugs(dog["id"], await progress.active_skills())
        assert await progress.add_pass(dog["id"], "reliable-recalls", "assessment") is True
        assert await progress.add_pass(dog["id"], "reliable-recalls", "assessment") is False
        assert await progress.achieve(uid, dog["id"], f"skill-master:{dog['id']}", "skill-master", "Skill Master", "x") is True
        assert await progress.achieve(uid, dog["id"], f"skill-master:{dog['id']}", "skill-master", "Skill Master", "x") is False
        await progress.save_checks(dog["id"], uid, "reliable-recalls", 1, [0, 1], "in_progress")
        await progress.save_checks(dog["id"], uid, "reliable-recalls", 1, [0], "in_progress")  # upsert, not a second row
        rows = await progress.stage_rows(dog["id"], "reliable-recalls")
        assert list(rows) == [1] and rows[1]["checked"] == [0]
        claim = {"dog_id": dog["id"], "owner_id": uid, "milestone_key": "trail-dog-starter", "title": "T", "reward": "",
                 "status": "fulfilled"}
        assert await progress.create_claim(claim) is True and await progress.create_claim(claim) is False
        await members.delete_dog(dog["id"])  # every progress row hangs off the dog: ON DELETE CASCADE
        assert await progress.points_entries([dog["id"]]) == [] and await progress.passes_for([dog["id"]]) == []
        assert await progress.claims([dog["id"]]) == [] and await progress.achievements_of(dog_id=dog["id"]) == []
        assert await progress.stage_rows(dog["id"], "reliable-recalls") == {}
        await members.purge_user(uid)
    run(body)


def test_daily_log_points_follow_soft_deletes_and_media():
    from lib import members, progress
    from models.pods import TrainingLog

    async def body():
        uid, dog = await _member_with_dog()
        logs = [TrainingLog(owner_id=uid, dog_id=dog["id"], date="2026-01-05", duration_min=15, outcome="good").model_dump()
                for _ in range(2)]
        for lg in logs:
            await progress.create_log(lg)
            await progress.sync_log_points(dog["id"], "2026-01-05")
        assert await progress.dog_points(dog["id"]) == progress.LOG_POINTS  # once per dog per day
        fid = await progress.add_log_media(logs[0]["id"], uid, "whc/logs/t3.png", "t3.png", "image/png", 5)
        got = await progress.get_log(logs[0]["id"], owner_id=uid)
        assert got["date"] == "2026-01-05" and got["media"] == [{"id": fid, "content_type": "image/png"}]
        assert await progress.get_log(logs[0]["id"], owner_id="someone_else") is None
        assert await progress.get_log("junk") is None
        done = await progress.soft_delete_logs(uid, [logs[0]["id"]])
        for d, day in done:
            await progress.sync_log_points(d, day)
        assert await progress.dog_points(dog["id"]) == progress.LOG_POINTS  # the other log still counts
        done = await progress.soft_delete_logs(uid, [logs[1]["id"], logs[0]["id"]])  # already-deleted one is skipped
        assert len(done) == 1
        await progress.sync_log_points(*done[0])
        assert await progress.dog_points(dog["id"]) == 0
        assert await progress.count_logs(owner_id=uid) == 0 and await progress.list_logs(owner_id=uid) == []
        await members.purge_user(uid)
    run(body)


def test_settings_merge_keeps_an_object():
    from lib import catalogue

    async def body():
        before = await catalogue.get_config()
        await catalogue.set_config(signups_open=False, signups_closed_at=datetime(2026, 1, 1, tzinfo=timezone.utc))
        after = await catalogue.get_config()
        assert after["membership_price_gbp"] == before["membership_price_gbp"]
        assert after["signups_open"] is False and after["signups_closed_at"].startswith("2026-01-01")
        await catalogue.set_config(signups_open=True, signups_closed_at=None)
        assert (await catalogue.get_config())["signups_open"] is True
        assert len(await catalogue.list_skills()) == 14 and (await catalogue.get_skill("nope")) is None
        assert [m["threshold"] for m in await catalogue.list_milestones(kind="rank", by_threshold=True)] == sorted(
            m["threshold"] for m in await catalogue.list_milestones(kind="rank"))
    run(body)
