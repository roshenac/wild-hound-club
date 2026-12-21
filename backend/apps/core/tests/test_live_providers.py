"""Live provider checks: your real S3/R2 bucket and your real Resend account.

Skipped by default. Run on demand (development credentials only):
    LIVE_PROVIDER_CHECKS=1 ../.venv-django/bin/pytest -c pytest-django.ini apps/core/tests/test_live_providers.py -v
Writes one TEST_ object (deleted again) and sends one email to Resend's test inbox delivered@resend.dev (no real person).
"""
import os
import time
import uuid

import pytest

from apps.core.tests.test_stage1 import H, fakes  # noqa: F401  (offline Clerk sign-in fakes, applied below)

pytestmark = pytest.mark.skipif(os.environ.get("LIVE_PROVIDER_CHECKS") != "1", reason="set LIVE_PROVIDER_CHECKS=1")


def test_s3_bucket_round_trip(monkeypatch):
    from apps.core import storage
    monkeypatch.setenv("STORAGE_BACKEND", "s3")
    path = f"{storage.APP_NAME}/TEST_live/{uuid.uuid4()}.png"
    data = b"\x89PNG\r\n\x1a\n" + os.urandom(2048)
    assert storage.put_object(path, data, "image/png") == {"path": path, "size": len(data)}
    got, ctype = storage.get_object(path)
    assert got == data and ctype == "image/png"
    storage.delete_object(path)
    with pytest.raises(storage.StorageError):
        storage.get_object(path)


@pytest.mark.django_db
def test_admin_upload_download_delete_through_api_on_s3(client, monkeypatch, fakes):
    """The real endpoint path (admin upload -> member download -> delete) with the bucket as storage."""
    from apps.data.management.commands.seed import seed_all
    from django.core.files.uploadedfile import SimpleUploadedFile
    monkeypatch.setenv("STORAGE_BACKEND", "s3")
    seed_all()
    png = b"\x89PNG\r\n\x1a\n" + os.urandom(4096)
    r = client.post("/api/admin/files", {"file": SimpleUploadedFile("TEST_live.png", png, content_type="image/png")}, **H("user_admin"))
    assert r.status_code == 201, r.content
    f = r.json()
    got = client.get(f["url"], **H("user_member"))
    assert got.status_code == 200 and got.content == png
    assert client.delete(f"/api/admin/files/{f['id']}", **H("user_admin")).status_code == 204
    from apps.core import storage
    from apps.data.models import AdminFile
    storage.delete_object(AdminFile.objects.get(id=f["id"]).storage_path)  # tidy the bucket (the API soft-deletes)


@pytest.mark.django_db
def test_dog_and_profile_photos_on_s3(client, monkeypatch, fakes):
    """Stage 2 on the real bucket: dog photo upload -> download -> replace (old object erased) -> dog deleted
    (photo erased); profile photo upload -> download -> remove (erased); account purge erases what is left."""
    import datetime as dt
    from django.core.files.uploadedfile import SimpleUploadedFile
    from django.utils import timezone
    from apps.accounts import purge
    from apps.core import storage
    from apps.data.models import Dog, User
    monkeypatch.setenv("STORAGE_BACKEND", "s3")
    monkeypatch.setattr(purge, "delete_clerk_user", lambda uid: None)

    def exists(path):
        try:
            storage.get_object(path)
            return True
        except storage.StorageError:
            return False

    def up(url, data):
        return client.post(url, {"file": SimpleUploadedFile("TEST_live", data, content_type="image/jpeg")}, **H("user_member"))

    jpg, png = b"\xff\xd8\xff\xe0" + os.urandom(4096), b"\x89PNG\r\n\x1a\n" + os.urandom(4096)
    dog = client.post("/api/dogs", {"name": "TEST_live dog"}, content_type="application/json", **H("user_member")).json()
    url = f"/api/dogs/{dog['id']}/photo"
    assert up(url, jpg).status_code == 200
    first = Dog.objects.get(id=dog["id"]).photo_path
    got = client.get(url, **H("user_member"))
    assert (got.status_code, got.content, got["Content-Type"]) == (200, jpg, "image/jpeg")
    assert up(url, png).status_code == 200
    second = Dog.objects.get(id=dog["id"]).photo_path
    assert client.get(url, **H("user_member")).content == png and exists(second) and not exists(first)
    assert client.delete(f"/api/dogs/{dog['id']}", **H("user_member")).status_code == 204
    assert not exists(second)
    assert up("/api/me/photo", jpg).status_code == 200
    mine = User.objects.get(user_id="user_member").photo_path
    assert client.get("/api/me/photo", **H("user_member")).content == jpg
    assert client.delete("/api/me/photo", **H("user_member")).status_code == 200 and not exists(mine)
    # purge: a dog photo and a profile photo left in the bucket are erased with the account
    dog = client.post("/api/dogs", {"name": "TEST_live dog 2"}, content_type="application/json", **H("user_member")).json()
    up(f"/api/dogs/{dog['id']}/photo", jpg), up("/api/me/photo", png)
    left = [Dog.objects.get(id=dog["id"]).photo_path, User.objects.get(user_id="user_member").photo_path]
    assert all(exists(p) for p in left)
    client.post("/api/me/delete-request", {"confirm": True}, content_type="application/json", **H("user_member"))
    assert purge.purge_due(timezone.now() + dt.timedelta(days=31))["removed"] == 1
    assert not any(exists(p) for p in left)


def test_resend_real_send(monkeypatch):
    """Proves the API key and the integration. Sent from Resend's own test sender, because EMAIL_FROM_ADDRESS must be
    on a domain verified in Resend before real member emails can go out (set LIVE_FROM_OWN_DOMAIN=1 to use it)."""
    from apps.core import mailer
    monkeypatch.setenv("EMAIL_BACKEND", "resend")
    if os.environ.get("LIVE_FROM_OWN_DOMAIN") != "1":
        monkeypatch.setenv("EMAIL_FROM_ADDRESS", "onboarding@resend.dev")
    key = f"whc-live-check-{int(time.time())}"
    first = mailer.send_email(to=["delivered@resend.dev"], subject="Wild Hound Club live check",
                              html="<p>Live check from the Django migration (development).</p>", idempotency_key=key)
    assert first
    again = mailer.send_email(to=["delivered@resend.dev"], subject="Wild Hound Club live check",
                              html="<p>Live check from the Django migration (development).</p>", idempotency_key=key)
    assert again == first  # same idempotency key: Resend returns the original email, no second send
