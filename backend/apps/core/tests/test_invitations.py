"""Test registration approval without contacting Authentik or sending mail."""
import uuid
from datetime import datetime, timedelta, timezone
from unittest.mock import Mock

import httpx
import pytest
from django.core import mail

from apps.core import authentik, middleware
from apps.core.tests.test_stage1 import H
from apps.data.management.commands.seed import seed_all
from apps.data.models import RegistrationRequest, User
from models.names import capitalize_name

pytestmark = pytest.mark.django_db
INVITE = str(uuid.uuid4())
EMAIL = "trail@example.org"
BASE = "https://identity.example.org/api/v3/stages/invitation/invitations/"


@pytest.fixture
def signup(client, monkeypatch):
    seed_all()
    monkeypatch.setattr(middleware, "_mem", {})
    monkeypatch.delenv("REDIS_URL", raising=False)
    monkeypatch.setenv("AUTHENTIK_API_URL", "https://identity.example.org/")
    monkeypatch.setenv("AUTHENTIK_API_TOKEN", "test-only")
    monkeypatch.setenv("AUTHENTIK_ENROLLMENT_URL",
                       "https://auth.example.org/if/flow/wildhound-member-enrollment/")
    flow = str(uuid.uuid4())
    monkeypatch.setenv("AUTHENTIK_ENROLLMENT_FLOW", flow)
    api = Mock()
    monkeypatch.setattr(authentik, "httpx", api)
    monkeypatch.setattr(authentik, "add_existing_user_to_members_group", lambda email: False)
    api.HTTPStatusError = httpx.HTTPStatusError
    api.post.return_value.json.return_value = {"pk": INVITE}
    response = client.post("/api/auth/register", {"email": EMAIL, "first_name": "Trail", "last_name": "Dog"},
                           content_type="application/json")
    assert response.status_code == 202
    record = RegistrationRequest.objects.get(email=EMAIL)
    assert record.status == "pending" and not api.mock_calls
    return api, flow, f"/api/admin/registration-requests/{record.id}/"


def test_approval_adds_existing_authentik_user_to_group(client, signup, monkeypatch):
    api, _, url = signup
    added = []
    monkeypatch.setattr(authentik, "add_existing_user_to_members_group", lambda email: added.append(email) or True)
    assert client.post(url+"approve", **H("user_admin")).status_code == 200
    assert added == [EMAIL]
    assert not RegistrationRequest.objects.filter(email=EMAIL).exists()
    assert User.objects.filter(email=EMAIL, role="member").exists()
    api.post.assert_not_called()


def test_approval(client, signup):
    api, flow, url = signup
    assert client.post(url+"approve", **H("user_member")).status_code == 403
    assert not api.mock_calls
    assert client.post(url+"approve", **H("user_admin")).status_code == 200
    api.get.assert_not_called()
    api.delete.assert_not_called()
    assert INVITE not in client.get("/api/admin/signups", **H("user_admin")).content.decode()
    (create,) = api.post.call_args_list
    data = create.kwargs["json"]
    assert create.args == (BASE,) and data["name"].startswith("whc-")
    assert data["flow"] == flow and data["single_use"] is True
    assert data["fixed_data"] == {"username": EMAIL, "email": EMAIL, "name": "Trail Dog"}
    assert timedelta(hours=23) < datetime.fromisoformat(data["expires"]) - datetime.now(timezone.utc) <= timedelta(days=1)
    assert api.post.call_count == 1
    assert len(mail.outbox) == 1
    assert mail.outbox[0].to == [EMAIL]
    assert mail.outbox[0].from_email == "noreply@wildhound.club"
    assert "https://auth.example.org/if/flow/wildhound-member-enrollment/?itoken="+INVITE in mail.outbox[0].body
    assert mail.outbox[0].content_subtype == "html"
    assert "Set your password" in mail.outbox[0].body
    assert not User.objects.filter(email=EMAIL).exists()
    authentik._member_session({"email": EMAIL, "sub": "test-subject"})
    assert client.post(url+"approve", **H("user_admin")).status_code == 409
    assert api.post.call_count == 1


