"""Authentik OIDC sign-in, with the app retaining its own Django session."""
import base64
import hashlib
import logging
import os
import secrets
import uuid
from datetime import datetime, timedelta, timezone
from urllib.parse import urlencode, urlsplit, urlunsplit

import httpx
import jwt
from django.conf import settings
from django.contrib.auth import get_user_model, login, logout
from django.core.exceptions import ValidationError
from django.core.validators import validate_email
from django.core.mail import EmailMessage
from django.db import IntegrityError, transaction
from django.http import HttpResponseRedirect, JsonResponse
from django.template.loader import render_to_string
from django.views.decorators.http import require_GET

from apps.core.access import provision_user, signups_open
from apps.core.admin_email import send_admin_email
from apps.data.models import AuthentikIdentity, RegistrationRequest, User

logger = logging.getLogger(__name__)


class _OIDCFailure(ValueError):
    """Only fixed diagnostic labels, never provider data or credentials."""


def _config():
    values = {
        "discovery_url": os.environ.get("AUTHENTIK_DISCOVERY_URL", "").strip(),
        "client_id": os.environ.get("AUTHENTIK_CLIENT_ID", "").strip(),
        "client_secret": os.environ.get("AUTHENTIK_CLIENT_SECRET", "").strip(),
        "redirect_uri": os.environ.get("AUTHENTIK_REDIRECT_URI", "").strip(),
    }
    if not all(values.values()):
        raise _OIDCFailure("configuration_missing")
    return values


def _discovery():
    config = _config()
    response = httpx.get(config["discovery_url"], timeout=10)
    response.raise_for_status()
    metadata = response.json()
    for key in ("issuer", "authorization_endpoint", "token_endpoint", "jwks_uri"):
        if not metadata.get(key):
            raise _OIDCFailure("discovery_incomplete")
    return config, metadata


def authentik_api(token=""):
    api_url = os.environ.get("AUTHENTIK_API_URL", "").strip().rstrip("/")
    api_token = token or os.environ.get("AUTHENTIK_API_TOKEN", "").strip()
    if not all((api_url, api_token)):
        raise ValueError("Authentik invitation API is not configured")
    origin = urlsplit(api_url)
    if origin.scheme != "https" or not origin.hostname or origin.username is not None or origin.path or origin.query or origin.fragment:
        raise ValueError("Authentik API URL must be the public HTTPS origin")

    headers = {"Authorization": f"Bearer {api_token}"}
    return f"{api_url}/api/v3/", headers


def _invitation_api():
    base, headers = authentik_api()
    return base + "stages/invitation/invitations/", headers


def add_existing_user_to_members_group(email: str) -> bool:
    """Add an existing Authentik identity to the configured club group. Return False when absent."""
    group_id = os.environ.get("AUTHENTIK_MEMBERS_GROUP_ID", "9a0b62d8-38d1-444b-b0b5-7084d10bd3df").strip()
    uuid.UUID(group_id)
    base, headers = authentik_api()
    response = httpx.get(base + "core/users/", params={"email": email, "include_groups": "true"}, headers=headers, timeout=15)
    response.raise_for_status()
    matches = [user for user in response.json().get("results", [])
               if str(user.get("email", "")).strip().lower() == email.lower()]
    if not matches:
        return False
    if len(matches) != 1:
        raise ValueError("More than one Authentik user has this email address")
    response = httpx.post(base + f"core/groups/{group_id}/add_user/",
                          json={"pk": matches[0]["pk"]}, headers=headers, timeout=15)
    response.raise_for_status()
    return True


def is_existing_user_in_members_group(email: str) -> bool:
    group_id = os.environ.get("AUTHENTIK_MEMBERS_GROUP_ID", "9a0b62d8-38d1-444b-b0b5-7084d10bd3df").strip()
    uuid.UUID(group_id)
    base, headers = authentik_api()
    response = httpx.get(base + "core/users/", params={"email": email, "include_groups": "true"}, headers=headers, timeout=15)
    response.raise_for_status()
    matches = [user for user in response.json().get("results", [])
               if str(user.get("email", "")).strip().lower() == email.lower()]
    if len(matches) != 1:
        return False
    # The user list serializer returns group UUIDs in `groups`. Checking that
    # field avoids relying on the group detail serializer's user ID format.
    return group_id in {str(value) for value in matches[0].get("groups", [])}


