"""First-party email and password authentication using Django sessions."""
import json
import logging
import os
import uuid

from django.contrib.auth import authenticate, get_user_model, login, logout, update_session_auth_hash
from django.contrib.auth.tokens import default_token_generator
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.http import JsonResponse
from django.middleware.csrf import get_token
from django.utils.encoding import force_bytes, force_str
from django.utils.http import urlsafe_base64_decode, urlsafe_base64_encode
from django.views.decorators.csrf import csrf_protect, ensure_csrf_cookie
from django.views.decorators.http import require_http_methods

from apps.core.access import signups_open
from apps.data.models import User

logger = logging.getLogger(__name__)


def _body(request):
    try:
        return json.loads(request.body or b"{}")
    except (ValueError, TypeError):
        return {}


def _error(message, status=400):
    return JsonResponse({"detail": message}, status=status)


def _password_error(password, user=None):
    try:
        validate_password(password, user)
    except ValidationError as exc:
        return "; ".join(exc.messages)
    return None


@ensure_csrf_cookie
def csrf(request):
    return JsonResponse({"csrfToken": get_token(request)})


@csrf_protect
@require_http_methods(["GET", "POST"])
def session(request):
    if request.method == "GET":
        return JsonResponse({"authenticated": request.user.is_authenticated,
                             "user_id": request.user.username if request.user.is_authenticated else None})
    logout(request)
    return JsonResponse({"authenticated": False})


@csrf_protect
@require_http_methods(["POST"])
def register(request):
    data = _body(request)
    email = str(data.get("email", "")).strip().lower()
    password = str(data.get("password", ""))
    first = str(data.get("first_name", "")).strip()[:150]
    last = str(data.get("last_name", "")).strip()[:150]
    if "@" not in email or len(email) > 254:
        return _error("Enter a valid email address.")
    Model = get_user_model()
    existing_member = User.objects.filter(email__iexact=email).first()
    if not signups_open() and not existing_member and email not in {x.strip().lower() for x in os.environ.get("ADMIN_EMAIL", "").split(",") if x.strip()}:
        return _error("signups_closed", 403)
    uid = existing_member.user_id if existing_member else str(uuid.uuid4())
    user = Model.objects.filter(email__iexact=email).first()
    if user and user.is_active and user.has_usable_password():
        return _error("An account with this email already exists. Sign in or reset your password.", 409)
    if user:
        user.username = uid
        user.email = email
        user.first_name = first
        user.last_name = last
        user.is_active = False
    else:
        user = Model(username=uid, email=email, first_name=first, last_name=last, is_active=False)
    issue = _password_error(password, user)
    if issue:
        return _error(issue)
    user.set_password(password)
    user.save()
    token = default_token_generator.make_token(user)
    encoded_uid = urlsafe_base64_encode(force_bytes(uid))
    base = os.environ.get("APP_URL", "http://localhost:3000").rstrip("/")
    link = f"{base}/verify-email?uid={encoded_uid}&token={token}"
    link_html = f'<a href="{link}">verify your email</a>' if base.startswith("https://") else link
    try:
        from apps.core.mailer import send_email
        send_email(to=[email], subject="Confirm your Wild Hound Club email",
                   html=f"<p>Open this link to finish creating your account: {link_html}</p>",
                   idempotency_key=f"whc-verify-{uid}-{token}")
    except Exception as exc:
        user.delete()
        logger.error("account verification email failed (%s)", exc.__class__.__name__)
        return _error("We couldn't send the verification email. Please try again later.", 503)
    return JsonResponse({"verification_required": True}, status=201)


