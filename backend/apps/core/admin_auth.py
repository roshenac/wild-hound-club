"""Django Admin sign-in with the normal Wild Hound (Clerk) admin login. No separate passwords.

/django-admin/login/ reads the Clerk `__session` cookie the React app keeps on this domain, verifies it with the same
JWKS check as the API, and signs the person into Django Admin only if their Wild Hound role is admin. They are mapped
to a Django staff user named after their Clerk user id (unusable password). Every admin request re-checks the role in
the members table, so demoting someone or scheduling their account for deletion removes access straight away."""
from urllib.parse import quote

from django.contrib.auth import get_user_model, login, logout
from django.http import HttpResponse, HttpResponseRedirect
from django.utils.html import escape
from django.utils.http import url_has_allowed_host_and_scheme

from apps.core.access import effective_role, member_dict
from apps.core.api import ApiError
from apps.core.clerk import verify_session_token

from django.conf import settings  # noqa: E402

ADMIN_PREFIX = settings.DJANGO_ADMIN_PREFIX


def still_admin(username: str) -> bool:
    m = member_dict(username)
    return bool(m) and effective_role(m.get("role")) == "admin" and not m.get("deletion_scheduled_for")


def _page(title: str, body: str, status: int = 200) -> HttpResponse:
    html = (f'<!doctype html><html><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">'
            f'<title>{escape(title)}</title></head><body style="font-family:Arial,sans-serif;color:#1D3525;background:#FBF8EE;'
            f'max-width:520px;margin:12vh auto;padding:0 24px"><h1 style="font-size:22px">{escape(title)}</h1>{body}</body></html>')
    return HttpResponse(html, status=status)


def clerk_admin_login(request):
    nxt = request.GET.get("next") or ADMIN_PREFIX
    if not url_has_allowed_host_and_scheme(nxt, allowed_hosts={request.get_host()}) or not nxt.startswith(ADMIN_PREFIX):
        nxt = ADMIN_PREFIX
    sign_in = f"/sign-in?redirect_url={quote(ADMIN_PREFIX)}"
    token = request.COOKIES.get("__session", "")
    claims = None
    if token:
        try:
            claims = verify_session_token(token)
        except ApiError:
            claims = None
    if not claims:
        return _page("Sign in first", f'<p>Django Admin uses your normal Wild Hound Club admin login.</p>'
                     f'<p><a href="{escape(sign_in)}" data-testid="django-admin-sign-in-link">Sign in to Wild Hound Club</a>, '
                     f'then come back to <a href="{ADMIN_PREFIX}">Django Admin</a>.</p>'
                     f'<p style="font-size:13px;color:#5C6B5E">Already signed in? Open the app once so your session refreshes, then try again.</p>')
    uid = claims["sub"]
    if not still_admin(uid):
        return _page("Admins only", "<p>Your Wild Hound Club account is not an admin, so it can't open Django Admin.</p>"
                     '<p><a href="/">Back to the app</a></p>', status=403)
    m = member_dict(uid) or {}
    user, _ = get_user_model().objects.get_or_create(username=uid, defaults={"email": m.get("email") or ""})
    changed = False
    for field, value in (("email", m.get("email") or ""), ("first_name", (m.get("first_name") or "")[:150]),
                         ("last_name", (m.get("last_name") or "")[:150]), ("is_staff", True), ("is_superuser", True), ("is_active", True)):
        if getattr(user, field) != value:
            setattr(user, field, value)
            changed = True
    if user.has_usable_password():
        user.set_unusable_password()
        changed = True
    if changed:
        user.save()
    login(request, user, backend="django.contrib.auth.backends.ModelBackend")
    return HttpResponseRedirect(nxt)


class AdminAccessMiddleware:
    """On every Django Admin request: the signed-in staff user must still be a Wild Hound admin."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if request.path.startswith(ADMIN_PREFIX) and request.user.is_authenticated and not still_admin(request.user.username):
            user = request.user
            logout(request)
            get_user_model().objects.filter(pk=user.pk).update(is_staff=False, is_superuser=False)
        return self.get_response(request)
