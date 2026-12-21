"""Stage 1: sign-in, access levels, member setup, errors, rate limits, storage and email (offline: Clerk tokens are
signed with a test key, Clerk's user lookup and Resend are replaced by fakes; nothing leaves the machine)."""
import time

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa

from apps.core import access, clerk, mailer, middleware
from apps.data.management.commands.seed import seed_all
from apps.data.models import AppConfig, User

KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048)
ADMIN, MEMBER = "admin@example.com", "member@example.com"


def token(sub: str, exp_in: int = 300) -> str:
    return jwt.encode({"sub": sub, "sid": "sess_1", "exp": int(time.time()) + exp_in, "iat": int(time.time())},
                      KEY, algorithm="RS256")


def H(sub: str) -> dict:
    return {"HTTP_AUTHORIZATION": f"Bearer {token(sub)}"}


@pytest.fixture(autouse=True)
def fakes(monkeypatch, tmp_path):
    monkeypatch.setenv("CLERK_SECRET_KEY", "sk_test_fake")
    monkeypatch.setenv("CLERK_PUBLISHABLE_KEY", "pk_test_fake")
    monkeypatch.setenv("ADMIN_EMAIL", ADMIN)
    monkeypatch.setenv("EMAIL_BACKEND", "memory")
    monkeypatch.setenv("STORAGE_BACKEND", "local")
    monkeypatch.setenv("STORAGE_LOCAL_DIR", str(tmp_path / "storage"))
    monkeypatch.delenv("REDIS_URL", raising=False)
    monkeypatch.setattr(clerk, "signing_key", lambda t: KEY.public_key())
    emails = {"user_admin": ADMIN, "user_member": MEMBER}
    monkeypatch.setattr(access, "first_sign_in_facts", lambda uid: {
        "role": "admin" if emails.get(uid, f"{uid}@example.com") == ADMIN else "member",
        "email": emails.get(uid, f"{uid}@example.com"), "first_name": "Ann", "last_name": "T"})

    class SyncThread:  # run the background welcome email inline so the test can see it
        def __init__(self, target, args, daemon):
            self.target, self.args = target, args

        def start(self):
            self.target(*self.args)
    monkeypatch.setattr("apps.accounts.welcome.threading.Thread", SyncThread)
    monkeypatch.setattr(middleware, "_mem", {})
    mailer.outbox.clear()
    mailer._sent_keys.clear()


@pytest.mark.django_db
def test_sign_in_errors(client, monkeypatch):
    assert client.get("/api/milestones").json() == {"detail": "Not signed in"}
    r = client.get("/api/milestones", HTTP_AUTHORIZATION="Bearer nope")
    assert (r.status_code, r.json()) == (401, {"detail": "Invalid or expired session"})
    r = client.get("/api/milestones", HTTP_AUTHORIZATION=f"Bearer {token('user_member', exp_in=-60)}")
    assert r.status_code == 401  # expired
    client.cookies["__session"] = token("user_member")
    assert client.get("/api/milestones").status_code == 200  # Clerk's cookie works too
    monkeypatch.delenv("CLERK_SECRET_KEY")
    assert client.get("/api/skills", **H("user_member")).json() == {"detail": "Clerk is not configured"}


@pytest.mark.django_db(transaction=True)
def test_first_sign_in_roles_and_welcome_once(client):
    seed_all()
    assert client.get("/api/skills", **H("user_member")).status_code == 200
    assert client.get("/api/skills", **H("user_member")).status_code == 200
    u = User.objects.get(user_id="user_member")
    assert (u.role, u.email, u.env, u.membership_status, u.welcome_sent) == ("member", MEMBER, "preview", "none", True)
    assert [m["to"] for m in mailer.outbox] == [[MEMBER]]  # exactly one welcome email
    assert mailer.outbox[0]["key"] == "whc-welcome-user_member"
    r = client.put("/api/admin/config/monthly-skill", '{"slug": "reliable-recalls"}', content_type="application/json",
                   **H("user_member"))
    assert (r.status_code, r.json()) == (403, {"detail": "Not allowed"})
    r = client.put("/api/admin/config/monthly-skill", '{"slug": "reliable-recalls"}', content_type="application/json",
                   **H("user_admin"))
    assert r.status_code == 200 and r.json()["monthly_skill_slug"] == "reliable-recalls"
    assert User.objects.get(user_id="user_admin").role == "admin"  # ADMIN_EMAIL verified address


