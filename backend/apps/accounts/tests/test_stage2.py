"""Stage 2: My Account, dogs and photos, deletion/restore/purge, data export, admin members and roles."""
import datetime as dt
from pathlib import Path

import pytest
from django.apps import apps as django_apps
from django.utils import timezone

from apps.accounts import purge
from apps.core.tests.test_stage1 import H, fakes  # noqa: F401
from apps.data.management.commands.seed import seed_all
from apps.data.models import (DeletionLog, Dog, File, MedicalCard, Notification, Pack, PackMessage, PackMessagePhoto,
                              PaymentTransaction, PointsEntry, Pod, PodMember, ShopOrder, SkillUnlock, TrainingLog,
                              User)

pytestmark = [pytest.mark.django_db, pytest.mark.usefixtures("fakes")]
from apps.core.tests.photos import PNG, JPG, picture
J = "application/json"


def signin(client, who: str) -> dict:
    assert client.get("/api/me", **H(who)).status_code == 200  # first sign-in creates the member
    return H(who)


def new_dog(client, who: str, name: str = "Bramble") -> dict:
    r = client.post("/api/dogs", {"name": f"  {name} ", "breed": "Collie"}, content_type=J, **H(who))
    assert r.status_code == 201, r.content
    return r.json()


def stored(path: str) -> bool:
    import os
    return (Path(os.environ["STORAGE_LOCAL_DIR"]) / path).exists()


def upload(client, url: str, who: str, data: bytes = PNG, name: str = "photo"):
    from django.core.files.uploadedfile import SimpleUploadedFile
    return client.post(url, {"file": SimpleUploadedFile(name, data, content_type="application/octet-stream")}, **H(who))


def test_profile_read_and_update(client):
    signin(client, "user_member")
    me = client.get("/api/me", **H("user_member")).json()
    assert (me["role"], me["has_photo"], me["deletion_scheduled_for"]) == ("member", False, None)
    assert "photo_path" not in me  # storage paths are never sent
    r = client.patch("/api/me", {"first_name": "  Jo ", "phone": "07700 900000"}, content_type=J, **H("user_member"))
    assert (r.json()["first_name"], r.json()["last_name"], r.json()["phone"]) == ("Jo", "", "07700 900000")
    assert User.objects.get(user_id="user_member").first_name == "Jo"
    r = client.patch("/api/me", {"first_name": "x" * 61}, content_type=J, **H("user_member"))
    assert r.status_code == 422 and r.json()["detail"][0]["loc"] == ["body", "first_name"]
    assert client.get("/api/me").status_code == 401


def test_dogs_crud_limit_and_validation(client):
    signin(client, "user_member")
    dog = new_dog(client, "user_member")
    assert (dog["name"], dog["breed"], dog["has_photo"], dog["owner_id"]) == ("Bramble", "Collie", False, "user_member")
    future = (dt.date.today() + dt.timedelta(days=2)).isoformat()
    r = client.post("/api/dogs", {"name": "Pip", "date_of_birth": future}, content_type=J, **H("user_member"))
    assert r.status_code == 422 and "future" in r.json()["detail"][0]["msg"]
    assert client.post("/api/dogs", {"name": ""}, content_type=J, **H("user_member")).status_code == 422
    assert client.post("/api/dogs", {"name": "   "}, content_type=J, **H("user_member")).status_code == 422  # fixed
    r = client.put(f"/api/dogs/{dog['id']}", {"name": "Bramble II", "date_of_birth": "2021-05-01"}, content_type=J,
                   **H("user_member"))
    assert (r.json()["name"], r.json()["date_of_birth"], r.json()["breed"]) == ("Bramble II", "2021-05-01", "")
    for i in range(9):
        new_dog(client, "user_member", f"Dog {i}")
    r = client.post("/api/dogs", {"name": "Eleven"}, content_type=J, **H("user_member"))
    assert (r.status_code, r.json()) == (400, {"detail": "You can add up to 10 dogs"})
    assert len(client.get("/api/dogs", **H("user_member")).json()) == 10
    assert client.put("/api/dogs/not-a-uuid", {"name": "x"}, content_type=J, **H("user_member")).status_code == 404
    assert client.delete(f"/api/dogs/{dog['id']}", **H("user_member")).status_code == 204
    assert client.delete(f"/api/dogs/{dog['id']}", **H("user_member")).json() == {"detail": "Dog not found"}


