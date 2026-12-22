"""Authentik OIDC sign-in, with the app retaining its own Django session."""
import base64
import hashlib
import logging
import os
import secrets
import uuid
from urllib.parse import urlencode, urlsplit

import httpx
import jwt
from django.conf import settings
from django.contrib.auth import get_user_model, login, logout
from django.core.exceptions import ValidationError
from django.core.validators import validate_email
from django.db import IntegrityError, transaction
from django.http import HttpResponse, HttpResponseRedirect, JsonResponse
from django.middleware.csrf import get_token
from django.utils.html import escape
from django.views.decorators.csrf import csrf_protect
from django.views.decorators.http import require_GET, require_http_methods

from apps.core.access import provision_user
from apps.data.models import AuthentikIdentity, RegistrationRequest, User

logger = logging.getLogger(__name__)


def _config():
    values = {
        "discovery_url": os.environ.get("AUTHENTIK_DISCOVERY_URL", "").strip(),
        "client_id": os.environ.get("AUTHENTIK_CLIENT_ID", "").strip(),
        "client_secret": os.environ.get("AUTHENTIK_CLIENT_SECRET", "").strip(),
        "redirect_uri": os.environ.get("AUTHENTIK_REDIRECT_URI", "").strip(),
    }
    if not all(values.values()):
        raise ValueError("Authentik OIDC is not configured")
    return values


def _discovery():
    config = _config()
    response = httpx.get(config["discovery_url"], timeout=10)
    response.raise_for_status()
    metadata = response.json()
    for key in ("issuer", "authorization_endpoint", "token_endpoint", "jwks_uri"):
        if not metadata.get(key):
            raise ValueError("Authentik discovery response is missing required endpoints")
    return config, metadata


def send_registration_invitation(request_id: str, email: str) -> None:
    """Create (or reuse) a single-use Authentik enrollment invitation and email it."""
    api_url = os.environ.get("AUTHENTIK_API_URL", "").strip().rstrip("/")
    api_token = os.environ.get("AUTHENTIK_API_TOKEN", "").strip()
    flow = os.environ.get("AUTHENTIK_ENROLLMENT_FLOW", "").strip()
    if not all((api_url, api_token, flow)):
        raise ValueError("Authentik invitation API is not configured")
    if not api_url.startswith("https://"):
        raise ValueError("Authentik API URL must use HTTPS")

    headers = {"Authorization": f"Bearer {api_token}"}
    base = f"{api_url}/api/v3/stages/invitation/invitations/"
    name = f"whc-{request_id.replace('-', '')}"
    response = httpx.get(base, params={"name": name}, headers=headers, timeout=15)
    response.raise_for_status()
    results = response.json().get("results", [])
    invitation = next((item for item in results if item.get("name") == name), None)
    if invitation is not None:
        old_id = invitation.get("pk") or invitation.get("id")
        if old_id:
            response = httpx.delete(f"{base}{old_id}/", headers=headers, timeout=15)
            response.raise_for_status()
    response = httpx.post(base, json={"name": name, "single_use": True, "flow": flow},
                          headers=headers, timeout=15)
    response.raise_for_status()
    invitation = response.json()
    invitation_id = invitation.get("pk") or invitation.get("id")
    if not invitation_id:
        raise ValueError("Authentik did not return an invitation ID")
    response = httpx.post(f"{base}{invitation_id}/send_email/",
                          json={"email_addresses": [email], "template": "invitation"},
                          headers=headers, timeout=15)
    response.raise_for_status()


def _frontend_url(path="/sign-in", **params):
    base = (os.environ.get("APP_URL") or "").rstrip("/")
    if not base:
        base = "http://localhost:3000"
    parts = urlsplit(path)
    safe_path = path if parts.scheme == "" and path.startswith("/") and not path.startswith("//") else "/sign-in"
    return f"{base}{safe_path}?{urlencode(params)}" if params else f"{base}{safe_path}"


def mock_enabled():
    return settings.DEBUG and os.environ.get("AUTHENTIK_MOCK", "false").strip().lower() in {"1", "true", "yes"}


