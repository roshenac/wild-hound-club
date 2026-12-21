"""Owner decisions after Stage 2: blank dog names refused, correct has_photo in the export, the ZIP export with
photos, waiting-list/contact entries removed at purge, six-year anonymisation of financial records with legal holds,
and no server errors on malformed requests anywhere."""
import datetime as dt
import io
import json
import logging
import zipfile

import pytest
from django.urls import get_resolver
from django.utils import timezone

from apps.accounts import purge
from apps.accounts.tests.test_stage2 import JPG, PNG, J, new_dog, signin, upload
from apps.commerce.retention import anonymise_financial, set_hold
from apps.core.tests.test_stage1 import H, fakes  # noqa: F401
from apps.data.models import ContactMessage, PaymentTransaction, ShopOrder, User, WaitlistEntry

pytestmark = [pytest.mark.django_db, pytest.mark.usefixtures("fakes")]


def test_blank_dog_names_are_refused(client):
    signin(client, "user_member")
    for name in ("   ", "\t \n"):
        r = client.post("/api/dogs", {"name": name}, content_type=J, **H("user_member"))
        assert r.status_code == 422
        assert r.json()["detail"][0]["msg"] == "Value error, Please enter your dog's name"
    dog = new_dog(client, "user_member")
    r = client.put(f"/api/dogs/{dog['id']}", {"name": "  "}, content_type=J, **H("user_member"))
    assert r.status_code == 422 and r.json()["detail"][0]["loc"] == ["body", "name"]


def test_export_reports_photos_and_zip_contains_them(client):
    signin(client, "user_member"), signin(client, "user_other")
    dog = new_dog(client, "user_member", "Bramble Rose")
    upload(client, f"/api/dogs/{dog['id']}/photo", "user_member", PNG)
    new_dog(client, "user_member", "Pip")  # no photo
    upload(client, "/api/me/photo", "user_member", JPG)
    other = new_dog(client, "user_other", "Rex")
    upload(client, f"/api/dogs/{other['id']}/photo", "user_other", JPG)
    data = client.get("/api/me/export", **H("user_member")).json()
    assert {d["name"]: d["has_photo"] for d in data["dogs"]} == {"Bramble Rose": True, "Pip": False}
    r = client.get("/api/me/export/archive", **H("user_member"))
    assert (r.status_code, r["Content-Type"], r["Cache-Control"]) == (200, "application/zip", "no-store")
    assert r["Content-Disposition"] == 'attachment; filename="wild-hound-club-my-data.zip"'
    z = zipfile.ZipFile(io.BytesIO(r.content))
    names = set(z.namelist())
    assert names == {"data.json", "README.txt", "photos/profile.jpg", f"photos/dogs/Bramble-Rose-{dog['id'][:8]}.png"}
    assert z.read("photos/profile.jpg") == JPG and z.read(f"photos/dogs/Bramble-Rose-{dog['id'][:8]}.png") == PNG
    assert json.loads(z.read("data.json")) == data  # the same content as the JSON export
    assert "user_other" not in z.read("data.json").decode()
    client.post("/api/me/delete-request", {"confirm": True}, content_type=J, **H("user_member"))
    assert client.get("/api/me/export/archive", **H("user_member")).status_code == 200  # allowed while pending
    assert client.get("/api/me/export/archive").status_code == 401


def test_purge_removes_waitlist_and_contact_entries_by_email(client, monkeypatch, caplog):
    signin(client, "user_member")
    email = User.objects.get(user_id="user_member").email
    WaitlistEntry.objects.create(name="Molly", email=email.upper())
    WaitlistEntry.objects.create(name="Someone else", email="else@example.com")
    ContactMessage.objects.create(name="Molly", email=email, message="before I joined")
    ContactMessage.objects.create(name="Molly", email="old@example.com", account_email=email, message="other address")
    ContactMessage.objects.create(user_id="user_member", name="Molly", email=email, message="signed in")
    ContactMessage.objects.create(name="Else", email="else@example.com", message="keep")
    monkeypatch.setattr(purge, "delete_clerk_user", lambda uid: None)
    client.post("/api/me/delete-request", {"confirm": True}, content_type=J, **H("user_member"))
    with caplog.at_level(logging.INFO, logger="apps.accounts.purge"):
        assert purge.purge_due(timezone.now() + dt.timedelta(days=31))["removed"] == 1
    assert list(WaitlistEntry.objects.values_list("email", flat=True)) == ["else@example.com"]
    assert list(ContactMessage.objects.values_list("email", flat=True)) == ["else@example.com"]
    audit = next(r.getMessage() for r in caplog.records if "purge audit" in r.getMessage())
    assert "waitlist_entries=1" in audit and "contact_messages_unlinked=2" in audit and "contact_messages_linked=1" in audit
    assert email not in audit  # the audit holds counts, never personal data


