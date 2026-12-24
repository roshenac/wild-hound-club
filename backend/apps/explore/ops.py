"""Sign-ups and waiting list. Same contract as FastAPI's routers/waitlist.py:
admins can close new sign-ups; while closed, people join an interest waiting list instead (public, no account)."""
import logging
import uuid
from datetime import datetime, timedelta, timezone

import httpx

from django.core import signing
from django.db import IntegrityError, transaction
from django.db.models import Exists, OuterRef

from apps.community.packs import km, postcode_point
from apps.content.views import _is_uuid
from apps.core.access import provision_user, signups_open
from apps.core.api import ApiError, api_path, endpoint, row
from apps.core.middleware import client_ip
from apps.core import authentik
from apps.data.models import (RegistrationRequest as RegistrationRequestRow, User, WaitlistAttempt,
                              WaitlistEntry as EntryRow)
from apps.training.catalogue import get_config, set_config
from models.waitlist import (ConfirmMissingInvitation, RegistrationRequest as RegistrationRequestDoc, SignupAdmin, SignupStatus, WaitlistArea,
                             WaitlistEntry, WaitlistIn, WaitlistMap, WaitlistOut)

logger = logging.getLogger(__name__)

PER_IP_PER_HOUR = 10
PACK_RADIUS_KM = 15
MIN_PACK = 2  # same as Find Your Pack


def now() -> datetime:
    return datetime.now(timezone.utc)


# ---------- sign-ups and waiting list ----------
@endpoint("GET", response=SignupStatus)
def signup_status(request):
    return SignupStatus(open=signups_open())


def record_attempt(ip: str, per_hour: int) -> bool:
    """Log one waiting-list attempt for this IP. False (nothing logged) once the hourly limit is reached.
    Rows older than 24h are cleared here."""
    t = now()
    with transaction.atomic():
        WaitlistAttempt.objects.filter(at__lt=t - timedelta(hours=24)).delete()
        if WaitlistAttempt.objects.filter(ip=ip, at__gte=t - timedelta(hours=1)).count() >= per_hour:
            return False
        WaitlistAttempt.objects.create(ip=ip, at=t)
        return True


def join(email: str, fields: dict) -> tuple[dict, bool]:
    """Upsert the live entry for this email (one live entry per email). Returns (entry, created)."""
    data = {**fields, "email": email, "updated_at": now()}
    for _ in range(2):
        try:
            with transaction.atomic():
                if EntryRow.objects.filter(email=email, removed=False).update(**data):
                    return row(EntryRow.objects.get(email=email, removed=False)), False
                return row(EntryRow.objects.create(**data)), True
        except IntegrityError:  # a simultaneous first join: the second becomes an update
            continue
    return row(EntryRow.objects.get(email=email, removed=False)), False


@endpoint("POST", body=WaitlistIn, response=WaitlistOut)
def join_waitlist(request):
    body = request.payload
    # the same visitor address as the rest of Django's rate limits (FastAPI trusted the client-supplied left-most
    # X-Forwarded-For entry, which let anyone dodge the hourly limit)
    if not record_attempt(client_ip(request), PER_IP_PER_HOUR):
        raise ApiError(429, "Too many requests — please try again later")
    _, created = join(body.email.lower(), body.model_dump(exclude={"email"}))
    return WaitlistOut(ok=True, already=not created)


def waitlist() -> list[dict]:
    return [row(e) for e in EntryRow.objects.filter(removed=False).order_by("created_at")[:5000]]


def _district(pc: str) -> str:  # "S10 2TN" / "s102tn" / "S10" -> "S10"
    p = "".join(pc.split()).upper()
    return p[:-3] if len(p) >= 5 else p


@endpoint("GET", access="admin", response=WaitlistMap)
def waitlist_map(request):
    """Waiting-list people grouped by postcode district, with how many are close enough to form a pack."""
    groups: dict[str, list[str]] = {}
    unplaced = 0
    for d in waitlist():
        dist = _district(d.get("postcode", "")) if d.get("postcode") else ""
        if dist:
            groups.setdefault(dist, []).append(d["name"])
        else:
            unplaced += 1
    pts = {}
    for dist, names in groups.items():
        p = postcode_point(dist)
        if p:
            pts[dist] = p
        else:
            unplaced += len(names)
    areas = []
    for dist, (lat, lng) in pts.items():
        nearby = sum(len(groups[o]) for o, q in pts.items() if km((lat, lng), q) <= PACK_RADIUS_KM)
        areas.append(WaitlistArea(district=dist, lat=lat, lng=lng, count=len(groups[dist]), nearby=nearby,
                                  pack_ready=nearby >= MIN_PACK, names=groups[dist][:20]))
    return WaitlistMap(areas=sorted(areas, key=lambda a: -a.nearby), unplaced=unplaced, radius_km=PACK_RADIUS_KM, min_pack=MIN_PACK)