def authentik_user_exists(email: str) -> bool:
    """Return whether Authentik already has an account with this email."""
    base, headers = authentik_api()
    response = httpx.get(base + "core/users/", params={"email": email}, headers=headers, timeout=15)
    response.raise_for_status()
    return any(str(user.get("email", "")).strip().casefold() == email.casefold()
               for user in response.json().get("results", []))


class InvitationAccessDenied(Exception):
    """A forbidden DELETE cannot distinguish a consumed invitation from a live one."""

    def __init__(self, invitation_id):
        super().__init__("Invitation revocation denied")
        self.invitation_id = invitation_id


def revoke_registration_invitation(record: RegistrationRequest) -> None:
    invitation_id = record.authentik_invitation_id
    if not invitation_id:
        return
    base, headers = _invitation_api()
    response = httpx.delete(f"{base}{invitation_id}/", headers=headers, timeout=15)
    if response.status_code == 403:
        if record.invitation_expires_at and record.invitation_expires_at <= datetime.now(timezone.utc):
            return
        raise InvitationAccessDenied(invitation_id)
    if response.status_code != 404:  # Already consumed or expired.
        response.raise_for_status()


def _invitation_url(invitation_id: uuid.UUID) -> str:
    configured = os.environ.get("AUTHENTIK_ENROLLMENT_URL", "").strip()
    parts = urlsplit(configured)
    if (parts.scheme != "https" or not parts.hostname or parts.username is not None or parts.password is not None
            or not parts.path.startswith("/if/flow/") or parts.query or parts.fragment):
        raise ValueError("AUTHENTIK_ENROLLMENT_URL must be the HTTPS enrollment flow URL")
    return urlunsplit((parts.scheme, parts.netloc, parts.path,
                       urlencode({"itoken": str(invitation_id)}), ""))


def _send_registration_invitation_email(registration: RegistrationRequest, invitation_id: uuid.UUID) -> None:
    """Send a WHC-branded link while Authentik retains control of the invitation and enrollment."""
    if not settings.AUTHENTIK_INVITATION_EMAIL_ENABLED:
        raise RuntimeError("Wild Hound Authentik invitation email is disabled")
    validate_email(registration.email)
    context = {
        "first_name": registration.first_name.strip(),
        "email": registration.email,
        "invitation_url": _invitation_url(invitation_id),
    }
    message = EmailMessage(
        subject="You’re invited to join Wild Hound Club",
        body=render_to_string("core/emails/member_invitation.html", context),
        from_email=settings.DEFAULT_FROM_EMAIL,
        to=[registration.email],
        headers={"Message-ID": f"<whc-invitation-{registration.pk}@{settings.DEFAULT_FROM_EMAIL.rsplit('@', 1)[-1]}>",
                 "X-Wild-Hound-Invitation": str(registration.pk)},
    )
    message.content_subtype = "html"
    if message.send(fail_silently=False) != 1:
        raise RuntimeError("Invitation email was not accepted by SMTP")