@csrf_protect
@require_http_methods(["POST"])
def verify_email(request):
    data = _body(request)
    try:
        uid = force_str(urlsafe_base64_decode(data.get("uid", "")))
        user = get_user_model().objects.get(username=uid, is_active=False)
    except Exception:
        return _error("This verification link is invalid or has expired.", 400)
    if not default_token_generator.check_token(user, str(data.get("token", ""))):
        return _error("This verification link is invalid or has expired.", 400)
    email = user.email.lower()
    admins = {x.strip().lower() for x in os.environ.get("ADMIN_EMAIL", "").split(",") if x.strip()}
    role = "admin" if email in admins else "member"
    existing = User.objects.filter(email__iexact=email).first()
    if not signups_open() and not existing and role != "admin":
        return _error("signups_closed", 403)
    if existing:
        User.objects.filter(user_id=existing.user_id).update(email=email, first_name=user.first_name or existing.first_name,
                                                              last_name=user.last_name or existing.last_name,
                                                              role=existing.role or role, env="selfhosted")
        user.username = existing.user_id
        user.save(update_fields=["username"])
    else:
        User.objects.create(user_id=uid, email=email, first_name=user.first_name, last_name=user.last_name,
                            phone="", country="United Kingdom", role=role, env="selfhosted", membership_status="none")
    user.is_active = True
    user.save(update_fields=["is_active"])
    login(request, user, backend="django.contrib.auth.backends.ModelBackend")
    from apps.accounts.welcome import queue_welcome
    queue_welcome(user.username)
    return JsonResponse({"authenticated": True, "user_id": user.username})


@csrf_protect
@require_http_methods(["POST"])
def sign_in(request):
    data = _body(request)
    email, password = str(data.get("email", "")).strip().lower(), str(data.get("password", ""))
    candidate = get_user_model().objects.filter(email__iexact=email, is_active=True).first()
    user = authenticate(request, username=candidate.username, password=password) if candidate else None
    if not user or not user.is_active:
        return _error("Email or password is incorrect.", 401)
    login(request, user)
    return JsonResponse({"authenticated": True, "user_id": user.username})


@csrf_protect
@require_http_methods(["POST"])
def change_password(request):
    if not request.user.is_authenticated:
        return _error("Sign in to change your password.", 401)
    data = _body(request)
    if not request.user.check_password(str(data.get("current_password", ""))):
        return _error("Current password is incorrect.", 400)
    password = str(data.get("new_password", ""))
    issue = _password_error(password, request.user)
    if issue:
        return _error(issue)
    request.user.set_password(password)
    request.user.save(update_fields=["password"])
    update_session_auth_hash(request, request.user)
    return JsonResponse({"ok": True})


@csrf_protect
@require_http_methods(["POST"])
def reset_request(request):
    email = str(_body(request).get("email", "")).strip().lower()
    user = get_user_model().objects.filter(email__iexact=email, is_active=True).first()
    # Always return the same message so callers cannot enumerate accounts.
    if user:
        uid = urlsafe_base64_encode(force_bytes(user.username))
        token = default_token_generator.make_token(user)
        base = os.environ.get("APP_URL", "http://localhost:3000").rstrip("/")
        link = f"{base}/reset-password?uid={uid}&token={token}"
        try:
            from apps.core.mailer import send_email
            link_html = f'<a href="{link}">this link</a>' if base.startswith("https://") else link
            send_email(to=[user.email], subject="Reset your Wild Hound Club password",
                       html=f'<p>Open {link_html} to choose a new password.</p>',
                       idempotency_key=f"whc-password-reset-{uid}-{token}")
        except Exception as exc:
            logger.error("password reset email failed (%s)", exc.__class__.__name__)
    return JsonResponse({"detail": "If an account exists for that email, a reset link has been sent."})


@csrf_protect
@require_http_methods(["POST"])
def reset_confirm(request):
    data = _body(request)
    try:
        user = get_user_model().objects.get(username=force_str(urlsafe_base64_decode(data.get("uid", ""))))
    except Exception:
        return _error("This reset link is invalid or has expired.", 400)
    password = str(data.get("password", ""))
    if not default_token_generator.check_token(user, str(data.get("token", ""))):
        return _error("This reset link is invalid or has expired.", 400)
    issue = _password_error(password, user)
    if issue:
        return _error(issue)
    user.set_password(password)
    user.save(update_fields=["password"])
    return JsonResponse({"detail": "Password updated. You can now sign in."})