@endpoint("GET", access="admin", response=SignupAdmin)
def admin_signups(request):
    docs = waitlist()
    emails = {e.lower() for e in User.objects.filter(email__in={d["email"] for d in docs if d["email"]})
              .values_list("email", flat=True) if e}
    # First sign-in creates the member. Keep approval history, but exclude
    # completed registrations before limiting the two dashboard lists.
    members = User.objects.filter(email__iexact=OuterRef("email"))
    outstanding = RegistrationRequestRow.objects.filter(~Exists(members))
    pending = list(outstanding.filter(status="pending").order_by("created_at")[:200])
    reviewed = list(outstanding.exclude(status="pending").order_by("-reviewed_at")[:50])
    return SignupAdmin(open=signups_open(), closed_since=get_config().get("signups_closed_at"),
                       waitlist=[WaitlistEntry(**{k: v for k, v in d.items() if k in WaitlistEntry.model_fields},
                                               has_account=d["email"] in emails) for d in docs],
                       registration_requests=[RegistrationRequestDoc(**row(r)) for r in pending + reviewed])


def _missing_invite_signer(request, invitation_id):
    # Bind the confirmation to this admin and invitation without exposing the enrollment token.
    return signing.TimestampSigner(salt=f"missing-invite:{request.member['user_id']}:{invitation_id}")


def _invitation_conflict(request, record, exc):
    proof = _missing_invite_signer(request, exc.invitation_id).sign(str(record.pk))
    return ApiError(409, {
        "code": "check_invitation",
        "name": "whc-" + str(record.pk).replace("-", ""),
        "confirmation": proof,
    })


@endpoint("POST", access="admin", body=ConfirmMissingInvitation, status=204)
def confirm_missing_invitation(request, request_id: str):
    if not _is_uuid(request_id):
        raise ApiError(404, "Registration request not found")
    with transaction.atomic():
        record = RegistrationRequestRow.objects.select_for_update().filter(pk=request_id).first()
        if not record:
            raise ApiError(404, "Registration request not found")
        signer = _missing_invite_signer(request, record.authentik_invitation_id)
        try:
            confirmed = signer.unsign(request.payload.confirmation, max_age=600)
        except signing.BadSignature:
            confirmed = None
        if not record.authentik_invitation_id or confirmed != str(record.pk):
            raise ApiError(409, "The invitation changed or confirmation expired. Refresh and try again.")
        record.authentik_invitation_id = None
        record.invitation_expires_at = None
        record.save(update_fields=["authentik_invitation_id", "invitation_expires_at"])
        logger.info("Admin %s confirmed missing Authentik invitation for registration %s",
                    request.member["user_id"], record.pk)


