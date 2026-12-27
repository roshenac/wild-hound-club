import uuid

import httpx
import pytest
from django.contrib.auth import get_user_model

from apps.accounts import member_admin, purge
from apps.core.authentik import _member_session
from apps.core.tests.test_stage1 import H, MEMBER, fakes
from apps.data.models import AuthentikIdentity, RegistrationRequest, User, Dog

pytestmark = [pytest.mark.django_db, pytest.mark.usefixtures("fakes")]
URL = "/api/admin/members/user_member/manage"
STAGE = "607242da-9faa-4acb-8365-b03c1b204917"


@pytest.fixture
def club(client, monkeypatch):
    cookie = H("user_member")
    admin = H("user_admin")
    auth = get_user_model().objects.get(username="user_member")
    AuthentikIdentity.objects.create(subject="club-id", user=auth)
    RegistrationRequest.objects.create(first_name="Ann", email=MEMBER, status="approved",
                                       authentik_invitation_id=uuid.uuid4())
    monkeypatch.setenv("AUTHENTIK_API_URL", "https://auth.example.org")
    monkeypatch.setenv("AUTHENTIK_MEMBER_API_TOKEN", "test-member-token")
    monkeypatch.setenv("AUTHENTIK_RECOVERY_EMAIL_STAGE", STAGE)
    row = dict(pk=73, uid="club-id", email=MEMBER, type="external", is_active=True, is_superuser=False,
               groups=["g"], groups_obj=[{"name": "wildhound-members"}], roles=[], path="users/external/wildhound")
    calls, errors = [], {}

    def directory(method, url, headers, **kwargs):
        assert headers["Authorization"] == "Bearer test-member-token"
        assert url.startswith("https://auth.example.org/api/v3/core/")
        calls.append((method, url, kwargs.get("json")))
        req = httpx.Request(method, url)
        failure = errors.get((method, url.rsplit("/", 2)[-2])) or errors.get(method)
        if failure:
            return httpx.Response(failure, request=req)
        if method == "GET":
            return httpx.Response(200, json={"results": [] if row.get("_deleted") else [row]}, request=req)
        if url.endswith("/add_user/"):
            row["groups_obj"].append({"name": "wildhound-members"})
        elif url.endswith("/remove_user/"):
            row["groups_obj"] = [g for g in row["groups_obj"] if g["name"] != "wildhound-members"]
        return httpx.Response(204, request=req)

    monkeypatch.setattr(member_admin.httpx, "request", directory)

    def act(action, **extra):
        return client.post(URL, {"action": action, "email": MEMBER, **extra}, content_type="application/json", **admin)
    return act, row, calls, errors, cookie


def test_access(client, club):
    act, row, calls, errors, cookie = club
    assert client.post(URL, {"email": MEMBER, "action": "suspend"}, content_type="application/json", **cookie).status_code == 403
    assert act("suspend", email="different@example.com").status_code == 409
    assert not calls
    assert act("reset").status_code == 204
    assert calls[-1] == ("POST", "https://auth.example.org/api/v3/core/users/73/recovery_email/",
                         {"email_stage": STAGE, "token_duration": "minutes=30"})
    errors[("POST", "remove_user")] = 403
    assert act("suspend").status_code == 502
    assert User.objects.get(pk="user_member").access_state == "suspend_pending"
    assert not get_user_model().objects.get(username="user_member").is_active
    for sub in ["club-id", "other-id"]:
        with pytest.raises(PermissionError, match="account_disabled"):
            _member_session({"email": MEMBER, "sub": sub})
    errors.clear()
    assert act("suspend").status_code == 204
    assert row["is_active"] is True
    assert {g["name"] for g in row["groups_obj"]} == set()
    members = client.get("/api/admin/members", **H("user_admin")).json()["members"]
    assert next(m for m in members if m["email"] == MEMBER)["access_state"] == "suspended"
    assert act("reset").status_code == 409
    assert act("reinstate").status_code == 204
    assert row["is_active"] is True
    assert {g["name"] for g in row["groups_obj"]} == {"wildhound-members"}
    assert client.get("/api/me", **cookie).status_code in (401, 403)


@pytest.mark.parametrize("change", [dict(type="internal"), dict(path="users/external"), dict(roles=["admin"]),
                                    dict(uid="someone-else"), dict(is_superuser=True)])
def test_protected(club, change):
    act, row, calls, _, _ = club
    row.update(change)
    assert act("reset").status_code == 409
    assert act("suspend").status_code == 409
    assert act("reinstate").status_code == 409
    assert all(c[0] == "GET" for c in calls)
    User.objects.filter(pk="user_member").update(role="admin")
    assert act("suspend").status_code == 403


def test_delete(club, monkeypatch):
    act, row, calls, errors, _ = club
    Dog.objects.create(owner_id="user_member", name="Scout")
    member = User.objects.filter(pk="user_member")
    assert act("delete", confirmation="DELETE").status_code == 409
    assert act("suspend").status_code == 204
    assert act("delete").status_code == 409
    member.update(stripe_subscription_id="sub_test", subscription_status="active")
    assert act("delete", confirmation="DELETE").status_code == 409
    member.update(subscription_status="canceled")
    from types import SimpleNamespace
    monkeypatch.setenv("STRIPE_SECRET_KEY", "test-only")
    monkeypatch.setattr("stripe.Subscription.retrieve", lambda sid: SimpleNamespace(id=sid, status="canceled"))
    errors["DELETE"] = 403
    assert act("delete", confirmation="DELETE").status_code == 502
    assert member.get().access_state == "suspended"
    errors.clear()
    with monkeypatch.context() as patch:
        patch.setattr(purge, "remove_objects", lambda paths: ["failed"])
        assert act("delete", confirmation="DELETE").status_code == 503
    assert member.get().access_state == "cleanup"
    calls.clear()
    assert act("delete", confirmation="DELETE").status_code == 204
    assert not calls and not member.exists()
    assert not Dog.objects.filter(owner_id="user_member").exists()
    assert not RegistrationRequest.objects.filter(email=MEMBER).exists()
    assert not AuthentikIdentity.objects.filter(subject="club-id").exists()


def test_shared_authentik_account_keeps_other_groups(club):
    act, row, _, _, _ = club
    row["groups_obj"].append({"name": "jellyfin-users"})
    assert act("suspend").status_code == 204
    assert row["is_active"] is True
    assert {g["name"] for g in row["groups_obj"]} == {"jellyfin-users"}
    assert act("reinstate").status_code == 204
    assert {g["name"] for g in row["groups_obj"]} == {"jellyfin-users", "wildhound-members"}


def test_delete_pending_member_after_authentik_identity_was_deleted(club):
    act, row, _, errors, _ = club
    member = User.objects.get(pk="user_member")
    errors[("POST", "remove_user")] = 403
    assert act("suspend").status_code == 502
    member.refresh_from_db()
    assert member.access_state == "suspend_pending"

    # The owner removed this account directly in Authentik after the failed sync.
    row["_deleted"] = True
    assert act("delete", confirmation="DELETE").status_code == 204
    assert not User.objects.filter(pk="user_member").exists()
    assert not get_user_model().objects.filter(username="user_member").exists()