def test_member_vs_admin_dog_permissions(client):
    signin(client, "user_admin"), signin(client, "user_member"), signin(client, "user_other")
    dog = new_dog(client, "user_member")
    upload(client, f"/api/dogs/{dog['id']}/photo", "user_member")
    url = f"/api/dogs/{dog['id']}"
    # another member: the dog does not exist for them
    assert client.put(url, {"name": "Mine"}, content_type=J, **H("user_other")).status_code == 404
    assert client.delete(url, **H("user_other")).status_code == 404
    assert client.get(url + "/photo", **H("user_other")).status_code == 404
    assert upload(client, url + "/photo", "user_other").status_code == 404
    assert client.get("/api/dogs", **H("user_other")).json() == []
    # an admin may view and correct any dog, but only the owner deletes it or changes its photo
    assert client.get(url + "/photo", **H("user_admin")).status_code == 200
    assert client.put(url, {"name": "Fixed"}, content_type=J, **H("user_admin")).json()["name"] == "Fixed"
    assert client.delete(url, **H("user_admin")).status_code == 404
    assert upload(client, url + "/photo", "user_admin").status_code == 404
    # pod co-members may see the dog's photo, nothing else
    pod = Pod.objects.create(name="P", category="c", start_date=dt.date.today(), duration_weeks=4, capacity=6,
                             weekly_target_sessions=3)
    other_dog = new_dog(client, "user_other", "Rex")
    PodMember.objects.create(pod=pod, user_id="user_member", dog_id=dog["id"])
    PodMember.objects.create(pod=pod, user_id="user_other", dog_id=other_dog["id"])
    assert client.get(url + "/photo", **H("user_other")).status_code == 200
    assert client.put(url, {"name": "Mine"}, content_type=J, **H("user_other")).status_code == 404


def test_dog_photo_upload_download_and_replacement_erased(client):
    signin(client, "user_member")
    dog = new_dog(client, "user_member")
    url = f"/api/dogs/{dog['id']}/photo"
    assert client.get(url, **H("user_member")).json() == {"detail": "No photo"}
    r = upload(client, url, "user_member", PNG, "IMG_0001")  # phones often send no extension
    assert (r.status_code, r.json()["has_photo"]) == (200, True)
    first = Dog.objects.get(id=dog["id"]).photo_path
    assert first.startswith("wild-hound-club/dogs/user_member/") and first.endswith(".png") and stored(first)
    g = client.get(url, **H("user_member"))
    assert (g.content, g["Content-Type"], g["Cache-Control"]) == (PNG, "image/png", "private, no-cache")
    assert upload(client, url, "user_member", picture("HEIF")).status_code == 200  # HEIC from iPhones is accepted
    second = Dog.objects.get(id=dog["id"]).photo_path
    assert second.endswith(".jpg") and stored(second) and not stored(first)  # the replaced photo is erased
    old = File.objects.get(storage_path=first)
    assert (old.is_deleted, old.purged) == (True, True)
    assert File.objects.filter(dog_id=dog["id"], is_deleted=False).count() == 1
    r = upload(client, url, "user_member", b"not an image at all")
    assert (r.status_code, r.json()) == (415, {"detail": "Please upload a JPG, PNG, WEBP or HEIC photo"})
    r = upload(client, url, "user_member", JPG + b"0" * (15 * 1024 * 1024))
    assert (r.status_code, r.json()) == (413, {"detail": "Photo is too large (max 15 MB)"})
    r = client.post(url, {}, **H("user_member"))
    assert r.status_code == 422 and r.json()["detail"][0]["loc"] == ["body", "file"]
    assert client.delete(f"/api/dogs/{dog['id']}", **H("user_member")).status_code == 204
    assert not stored(second)  # deleting the dog erases its photos
    assert File.objects.filter(storage_path=second, purged=True).count() == 1