def _mock_default_email():
    configured = os.environ.get("AUTHENTIK_MOCK_EMAIL", "").strip()
    admin = next((item.strip() for item in os.environ.get("ADMIN_EMAIL", "").split(",") if item.strip()), "")
    return configured or admin or "tester@example.test"


def _mock_settings_page(title):
    return HttpResponse(
        '<!doctype html><html><head><meta charset="utf-8"></head>'
        '<body style="font:16px system-ui;max-width:440px;margin:12vh auto;padding:24px;color:#1D3525;background:#FBF8EE">'
        f'<h1>{escape(title)}</h1><p>This local Authentik mock does not store or change passwords. '
        'Use a real Authentik instance to test password management and recovery.</p>'
        '<p><a href="/">Back to Wild Hound Club</a></p></body></html>'
    )


@require_GET
def login_start(request):
    if mock_enabled():
        redirect = request.GET.get("redirect_url", "/")
        request.session["authentik_mock_redirect"] = redirect if redirect.startswith("/") and not redirect.startswith("//") else "/"
        return HttpResponseRedirect("/api/auth/mock/login")
    try:
        config, metadata = _discovery()
    except Exception as exc:
        logger.error("Authentik OIDC configuration/discovery failed: %s", exc.__class__.__name__)
        return HttpResponseRedirect(_frontend_url("/sign-in", auth_error="unavailable"))
    state, nonce = secrets.token_urlsafe(32), secrets.token_urlsafe(32)
    verifier = secrets.token_urlsafe(64)
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
    redirect = request.GET.get("redirect_url", "/")
    if not redirect.startswith("/") or redirect.startswith("//"):
        redirect = "/"
    request.session["authentik_oidc"] = {"state": state, "nonce": nonce, "verifier": verifier, "redirect": redirect}
    params = {
        "client_id": config["client_id"], "response_type": "code", "scope": "openid profile email",
        "redirect_uri": config["redirect_uri"], "state": state, "nonce": nonce,
        "code_challenge": challenge, "code_challenge_method": "S256",
    }
    return HttpResponseRedirect(f"{metadata['authorization_endpoint']}?{urlencode(params)}")


def _verified_claims(code, pending):
    config, metadata = _discovery()
    response = httpx.post(metadata["token_endpoint"], data={
        "grant_type": "authorization_code", "code": code, "redirect_uri": config["redirect_uri"],
        "code_verifier": pending["verifier"],
    }, auth=(config["client_id"], config["client_secret"]), timeout=15)
    response.raise_for_status()
    token = response.json().get("id_token")
    if not token:
        raise ValueError("Authentik did not return an ID token")
    key = jwt.PyJWKClient(metadata["jwks_uri"], cache_jwk_set=True).get_signing_key_from_jwt(token).key
    claims = jwt.decode(token, key, algorithms=["RS256"], audience=config["client_id"], issuer=metadata["issuer"],
                        options={"require": ["exp", "iat", "sub", "iss", "aud", "nonce"]})
    if not secrets.compare_digest(str(claims.get("nonce", "")), str(pending["nonce"])):
        raise ValueError("Authentik nonce did not match")
    if claims.get("email_verified") is not True:
        raise ValueError("Authentik email is not verified")
    email = str(claims.get("email", "")).strip().lower()
    subject = f"{claims.get('iss', '')}|{claims.get('sub', '')}"
    if not email or len(email) > 254 or not claims.get("sub"):
        raise ValueError("Authentik did not return a verified email and subject")
    return claims, token


def _approved(claims):
    email = claims["email"].lower()
    allowed_admins = {value.strip().lower() for value in os.environ.get("ADMIN_EMAIL", "").split(",") if value.strip()}
    return (email in allowed_admins or User.objects.filter(email__iexact=email).exists()
            or RegistrationRequest.objects.filter(email__iexact=email, status="approved").exists())