def test_six_year_anonymisation_with_holds(client):
    signin(client, "user_member")
    now = timezone.now()
    old, recent = now - dt.timedelta(days=6 * 366 + 5), now - dt.timedelta(days=400)

    def pay(sid, created, **kw):
        PaymentTransaction.objects.create(session_id=sid, kind=kw.pop("kind", "assessment"), user_id="user_member",
                                          description="Reliable recalls for Bramble", stripe_customer_id="cus_1",
                                          stripe_payment_intent_id="pi_" + sid, amount_cents=3500, **kw)
        PaymentTransaction.objects.filter(session_id=sid).update(created_at=created)
    pay("old", old)
    pay("held", old)
    pay("recent", recent)
    pay("refunded_lately", old, refunded=True)
    PaymentTransaction.objects.filter(session_id="refunded_lately").update(refunded_at=recent)
    ShopOrder.objects.create(session_id="old", user_id="user_member", customer_name="Molly", customer_email="m@x.com",
                             address="1 Fell Road", note="leave by door", subtotal_pence=1, delivery_pence=0, total_pence=1)
    ShopOrder.objects.filter(session_id="old").update(created_at=old)
    assert set_hold("held", "chargeback dispute")
    assert anonymise_financial(now) == {"payments_anonymised": 1, "orders_anonymised": 1, "on_hold": 1}
    p = PaymentTransaction.objects.get(session_id="old")
    assert (p.user_id, p.dog_id, p.stripe_customer_id, p.description) == (None, None, None, "Reliable recalls")
    assert (p.amount_cents, p.stripe_payment_intent_id) == (3500, "pi_old") and "anonymised_at" in p.meta  # kept
    o = ShopOrder.objects.get(session_id="old")
    assert (o.user_id, o.customer_name, o.customer_email, o.address, o.note, o.total_pence) == (None, "", "", "", "", 1)
    for sid in ("held", "recent", "refunded_lately"):
        assert PaymentTransaction.objects.get(session_id=sid).user_id == "user_member"
    assert anonymise_financial(now)["payments_anonymised"] == 0  # idempotent
    set_hold("held", release=True)
    assert anonymise_financial(now)["payments_anonymised"] == 1


def _endpoints_with_body():
    from apps.core.api import _ApiView
    for p in get_resolver().url_patterns:
        view = getattr(getattr(p, "callback", None), "view_class", None)
        if view and issubclass(view, _ApiView):
            for method, ep in view.endpoints.items():
                if ep.body is not None:
                    yield str(p.pattern), method, ep


def test_malformed_requests_never_cause_server_errors(client):
    """Every Django endpoint that takes a body, sent wrong JSON shapes and values: 4xx answers only, never a 500."""
    signin(client, "user_admin")
    bodies = ["", "{bad", "[]", "null", '"x"', "5", json.dumps({"name": 5, "role": [], "slug": {}, "confirm": "x",
              "sections": "x", "first_name": None, "date_of_birth": "not-a-date"}), json.dumps({"x" * 100: "y" * 10000})]
    seen = 0
    for pattern, method, _ep in _endpoints_with_body():
        url = "/" + pattern.replace("<str:dog_id>", "7f0c6a2e-1c1e-4c39-9b1a-1a2b3c4d5e6f").replace("<str:user_id>", "user_admin") \
            .replace("<str:slug>", "nope").replace("<str:file_id>", "nope")
        for b in bodies:
            r = client.generic(method, url, b, content_type=J, **H("user_admin"))
            assert r.status_code < 500, (method, url, b[:30], r.status_code)
            assert r["Content-Type"] == "application/json"
        seen += 1
    assert seen >= 6
