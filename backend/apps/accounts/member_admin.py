"""Club-only member administration. Never issue a directory mutation by email alone."""
import logging
import os
from typing import Literal
from uuid import UUID

import httpx
from django.contrib.auth import get_user_model
from django.db import transaction
from pydantic import BaseModel, Field

from apps.accounts.billing_guard import require_settled
from apps.accounts.members import in_env
from apps.accounts.purge import purge_member
from apps.core.api import ApiError, endpoint
from apps.core.authentik import authentik_api
from apps.data.models import AuthentikIdentity, RegistrationRequest, User

log = logging.getLogger(__name__)


class Action(BaseModel):
    action: Literal["suspend", "reinstate", "reset", "delete"]
    email: str
    confirmation: str = ""
    reason: str = Field(default="", max_length=200)


def _request(method, path, **kwargs):
    try:
        base, headers = authentik_api(os.environ.get("AUTHENTIK_MEMBER_API_TOKEN", "").strip())
    except ValueError:
        raise ApiError(503, "Check the Authentik API URL and token.") from None
    url = base + path
    try:
        result = httpx.request(method, url, headers=headers, timeout=8, **kwargs)
        result.raise_for_status()
        if method in ("POST", "DELETE") and result.status_code != 204:
            raise ValueError
        if result.status_code == 204:
            return None
        data = result.json()
        if not isinstance(data, dict):
            raise ValueError
        return data
    except httpx.HTTPStatusError as exc:
        status = exc.response.status_code
        if status in (401, 403):
            # Keep the token and response body private, but identify the denied
            # operation so an admin can tell which Authentik permission to check.
            log.warning("Authentik member-admin request denied: %s %s (HTTP %s)", method, path, status)
            if path == "core/users/":
                message = (
                    "Authentik denied the Wild Hound account lookup. Check that the API token belongs to "
                    "wildhound-api and that its role has Can view User permission."
                )
            elif path.endswith("/recovery_email/"):
                message = (
                    "Authentik denied the password-reset request. Check that the API token belongs to "
                    "wildhound-api and its role has Reset Password permission for this user."
                )
            elif path == "stages/email/":
                message = (
                    "Authentik denied access to the email-stage lookup. Check that the API token's role "
                    "can view the Wild Hound email stage."
                )
            elif path.endswith("/add_user/") or path.endswith("/remove_user/"):
                message = (
                    "Authentik denied the Wild Hound group change. Check the API token's role permissions "
                    "on the wildhound-members group."
                )
            else:
                message = f"Authentik denied the {method} request to {path}. Check the API token and its permissions."
            raise ApiError(502, message) from None
        if status == 400 and path.endswith("/recovery_email/"):
            # Authentik uses 400 for several distinct recovery prerequisites.
            # Preserve the useful distinction without forwarding arbitrary API
            # response content to the admin UI.
            try:
                payload = exc.response.json()
            except ValueError:
                payload = {}

            def strings(value):
                if isinstance(value, str):
                    yield value
                elif isinstance(value, dict):
                    for child in value.values():
                        yield from strings(child)
                elif isinstance(value, list):
                    for child in value:
                        yield from strings(child)

            detail = " ".join(strings(payload)).casefold()
            if "no recovery flow set" in detail:
                message = "Set the Wild Hound brand's default recovery flow in Authentik."
            elif "recovery flow not applicable" in detail:
                message = "The Wild Hound recovery flow does not apply to this account. Check its flow designation and user-type conditions."
            elif "does not have an email address" in detail:
                message = "This Authentik account has no email address set, so it cannot receive a password reset."
            elif "email stage not found" in detail:
                message = "Authentik could not find or view the Wild Hound email stage. Check its UUID and the role's Can view Email Stage permission."
            else:
                message = "Authentik rejected a recovery prerequisite. Check the Wild Hound brand recovery flow and email stage."
            raise ApiError(502, message) from None
        raise ApiError(502, f"Authentik returned HTTP {status}. Refresh and check the account.") from None
    except (httpx.HTTPError, ValueError):
        raise ApiError(502, "Could not confirm the Authentik response. Check connectivity and retry.") from None


def _members_group_id():
    group_id = os.environ.get("AUTHENTIK_MEMBERS_GROUP_ID", "9a0b62d8-38d1-444b-b0b5-7084d10bd3df").strip()
    try:
        return str(UUID(group_id))
    except (ValueError, TypeError):
        raise ApiError(503, "AUTHENTIK_MEMBERS_GROUP_ID must be the Wild Hound members group UUID.") from None


