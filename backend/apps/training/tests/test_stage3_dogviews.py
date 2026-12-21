"""Stage 3 (part 1): skill cards, overview, achievements, rewards status, points history."""
import pytest

from apps.accounts.tests.test_stage2 import new_dog, signin
from apps.core.tests.test_stage1 import H, fakes  # noqa: F401
from apps.data.management.commands.seed import seed_all
from apps.data.models import Achievement, Milestone, PointsEntry, RewardClaim, SkillPass, SkillUnlock, StageProgress

pytestmark = [pytest.mark.django_db, pytest.mark.usefixtures("fakes")]
PARTS = ("skills", "overview", "achievements", "rewards", "points-history")


def test_dog_training_views(client):
    seed_all()
    signin(client, "user_admin"), signin(client, "user_member"), signin(client, "user_other")
    dog = new_dog(client, "user_member")
    url = f"/api/dogs/{dog['id']}"
    skills = client.get("/api/skills", **H("user_member")).json()
    cards = {c["slug"]: c["status"] for c in client.get(url + "/skills", **H("user_member")).json()}
    assert len(cards) == len(skills) and set(cards.values()) <= {"locked", "not_started"}
    locked = [s for s, st in cards.items() if st == "locked"][:3]
    for slug in locked:
        SkillUnlock.objects.create(dog_id=dog["id"], owner_id="user_member", skill_slug_id=slug, source="admin")
    StageProgress.objects.create(dog_id=dog["id"], owner_id="user_member", skill_slug_id=locked[1], stage=1, status="in_progress")
    SkillPass.objects.create(dog_id=dog["id"], skill_slug_id=locked[2])
    cards = {c["slug"]: c["status"] for c in client.get(url + "/skills", **H("user_member")).json()}
    assert [cards[s] for s in locked] == ["not_started", "in_progress", "passed"]
    PointsEntry.objects.create(source_key="a", dog_id=dog["id"], owner_id="user_member", points=50, reason="Stage 1")
    PointsEntry.objects.create(source_key="b", dog_id=dog["id"], owner_id="user_member", points=40, reason="Walk")
    ov = client.get(url + "/overview", **H("user_member")).json()
    first_rank = Milestone.objects.filter(kind="rank").exclude(threshold=None).order_by("threshold").first()
    assert ov["points"] == 90 and ov["activity"]["skills_passed"] == 1
    assert ov["rank"]["title"] == (first_rank.title if 90 >= first_rank.threshold else None)
    hist = client.get(url + "/points-history", **H("user_member")).json()
    assert [h["points"] for h in hist] == [40, 50] and hist[0]["reason"] == "Walk"
    RewardClaim.objects.create(dog_id=dog["id"], owner_id="user_member", milestone_key_id=first_rank.key, title="t",
                               reward="Digital Badge", status="fulfilled")
    rewards = {r["key"]: r for r in client.get(url + "/rewards", **H("user_member")).json()}
    assert rewards[first_rank.key]["claim_status"] == "fulfilled" and rewards[first_rank.key]["eligible"] is True
    Achievement.objects.create(user_id="user_member", dog_id=dog["id"], key="k", badge="b", title="Hill Hound")
    ach = client.get(url + "/achievements", **H("user_member")).json()
    assert ach[0]["title"] == "Hill Hound" and "user_id" not in ach[0]
    for part in PARTS:
        assert client.get(f"{url}/{part}", **H("user_other")).json() == {"detail": "Dog not found"}  # other member
        assert client.get(f"{url}/{part}", **H("user_admin")).status_code == 200  # admin sees every dog
        assert client.get(f"/api/dogs/x/{part}", **H("user_member")).status_code == 404
        assert client.get(f"{url}/{part}").status_code == 401


def test_skill_favourite(client):
    seed_all()
    signin(client, "user_member")
    slug = client.get("/api/skills", **H("user_member")).json()[0]["slug"]
    url = f"/api/skills/{slug}/favourite"
    J = "application/json"
    assert client.put(url, {"favourite": True}, content_type=J, **H("user_member")).status_code == 204
    assert client.put(url, {"favourite": True}, content_type=J, **H("user_member")).status_code == 204  # idempotent
    assert client.get("/api/me", **H("user_member")).status_code == 200
    from apps.data.models import UserFavouriteSkill
    assert list(UserFavouriteSkill.objects.filter(user_id="user_member").values_list("skill_slug_id", flat=True)) == [slug]
    assert client.put(url, {"favourite": False}, content_type=J, **H("user_member")).status_code == 204
    assert not UserFavouriteSkill.objects.filter(user_id="user_member").exists()
    assert client.put("/api/skills/nope/favourite", {"favourite": True}, content_type=J, **H("user_member")).json() == {"detail": "Skill not found"}
    assert client.put(url, {"favourite": "maybe"}, content_type=J, **H("user_member")).status_code == 422


def test_reward_admin(client):
    from apps.data.models import Notification
    seed_all()
    signin(client, "user_admin"), signin(client, "user_member")
    dog = new_dog(client, "user_member")
    c = RewardClaim.objects.create(dog_id=dog["id"], owner_id="user_member", milestone_key_id="trail-dog-starter",
                                   title="Trail Dog Starter", reward="Patch", physical=True, status="requested")
    J = "application/json"
    rows = client.get("/api/admin/reward-claims", **H("user_admin")).json()
    assert (rows[0]["dog_name"], rows[0]["owner_name"], rows[0]["status"]) == ("Bramble", "Ann", "requested")
    assert client.get("/api/admin/reward-claims", **H("user_member")).status_code == 403
    url = f"/api/admin/reward-claims/{c.id}"
    assert client.patch(url, {"status": "processing"}, content_type=J, **H("user_admin")).status_code == 204
    assert Notification.objects.count() == 0  # only dispatched/fulfilled notify
    assert client.patch(url, {"status": "dispatched", "note": " sent "}, content_type=J, **H("user_admin")).status_code == 204
    client.patch(url, {"status": "dispatched"}, content_type=J, **H("user_admin"))  # same status again: no second notice
    assert list(Notification.objects.values_list("text", flat=True)) == ["Your “Trail Dog Starter” reward is dispatched."]
    assert RewardClaim.objects.get(id=c.id).updated_at is not None
    r = client.put("/api/admin/milestones/trail-dog-starter", {"title": "Starter", "reward": "Badge"}, content_type=J, **H("user_admin"))
    assert (r.status_code, r.json()) == (400, {"detail": "Rank milestones need a points threshold"})
    assert client.put("/api/admin/milestones/trail-dog-starter", {"title": "Starter", "threshold": 80, "reward": "Badge"},
                      content_type=J, **H("user_admin")).status_code == 204
    assert Milestone.objects.get(key="trail-dog-starter").threshold == 80