def send_registration_invitation(registration: RegistrationRequest) -> None:
    """Create an Authentik invite and email its one-use enrollment link through WHC SMTP."""
    if registration.status != "approved":
        raise ValueError("Registration must be approved before sending an invitation")
    request_id = str(registration.id)
    email = registration.email
    flow = str(uuid.UUID(os.environ.get("AUTHENTIK_ENROLLMENT_FLOW", "").strip()))
    base, headers = _invitation_api()
    name = f"whc-{request_id.replace('-', '')}"
    # The club flow prompts only for the password. Bind identity to the reviewed request.
    expires = datetime.now(timezone.utc) + timedelta(days=1)
    payload = {
        "name": name,
        "single_use": True,
        "flow": flow,
        "expires": expires.isoformat(),
        "fixed_data": {
            "email": email,
            "username": email if len(email) <= 150 else name,
            "name": f"{registration.first_name} {registration.last_name}".strip(),
        },
    }
    # Serialize replacements, including retries from a stale admin tab. Commit
    # the ID before requesting mail so a failed delivery can still be revoked.
    operation = "create"
    try:
        with transaction.atomic():
            current = RegistrationRequest.objects.select_for_update().get(
                pk=registration.pk, status="approved", email=email,
            )
            if current.authentik_invitation_id:
                operation = "revoke"
                revoke_registration_invitation(current)
            operation = "create"
            response = httpx.post(base, json=payload, headers=headers, timeout=15)
            response.raise_for_status()
            invitation = response.json()
            invitation_id = uuid.UUID(str(invitation.get("pk") or invitation.get("id")))
            current.authentik_invitation_id = invitation_id
            # Older rows have no reliable expiry. Never infer it from approval time.
            returned_expiry = invitation.get("expires", expires.isoformat())
            current.invitation_expires_at = (
                datetime.fromisoformat(returned_expiry) if returned_expiry else None
            )
            current.save(update_fields=["authentik_invitation_id", "invitation_expires_at"])

        operation = "send_email"
        _send_registration_invitation_email(registration, invitation_id)
    except InvitationAccessDenied:
        logger.warning("Authentik invitation revoke denied for registration %s (HTTP 403)", request_id)
        raise
    except httpx.HTTPStatusError as exc:
        logger.warning("Authentik invitation %s failed for registration %s (HTTP %s)",
                       operation, request_id, exc.response.status_code)
        raise
    except Exception as exc:
        if operation == "send_email":
            logger.warning("Wild Hound invitation email failed for registration %s (%s)",
                           request_id, exc.__class__.__name__)
        raise


def _frontend_url(path="/sign-in", **params):
    base = (os.environ.get("APP_URL") or "").rstrip("/")
    parts = urlsplit(path)
    safe_path = path if parts.scheme == "" and path.startswith("/") and not path.startswith("//") else "/sign-in"
    return f"{base}{safe_path}?{urlencode(params)}" if params else f"{base}{safe_path}"


@require_GET
def login_start(request):
    email = request.GET.get("email", "").strip().lower()
    if request.GET.get("reauth") != "1":
        try:
            registered = bool(email) and is_existing_user_in_members_group(email)
        except Exception as exc:
            if isinstance(exc, httpx.HTTPStatusError):
                logger.error("Authentik membership check failed: HTTP %s", exc.response.status_code)
            elif isinstance(exc, httpx.RequestError):
                logger.error("Authentik membership check failed: network error (%s)", exc.__class__.__name__)
            else:
                logger.error("Authentik membership check failed: %s", exc.__class__.__name__)
            return HttpResponseRedirect(_frontend_url("/sign-in", auth_error="unavailable"))
        if not registered:
            return HttpResponseRedirect(_frontend_url("/sign-in", auth_error="not_wildhound_member"))
    try:
        config, metadata = _discovery()
    except Exception as exc:
        if isinstance(exc, httpx.HTTPStatusError):
            logger.error("Authentik OIDC discovery failed: HTTP %s", exc.response.status_code)
        elif isinstance(exc, httpx.RequestError):
            logger.error("Authentik OIDC discovery failed: network error (%s)", exc.__class__.__name__)
        elif isinstance(exc, _OIDCFailure):
            logger.error("Authentik OIDC discovery failed: %s", exc)
        else:
            logger.error("Authentik OIDC configuration/discovery failed: %s", exc.__class__.__name__)
        return HttpResponseRedirect(_frontend_url("/sign-in", auth_error="unavailable"))
    state, nonce = secrets.token_urlsafe(32), secrets.token_urlsafe(32)
    verifier = secrets.token_urlsafe(64)
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
    redirect = request.GET.get("redirect_url", "/")
    if not redirect.startswith("/") or redirect.startswith("//"):
        redirect = "/"
    request.session["authentik_oidc"] = {
        "state": state, "nonce": nonce, "verifier": verifier, "redirect": redirect,
        "email": email, "remember": request.GET.get("remember") == "1",
    }
    params = {
        "client_id": config["client_id"], "response_type": "code", "scope": "openid profile email",
        "redirect_uri": config["redirect_uri"], "state": state, "nonce": nonce,
        "code_challenge": challenge, "code_challenge_method": "S256",
    }
    if email:
        params["login_hint"] = email
    # Authentik 2026.11 can execute the authentication flow twice for
    # `prompt=login`. A short positive max_age avoids that bug while still
    # requiring recent authentication for account access.
    params["max_age"] = "30"
    if request.GET.get("reauth") == "1" and request.user.is_authenticated:
        request.session["authentik_oidc"]["reauth_uid"] = request.user.username
    return HttpResponseRedirect(f"{metadata['authorization_endpoint']}?{urlencode(params)}")


