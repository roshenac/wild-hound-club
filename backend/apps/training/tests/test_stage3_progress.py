"""Stage 3: skill progression, Mastery approvals, the skill editor and manual unlocks (apps/training/stages.py)."""
import pytest

from apps.accounts.tests.test_stage2 import new_dog, signin
from apps.core.tests.test_stage1 import H, fakes  # noqa: F401
from apps.data.management.commands.seed import seed_all
from apps.data.models import Achievement, Notification, PointsEntry, Skill, SkillPass, SkillUnlock

J = "application/json"
SLUG = "loose-lead-legends"  # open to every dog
pytestmark = [pytest.mark.django_db, pytest.mark.usefixtures("fakes")]


def stage_url(dog, n, action, slug=SLUG):
    return f"/api/dogs/{dog['id']}/skills/{slug}/stages/{n}/{action}"


def tick_and_complete(client, dog, n, user="user_member"):
    size = len(client.get(f"/api/dogs/{dog['id']}/skills/{SLUG}/progress", **H(user)).json()["stages"][n - 1]["checklist"])
    assert client.put(stage_url(dog, n, "checks"), {"checked": list(range(size))}, content_type=J, **H(user)).status_code == 200
    if n == 4:
        return client.post(stage_url(dog, n, "submit-mastery"),
                           {"method": "video", "video_url": "https://video.example/watch/loose-lead"},
                           content_type=J, **H(user))
    return client.post(stage_url(dog, n, "complete"), **H(user))


def test_levels_points_and_undo(client):
    seed_all()
    signin(client, "user_member"), signin(client, "user_admin")
    dog = new_dog(client, "user_member")
    p = client.get(f"/api/dogs/{dog['id']}/skills/{SLUG}/progress", **H("user_member")).json()
    assert [s["status"] for s in p["stages"]] == ["available", "locked", "locked", "locked", "locked"]
    # out-of-range ticks are dropped; a level needs every tick before it completes
    r = client.put(stage_url(dog, 1, "checks"), {"checked": [0, 0, 99, -1]}, content_type=J, **H("user_member"))
    assert r.json()["stages"][0] == {**r.json()["stages"][0], "status": "in_progress", "checked": [0]}
    r = client.post(stage_url(dog, 1, "complete"), **H("user_member"))
    assert (r.status_code, r.json()) == (400, {"detail": "Tick every item on the checklist first"})
    assert client.post(stage_url(dog, 2, "complete"), **H("user_member")).json() == {"detail": "Complete the previous level first"}
    assert tick_and_complete(client, dog, 1).json()["stages"][1]["status"] == "available"
    assert PointsEntry.objects.filter(source_key=f"stage:{dog['id']}:{SLUG}:1").count() == 1
    assert client.post(stage_url(dog, 1, "complete"), **H("user_member")).json() == {"detail": "This level is already submitted"}
    tick_and_complete(client, dog, 2)
    assert client.post(stage_url(dog, 1, "undo"), **H("user_member")).json() == {"detail": "Undo the later level first"}
    assert client.post(stage_url(dog, 2, "undo"), **H("user_member")).json()["stages"][1]["status"] == "in_progress"
    assert not PointsEntry.objects.filter(source_key=f"stage:{dog['id']}:{SLUG}:2").exists()  # undo takes the points back
    tick_and_complete(client, dog, 2)
    assert PointsEntry.objects.filter(source_key=f"stage:{dog['id']}:{SLUG}:2").count() == 1  # and pays once again
    # typed level number: FastAPI's combined path + body errors, after the sign-in check
    r = client.put(stage_url(dog, "abc", "checks"), {}, content_type=J, **H("user_member"))
    assert [e["loc"] for e in r.json()["detail"]] == [["path", "n"], ["body", "checked"]]
    assert client.put(stage_url(dog, "abc", "checks"), {}, content_type=J).status_code == 401
    assert client.post(stage_url(dog, 9, "complete"), **H("user_member")).json() == {"detail": "Level not found"}
    # an admin cannot tick another member's dog (progression is the owner's own)
    assert client.post(stage_url(dog, 3, "complete"), **H("user_admin")).status_code == 404