def _directory_user(member, subject, *, require_membership=True, missing_ok=False):
    data = _request("GET", "core/users/", params={"email": member.email, "include_groups": "true"})
    rows = (data or {}).get("results") or []
    if not rows and missing_ok:
        return None
    if len(rows) != 1 or data.get("pagination", {}).get("next"):
        raise ApiError(409, "No unique visible Authentik account. Check the email and service account permissions.")
    row = rows[0]
    roles = row.get("roles") or []
    if not isinstance(roles, list):
        raise ApiError(409, "Authentik returned an invalid account role list. Refresh and retry.")
    groups = row.get("groups_obj") or []
    group_names = {
        group.get("name")
        for group in groups
        if isinstance(group, dict) and isinstance(group.get("name"), str)
    }
    if not (
        type(row.get("pk")) is int and row["pk"] > 0
        and type(row.get("is_active")) is bool
        and subject and subject in (row.get("uid"), row.get("uuid"))
        and row.get("type") == "external" and row.get("is_superuser") is False
        and row.get("path") in {"users/external", "users/external/wildhound", "users/wildhound"}
        and row.get("email", "").casefold() == member.email.casefold()
        and not roles
        and (not require_membership or "wildhound-members" in group_names)
    ):
        raise ApiError(409, "Protected or mismatched Authentik account. Check the linked identity, external user type, Wild Hound folder and group; accounts with Authentik roles are protected.")
    return f"core/users/{row['pk']}/", row["is_active"], row["pk"], group_names, roles


def _authentik_account_missing(member):
    data = _request("GET", "core/users/", params={"email": member.email, "include_groups": "true"})
    return not (data or {}).get("results") and not (data or {}).get("pagination", {}).get("next")


def _set_members_group(member, subject, *, add):
    path, active, pk, group_names, _ = _directory_user(member, subject, require_membership=False)
    if add and not active:
        raise ApiError(409, "The Authentik account is disabled. Check its status before restoring Wild Hound access.")
    is_member = "wildhound-members" in group_names
    if is_member != add:
        action = "add_user" if add else "remove_user"
        _request("POST", f"core/groups/{_members_group_id()}/{action}/", json={"pk": pk})
    _, verified_active, _, verified_groups, _ = _directory_user(member, subject, require_membership=False)
    if ("wildhound-members" in verified_groups) != add:
        raise ApiError(502, "Authentik did not confirm the Wild Hound group change. Check the service account permissions and retry.")
    return path, verified_active, verified_groups


def _authentik_created_by_wildhound(member):
    return RegistrationRequest.objects.filter(
        email__iexact=member.email, status="approved", authentik_invitation_id__isnull=False
    ).exists()


def remove_wildhound_authentik_access(member, subject):
    """Remove club membership; return None when Authentik already has no linked user."""
    directory_user = _directory_user(member, subject, require_membership=False, missing_ok=True)
    if directory_user is None:
        return None
    path, _, _, group_names, roles = directory_user
    if "wildhound-members" in group_names:
        _set_members_group(member, subject, add=False)
        _, _, _, group_names, roles = _directory_user(member, subject, require_membership=False)
    other_groups = group_names - {"wildhound-members"}
    delete_identity = _authentik_created_by_wildhound(member) and not other_groups and not roles
    if delete_identity:
        _request("DELETE", path)
    return delete_identity


def _recovery(path):
    stage = os.environ.get("AUTHENTIK_RECOVERY_EMAIL_STAGE", "").strip()
    if not stage:
        data = _request("GET", "stages/email/", params={"name": "wildhound-email"})
        matches = [s for s in (data or {}).get("results", []) if s.get("name") == "wildhound-email"]
        if len(matches) == 1:
            stage = matches[0]["pk"]
    try:
        stage = str(UUID(stage))
    except (ValueError, TypeError):
        raise ApiError(503, "Set AUTHENTIK_RECOVERY_EMAIL_STAGE to the UUID of the Wild Hound email stage.") from None
    _request("POST", path + "recovery_email/", json={"email_stage": stage, "token_duration": "minutes=30"})


def _target(uid, email, actor):
    member = User.objects.select_for_update().filter(in_env(), user_id=uid).first()
    if not member or not email or email != member.email:
        raise ApiError(409, "Member details changed. Refresh before continuing.")
    protected = {e.strip().casefold() for e in os.environ.get("ADMIN_EMAIL", "").split(",")}
    if uid == actor or member.role != "member" or email.casefold() in protected:
        raise ApiError(403, "Administrator and personal accounts are protected.")
    if member.deletion_scheduled_for:
        raise ApiError(409, "This member already requested deletion. Their grace period is protected.")
    if User.objects.filter(email__iexact=email).exclude(pk=uid).exists():
        raise ApiError(409, "Multiple accounts have this email. Resolve the duplicate first.")
    return member


def _auth(member):
    auth = get_user_model().objects.select_for_update().filter(username=member.pk, email__iexact=member.email).first()
    if not auth or auth.is_staff or auth.is_superuser:
        raise ApiError(409, "Missing or protected local sign-in account.")
    subject = AuthentikIdentity.objects.filter(user=auth).values_list("subject", flat=True).first()
    if not subject:
        raise ApiError(409, "This member's Authentik identity is not linked to their Wild Hound account yet. Ask them to sign in once, then retry.")
    return auth, subject