def test_profile_photo_replace_and_remove_erase(client, monkeypatch):
    signin(client, "user_member")
    assert upload(client, "/api/me/photo", "user_member", JPG).json()["has_photo"] is True
    first = User.objects.get(user_id="user_member").photo_path
    assert first.startswith("wild-hound-club/users/user_member/") and stored(first)
    assert client.get("/api/me/photo", **H("user_member")).content == JPG
    upload(client, "/api/me/photo", "user_member", PNG)
    second = User.objects.get(user_id="user_member").photo_path
    assert stored(second) and not stored(first)
    assert client.delete("/api/me/photo", **H("user_member")).json()["has_photo"] is False
    assert not stored(second) and client.get("/api/me/photo", **H("user_member")).status_code == 404
    # storage down: the member gets a clear message and nothing changes
    monkeypatch.setattr("apps.accounts.members.put_object", lambda *a: (_ for _ in ()).throw(OSError("down")))
    r = upload(client, "/api/me/photo", "user_member", PNG)
    assert (r.status_code, r.json()) == (502, {"detail": "Photo upload failed — please try again shortly"})
    assert User.objects.get(user_id="user_member").photo_path is None


def test_deletion_request_lockout_export_and_restore(client):
    signin(client, "user_admin"), signin(client, "user_member")
    dog = new_dog(client, "user_member")
    pod = Pod.objects.create(name="P", category="c", start_date=dt.date.today(), duration_weeks=4, capacity=6,
                             weekly_target_sessions=3)
    PodMember.objects.create(pod=pod, user_id="user_member", dog_id=dog["id"])
    for body in ("", "{}", '{"confirm": false}'):
        assert client.post("/api/me/delete-request", body, content_type=J, **H("user_member")).status_code == 422
    r = client.post("/api/me/delete-request", {"confirm": True}, content_type=J, **H("user_member"))
    me = r.json()
    when = dt.datetime.fromisoformat(me["deletion_scheduled_for"].replace("Z", "+00:00"))
    assert r.status_code == 200 and abs((when - timezone.now()).days - 30) <= 1
    pm = PodMember.objects.get(user_id="user_member")
    assert (pm.status, pm.left_reason) == ("left", "account_deletion")
    # hidden: everything is refused except My Account, restore and the data export
    blocked = {"detail": "This account is scheduled for deletion. Restore it from My Account to continue."}
    assert client.get("/api/dogs", **H("user_member")).json() == blocked
    assert client.patch("/api/me", {}, content_type=J, **H("user_member")).status_code == 403
    assert client.get("/api/me", **H("user_member")).status_code == 200
    assert client.get("/api/me/export", **H("user_member")).json()["dogs"][0]["id"] == dog["id"]
    assert client.post("/api/me/restore", **H("user_member")).json()["deletion_scheduled_for"] is None
    assert client.get("/api/dogs", **H("user_member")).status_code == 200
    r = client.post("/api/me/restore", **H("user_member"))
    assert (r.status_code, r.json()) == (409, {"detail": "This account isn't scheduled for deletion"})
    assert Dog.objects.filter(id=dog["id"]).exists()  # nothing was removed during the grace period


def test_only_admin_cannot_request_deletion(client):
    signin(client, "user_admin")
    r = client.post("/api/me/delete-request", {"confirm": True}, content_type=J, **H("user_admin"))
    assert r.status_code == 409 and "only admin" in r.json()["detail"]


def test_export_contains_only_this_members_data(client):
    signin(client, "user_member"), signin(client, "user_other")
    dog = new_dog(client, "user_member")
    new_dog(client, "user_other", "Rex")
    PaymentTransaction.objects.create(session_id="cs_1", kind="membership", user_id="user_member",
                                      meta={"lines": [{"name": "Membership"}]}, fulfil_error_message="internal")
    ShopOrder.objects.create(session_id="cs_2", user_id="user_member", subtotal_pence=2500, delivery_pence=395,
                             total_pence=2895)
    Notification.objects.create(user_id="user_member", text="Hello")
    data = client.get("/api/me/export", **H("user_member")).json()
    assert set(data) >= {"profile", "dogs", "training_logs", "payments", "shop_orders", "pod_memberships",
                         "medical_cards", "notifications", "adventure_favourites", "pack_messages"}
    assert [d["id"] for d in data["dogs"]] == [dog["id"]]
    assert data["payments"][0]["lines"] == [{"name": "Membership"}]
    assert not any(k.startswith("fulfil_") for k in data["payments"][0])
    assert data["shop_orders"][0]["total_gbp"] == 28.95 and data["notifications"][0]["text"] == "Hello"
    assert "user_other" not in str(data)


