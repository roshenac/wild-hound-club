"""Stage 4: Training Pods for members (apps/community/pods.py)."""
import datetime as dt

import pytest

from apps.accounts.tests.test_stage2 import new_dog, signin
from apps.core.tests.test_stage1 import H, fakes  # noqa: F401
from apps.data.management.commands.seed import seed_all
from apps.data.models import Achievement, Notification, Pod, PodMember, PointsEntry, SkillUnlock, User

pytestmark = [pytest.mark.django_db, pytest.mark.usefixtures("fakes")]
J = "application/json"


def active_member_signin(client, *user_ids):
    """Sign in test users and give them the membership required by pod features."""
    for user_id in user_ids:
        signin(client, user_id)
    User.objects.filter(user_id__in=user_ids, role="member").update(membership_status="active")


def pod(start=None, weeks=1, skill="loose-lead-legends", capacity=3, **kw):
    return Pod.objects.create(name="Test pod", objective="Walk nicely together", category="Recall", skill_slug_id=skill,
                              start_date=start or dt.date.today(), duration_weeks=weeks, capacity=capacity,
                              weekly_target_sessions=3, **kw)


def test_join_rules_privacy_and_leave(client):
    seed_all()
    active_member_signin(client, "user_member", "user_other", "user_admin")
    dog, other = new_dog(client, "user_member"), new_dog(client, "user_other")
    p = pod(start=dt.date.today() + dt.timedelta(days=3))
    url = f"/api/pods/{p.id}"
    # Active memberships unlock skills for new dogs, so revoke one explicitly to test
    # the pod's per-skill eligibility rule.
    SkillUnlock.objects.filter(dog_id=dog["id"], skill_slug_id="muzzle-training").delete()
    locked = pod(skill="muzzle-training")
    assert client.post(f"/api/pods/{locked.id}/join", {"dog_id": dog["id"]}, content_type=J,
                       **H("user_member")).status_code == 403
    r = client.post(url + "/join", {"dog_id": dog["id"]}, content_type=J, **H("user_member"))
    assert r.status_code == 200 and (r.json()["status"], r.json()["is_member"], r.json()["current_week"]) == ("open", True, 0)
    assert client.post(url + "/join", {"dog_id": dog["id"]}, content_type=J, **H("user_member")).json() == {"detail": "Already in this pod"}
    busy = pod(start=dt.date.today() + dt.timedelta(days=3))
    assert client.post(f"/api/pods/{busy.id}/join", {"dog_id": dog["id"]}, content_type=J, **H("user_member")).json() == {
        "detail": "This dog is already in an active pod. Finish that challenge first."}
    # Only active members, including admins, can access pods. Sharing off hides progress from other members,
    # while an active admin can still review it.
    assert client.get(url, **H("user_other")).json() == {"detail": "Pod not found"}
    client.post(url + "/join", {"dog_id": other["id"]}, content_type=J, **H("user_other"))
    client.patch(url + "/me", {"share_progress": False}, content_type=J, **H("user_member"))
    seen = {x["user_id"]: x for x in client.get(url, **H("user_other")).json()["members"]}
    assert seen["user_member"]["progress_visible"] is False and seen["user_member"]["checkins_done"] is None
    assert client.get(url, **H("user_admin")).status_code == 403  # admin with no membership cannot access pods
    User.objects.filter(user_id="user_admin").update(membership_status="active")
    assert {x["user_id"]: x for x in client.get(url, **H("user_admin")).json()["members"]}["user_member"]["progress_visible"] is True
    r = client.post(url + "/leave", **H("user_member"))
    assert (r.status_code, r.has_header("Content-Type")) == (204, False)
    assert client.post(url + "/leave", **H("user_member")).json() == {"detail": "You are not in this pod"}
    assert PodMember.objects.get(pod_id=p.id, user_id="user_member").status == "left"
    # a full pod, and a pod past week 1, take no one new
    full = pod(capacity=3)
    for n in range(3):
        PodMember.objects.create(pod_id=full.id, user_id="user_admin" if n == 0 else ("user_other" if n == 1 else "user_member"),
                                 dog_id=other["id"], status="active")
    assert client.post(f"/api/pods/{full.id}/join", {"dog_id": dog["id"]}, content_type=J, **H("user_member")).json() == {
        "detail": "Already in this pod"}
    late = pod(start=dt.date.today() - dt.timedelta(days=8), weeks=3)
    assert client.post(f"/api/pods/{late.id}/join", {"dog_id": dog["id"]}, content_type=J, **H("user_member")).json() == {
        "detail": "This pod is no longer taking new members"}


