"""Use the Authentik-backed Django session for staff admin; admin role is rechecked on every request."""
from urllib.parse import quote

from django.conf import settings
from django.contrib.auth import get_user_model, logout
from django.http import HttpResponse, HttpResponseRedirect
from django.utils.html import escape
from django.utils.http import url_has_allowed_host_and_scheme

from apps.core.access import effective_role, member_dict

ADMIN_PREFIX = settings.DJANGO_ADMIN_PREFIX


def still_admin(username: str) -> bool:
    m = member_dict(username)
    return bool(m) and m.get("access_state") == "active" and effective_role(m.get("role")) == "admin" and not m.get("deletion_scheduled_for")


def _page(title: str, body: str, status: int = 200) -> HttpResponse:
    return HttpResponse(f'<!doctype html><html><head><meta charset="utf-8"><title>{escape(title)}</title></head>'
                        f'<body style="font-family:Arial,sans-serif;color:#1D3525;background:#FBF8EE;max-width:520px;'
                        f'margin:12vh auto;padding:0 24px"><h1>{escape(title)}</h1>{body}</body></html>', status=status)


def local_admin_login(request):
    nxt = request.GET.get("next") or ADMIN_PREFIX
    if not url_has_allowed_host_and_scheme(nxt, allowed_hosts={request.get_host()}) or not nxt.startswith(ADMIN_PREFIX):
        nxt = ADMIN_PREFIX
    if not request.user.is_authenticated:
        url = f"/sign-in?redirect_url={quote(ADMIN_PREFIX)}"
        return _page("Sign in first", f'<p><a href="{escape(url)}">Sign in to Wild Hound Club</a>, then return to Django Admin.</p>')
    uid = request.user.username
    if not still_admin(uid):
        return _page("Admins only", '<p>Your account is not an admin.</p><p><a href="/">Back to the app</a></p>', 403)
    Model = get_user_model()
    Model.objects.filter(pk=request.user.pk).update(is_staff=True, is_superuser=True)
    request.user.is_staff = request.user.is_superuser = True
    return HttpResponseRedirect(nxt)


class AdminAccessMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if (request.path.startswith(ADMIN_PREFIX) and request.path != ADMIN_PREFIX + "login/"
                and request.user.is_authenticated and not still_admin(request.user.username)):
            get_user_model().objects.filter(pk=request.user.pk).update(is_staff=False, is_superuser=False)
            logout(request)
        return self.get_response(request)
