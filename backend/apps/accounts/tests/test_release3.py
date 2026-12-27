from datetime import timedelta
from types import SimpleNamespace

import pytest
import stripe
from django.contrib.sessions.backends.db import SessionStore
from django.utils import timezone

from apps.accounts import purge
from apps.accounts.tests.test_member_admin import club
from apps.commerce.payments import sync_subscription
from apps.core.tests.test_stage1 import H, MEMBER, fakes
from apps.data.models import User, RegistrationRequest, PaymentTransaction

pytestmark = [pytest.mark.django_db, pytest.mark.usefixtures("fakes")]
UID = "user_member"


def schedule(client, cookie):
    return client.post("/api/me/delete-request", {"confirm": True, "include_club_login": True},
                       content_type="application/json", **cookie)


def test_old_session(client):
    cookie = H(UID)
    session = SessionStore(cookie["HTTP_COOKIE"].split(";")[0].split("=")[1])
    session["whc_verified_at"] = timezone.now().timestamp() - 601
    session.save()
    assert schedule(client, cookie).status_code == 428
    for route in ("export", "export/archive"):
        assert client.get("/api/me/" + route, **cookie).status_code == 428
    assert User.objects.get(pk=UID).deletion_requested_at is None


def test_checkouts_and_live_subscription(client, monkeypatch):
    cookie = H(UID)
    monkeypatch.setenv("STRIPE_SECRET_KEY", "test-only")
    payment = PaymentTransaction.objects.create(user_id=UID, kind="membership", session_id="checkout")
    monkeypatch.setattr(stripe.checkout.Session, "retrieve", lambda sid: SimpleNamespace(id=sid, status="open"))
    assert schedule(client, cookie).status_code == 409
    payment.payment_status, payment.stripe_subscription_id = "paid", "sub"
    payment.save()
    User.objects.filter(pk=UID).update(stripe_subscription_id="sub")
    sync_subscription({"id": "sub", "status": "active", "cancel_at_period_end": True})
    assert User.objects.get(pk=UID).subscription_status == "active"
    assert schedule(client, cookie).status_code == 409
    sync_subscription({"id": "sub", "status": "canceled"})
    monkeypatch.setattr(stripe.Subscription, "retrieve", lambda sid: SimpleNamespace(id=sid, status="active"))
    assert schedule(client, cookie).status_code == 409
    monkeypatch.setattr(stripe.Subscription, "retrieve", lambda sid: SimpleNamespace(id=sid, status="canceled"))
    assert schedule(client, cookie).status_code == 200
    sync_subscription({"id": "sub", "status": "active"})
    assert purge.purge_due(timezone.now() + timedelta(days=31))["removed"] == 0


def test_club_cleanup_retry(client, club, monkeypatch):
    _, row, calls, errors, cookie = club
    assert schedule(client, cookie).status_code == 200
    later = timezone.now() + timedelta(days=31)
    assert purge.purge_due()["removed"] == 0
    row["type"] = "internal"
    assert purge.purge_due(later)["removed"] == 0
    assert all(c[0] == "GET" for c in calls)
    row["type"] = "external"
    errors["DELETE"] = 403
    assert purge.purge_due(later)["removed"] == 0
    assert RegistrationRequest.objects.filter(email=MEMBER).exists()
    errors.clear()
    with monkeypatch.context() as patch:
        patch.setattr(purge, "remove_objects", lambda paths: ["failed"])
        assert purge.purge_due(later)["removed"] == 0
    assert User.objects.get(pk=UID).access_state == "cleanup"
    calls.clear()
    assert purge.purge_due(later)["removed"] == 1
    assert not calls
    assert not RegistrationRequest.objects.filter(email=MEMBER).exists()


def test_restored_login(client, club):
    _, _, calls, _, cookie = club
    assert schedule(client, cookie).status_code == 200
    assert client.post("/api/me/restore", **cookie).status_code == 200
    assert not User.objects.get(pk=UID).delete_club_identity
    assert purge.purge_due(timezone.now() + timedelta(days=31))["removed"] == 0
    assert all(c[0] == "GET" for c in calls)