def test_denial(client, signup):
    api, _, url = signup
    assert client.post(url+"deny", **H("user_admin")).status_code == 200
    assert client.post(url+"approve", **H("user_admin")).status_code == 409
    assert not api.mock_calls


def test_resend(client, signup, monkeypatch):
    api, _, url = signup
    send_email = authentik._send_registration_invitation_email
    send_fails = True

    def send(registration, invitation_id):
        if send_fails:
            raise RuntimeError("mail unavailable")
        return send_email(registration, invitation_id)

    monkeypatch.setattr(authentik, "_send_registration_invitation_email", send)
    assert client.post(url+"approve", **H("user_admin")).status_code == 502
    record = RegistrationRequest.objects.get(email=EMAIL)
    assert record.status == "approved"
    assert str(record.authentik_invitation_id) == INVITE
    replacement = str(uuid.uuid4())
    api.post.return_value.json.return_value = {"pk": replacement}
    send_fails = False
    response = client.post(url+"approve", **H("user_admin"))
    assert response.status_code == 200 and replacement not in response.content.decode()
    api.get.assert_not_called()
    assert api.delete.call_args.args == (BASE+INVITE+"/",)
    assert api.post.call_args.args == (BASE,)
    assert len(mail.outbox) == 1
    record.refresh_from_db()
    assert str(record.authentik_invitation_id) == replacement


@pytest.mark.parametrize("status", [404, 403])
def test_resend_revocation(client, signup, status):
    api, _, url = signup
    RegistrationRequest.objects.filter(email=EMAIL).update(status="approved", authentik_invitation_id=INVITE)
    api.delete.return_value = httpx.Response(status, request=httpx.Request("DELETE", BASE+INVITE+"/"))
    response = client.post(url+"approve", **H("user_admin"))
    assert response.status_code == (200 if status == 404 else 409)
    assert api.post.call_count == (1 if status == 404 else 0)
    api.get.assert_not_called()


def test_legacy_approval_without_id(client, signup):
    api, _, url = signup
    RegistrationRequest.objects.filter(email=EMAIL).update(status="approved")
    assert client.post(url+"approve", **H("user_admin")).status_code == 200
    api.get.assert_not_called()
    api.delete.assert_not_called()
    assert api.post.call_count == 1


def test_slug_rejected_before_resend(client, signup, monkeypatch):
    api, _, url = signup
    monkeypatch.setenv("AUTHENTIK_ENROLLMENT_FLOW", "wildhound-member-enrollment")
    assert client.post(url+"approve", **H("user_admin")).status_code == 502
    assert not api.mock_calls


@pytest.mark.parametrize("status", ["pending", "denied", "approved"])
def test_delete_registration_without_invite(client, signup, status):
    api, _, url = signup
    RegistrationRequest.objects.filter(email=EMAIL).update(status=status)
    path = url.rstrip("/")
    assert client.delete(path, **H("user_member")).status_code == 403
    assert RegistrationRequest.objects.filter(email=EMAIL).exists()
    assert client.delete(path, **H("user_admin")).status_code == 204
    assert not RegistrationRequest.objects.filter(email=EMAIL).exists()
    assert client.delete(path, **H("user_admin")).status_code == 404
    assert not api.mock_calls


@pytest.mark.parametrize("status", [204, 404, 403, 500])
def test_delete_registration_with_invite(client, signup, status):
    api, _, url = signup
    RegistrationRequest.objects.filter(email=EMAIL).update(status="approved", authentik_invitation_id=INVITE)
    target = BASE+INVITE+"/"
    api.delete.return_value = httpx.Response(status, request=httpx.Request("DELETE", target))
    auth, uid, _ = authentik._member_session({"email": EMAIL, "sub": "existing-subject"})
    response = client.delete(url.rstrip("/"), **H("user_admin"))
    assert api.delete.call_args.args == (target,)
    assert not api.post.called and not api.get.called
    success = status in (204, 404)
    assert response.status_code == (204 if success else (409 if status == 403 else 502))
    assert INVITE not in response.content.decode()
    assert RegistrationRequest.objects.filter(email=EMAIL).exists() is not success
    assert User.objects.filter(user_id=uid).exists()
    auth.refresh_from_db()
    assert auth.is_active


