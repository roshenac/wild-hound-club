"""Stage 1: local account sessions, access levels, API errors, rate limits, storage and SMTP email."""
import pytest
from django.contrib.auth import get_user_model
from django.contrib.sessions.backends.db import SessionStore
from django.utils.crypto import get_random_string

from apps.core import mailer, middleware
from apps.data.management.commands.seed import seed_all
from apps.data.models import AppConfig, User

ADMIN, MEMBER = "admin@example.com", "member@example.com"


def H(sub: str) -> dict:
    email = ADMIN if sub == "user_admin" else MEMBER if sub == "user_member" else f"{sub}@example.com"
    role = "admin" if email == ADMIN else "member"
    auth = get_user_model().objects.filter(username=sub).first()
    if auth is None:
        auth = get_user_model().objects.create_user(username=sub, email=email, password="local-test-password-31",
                                                    first_name="Ann", last_name="T")
    User.objects.get_or_create(user_id=sub, defaults={"email": email, "first_name": "Ann", "last_name": "T",
                                                      "phone": "", "country": "United Kingdom", "role": role,
                                                      "env": "selfhosted", "membership_status": "none"})
    session = SessionStore()
    session["_auth_user_id"] = str(auth.pk)
    session["_auth_user_backend"] = "django.contrib.auth.backends.ModelBackend"
    session["_auth_user_hash"] = auth.get_session_auth_hash()
    session.create()
    csrf = get_random_string(32)
    return {"HTTP_COOKIE": f"sessionid={session.session_key}; csrftoken={csrf}", "HTTP_X_CSRFTOKEN": csrf}


@pytest.fixture(autouse=True)
def fakes(monkeypatch, tmp_path):
    monkeypatch.setenv("ADMIN_EMAIL", ADMIN)
    monkeypatch.setenv("EMAIL_BACKEND", "memory")
    monkeypatch.setenv("STORAGE_BACKEND", "local")
    monkeypatch.setenv("STORAGE_LOCAL_DIR", str(tmp_path / "storage"))
    monkeypatch.delenv("REDIS_URL", raising=False)

    class SyncThread:
        def __init__(self, target, args, daemon):
            self.target, self.args = target, args
        def start(self):
            self.target(*self.args)
    monkeypatch.setattr("apps.accounts.welcome.threading.Thread", SyncThread)
    monkeypatch.setattr(middleware, "_mem", {})
    mailer.outbox.clear()
    mailer._sent_keys.clear()


@pytest.mark.django_db
def test_local_session_access_and_roles(client):
    seed_all()
    assert client.get("/api/milestones").json() == {"detail": "Not signed in"}
    assert client.get("/api/milestones", **H("user_member")).status_code == 200
    assert User.objects.get(user_id="user_member").role == "member"
    assert User.objects.get(user_id="user_member").env == "selfhosted"
    r = client.put("/api/admin/config/monthly-skill", '{"slug": "reliable-recalls"}', content_type="application/json",
                   **H("user_member"))
    assert (r.status_code, r.json()) == (403, {"detail": "Not allowed"})
    r = client.put("/api/admin/config/monthly-skill", '{"slug": "reliable-recalls"}', content_type="application/json",
                   **H("user_admin"))
    assert r.status_code == 200 and r.json()["monthly_skill_slug"] == "reliable-recalls"


@pytest.mark.django_db
def test_signup_gate_and_pending_deletion(client):
    seed_all()
    AppConfig.objects.filter(key="main").update(value={**AppConfig.objects.get(key="main").value, "signups_open": False})
    csrf = get_random_string(32)
    r = client.post("/api/auth/register", '{"email":"new@example.com","password":"A-long-test-password-1"}',
                    content_type="application/json", HTTP_X_CSRFTOKEN=csrf, HTTP_COOKIE=f"csrftoken={csrf}")
    assert (r.status_code, r.json()) == (403, {"detail": "signups_closed"})
    assert client.get("/api/skills", **H("user_admin")).status_code == 200
    assert client.get("/api/signup-status").json() == {"open": False}
    from django.utils import timezone
    User.objects.filter(user_id="user_admin").update(deletion_scheduled_for=timezone.now())
    r = client.get("/api/skills", **H("user_admin"))
    assert r.status_code == 403 and "scheduled for deletion" in r.json()["detail"]