def _review_registration_request(request, request_id: str, status: str):
    if not _is_uuid(request_id):
        raise ApiError(404, "Registration request not found")
    now_at = now()
    reviewed_by = request.member.get("email") or request.member["user_id"]
    with transaction.atomic():
        record = RegistrationRequestRow.objects.select_for_update().filter(id=request_id).first()
        if not record:
            raise ApiError(404, "Registration request not found")
        if status == "approved" and record.status != "approved" and User.objects.filter(email__iexact=record.email).exists():
            raise ApiError(409, "This person already has a Wild Hound account. Use password recovery instead.")
        if record.status == "approved" and status == "approved":
            pass  # Repeating approval resends the Authentik invitation.
        elif record.status != "pending":
            raise ApiError(409, "This registration request has already been reviewed")
        else:
            RegistrationRequestRow.objects.filter(id=request_id, status="pending").update(
                status=status, reviewed_at=now_at, reviewed_by=reviewed_by)
        record = RegistrationRequestRow.objects.get(id=request_id)
    if status == "approved":
        try:
            existing_user_added = authentik.add_existing_user_to_members_group(record.email)
        except Exception as exc:
            if isinstance(exc, httpx.HTTPStatusError):
                logger.error("Authentik group add failed for registration %s: HTTP %s", record.id, exc.response.status_code)
            else:
                logger.error("Authentik group add failed for registration %s: %s", record.id, exc.__class__.__name__)
            raise ApiError(502, "Request approved, but the existing Authentik account could not be added to Wild Hound members. Check the Authentik API permissions and retry.")
        if not existing_user_added:
            try:
                authentik.send_registration_invitation(record)
            except authentik.InvitationAccessDenied as exc:
                raise _invitation_conflict(request, record, exc) from None
            except Exception as exc:
                if isinstance(exc, httpx.HTTPStatusError):
                    logger.error("Authentik invitation failed for registration %s: HTTP %s", record.id, exc.response.status_code)
                else:
                    logger.error("Authentik invitation failed for registration %s: %s", record.id, exc.__class__.__name__)
                raise ApiError(502, "Request approved, but the Authentik invitation could not be sent. Use Resend invitation to retry.")
        else:
            # Existing Authentik users become visible in Members immediately. Their
            # verified OIDC subject is linked on first sign-in in authentik.py.
            with transaction.atomic():
                current = RegistrationRequestRow.objects.select_for_update().filter(pk=record.pk).first()
                member = User.objects.filter(email__iexact=record.email).first()
                if not member:
                    provision_user(str(uuid.uuid4()), {
                        "email": record.email.lower(),
                        "first_name": record.first_name,
                        "last_name": record.last_name,
                        "role": "member",
                    })
                if current:
                    current.delete()
    return RegistrationRequestDoc(**row(record))


@endpoint("POST", access="admin", response=RegistrationRequestDoc)
def approve_registration_request(request, request_id: str):
    return _review_registration_request(request, request_id, "approved")


@endpoint("POST", access="admin", response=RegistrationRequestDoc)
def deny_registration_request(request, request_id: str):
    return _review_registration_request(request, request_id, "denied")


@endpoint("DELETE", access="admin", status=204)
def delete_registration_request(request, request_id: str):
    if not _is_uuid(request_id):
        raise ApiError(404, "Registration request not found")
    with transaction.atomic():
        record = RegistrationRequestRow.objects.select_for_update().filter(pk=request_id).first()
        if not record:
            raise ApiError(404, "Registration request not found")
        if record.authentik_invitation_id:
            try:
                authentik.revoke_registration_invitation(record)
            except authentik.InvitationAccessDenied as exc:
                raise _invitation_conflict(request, record, exc) from None
            except (httpx.HTTPError, ValueError) as exc:
                # An HTTP error's URL contains the single-use invitation token.
                logger.warning("Could not revoke invitation for registration %s (%s, HTTP %s)",
                               request_id, type(exc).__name__, getattr(getattr(exc, "response", None), "status_code", "-"))
                raise ApiError(502, "Could not cancel the Authentik invitation. The request was kept. Try again later.") from None
        record.delete()


@endpoint("PUT", access="admin", body=SignupStatus, response=SignupStatus)
def set_signups(request):
    body = request.payload
    set_config(signups_open=body.open, signups_closed_at=None if body.open else now())
    return SignupStatus(open=body.open)


@endpoint("DELETE", access="admin", status=204)
def remove_entry(request, entry_id: str):
    if not _is_uuid(entry_id) or not EntryRow.objects.filter(id=entry_id).update(removed=True, removed_at=now()):
        raise ApiError(404, "Not found")


urlpatterns = [
    api_path("signup-status", signup_status),
    api_path("waitlist", join_waitlist),
    api_path("admin/waitlist/map", waitlist_map),
    api_path("admin/signups", admin_signups, set_signups),
    api_path("admin/registration-requests/<str:request_id>", delete_registration_request),
    api_path("admin/registration-requests/<str:request_id>/confirm-missing", confirm_missing_invitation),
    api_path("admin/registration-requests/<str:request_id>/approve", approve_registration_request),
    api_path("admin/registration-requests/<str:request_id>/deny", deny_registration_request),
    api_path("admin/waitlist/<str:entry_id>", remove_entry),
]