@pytest.fixture
def forbidden_invitation(signup):
    api, _, url = signup
    RegistrationRequest.objects.filter(email=EMAIL).update(status="approved", authentik_invitation_id=INVITE)
    api.delete.return_value = httpx.Response(403, request=httpx.Request("DELETE", BASE+INVITE+"/"))
    return api, url


@pytest.mark.parametrize("delete", [False, True])
def test_admin_recovers_consumed_invitation(client, forbidden_invitation, delete):
    api, url = forbidden_invitation

    def retry():
        if delete:
            return client.delete(url.rstrip("/"), **H("user_admin"))
        return client.post(url+"approve", **H("user_admin"))

    response = retry()
    assert response.status_code == 409 and INVITE not in response.content.decode()
    detail = response.json()["detail"]
    assert detail["code"] == "check_invitation"
    record = RegistrationRequest.objects.get(email=EMAIL)
    assert detail["name"] == "whc-"+str(record.pk).replace("-", "")
    assert str(record.authentik_invitation_id) == INVITE
    body = {"confirmation": detail["confirmation"], "confirmed_missing": True}

    def confirm(user, payload):
        return client.post(url+"confirm-missing", payload, content_type="application/json", **H(user))

    assert confirm("user_member", body).status_code == 403
    assert confirm("user_admin", dict(body, confirmed_missing=False)).status_code == 422
    assert confirm("user_admin", dict(body, confirmation="invalid")).status_code == 409
    assert confirm("user_admin", body).status_code == 204
    record.refresh_from_db()
    assert record.status == "approved" and record.authentik_invitation_id is None
    assert not api.post.called
    api.post.return_value.json.return_value = {"pk": str(uuid.uuid4())}
    assert retry().status_code == (204 if delete else 200)
    assert api.delete.call_count == 1
    assert api.post.call_count == (0 if delete else 1)
    if not delete:
        record.refresh_from_db()
        assert record.invitation_expires_at > datetime.now(timezone.utc)
        assert confirm("user_admin", body).status_code == 409


@pytest.mark.parametrize("delete", [False, True])
def test_expired_invitation_does_not_block_admin(client, forbidden_invitation, delete):
    api, url = forbidden_invitation
    RegistrationRequest.objects.filter(email=EMAIL).update(
        invitation_expires_at=datetime.now(timezone.utc)-timedelta(minutes=5))
    if delete:
        assert client.delete(url.rstrip("/"), **H("user_admin")).status_code == 204
        assert not RegistrationRequest.objects.filter(email=EMAIL).exists()
    else:
        assert client.post(url+"approve", **H("user_admin")).status_code == 200
        assert api.post.call_count == 1


def test_expired_confirmation_preserves_link(client, forbidden_invitation, monkeypatch):
    _, url = forbidden_invitation
    monkeypatch.setattr("django.core.signing.time.time", lambda: 1700000000)
    proof = client.post(url+"approve", **H("user_admin")).json()["detail"]["confirmation"]
    monkeypatch.setattr("django.core.signing.time.time", lambda: 1700000601)
    body = {"confirmation": proof, "confirmed_missing": True}
    response = client.post(url+"confirm-missing", body, content_type="application/json", **H("user_admin"))
    assert response.status_code == 409
    assert RegistrationRequest.objects.filter(authentik_invitation_id=INVITE).exists()