@require_GET
def enrollment_start(request):
    """Send public signups to the separately configured Authentik enrollment flow."""
    if not signups_open():
        return HttpResponseRedirect(_frontend_url("/sign-up", signup_error="closed"))
    email = request.GET.get("email", "").strip().lower()
    try:
        validate_email(email)
    except ValidationError:
        return HttpResponseRedirect(_frontend_url("/sign-in", auth_error="email_required"))
    try:
        if User.objects.filter(email__iexact=email).exists() or authentik_user_exists(email):
            return HttpResponseRedirect(_frontend_url("/sign-in", auth_error="email_already_registered"))
    except Exception as exc:
        logger.warning("Could not check registration email against Authentik (%s)", exc.__class__.__name__)
        return HttpResponseRedirect(_frontend_url("/sign-in", auth_error="unavailable"))
    configured = os.environ.get("AUTHENTIK_PUBLIC_ENROLLMENT_URL", "").strip()
    parts = urlsplit(configured)
    if (parts.scheme != "https" or not parts.hostname or parts.username is not None or parts.password is not None
            or not parts.path.startswith("/if/flow/") or parts.query or parts.fragment):
        logger.error("Public Authentik enrollment flow URL is missing or invalid")
        return HttpResponseRedirect(_frontend_url("/sign-up", signup_error="unavailable"))
    return HttpResponseRedirect(urlunsplit((parts.scheme, parts.netloc, parts.path, "", "")))


def _verified_claims(code, pending):
    config, metadata = _discovery()
    response = httpx.post(metadata["token_endpoint"], data={
        "grant_type": "authorization_code", "code": code, "redirect_uri": config["redirect_uri"],
        "code_verifier": pending["verifier"],
    }, auth=(config["client_id"], config["client_secret"]), timeout=15)
    response.raise_for_status()
    token = response.json().get("id_token")
    if not token:
        raise _OIDCFailure("id_token_missing")
    key = jwt.PyJWKClient(metadata["jwks_uri"], cache_jwk_set=True).get_signing_key_from_jwt(token).key
    claims = jwt.decode(token, key, algorithms=["RS256"], audience=config["client_id"], issuer=metadata["issuer"],
                        options={"require": ["exp", "iat", "sub", "iss", "aud", "nonce"]})
    if not secrets.compare_digest(str(claims.get("nonce", "")), str(pending["nonce"])):
        raise _OIDCFailure("nonce_mismatch")
    if "email_verified" not in claims:
        raise _OIDCFailure("email_verified_missing")
    if claims["email_verified"] is False:
        raise _OIDCFailure("email_verified_false")
    if claims["email_verified"] is not True:
        raise _OIDCFailure("email_verified_invalid_type")
    email = str(claims.get("email", "")).strip().lower()
    if not email or len(email) > 254 or not isinstance(claims.get("sub"), str) or not claims["sub"].strip():
        raise _OIDCFailure("email_or_subject_invalid")
    return claims, token


def _registration_names(email):
    # Authentik may return the entire display name as given_name. Use the
    # original fields as a pair, including an intentionally empty surname.
    return (RegistrationRequest.objects.select_for_update().filter(email__iexact=email, status="approved")
            .order_by("-reviewed_at", "-created_at", "-pk")
            .values_list("first_name", "last_name").first())


def _schedule_first_member_login_email(email: str, first_name: str, last_name: str) -> None:
    name = " ".join(part for part in (first_name.strip(), last_name.strip()) if part)
    base_url = os.environ.get("APP_URL", "https://wildhound.club").strip().rstrip("/")
    body = (
        "A new member has completed their first Wild Hound Club sign-in.\n\n"
        f"Name: {name or 'Not provided'}\n"
        f"Email: {email}\n\n"
        f"View members in the admin dashboard: {base_url}/admin"
    )
    transaction.on_commit(lambda: send_admin_email("New Wild Hound Club member signed in", body))