def test_checkin_graduation_sessions_and_certificate(client):
    seed_all()
    active_member_signin(client, "user_member")
    dog = new_dog(client, "user_member")
    p = pod()
    url = f"/api/pods/{p.id}"
    client.post(url + "/join", {"dog_id": dog["id"]}, content_type=J, **H("user_member"))
    assert client.get(url + "/certificate", **H("user_member")).status_code == 403
    today = dt.date.today().isoformat()
    r = client.post(url + "/sessions", {"date": today, "duration_min": 20, "outcome": "good"}, content_type=J, **H("user_member"))
    assert r.status_code == 201 and (r.json()["pod_id"], r.json()["skill_slug"]) == (str(p.id), "loose-lead-legends")
    assert PointsEntry.objects.filter(source_key=f"log:{dog['id']}:{today}").count() == 1
    assert len(client.get(url + "/sessions", **H("user_member")).json()) == 1
    r = client.post(url + "/checkins", {"sessions_done": 3, "confidence": 4}, content_type=J, **H("user_member"))
    assert r.status_code == 201 and r.json()["week"] == 1
    assert client.post(url + "/checkins", {"sessions_done": 3, "confidence": 4}, content_type=J, **H("user_member")).json() == {
        "detail": "You've already checked in for week 1"}
    assert PodMember.objects.get(pod_id=p.id, user_id="user_member").completed_at is not None
    assert Achievement.objects.filter(key=f"pod-graduate:{p.id}:{dog['id']}").count() == 1
    assert Notification.objects.filter(user_id="user_member", text__startswith="Challenge complete!").count() == 1
    detail = client.get(url, **H("user_member")).json()
    assert (detail["my_completed"], detail["current_week_checked_in"], detail["participation_pct"]) == (True, True, 100)
    cert = client.get(url + "/certificate", **H("user_member"))
    assert (cert.status_code, cert["Content-Type"], cert.content[:5]) == (200, "application/pdf", b"%PDF-")
    assert cert["Content-Disposition"] == 'attachment; filename="wild-hound-certificate-Bramble.pdf"'


def test_pod_chat_media_report_and_bell(client):
    from django.core.files.uploadedfile import SimpleUploadedFile
    from apps.data.models import Notification as N, Report
    seed_all()
    active_member_signin(client, "user_member", "user_other", "user_admin")
    dog = new_dog(client, "user_member")
    p = pod()
    url = f"/api/pods/{p.id}"
    client.post(url + "/join", {"dog_id": dog["id"]}, content_type=J, **H("user_member"))
    r = client.post(url + "/messages", {"text": "  Hello  "}, content_type=J, **H("user_member"))
    assert r.status_code == 201 and (r.json()["text"], r.json()["author_name"], r.json()["is_me"]) == ("Hello", "Ann", True)
    assert client.post(url + "/messages", {"text": "hi"}, content_type=J, **H("user_admin")).json() == {"detail": "Pod not found"}
    assert client.get(url + "/messages", **H("user_other")).status_code == 404
    from apps.core.tests.photos import PNG as png
    assert client.post(url + "/messages/media", {"file": SimpleUploadedFile("a.gif", b"GIF89a")}, **H("user_member")).status_code == 415
    r = client.post(url + "/messages/media", {"file": SimpleUploadedFile("walk.png", png), "text": " look "}, **H("user_member"))
    assert r.status_code == 201 and (r.json()["text"], r.json()["media_type"]) == ("look", "image/png")
    got = client.get(f"{url}/media/{r.json()['media_id']}", **H("user_admin"))
    assert (got.status_code, got.content, got["Cache-Control"]) == (200, png, "private, no-store")
    assert [x["text"] for x in client.get(url + "/messages", **H("user_member")).json()] == ["Hello", "look"]
    first = client.get(url + "/messages", **H("user_member")).json()[0]["id"]
    assert client.post(f"{url}/messages/{first}/report", {"reason": " rude "}, content_type=J, **H("user_member")).json() == {"ok": True}
    assert Report.objects.get(target_id=first).pod_id == str(p.id)
    N.objects.create(user_id="user_member", text="One"), N.objects.create(user_id="user_member", text="Two")
    assert [n["read"] for n in client.get("/api/notifications", **H("user_member")).json()] == [False, False]
    assert client.post("/api/notifications/read-all", **H("user_member")).status_code == 204
    assert {n["read"] for n in client.get("/api/notifications", **H("user_member")).json()} == {True}
    report_url = f"{url}/messages/{r.json()['id']}/report"
    assert client.post(report_url, {"reason": "   "}, content_type=J, **H("user_member")).status_code == 422
    for _ in range(2):
        assert client.post(report_url, {"reason": "photo concern"}, content_type=J, **H("user_member")).status_code == 201
    rep = Report.objects.get(target_id=r.json()["id"])
    review = f"/api/admin/reports/{rep.id}"
    assert client.get(review + "/media/0", **H("user_member")).status_code == 403
    preview = client.get(review + "/media/0", **H("user_admin"))
    assert preview.content == png and preview["Cache-Control"] == "private, no-store"
    assert client.post(review + "/resolve", {"action": "remove_message"}, content_type=J, **H("user_admin")).status_code == 204
    assert client.post(review + "/resolve", {"action": "dismiss"}, content_type=J, **H("user_admin")).status_code == 409
    assert client.get(review + "/media/0", **H("user_admin")).status_code == 404
    assert client.get(f"{url}/media/{r.json()['media_id']}", **H("user_member")).status_code == 404
    assert N.objects.filter(user_id="user_member", text__contains="removed the message").count() == 1
    from apps.data.models import AccountAccess
    assert AccountAccess.objects.filter(event="moderation.remove_message.post", target=str(rep.id), status=204).exists()