@pytest.mark.parametrize("first,last", [("Mary Jane", "de la Cruz"), ("Jo", "")])
def test_first_login_capitalizes_registration_names(signup, first, last):
    RegistrationRequest.objects.filter(email=EMAIL).update(status="approved", first_name=first, last_name=last)
    claims = {"email": EMAIL.upper(), "sub": "new-subject",
              "given_name": f"{first} {last}".strip(), "family_name": "provider fallback"}
    auth, uid, created = authentik._member_session(claims)
    assert created
    auth.refresh_from_db()
    member = User.objects.get(user_id=uid)
    assert (auth.first_name, auth.last_name) == (first, last)
    assert (member.first_name, member.last_name) == (capitalize_name(first), capitalize_name(last))

    User.objects.filter(user_id=uid).update(first_name="Edited", last_name="Profile")
    assert not authentik._member_session(claims)[2]
    member.refresh_from_db()
    assert (member.first_name, member.last_name) == ("Edited", "Profile")


def test_admin_without_registration_uses_provider_names(monkeypatch):
    monkeypatch.setenv("ADMIN_EMAIL", EMAIL)
    monkeypatch.setenv("ADMIN_AUTHENTIK_SUBJECT", "admin-subject")
    _, uid, created = authentik._member_session({
        "email": EMAIL, "sub": "admin-subject", "given_name": "Sam", "family_name": "Green",
    })
    assert created
    member = User.objects.get(user_id=uid)
    assert (member.first_name, member.last_name, member.role) == ("Sam", "Green", "admin")


def test_registration_leaves_admin_queue_on_first_login(client, signup):
    _, _, url = signup

    def visible():
        response = client.get("/api/admin/signups", **H("user_admin"))
        assert response.status_code == 200
        return {r["email"]: r["status"] for r in response.json()["registration_requests"]}

    assert visible()[EMAIL] == "pending"
    assert client.post(url+"approve", **H("user_admin")).status_code == 200
    assert visible()[EMAIL] == "approved"
    other = "another@example.org"
    RegistrationRequest.objects.create(email=other, first_name="Sam", status="pending")
    _, uid, created = authentik._member_session({"email": EMAIL, "sub": "new-member"})
    assert created and EMAIL not in visible()
    assert RegistrationRequest.objects.filter(email=EMAIL, status="approved").exists()
    assert User.objects.filter(user_id=uid).exists()
    User.objects.filter(user_id=uid).update(email=EMAIL.upper())
    remaining = visible()
    assert EMAIL not in remaining and remaining[other] == "pending"


def test_email_cannot_link_an_existing_account_or_grant_admin(monkeypatch):
    from apps.data.models import AuthentikIdentity
    monkeypatch.setenv("ADMIN_EMAIL", EMAIL)
    monkeypatch.delenv("ADMIN_AUTHENTIK_SUBJECT", raising=False)
    claims = {"iss": "https://auth.example.org/", "email": EMAIL, "sub": "owner"}
    with pytest.raises(PermissionError):
        authentik._member_session(claims)
    monkeypatch.setenv("ADMIN_AUTHENTIK_SUBJECT", "owner")
    _, uid, created = authentik._member_session(claims)
    assert created
    monkeypatch.delenv("ADMIN_AUTHENTIK_SUBJECT")
    assert authentik._member_session(claims)[1] == uid
    for change in ({"iss": "https://other.example.org/"}, {"sub": "someone"}, {"email": "other@example.org"}):
        with pytest.raises(PermissionError):
            authentik._member_session({**claims, **change})
    AuthentikIdentity.objects.filter(subject="owner").delete()
    monkeypatch.setenv("ADMIN_AUTHENTIK_SUBJECT", "owner")
    with pytest.raises(PermissionError):
        authentik._member_session(claims)
    assert not AuthentikIdentity.objects.filter(subject="owner").exists()


def test_invitation_rate_limit(client, signup):
    api, _, url = signup
    for _ in range(30):
        assert client.post(url + "approve", **H("user_member")).status_code == 403
    assert client.post(url + "approve", **H("user_admin")).status_code == 429
    assert not api.mock_calls