def _references(uid: str, dog_ids: list) -> dict:
    """Every row in any table that still points at this member or one of their dogs."""
    left = {}
    for model in django_apps.get_app_config("data").get_models():
        for f in model._meta.concrete_fields:
            target = getattr(f, "related_model", None)
            if target is User and model.objects.filter(**{f.attname: uid}).exists():
                left[f"{model._meta.db_table}.{f.column}"] = "member"
            if target is Dog and dog_ids and model.objects.filter(**{f"{f.attname}__in": dog_ids}).exists():
                left[f"{model._meta.db_table}.{f.column}"] = "dog"
    return left


def _member_with_everything(client) -> tuple[str, list, list]:
    """A member with dogs, photos, logs with media, pod and pack activity, a payment and a shop order."""
    seed_all()
    signin(client, "user_admin"), signin(client, "user_member"), signin(client, "user_other")
    dog = new_dog(client, "user_member")
    upload(client, f"/api/dogs/{dog['id']}/photo", "user_member")
    upload(client, "/api/me/photo", "user_member", JPG)
    log = TrainingLog.objects.create(owner_id="user_member", dog_id=dog["id"], date=dt.date.today(), duration_min=10,
                                     outcome="good")
    from apps.core.storage import put_object
    media = put_object("wild-hound-club/logs/user_member/clip.png", PNG, "image/png")["path"]
    File.objects.create(owner_id="user_member", log_id=log.id, storage_path=media, content_type="image/png", size=1)
    pod = Pod.objects.create(name="P", category="c", start_date=dt.date.today(), duration_weeks=4, capacity=6,
                             weekly_target_sessions=3)
    PodMember.objects.create(pod=pod, user_id="user_member", dog_id=dog["id"])
    pack = Pack.objects.create(name="CA Pack", month="2026-01")
    msg = PackMessage.objects.create(pack=pack, user_id="user_member", text="hi")
    pack_photo = put_object("wild-hound-club/packs/x/photo.png", PNG, "image/png")["path"]
    PackMessagePhoto.objects.create(message=msg, path=pack_photo, content_type="image/png")
    MedicalCard.objects.create(dog_id=dog["id"], user_id="user_member")
    Notification.objects.create(user_id="user_member", text="Hello")
    SkillUnlock.objects.create(dog_id=dog["id"], owner_id="user_member",
                               skill_slug_id=client.get("/api/skills", **H("user_member")).json()[0]["slug"])
    PointsEntry.objects.create(source_key="k1", dog_id=dog["id"], owner_id="user_member", points=5)
    PaymentTransaction.objects.create(session_id="cs_1", kind="membership", user_id="user_member", payment_status="expired")
    ShopOrder.objects.create(session_id="cs_2", user_id="user_member", subtotal_pence=1, delivery_pence=0,
                             total_pence=1)
    u = User.objects.get(user_id="user_member")
    paths = [Dog.objects.get(id=dog["id"]).photo_path, u.photo_path, media, pack_photo]
    assert all(stored(p) for p in paths)
    client.post("/api/me/delete-request", {"confirm": True}, content_type=J, **H("user_member"))
    return "user_member", [dog["id"]], paths


def test_purge_removes_all_personal_data_and_keeps_financial_records(client, monkeypatch):
    uid, dog_ids, paths = _member_with_everything(client)
    assert purge.purge_due()["removed"] == 0  # grace period not over: nothing happens
    assert User.objects.filter(user_id=uid).exists()
    later = timezone.now() + dt.timedelta(days=31)
    assert purge.purge_due(later)["removed"] == 1
    assert not User.objects.filter(user_id=uid).exists()
    assert _references(uid, dog_ids) == {}  # no row anywhere still points at the member or their dogs
    assert not any(stored(p) for p in paths)  # every stored file erased
    assert File.objects.filter(storage_path__in=paths).count() == 0  # and no file metadata kept
    assert PaymentTransaction.objects.get(session_id="cs_1").user_id is None  # financial records kept, detached
    assert ShopOrder.objects.get(session_id="cs_2").user_id is None
    assert DeletionLog.objects.get().dogs == 1
    assert User.objects.filter(user_id="user_other").exists() and Dog.objects.filter(owner_id="user_other").count() == 0
    assert purge.purge_due(later)["removed"] == 0  # running again is harmless