@pytest.mark.django_db(transaction=True)
def test_signups_closed_and_pending_deletion(client):
    seed_all()
    AppConfig.objects.filter(key="main").update(value={**AppConfig.objects.get(key="main").value, "signups_open": False})
    r = client.get("/api/skills", **H("user_newbie"))
    assert (r.status_code, r.json()) == (403, {"detail": "signups_closed"})
    assert not User.objects.filter(user_id="user_newbie").exists()
    assert client.get("/api/skills", **H("user_admin")).status_code == 200  # admins can always get in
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
    assert client.get("/api/signup-status", REMOTE_ADDR="10.0.0.10").status_code == 200  # per IP
    import redis
    try:
        redis.Redis.from_url("redis://127.0.0.1:6379/15").ping()
    except redis.exceptions.ConnectionError:
        pytest.skip("Redis not running")
    monkeypatch.setenv("REDIS_URL", "redis://127.0.0.1:6379/15")
    monkeypatch.setattr(middleware, "_redis", None)
    redis.Redis.from_url("redis://127.0.0.1:6379/15").flushdb()
    codes = [client.get("/api/signup-status", REMOTE_ADDR="10.0.0.11").status_code for _ in range(4)]
    assert codes == [200, 200, 200, 429]  # shared through Redis (every worker sees the same counts)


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
    assert got.status_code == 200 and got.content == png and got["Content-Disposition"] == 'inline; filename="Guide.png"'
    assert client.get("/api/admin/files", **H("user_admin")).json()[0]["id"] == f["id"]
    assert client.delete(f"/api/admin/files/{f['id']}", **H("user_admin")).status_code == 204
    assert client.get(f["url"], **H("user_member")).json() == {"detail": "File not found"}
    r = client.post("/api/admin/files", {"file": SimpleUploadedFile("a.txt", b"x", content_type="text/plain")}, **H("user_admin"))
    assert r.json() == {"detail": "Upload a JPG, PNG, WebP image or a PDF"}
    r = client.post("/api/admin/files", {"note": "x"}, **H("user_admin"))
    assert r.json()["detail"][0]["loc"] == ["body", "file"]


def test_email_guard_and_resend(monkeypatch):
    from apps.core.api import ApiError
    with pytest.raises(ValueError):
        mailer.send_email(to=["a@example.com"], subject="Hi", html='<a href="http://insecure.example">x</a>')
    monkeypatch.setenv("EMAIL_BACKEND", "resend")
    monkeypatch.delenv("RESEND_API_KEY", raising=False)
    with pytest.raises(ApiError) as e:
        mailer.send_email(to=["a@example.com"], subject="Hi", html="<p>Hi</p>")
    assert e.value.status == 503
    monkeypatch.setenv("RESEND_API_KEY", "re_test")
    monkeypatch.setenv("EMAIL_FROM_ADDRESS", "hello@mail.example.com")
    sent = {}

    class Resp:
        def __init__(self, code, body):
            self.status_code, self._body = code, body

        def json(self):
            return self._body

    def fake_post(url, json, headers, timeout):
        sent.update(url=url, json=json, headers=headers, timeout=timeout)
        return Resp(200, {"id": "email_1"})
    monkeypatch.setattr(mailer.httpx, "post", fake_post)
    assert mailer.send_email(to=["a@example.com"], subject="Hi", html="<p>Hi</p>", idempotency_key="whc-x-1") == "email_1"
    assert sent["url"] == "https://api.resend.com/emails" and sent["headers"]["Idempotency-Key"] == "whc-x-1"
    assert sent["json"]["from"] == "Wild Hound Club <hello@mail.example.com>" and sent["timeout"] == 30
    monkeypatch.setattr(mailer.httpx, "post", lambda *a, **k: Resp(429, {}))
    with pytest.raises(ApiError) as e:
        mailer.send_email(to=["a@example.com"], subject="Hi", html="<p>Hi</p>")
    assert e.value.status == 429


def test_trailing_slash_redirects_like_fastapi(client):
    r = client.get("/api/config/?a=1", HTTP_HOST="example.org")
    assert (r.status_code, r["Location"], r.has_header("Content-Type"), r.content) == (
        307, "http://example.org/api/config?a=1", False, b"")
    assert client.get("/api").status_code == 307 and client.get("/api")["Location"].endswith("/api/")
    assert (client.get("/api/nope/").status_code, client.get("/api/nope/").json()) == (404, {"detail": "Not Found"})


def test_cloudflare_header_trust_is_configurable(rf, monkeypatch):
    from apps.core.middleware import client_ip
    req = rf.get("/api/config", HTTP_CF_CONNECTING_IP="203.0.113.9", REMOTE_ADDR="10.0.0.2")
    assert client_ip(req) == "203.0.113.9"  # default: behind Cloudflare (hosted)
    monkeypatch.setenv("RATE_LIMIT_TRUST_CLOUDFLARE", "false")
    assert client_ip(req) == "10.0.0.2"  # self-hosted without Cloudflare: a sent header is ignored