def _member_session(claims, store_identity=True):
    subject, email = str(claims["sub"]), str(claims["email"]).lower()
    AuthUser = get_user_model()
    with transaction.atomic():
        identity = AuthentikIdentity.objects.select_related("user").filter(subject=subject).first() if store_identity else None
        if identity:
            auth_user = identity.user
        else:
            if not _approved(claims):
                raise PermissionError("registration_not_approved")
            existing = list(AuthUser.objects.filter(email__iexact=email, is_active=True)[:2])
            if len(existing) > 1:
                raise PermissionError("account_needs_admin_help")
            member = User.objects.filter(email__iexact=email).first()
            auth_user = existing[0] if existing else None
            created_auth_user = False
            if auth_user and member and auth_user.username != member.user_id:
                if AuthUser.objects.filter(username=member.user_id).exclude(pk=auth_user.pk).exists():
                    raise PermissionError("account_needs_admin_help")
                auth_user.username = member.user_id
                auth_user.save(update_fields=["username"])
            if auth_user is None and member is not None:
                auth_user = AuthUser(username=member.user_id, email=email, first_name=member.first_name,
                                     last_name=member.last_name, is_active=True)
                auth_user.set_unusable_password()
                auth_user.save()
                created_auth_user = True
            if auth_user is None:
                auth_user = AuthUser(username=str(uuid.uuid4()), email=email,
                                     first_name=str(claims.get("given_name", ""))[:150],
                                     last_name=str(claims.get("family_name", ""))[:150], is_active=True)
                auth_user.set_unusable_password()
                auth_user.save()
                created_auth_user = True
            if store_identity:
                try:
                    with transaction.atomic():
                        AuthentikIdentity.objects.create(subject=subject, user=auth_user)
                except IntegrityError:
                    identity = AuthentikIdentity.objects.select_related("user").filter(subject=subject).first()
                    if not identity:
                        raise PermissionError("account_needs_admin_help")
                    if created_auth_user and auth_user.pk != identity.user_id:
                        auth_user.delete()
                    auth_user = identity.user

        if not auth_user.is_active:
            raise PermissionError("account_disabled")
        auth_user.email = email
        auth_user.save(update_fields=["email"])
        uid = str(auth_user.username)
        existed = User.objects.filter(user_id=uid).exists()
        if existed:
            User.objects.filter(user_id=uid).update(email=email)
        else:
            allowed_admins = {value.strip().lower() for value in os.environ.get("ADMIN_EMAIL", "").split(",") if value.strip()}
            role = "admin" if email in allowed_admins else "member"
            provision_user(uid, {"email": email, "first_name": auth_user.first_name or str(claims.get("given_name", ""))[:150],
                                 "last_name": auth_user.last_name or str(claims.get("family_name", ""))[:150], "role": role})
        return auth_user, uid, not existed


@csrf_protect
@require_http_methods(["GET", "POST"])
def mock_login(request):
    if not mock_enabled():
        return JsonResponse({"detail": "Not found"}, status=404)
    if request.method == "GET":
        csrf_token = escape(get_token(request))
        default_email = escape(_mock_default_email())
        return HttpResponse(
            '<!doctype html><html><head><meta charset="utf-8"><title>Local Authentik mock</title></head>'
            '<body style="font:16px system-ui;max-width:440px;margin:12vh auto;padding:24px;color:#1D3525;background:#FBF8EE">'
            '<h1>Local Authentik mock</h1><p>Development only. No password is checked or sent anywhere.</p>'
            '<form method="post" action="/api/auth/mock/login">'
            f'<input type="hidden" name="csrfmiddlewaretoken" value="{csrf_token}">'
            f'<p><label>Email<br><input name="email" type="email" required value="{default_email}" style="width:100%;padding:10px"></label></p>'
            '<p><label>First name<br><input name="first_name" value="Test" style="width:100%;padding:10px"></label></p>'
            '<p><label>Last name<br><input name="last_name" value="Member" style="width:100%;padding:10px"></label></p>'
            '<button style="padding:10px 18px">Continue to Wild Hound Club</button></form></body></html>'
        )
    email = request.POST.get("email", "").strip().lower()
    try:
        validate_email(email)
    except ValidationError:
        return JsonResponse({"detail": "Enter a valid email address."}, status=400)
    redirect = request.session.pop("authentik_mock_redirect", "/")
    claims = {
        "iss": "mock-authentik-local", "sub": email, "email": email, "email_verified": True,
        "given_name": request.POST.get("first_name", "Test")[:150],
        "family_name": request.POST.get("last_name", "Member")[:150],
    }
    try:
        auth_user, uid, created = _member_session(claims, store_identity=False)
        login(request, auth_user, backend="django.contrib.auth.backends.ModelBackend")
        if created:
            from apps.accounts.welcome import queue_welcome
            queue_welcome(uid)
        return HttpResponseRedirect(_frontend_url(redirect))
    except PermissionError as exc:
        code = str(exc) if str(exc) in {"registration_not_approved", "account_needs_admin_help", "account_disabled"} else "failed"
        return HttpResponseRedirect(_frontend_url("/sign-in", auth_error=code))