def test_mastery_approval_stretch_and_unlocks(client):
    seed_all()
    signin(client, "user_member"), signin(client, "user_admin")
    dog = new_dog(client, "user_member")
    for n in (1, 2, 3):
        tick_and_complete(client, dog, n)
    assert tick_and_complete(client, dog, 4).json()["stages"][3]["status"] == "pending_approval"
    queue = client.get("/api/admin/approvals", **H("user_admin")).json()
    assert [(q["dog_name"], q["skill_slug"], q["owner_name"]) for q in queue] == [("Bramble", SLUG, "Ann")]
    url = f"/api/admin/approvals/{queue[0]['id']}"
    assert client.post(url, {"approve": False, "feedback": " more loose lead "}, content_type=J, **H("user_admin")).status_code == 204
    p = client.get(f"/api/dogs/{dog['id']}/skills/{SLUG}/progress", **H("user_member")).json()
    assert (p["stages"][3]["status"], p["stages"][3]["feedback"]) == ("in_progress", "more loose lead")
    assert client.post(url, {"approve": True}, content_type=J, **H("user_admin")).json() == {"detail": "Nothing waiting for approval"}
    resubmitted = tick_and_complete(client, dog, 4)
    assert resubmitted.json()["stages"][3]["submission_method"] == "video"
    assert resubmitted.json()["stages"][3]["video_url"] == "https://video.example/watch/loose-lead"
    r = client.post(url, {"approve": True}, content_type=J, **H("user_admin"))
    assert (r.status_code, r.content, r.has_header("Content-Type")) == (204, b"", False)
    assert SkillPass.objects.filter(dog_id=dog["id"], skill_slug_id=SLUG).exists()
    assert Achievement.objects.filter(key=f"skill-master:{dog['id']}:{SLUG}").exists()
    assert client.post(stage_url(dog, 4, "undo"), **H("user_member")).status_code == 409
    assert tick_and_complete(client, dog, 5).json()["passed"] is True
    assert Achievement.objects.filter(key=f"stretch:{dog['id']}:{SLUG}").exists()
    client.post(stage_url(dog, 5, "undo"), **H("user_member"))
    assert not Achievement.objects.filter(key=f"stretch:{dog['id']}:{SLUG}").exists()
    # manual unlocks: points once, a notice, and no repeat
    unlock = f"/api/admin/dogs/{dog['id']}/unlocks"
    assert client.post(unlock, {"skill_slug": SLUG}, content_type=J, **H("user_admin")).json() == {"detail": "This skill is already open to every dog"}
    r = client.post(unlock, {"skill_slug": "muzzle-training"}, content_type=J, **H("user_admin"))
    assert (r.status_code, r.json()) == (201, {"ok": True})
    assert client.post(unlock, {"skill_slug": "muzzle-training"}, content_type=J, **H("user_admin")).status_code == 409
    assert SkillUnlock.objects.filter(dog_id=dog["id"], skill_slug_id="muzzle-training", source="admin").exists()
    assert PointsEntry.objects.filter(source_key=f"unlock:{dog['id']}:muzzle-training").count() == 1
    assert Notification.objects.filter(user_id="user_member").count() == 3  # needs-work, passed, unlocked
    assert client.post(unlock, {"skill_slug": "nope"}, content_type=J, **H("user_admin")).json() == {"detail": "Skill not found"}
    assert client.get("/api/admin/approvals", **H("user_member")).status_code == 403


def test_skill_editor(client):
    seed_all()
    signin(client, "user_admin")
    before = Skill.objects.get(slug=SLUG)
    r = client.put(f"/api/admin/skills/{SLUG}", {"name": " Loose Lead ", "description": "Walk nicely",
                   "stages": [{"number": 2, "points": 7, "exercises": ["One", "Two"]}, {"number": 9, "points": 1}]},
                   content_type=J, **H("user_admin"))
    assert r.status_code == 200 and r.json()["name"] == "Loose Lead"
    after = Skill.objects.get(slug=SLUG)
    assert (after.stages[1]["points"], after.stages[1]["exercises"], after.stages[1]["title"]) == (7, ["One", "Two"], before.stages[1]["title"])
    assert after.stages[0] == before.stages[0] and len(after.stages) == len(before.stages)  # unknown level numbers ignored
    bad = client.put(f"/api/admin/skills/{SLUG}", {"name": "L", "description": "Walk", "stages": [{"number": 1, "points": 999}]},
                     content_type=J, **H("user_admin"))
    assert [e["loc"] for e in bad.json()["detail"]] == [["body", "name"], ["body", "stages", 0, "points"]]
