"""Purge scheduled self-service deletions after 30 days, or complete a confirmed admin deletion
after the linked club identity has been removed. Admin cleanup failures are retried from Members.

What happens to each kind of data is written down in memory/django_migration/RETENTION.md. In short:
- every stored file of the member is erased from storage first (profile photo, dog photos, practice-log and pod
  media, pack chat photos); if any erase fails nothing is deleted and cleanup can be retried;
- the local Django sign-in account is deleted;
- the member row is deleted and the database removes everything that hangs off it (dogs, logs, pods, packs, reviews,
  favourites, notifications, guide tools, contact messages) through ON DELETE CASCADE;
- payments and shop orders are kept as financial records with no member attached (ON DELETE SET NULL);
- waiting-list entries and contact messages sent with the member's email (before signing up, or signed out) are
  deleted too: once the account is gone there is no reason to keep them;
- a deletion_log row records that a purge happened (date and number of dogs only, no personal data), and an audit
  line in the log records what was removed (counts only).
Each run also anonymises payments and orders past the six-year review point (apps/commerce/retention.py).
"""
import logging
from datetime import timedelta
from django.db import transaction
from django.db.models import Q
from django.utils import timezone

from apps.accounts.billing_guard import require_settled
from apps.core.api import ApiError
from apps.accounts.members import erase_files, remove_objects
from apps.data.models import RegistrationRequest, ContactMessage, DeletionLog, Dog, File, PackMessagePhoto, User, WaitlistEntry

logger = logging.getLogger(__name__)
BATCH = 500


class Deferred(Exception):
    """Storage could not be erased; the member is left untouched and retried next run."""


def _stored_paths(uid: str, dog_paths: list) -> set:
    files = File.objects.filter(owner_id=uid).values_list("storage_path", flat=True)
    pack_photos = PackMessagePhoto.objects.filter(message__user_id=uid).values_list("path", flat=True)
    return {*dog_paths, *files, *pack_photos} | set(User.objects.filter(user_id=uid).values_list("photo_path", flat=True))


def purge_member(uid: str, now=None, *, admin_cleanup=False) -> bool:
    """True when the member was removed. The member row stays locked throughout, so a restore can't slip in between."""
    now = now or timezone.now()
    try:
        if not admin_cleanup:
            # Commit confirmation separately so file retries never delete a second identity.
            with transaction.atomic():
                pending = User.objects.select_for_update().filter(pk=uid, deletion_scheduled_for__lte=now,
                                                                  access_state__in=["active", "cleanup"]).first()
                if pending is None:
                    return False
                if pending.access_state == "active" and pending.delete_club_identity:
                    require_settled(pending)
                    from apps.accounts.member_admin import _auth, remove_wildhound_authentik_access
                    _, subject = _auth(pending)
                    identity_deleted = remove_wildhound_authentik_access(pending, subject)
                    logger.info("Account %s scheduled for deletion; Authentik identity deleted=%s",
                                uid, identity_deleted)
                    pending.access_state = "cleanup"
                    pending.save(update_fields=["access_state"])
        with transaction.atomic():
            candidates = User.objects.select_for_update().filter(user_id=uid)
            if admin_cleanup:
                user = candidates.filter(access_state="cleanup", role="member").first()
            else:
                user = candidates.filter(deletion_scheduled_for__lte=now, access_state__in=["active", "cleanup"]).first()
                if user and user.access_state == "active":
                    if user.delete_club_identity:
                        return False
                    require_settled(user)
            if user is None:
                return False  # restored in the meantime, or already gone
            dogs = list(Dog.objects.filter(owner_id=uid).values_list("id", "photo_path"))
            failed = remove_objects(_stored_paths(uid, [p for _, p in dogs]))
            if failed:
                raise Deferred(f"{len(failed)} stored file(s) could not be erased")
            # Authentication uses Django's own user table, so remove the local credentials with the member.
            from django.contrib.auth import get_user_model
            get_user_model().objects.filter(username=uid).delete()
            email = (user.email or "").strip()
            audit = {"dogs": len(dogs), "files_erased": len(_stored_paths(uid, [p for _, p in dogs]))}
            if email:  # entries made with the same email but not linked to the account
                # A retained approved request would allow sign-in to recreate the member.
                if not User.objects.filter(email__iexact=email).exclude(pk=uid).exists():
                    RegistrationRequest.objects.filter(email__iexact=email).delete()
                audit["waitlist_entries"] = WaitlistEntry.objects.filter(email__iexact=email).delete()[0]
                audit["contact_messages_unlinked"] = ContactMessage.objects.filter(
                    Q(email__iexact=email) | Q(account_email__iexact=email), user__isnull=True).delete()[0]
            audit["contact_messages_linked"] = ContactMessage.objects.filter(user_id=uid).count()  # cascade below
            File.objects.filter(owner_id=uid).delete()  # objects erased above; no file metadata is kept
            Dog.objects.filter(owner_id=uid).delete()
            User.objects.filter(user_id=uid).delete()
            log = DeletionLog.objects.create(dogs=len(dogs))
            logger.info("purge audit: deletion_log=%s %s", log.id, " ".join(f"{k}={v}" for k, v in audit.items()))
            return True
    except ApiError as exc:
        logger.warning("Scheduled deletion deferred for account %s (verification status %s)", uid, exc.status)
        return False
    except Deferred as exc:
        logger.error("purge: deferred %s: %s", uid, exc)
        return False


def retry_unerased_files(limit: int = 1000) -> int:
    """Files hidden earlier whose stored object could not be erased at the time (see members.erase_files)."""
    ids = list(File.objects.filter(is_deleted=True, purged=False).values_list("id", flat=True)[:limit])
    erase_files(ids)
    return len(ids)


def purge_due(now=None) -> dict:
    now = now or timezone.now()
    due = list(User.objects.filter(deletion_scheduled_for__lte=now).values_list("user_id", flat=True)[:BATCH])
    # Never expire approved registrations here. They authorise sign-in.
    cutoff = now - timedelta(days=90)
    stale = RegistrationRequest.objects.filter(authentik_invitation_id__isnull=True).filter(
        Q(status="pending", created_at__lt=cutoff) | Q(status="denied", reviewed_at__lt=cutoff))
    expired = stale.delete()[0]
    removed = sum(purge_member(uid, now) for uid in due)
    retried = retry_unerased_files()
    from apps.commerce.retention import anonymise_financial
    financial = anonymise_financial(now)
    if removed or len(due) != removed:
        logger.info("purge: removed %d of %d due account(s)", removed, len(due))
    return {"expired_requests": expired, "due": len(due), "removed": removed, "files_retried": retried, **financial}
