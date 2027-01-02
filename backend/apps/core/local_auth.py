"""CSRF/session support and pre-account registration requests."""
import json
import logging

from django.contrib.auth import logout
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.core.validators import validate_email
from django.db import IntegrityError, transaction
from django.http import JsonResponse
from django.middleware.csrf import get_token
from django.views.decorators.csrf import csrf_protect, ensure_csrf_cookie
from django.views.decorators.http import require_http_methods

from apps.core.access import signups_open
from apps.core.push import send_registration_request_notification
from apps.core.registration_email import send_registration_request_email
from apps.data.models import RegistrationRequest as RegistrationRequestRow, User as Member
from models.names import capitalize_name


def _body(request):
    try:
        return json.loads(request.body or b"{}")
    except (ValueError, TypeError):
        return {}


def _error(message, status=400):
    return JsonResponse({"detail": message}, status=status)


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
    if not signups_open():
        return _error("signups_closed", 403)
    data = _body(request)
    email = str(data.get("email", "")).strip().lower()
    first = capitalize_name(str(data.get("first_name", "")))[:150]
    last = capitalize_name(str(data.get("last_name", "")))[:150]
    if len(email) > 254:
        return _error("Enter a valid email address.")
    try:
        validate_email(email)
    except ValidationError:
        return _error("Enter a valid email address.")
    if not first:
        return _error("Enter your first name.")
    try:
        already_registered = (
            Member.objects.filter(email__iexact=email).exists()
            or get_user_model().objects.filter(email__iexact=email).exists()
        )
    except Exception:
        return _error("Could not check whether this email is already registered. Please try again.", 503)
    if already_registered:
        return _error("An account already exists for this email. Please sign in or contact the club team.", 409)
    existing = RegistrationRequestRow.objects.filter(email=email, status="pending").first()
    if existing:
        return JsonResponse({"request_pending": True, "already_pending": True}, status=202)
    already_pending = False
    try:
        with transaction.atomic():
            RegistrationRequestRow.objects.create(first_name=first, last_name=last, email=email)
    except IntegrityError:
        already_pending = True
    if not already_pending:
        try:
            send_registration_request_email(first, last, email)
        except Exception as exc:
            # A mail alert must never stop a member from submitting their request.
            logging.getLogger(__name__).warning("Registration email notification failed (%s)", exc.__class__.__name__)
        try:
            send_registration_request_notification()
        except Exception as exc:
            # Push delivery must never prevent someone from submitting a request.
            logging.getLogger(__name__).warning("Registration push notification failed (%s)", exc.__class__.__name__)
    return JsonResponse({"request_pending": True, "already_pending": already_pending}, status=202)