@require_GET
def callback(request):
    pending = request.session.pop("authentik_oidc", None)
    error = request.GET.get("error")
    if error or not pending or not secrets.compare_digest(request.GET.get("state", ""), pending.get("state", "")):
        return HttpResponseRedirect(_frontend_url("/sign-in", auth_error="cancelled" if error == "access_denied" else "failed"))
    try:
        claims, id_token = _verified_claims(request.GET.get("code", ""), pending)
        auth_user, uid, created = _member_session(claims)
        login(request, auth_user, backend="django.contrib.auth.backends.ModelBackend")
        request.session["authentik_id_token"] = id_token
        if created:
            from apps.accounts.welcome import queue_welcome
            queue_welcome(uid)
        return HttpResponseRedirect(_frontend_url(pending.get("redirect", "/")))
    except PermissionError as exc:
        code = str(exc) if str(exc) in {"registration_not_approved", "account_needs_admin_help", "account_disabled"} else "failed"
        return HttpResponseRedirect(_frontend_url("/sign-in", auth_error=code))
    except Exception as exc:
        logger.warning("Authentik OIDC callback failed (%s)", exc.__class__.__name__)
        return HttpResponseRedirect(_frontend_url("/sign-in", auth_error="failed"))


@require_GET
def logout_start(request):
    token = request.session.get("authentik_id_token", "")
    logout(request)
    if mock_enabled():
        return HttpResponseRedirect(_frontend_url("/sign-in"))
    try:
        _, metadata = _discovery()
        endpoint = metadata.get("end_session_endpoint")
        redirect = os.environ.get("AUTHENTIK_LOGOUT_REDIRECT_URI", "").strip()
        if endpoint and redirect:
            params = {"post_logout_redirect_uri": redirect}
            if token:
                params["id_token_hint"] = token
            return HttpResponseRedirect(f"{endpoint}?{urlencode(params)}")
    except Exception as exc:
        logger.warning("Authentik logout redirect unavailable (%s)", exc.__class__.__name__)
    return HttpResponseRedirect(os.environ.get("AUTHENTIK_LOGOUT_REDIRECT_URI", "") or "/sign-in")


@require_GET
def user_settings(request):
    if not request.user.is_authenticated:
        return HttpResponseRedirect("/sign-in")
    if mock_enabled():
        return _mock_settings_page("Local Authentik mock")
    target = os.environ.get("AUTHENTIK_USER_SETTINGS_URL", "").strip()
    if not target.startswith("https://"):
        return JsonResponse({"detail": "Authentik user settings are not configured."}, status=503)
    return HttpResponseRedirect(target)


@require_GET
def password_recovery(request):
    if mock_enabled():
        return _mock_settings_page("Local password recovery")
    target = os.environ.get("AUTHENTIK_RECOVERY_URL", "").strip()
    if not target.startswith("https://"):
        return JsonResponse({"detail": "Authentik password recovery is not configured."}, status=503)
    return HttpResponseRedirect(target)
