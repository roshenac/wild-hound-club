"""Stage 3: practice logs and their media (apps/training/logs.py)."""
import datetime as dt

import pytest

from apps.accounts.tests.test_stage2 import new_dog, signin
from apps.core.tests.test_stage1 import H, fakes  # noqa: F401
from apps.data.management.commands.seed import seed_all
from apps.data.models import File, PointsEntry, TrainingLog

pytestmark = [pytest.mark.django_db, pytest.mark.usefixtures("fakes")]
J = "application/json"
from apps.core.tests.photos import PNG, JPG, picture


def body(dog, **kw):
    return {"dog_id": dog["id"], "date": dt.date.today().isoformat(), "duration_min": 15, "outcome": "good", **kw}


def day_points(dog):
    return list(PointsEntry.objects.filter(dog_id=dog["id"], source_key__startswith="log:").values_list("source_key", "points"))


def test_logs_points_and_soft_delete(client):
    seed_all()
    signin(client, "user_member"), signin(client, "user_other")
    dog = new_dog(client, "user_member")
    r = client.post("/api/training-logs", body(dog, skill_slug="loose-lead-legends", stage=1, notes="calm"),
                    content_type=J, **H("user_member"))
    assert r.status_code == 201 and (r.json()["owner_name"], r.json()["dog_name"], r.json()["media"]) == ("Ann", "Bramble", [])
    first = r.json()
    client.post("/api/training-logs", body(dog), content_type=J, **H("user_member"))
    today = dt.date.today().isoformat()
    assert day_points(dog) == [(f"log:{dog['id']}:{today}", 2)]  # once per dog per day
    # editing the date moves the day's award (the other session keeps today's)
    yday = (dt.date.today() - dt.timedelta(days=1)).isoformat()
    r = client.put(f"/api/training-logs/{first['id']}", body(dog, date=yday), content_type=J, **H("user_member"))
    assert r.status_code == 200 and r.json()["date"] == yday and r.json()["skill_slug"] is None
    assert sorted(day_points(dog)) == sorted([(f"log:{dog['id']}:{today}", 2), (f"log:{dog['id']}:{yday}", 2)])
    # listing: own only, newest first, filters
    assert [x["date"] for x in client.get("/api/training-logs", **H("user_member")).json()] == [today, yday]
    assert len(client.get(f"/api/training-logs?from={today}", **H("user_member")).json()) == 1
    assert client.get("/api/training-logs?dog_id=x", **H("user_member")).json() == []
    assert client.get("/api/training-logs", **H("user_other")).json() == []
    bad = client.get("/api/training-logs?from=soon", **H("user_member"))
    assert (bad.status_code, bad.json()["detail"][0]["loc"]) == (422, ["query", "from"])
    # delete is soft and takes back the day's award only when no session is left that day
    assert client.delete(f"/api/training-logs/{first['id']}", **H("user_other")).json() == {"detail": "Session not found"}
    r = client.delete(f"/api/training-logs/{first['id']}", **H("user_member"))
    assert (r.status_code, r.has_header("Content-Type")) == (204, False)
    assert TrainingLog.objects.get(id=first["id"]).is_deleted is True
    assert day_points(dog) == [(f"log:{dog['id']}:{today}", 2)]
    ids = [x["id"] for x in client.get("/api/training-logs", **H("user_member")).json()]
    assert client.post("/api/training-logs/bulk-delete", {"ids": ids + ["x"]}, content_type=J, **H("user_member")).status_code == 204
    assert day_points(dog) == [] and client.get("/api/training-logs", **H("user_member")).json() == []


def test_log_validation(client):
    seed_all()
    signin(client, "user_member"), signin(client, "user_other")
    dog = new_dog(client, "user_member")
    post = lambda b, who="user_member": client.post("/api/training-logs", b, content_type=J, **H(who))  # noqa: E731
    assert post(body(dog, stage=2)).json() == {"detail": "Choose a skill for this level"}
    assert post(body(dog, skill_slug="nope")).json() == {"detail": "Skill not found"}
    assert post(body(dog), "user_other").json() == {"detail": "Dog not found"}
    future = post(body(dog, date=(dt.date.today() + dt.timedelta(days=1)).isoformat())).json()["detail"][0]
    assert (future["loc"], future["msg"]) == (["body", "date"], "Value error, Session date cannot be in the future")
    assert post(body(dog, duration_min=0, outcome="meh")).status_code == 422


def test_log_media(client):
    seed_all()
    signin(client, "user_member"), signin(client, "user_other"), signin(client, "user_admin")
    dog = new_dog(client, "user_member")
    log = client.post("/api/training-logs", body(dog), content_type=J, **H("user_member")).json()
    url = f"/api/training-logs/{log['id']}/media"
    from django.core.files.uploadedfile import SimpleUploadedFile
    up = lambda name, data=PNG: client.post(url, {"file": SimpleUploadedFile(name, data)}, **H("user_member"))  # noqa: E731
    assert up("walk.gif", b"GIF89a").status_code == 415
    assert up("wrong.jpg", PNG).status_code == 415
    r = up("walk.PNG")
    assert r.status_code == 200 and r.json()["media"][0]["content_type"] == "image/png"
    fid = r.json()["media"][0]["id"]
    got = client.get(f"{url}/{fid}", **H("user_member"))
    assert (got.status_code, got.content, got["Content-Type"], got["Cache-Control"]) == (200, PNG, "image/png", "private, no-store")
    assert client.get(f"{url}/{fid}", **H("user_admin")).status_code == 200
    assert client.get(f"{url}/{fid}", **H("user_other")).json() == {"detail": "Log not found"}
    assert client.get(f"{url}/x", **H("user_member")).json() == {"detail": "File not found"}
    for i in range(5):
        assert up(f"p{i}.jpg", JPG).status_code == 200
    assert up("seventh.mp4").json() == {"detail": "Up to 6 photos or videos per log"}
    assert File.objects.filter(log_id=log["id"]).count() == 6
    assert client.post(url, {}, **H("user_member")).json()["detail"][0]["loc"] == ["body", "file"]