@pytest.mark.django_db
def test_error_shapes(client):
    seed_all()
    assert client.get("/api/nope").json() == {"detail": "Not Found"}
    r = client.post("/api/config", "{}", content_type="application/json")
    assert (r.status_code, r.json()) == (405, {"detail": "Method Not Allowed"})
    r = client.put("/api/admin/config/monthly-skill", '{"slug": 5}', content_type="application/json", **H("user_admin"))
    assert r.status_code == 422 and r.json()["detail"][0]["loc"] == ["body", "slug"]
    r = client.put("/api/admin/config/monthly-skill", "", content_type="application/json", **H("user_admin"))
    assert r.json() == {"detail": [{"type": "missing", "loc": ["body"], "msg": "Field required", "input": None}]}
    assert r["Cache-Control"] == "no-store" and r["X-Frame-Options"] == "DENY"


@pytest.mark.django_db
def test_rate_limit_memory_and_redis(client, monkeypatch):
    monkeypatch.setattr(middleware, "GLOBAL", ("all", 3, 60))
    codes = [client.get("/api/signup-status", REMOTE_ADDR="10.0.0.9").status_code for _ in range(4)]
    assert codes == [200, 200, 200, 429]
    r = client.get("/api/signup-status", REMOTE_ADDR="10.0.0.9")
    assert r.json()["detail"].startswith("Too many requests") and int(r["Retry-After"]) >= 1
    assert client.get("/api/signup-status", REMOTE_ADDR="10.0.0.10").status_code == 200


@pytest.mark.django_db
def test_admin_file_upload_download_delete_local_storage(client):
    seed_all()
    png = b"\x89PNG\r\n\x1a\n" + b"0" * 100
    from django.core.files.uploadedfile import SimpleUploadedFile
    r = client.post("/api/admin/files", {"file": SimpleUploadedFile("Guide.png", png, content_type="image/png")}, **H("user_admin"))
    assert r.status_code == 201, r.content
    f = r.json()
    assert (f["name"], f["size"], f["url"]) == ("Guide.png", len(png), f"/api/files/{f['id']}")
    got = client.get(f["url"], **H("user_member"))
    assert got.status_code == 200 and got.content == png
    assert client.get("/api/admin/files", **H("user_admin")).json()[0]["id"] == f["id"]
    assert client.delete(f"/api/admin/files/{f['id']}", **H("user_admin")).status_code == 204


def test_email_guard_and_smtp(monkeypatch):
    with pytest.raises(ValueError):
        mailer.send_email(to=["a@example.com"], subject="Hi", html='<a href="http://insecure.example">x</a>')
    sent = {}
    class FakeSMTP:
        def __init__(self, host, port, timeout): sent.update(host=host, port=port, timeout=timeout)
        def __enter__(self): return self
        def __exit__(self, *args): pass
        def send_message(self, message): sent["subject"] = message["Subject"]
    monkeypatch.setenv("EMAIL_BACKEND", "smtp")
    monkeypatch.setenv("EMAIL_SMTP_HOST", "mail.example.com")
    monkeypatch.setenv("EMAIL_SMTP_PORT", "587")
    monkeypatch.setattr(mailer.smtplib, "SMTP", FakeSMTP)
    mailer.send_email(to=["a@example.com"], subject="Hi", html="<p>Hi</p>")
    assert sent == {"host": "mail.example.com", "port": 587, "timeout": 15, "subject": "Hi"}


@pytest.mark.django_db
def test_trailing_slash_redirects_like_api(client):
    r = client.get("/api/config/?a=1", HTTP_HOST="example.org")
    assert (r.status_code, r["Location"], r.has_header("Content-Type"), r.content) == (
        307, "http://example.org/api/config?a=1", False, b"")
    assert client.get("/api").status_code == 307 and client.get("/api")["Location"].endswith("/api/")
    assert (client.get("/api/nope/").status_code, client.get("/api/nope/").json()) == (404, {"detail": "Not Found"})


def test_proxy_hops_are_configurable(rf, monkeypatch):
    from apps.core.middleware import client_ip
    req = rf.get("/api/config", HTTP_X_FORWARDED_FOR="198.51.100.1, 10.0.0.3", REMOTE_ADDR="10.0.0.2")
    monkeypatch.setenv("RATE_LIMIT_PROXY_HOPS", "2")
    assert client_ip(req) == "198.51.100.1"
    monkeypatch.setenv("RATE_LIMIT_PROXY_HOPS", "0")
    assert client_ip(req) == "10.0.0.2"