def deletion_path(member):
    """Only a uniquely linked external club identity can be removed."""
    protected = {e.strip().casefold() for e in os.environ.get("ADMIN_EMAIL", "").split(",")}
    if (member.role != "member" or member.email.casefold() in protected
            or User.objects.filter(email__iexact=member.email).exclude(pk=member.pk).exists()):
        raise ApiError(409, "Contact the club to review this protected account.")
    _, subject = _auth(member)
    path, _, _, _, _ = _directory_user(member, subject)
    return path


def _state(member, state):
    member.access_state = state
    member.save(update_fields=["access_state"])


def sync_suspension(uid, email, actor):
    with transaction.atomic():
        member = _target(uid, email, actor)
        if member.access_state != "suspend_pending":
            return
        local_auth = get_user_model().objects.select_for_update().filter(
            username=member.pk, email__iexact=member.email
        ).first()
        # An admin may have deleted this identity directly in Authentik. Wild Hound
        # already blocked its local sign-in; move it to the normal local cleanup path.
        if local_auth is None and _authentik_account_missing(member):
            require_settled(member)
            _state(member, "cleanup")
            log.info("Member %s Authentik identity already absent; local cleanup pending", uid)
            return
        if local_auth is None:
            raise ApiError(409, "Authentik still has an account for this email, but Wild Hound's local sign-in record is missing. Restore the local account link before suspending it.")
        subject = AuthentikIdentity.objects.filter(user=local_auth).values_list("subject", flat=True).first()
        if _directory_user(member, subject, require_membership=False, missing_ok=True) is None:
            require_settled(member)
            _state(member, "cleanup")
            log.info("Member %s Authentik identity already absent; local cleanup pending", uid)
            return
        _set_members_group(member, subject, add=False)
        _state(member, "suspended")
        log.info("Member %s suspended in Authentik by %s", uid, actor)


@endpoint("POST", access="admin", body=Action, status=204)
def manage_member(request, user_id: str):
    body = request.payload
    action, actor = body.action, request.member["user_id"]
    request._request.member_action = action
    authentik_identity_deleted = False
    with transaction.atomic():
        member = _target(user_id, body.email, actor)
        state = member.access_state
        if action == "suspend":
            if state not in ("active", "suspend_pending"):
                raise ApiError(409, "Refresh the member list before suspending.")
            if state == "active":
                auth = get_user_model().objects.select_for_update().filter(
                    username=member.pk, email__iexact=member.email
                ).first()
                if auth and (auth.is_staff or auth.is_superuser):
                    raise ApiError(409, "Missing or protected local sign-in account.")
                if auth is None:
                    if not _authentik_account_missing(member):
                        raise ApiError(409, "Authentik still has an account for this email, but Wild Hound's local sign-in record is missing. Restore the local account link before suspending it.")
                    require_settled(member)
                    _state(member, "cleanup")
                    log.info("Member %s has no local sign-in or Authentik account; local cleanup pending", user_id)
                else:
                    if not auth.is_active:
                        raise ApiError(409, "This sign-in account is already disabled.")
                    # Rotate Django's session hash so old cookies stay invalid after reinstatement.
                    auth.set_unusable_password()
                    auth.is_active = False
                    auth.save(update_fields=["is_active", "password"])
                    _state(member, "suspend_pending")
                    log.info("Member blocked locally")
        elif action == "reset":
            auth, subject = _auth(member)
            if state != "active" or not auth.is_active:
                raise ApiError(409, "Restore access before sending a password reset.")
            path, active, _, _, _ = _directory_user(member, subject)
            if not active:
                raise ApiError(409, "The Authentik account is inactive.")
            _recovery(path)
        elif action == "reinstate":
            auth, subject = _auth(member)
            if state not in ("suspended", "suspend_pending"):
                raise ApiError(409, "This account cannot be reinstated.")
            # Cancel a pending local block without enabling an independently disabled identity.
            _set_members_group(member, subject, add=True)
            auth.is_active = True
            auth.save(update_fields=["is_active"])
            _state(member, "active")
        else:
            if state not in ("suspended", "suspend_pending", "cleanup") or body.confirmation != "DELETE":
                raise ApiError(409, "Suspend the member first and type DELETE to confirm.")
            if state in ("suspended", "suspend_pending"):
                auth, subject = _auth(member)
                require_settled(member)
                authentik_identity_deleted = remove_wildhound_authentik_access(member, subject)
                _state(member, "cleanup")
        log.info("Member admin action=%s member=%s actor=%s", action, user_id, actor)

    if action == "suspend":
        try:
            sync_suspension(user_id, body.email, actor)
        except ApiError as exc:
            raise ApiError(exc.status, f"Blocked in Wild Hound. Authentik sync pending. {exc.detail}") from None
    if action == "delete" and not purge_member(user_id, admin_cleanup=True):
        detail = ("Authentik account deleted." if authentik_identity_deleted is True else
                  "Authentik account was already absent." if authentik_identity_deleted is None else
                  "Wild Hound group access removed; the Authentik account was kept.")
        raise ApiError(503, f"{detail} Retry local cleanup in Members.")