def _member_session(claims):
    """Only a validated OIDC subject can reopen an existing account."""
    subject = str(claims["sub"])
    email = str(claims["email"]).strip().lower()
    issuer = claims.get("iss", "")
    AuthUser = get_user_model()
    admins = {e.strip().lower() for e in os.environ.get("ADMIN_EMAIL", "").split(",") if e.strip()}
    bootstrap = email in admins and subject == os.environ.get("ADMIN_AUTHENTIK_SUBJECT", "").strip()
    with transaction.atomic():
        identity = AuthentikIdentity.objects.select_for_update().filter(subject=subject).first()
        if identity:
            auth = identity.user
            member = User.objects.filter(pk=auth.username).first()
            if not auth.is_active or (member and member.access_state != "active"):
                raise PermissionError("account_disabled")
            if (not member or member.email.lower() != email or auth.email.lower() != email
                    or (identity.issuer and identity.issuer != issuer)):
                raise PermissionError("account_needs_admin_help")
            # Existing links predate issuer storage. Pin once after all checks.
            if issuer and not identity.issuer:
                identity.issuer = issuer
                identity.save(update_fields=["issuer"])
            return auth, member.pk, False

        # Lock approval before checking for competing initial sign-ins.
        names = _registration_names(email)
        member = User.objects.select_for_update().filter(email__iexact=email).first()
        if member and member.access_state != "active":
            raise PermissionError("account_disabled")
        if member:
            # Existing Authentik accounts approved into the club group are
            # pre-provisioned locally by the admin approval flow. Link their
            # verified OIDC subject on first sign-in, after rechecking group access.
            if AuthUser.objects.filter(email__iexact=email).exists():
                raise PermissionError("account_needs_admin_help")
            if not is_existing_user_in_members_group(email):
                raise PermissionError("registration_not_approved")
            auth = AuthUser(username=member.user_id, email=email,
                            first_name=member.first_name, last_name=member.last_name, is_active=True)
            auth.set_unusable_password()
            auth.save()
            try:
                AuthentikIdentity.objects.create(subject=subject, issuer=issuer, user=auth)
            except IntegrityError:
                raise PermissionError("account_needs_admin_help") from None
            if member.role == "member":
                _schedule_first_member_login_email(email, member.first_name, member.last_name)
            return auth, member.user_id, True
        if AuthUser.objects.filter(email__iexact=email).exists():
            raise PermissionError("account_needs_admin_help")
        if email in admins and not bootstrap:
            raise PermissionError("account_needs_admin_help")
        # Existing admin-approved invitations are already authorized by the
        # approval record. Public self-enrollment has no such record, so it
        # must prove group membership before a local member account is created.
        if not bootstrap and names is None and not is_existing_user_in_members_group(email):
            raise PermissionError("not_wildhound_member")
        first, last = names or (claims.get("given_name") or claims.get("first_name") or "",
                                claims.get("family_name") or claims.get("last_name") or "")
        if not names and not first and claims.get("name"):
            name_parts = str(claims["name"]).strip().split(maxsplit=1)
            first, last = name_parts[0], name_parts[1] if len(name_parts) > 1 else ""
        auth = AuthUser(username=str(uuid.uuid4()), email=email,
                        first_name=str(first)[:150], last_name=str(last)[:150], is_active=True)
        auth.set_unusable_password()
        auth.save()
        try:
            AuthentikIdentity.objects.create(subject=subject, issuer=issuer, user=auth)
        except IntegrityError:
            raise PermissionError("account_needs_admin_help") from None
        provision_user(auth.username, {"email": email, "first_name": auth.first_name,
                                       "last_name": auth.last_name, "role": "admin" if bootstrap else "member"})
        if not bootstrap:
            _schedule_first_member_login_email(email, auth.first_name, auth.last_name)
        return auth, auth.username, True