def test_pod_admin_and_moderation(client):
    from apps.data.models import Notification as N, PodMessage
    seed_all()
    active_member_signin(client, "user_member", "user_admin")
    dog = new_dog(client, "user_member")
    spec = {"name": "TEST admin pod", "objective": "Walk nicely together", "category": "Recall",
            "start_date": dt.date.today().isoformat(), "duration_weeks": 2, "capacity": 3}
    r = client.post("/api/admin/pods", spec, content_type=J, **H("user_admin"))
    assert r.status_code == 201 and (r.json()["status"], r.json()["weekly_target_sessions"]) == ("active", 3)
    pid = r.json()["id"]
    assert client.post("/api/admin/pods", spec, content_type=J, **H("user_member")).status_code == 403
    assert client.post(f"/api/admin/pods/{pid}/members", {"user_id": "user_member", "dog_id": dog["id"]},
                       content_type=J, **H("user_admin")).json() == {"ok": True}
    assert N.objects.filter(user_id="user_member", text__startswith="You've been added").count() == 1
    msg = client.post(f"/api/pods/{pid}/messages", {"text": "rude"}, content_type=J, **H("user_member")).json()
    client.post(f"/api/pods/{pid}/messages/{msg['id']}/report", {"reason": "not nice"}, content_type=J, **H("user_member"))
    rep = client.get("/api/admin/reports", **H("user_admin")).json()[0]
    assert (rep["pod_name"], rep["message_text"], rep["message_author"], rep["status"]) == ("TEST admin pod", "rude", "Ann", "open")
    assert client.post(f"/api/admin/reports/{rep['id']}/resolve", {"action": "remove_message"}, content_type=J,
                       **H("user_admin")).status_code == 204
    assert PodMessage.objects.get(id=msg["id"]).is_deleted is True
    assert client.get("/api/admin/reports", **H("user_admin")).json()[0]["status"] == "removed"
    assert client.delete(f"/api/admin/pods/{pid}", **H("user_admin")).json() == {
        "detail": "This pod is running — cancel it first, then delete it"}
    assert client.post(f"/api/admin/pods/{pid}/cancel", **H("user_admin")).status_code == 204
    assert client.delete(f"/api/admin/pods/{pid}", **H("user_admin")).status_code == 204
    assert PodMember.objects.get(pod_id=pid, user_id="user_member").status == "removed"
    assert Pod.objects.get(id=pid).is_deleted is True