def test_registration_retention():
    old = timezone.now() - timedelta(days=91)
    for status in ("denied", "approved", "pending"):
        RegistrationRequest.objects.create(email=status+"@example.com", first_name="A",
                                           status=status, created_at=old, reviewed_at=old)
    assert purge.purge_due()["expired_requests"] == 2
    assert RegistrationRequest.objects.get().status == "approved"


@pytest.mark.parametrize("proof", ["recent", "missing", "old", "other"])
def test_oidc_reverification(client, club, monkeypatch, proof):
    from urllib.parse import parse_qs, urlsplit
    from apps.core import authentik

    _, _, _, _, cookie = club
    old_key = cookie["HTTP_COOKIE"].split(";")[0].split("=")[1]
    client.cookies["sessionid"] = old_key
    sess = client.session
    del sess["whc_verified_at"]
    sess.save()
    monkeypatch.setattr(authentik, "_discovery", lambda: (
        {"client_id": "test", "redirect_uri": "https://example.org/api/auth/callback"},
        {"authorization_endpoint": "https://auth.example.org/authorize"}))
    login = client.get("/api/auth/login?reauth=1&redirect_url=/account")
    params = parse_qs(urlsplit(login.url).query)
    assert params["prompt"] == ["login"] and "max_age" not in params
    claims = {"sub": "other" if proof == "other" else "club-id", "email": MEMBER}
    if proof != "missing":
        claims["auth_time"] = int(timezone.now().timestamp()) - (3600 if proof == "old" else 0)
    monkeypatch.setattr(authentik, "_verified_claims", lambda *_: (claims, "fake-token"))
    client.get("/api/auth/callback", {"code": "test", "state": params["state"][0]})
    assert client.get("/api/me/export").status_code == (200 if proof == "recent" else 428)
    if proof == "recent":
        assert client.session.session_key != old_key


def test_normal_oidc_login_forces_one_fresh_authentication_and_keeps_email_hint(client, monkeypatch):
    from urllib.parse import parse_qs, urlsplit
    from apps.core import authentik

    monkeypatch.setattr(authentik, "is_existing_user_in_members_group", lambda email: email == MEMBER)
    monkeypatch.setattr(authentik, "_discovery", lambda: (
        {"client_id": "test", "redirect_uri": "https://example.org/api/auth/callback"},
        {"authorization_endpoint": "https://auth.example.org/authorize"}))
    response = client.get(f"/api/auth/login?email={MEMBER}")
    params = parse_qs(urlsplit(response.url).query)
    assert params["login_hint"] == [MEMBER]
    assert params["prompt"] == ["login"] and "max_age" not in params


def test_oidc_login_rejects_different_authentik_email(client, monkeypatch):
    from apps.core import authentik

    session = client.session
    session["authentik_oidc"] = {"state": "signed-state", "email": MEMBER}
    session.save()
    monkeypatch.setattr(authentik, "_verified_claims", lambda *_: (
        {"sub": "other-member", "email": "another@example.com"}, "fake-token"))
    response = client.get("/api/auth/callback?code=code&state=signed-state")
    assert response.status_code == 302
    assert "auth_error=account_mismatch" in response.url


def test_unavailable_stripe_blocks_removal(client, monkeypatch):
    cookie = H(UID)
    monkeypatch.setenv("STRIPE_SECRET_KEY", "test-only")
    User.objects.filter(pk=UID).update(stripe_subscription_id="sub", subscription_status="canceled")

    def unavailable(*args):
        raise stripe.APIConnectionError("test failure")

    monkeypatch.setattr(stripe.Subscription, "retrieve", unavailable)
    assert schedule(client, cookie).status_code == 503
    assert User.objects.get(pk=UID).deletion_scheduled_for is None


def test_legacy_request_remains_local(club):
    _, _, calls, _, _ = club
    User.objects.filter(pk=UID).update(deletion_scheduled_for=timezone.now() - timedelta(days=1))
    assert purge.purge_due()["removed"] == 1
    assert not calls
    assert not RegistrationRequest.objects.filter(email=MEMBER).exists()