def test_purge_waits_when_storage_cannot_be_erased_and_skips_restored(client, monkeypatch):
    uid, dog_ids, paths = _member_with_everything(client)
    later = timezone.now() + dt.timedelta(days=31)
    real = purge.remove_objects
    monkeypatch.setattr(purge, "remove_objects", lambda p: list(p)[:1])  # storage refuses one erase
    assert purge.purge_due(later)["removed"] == 0
    assert User.objects.filter(user_id=uid).exists() and Dog.objects.filter(id__in=dog_ids).exists()
    monkeypatch.setattr(purge, "remove_objects", real)
    client.post("/api/me/restore", **H(uid))  # restored before the next run
    assert purge.purge_due(later)["removed"] == 0 and User.objects.filter(user_id=uid).exists()
    assert all(stored(p) for p in paths)


def test_new_dog_of_paying_member_gets_membership_unlocks(client):
    seed_all()
    signin(client, "user_member")
    User.objects.filter(user_id="user_member").update(membership_status="active")
    dog = new_dog(client, "user_member")
    assert SkillUnlock.objects.filter(dog_id=dog["id"], source="membership").count() >= 1
    assert PointsEntry.objects.filter(source_key=f"membership:{dog['id']}").count() == 1


def test_admin_members_and_roles(client):
    signin(client, "user_admin"), signin(client, "user_member")
    new_dog(client, "user_member")
    assert client.get("/api/admin/members", **H("user_member")).json() == {"detail": "Not allowed"}
    data = client.get("/api/admin/members", **H("user_admin")).json()
    assert data["roles"] == ["admin", "member"]
    rows = {r["user_id"]: r for r in data["members"]}
    assert (rows["user_member"]["dog_count"], rows["user_admin"]["role"]) == (1, "admin")
    assert len(client.get("/api/admin/members/user_member/dogs", **H("user_admin")).json()) == 1
    url = "/api/admin/members/{}/role"
    assert client.patch(url.format("user_member"), {"role": "owner"}, content_type=J, **H("user_admin")).status_code == 403
    assert client.patch(url.format("nobody"), {"role": "member"}, content_type=J, **H("user_admin")).status_code == 404
    assert client.patch(url.format("user_admin"), {"role": "member"}, content_type=J, **H("user_member")).status_code == 403
    r = client.patch(url.format("user_admin"), {"role": "member"}, content_type=J, **H("user_admin"))
    assert (r.status_code, r.json()) == (409, {"detail": "Keep at least one admin"})
    r = client.patch(url.format("user_member"), {"role": "admin"}, content_type=J, **H("user_admin"))
    assert r.json() == {"user_id": "user_member", "role": "admin"}
    assert client.get("/api/admin/members", **H("user_member")).status_code == 200  # role read from the database
    assert client.patch(url.format("user_admin"), {"role": "member"}, content_type=J, **H("user_member")).status_code == 200
    assert client.get("/api/admin/members", **H("user_admin")).status_code == 403


def test_role_changes_require_fresh_login_and_invalidate_sessions(client):
    from django.contrib.sessions.backends.db import SessionStore
    admin = H("user_admin")
    member = H("user_member")
    stale = H("user_admin")
    session = SessionStore(stale["HTTP_COOKIE"].split(";")[0].split("=")[1])
    session.pop("whc_verified_at")
    session.save()
    path = "/api/admin/members/user_member/role"
    assert client.patch(path, {"role": "admin"}, content_type=J, **stale).status_code == 428
    assert client.post("/api/admin/members/user_member/manage", {}, content_type=J, **stale).status_code == 428
    assert client.patch(path, {"role": "admin"}, content_type=J, **admin).status_code == 200
    assert client.get("/api/me", **member).status_code == 401
    promoted = H("user_member")
    assert client.get("/api/admin/members", **promoted).status_code == 200
    assert client.patch(path, {"role": "member"}, content_type=J, **admin).status_code == 200
    assert client.get("/api/me", **promoted).status_code == 401