@require_GET
def callback(request):
    from apps.core.audit import record
    pending = request.session.pop("authentik_oidc", None)
    error = request.GET.get("error")
    if error or not pending or not secrets.compare_digest(request.GET.get("state", ""), pending.get("state", "")):
        record("login.cancelled" if error == "access_denied" else "login.failed", 403)
        return HttpResponseRedirect(_frontend_url("/sign-in", auth_error="cancelled" if error == "access_denied" else "failed"))
    stage = "verify_identity"
    try:
        claims, id_token = _verified_claims(request.GET.get("code", ""), pending)
        expected_email = str(pending.get("email", "")).strip().lower()
        claimed_email = str(claims.get("email", "")).strip().lower()
        if expected_email and claimed_email != expected_email:
            return HttpResponseRedirect(_frontend_url("/sign-in", auth_error="account_mismatch"))
        stamp = claims.get("auth_time")
        expected = pending.get("reauth_uid")
        if expected:
            if (not request.user.is_authenticated or request.user.username != expected or
                    not AuthentikIdentity.objects.filter(user=request.user, subject=str(claims["sub"])).exists()):
                raise PermissionError("account_needs_admin_help")
            if type(stamp) not in (int, float) or not -30 <= datetime.now(timezone.utc).timestamp() - stamp <= 600:
                return HttpResponseRedirect(_frontend_url("/account", verification="failed"))
        stage = "link_member"
        auth_user, uid, created = _member_session(claims)
        stage = "create_session"
        login(request, auth_user, backend="django.contrib.auth.backends.ModelBackend")
        if pending.get("remember") is True:
            request.session.set_expiry(30 * 24 * 60 * 60)
        record("login", 200, uid, uid)
        if expected:
            request.session.cycle_key()
        request.session["whc_verified_at"] = stamp if type(stamp) in (int, float) else None
        request.session["authentik_id_token"] = id_token
        if created:
            stage = "welcome"
            from apps.accounts.welcome import queue_welcome
            queue_welcome(uid)
        return HttpResponseRedirect(_frontend_url(pending.get("redirect", "/")))
    except PermissionError as exc:
        record("login.denied", 403)
        code = str(exc) if str(exc) in {"registration_not_approved", "account_needs_admin_help", "account_disabled"} else "failed"
        return HttpResponseRedirect(_frontend_url("/sign-in", auth_error=code))
    except Exception as exc:
        record("login.failed", 400)
        reason = str(exc) if isinstance(exc, _OIDCFailure) else type(exc).__name__
        logger.warning("Authentik OIDC callback failed (stage=%s, reason=%s)", stage, reason)
        return HttpResponseRedirect(_frontend_url("/sign-in", auth_error="failed"))


@require_GET
def logout_start(request):
    token = request.session.get("authentik_id_token", "")
    from apps.core.audit import record
    if request.user.is_authenticated:
        record("logout", 200, request.user.username, request.user.username)
    logout(request)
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
    target = os.environ.get("AUTHENTIK_USER_SETTINGS_URL", "").strip()
    if not target:
        discovery = urlsplit(os.environ.get("AUTHENTIK_DISCOVERY_URL", "").strip())
        if discovery.scheme == "https" and discovery.hostname and discovery.username is None:
            target = urlunsplit((discovery.scheme, discovery.netloc, "/if/user/", "", "#/settings"))
    if not target.startswith("https://"):
        return JsonResponse({"detail": "Authentik user settings are not configured."}, status=503)
    return HttpResponseRedirect(target)


@require_GET
def password_recovery(request):
    target = os.environ.get("AUTHENTIK_RECOVERY_URL", "").strip()
    if not target:
        discovery = urlsplit(os.environ.get("AUTHENTIK_DISCOVERY_URL", "").strip())
        if discovery.scheme == "https" and discovery.hostname and discovery.username is None:
            target = urlunsplit((discovery.scheme, discovery.netloc,
                                 "/if/flow/wildhound-recovery-flow/", "", ""))
    if not target.startswith("https://"):
        return JsonResponse({"detail": "Authentik password recovery is not configured."}, status=503)
    return HttpResponseRedirect(target)


@require_GET
def password_change(request):
    if not request.user.is_authenticated:
        return HttpResponseRedirect("/sign-in")
    target = os.environ.get("AUTHENTIK_PASSWORD_CHANGE_URL", "").strip()
    if not target:
        discovery = urlsplit(os.environ.get("AUTHENTIK_DISCOVERY_URL", "").strip())
        if discovery.scheme == "https" and discovery.hostname and discovery.username is None:
            target = urlunsplit((discovery.scheme, discovery.netloc,
                                 "/if/flow/default-password-change/", "", ""))
    if not target.startswith("https://"):
        return JsonResponse({"detail": "Authentik password change is not configured."}, status=503)
    return HttpResponseRedirect(target)
