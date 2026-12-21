"""Member-requested account deletion: removed for good 30 days after the request (the only hard delete in the app,
scoped to the one member who asked). Run by `python manage.py purge_accounts` (scheduled every 6 hours).

What happens to each kind of data is written down in memory/django_migration/RETENTION.md. In short:
- every stored file of the member is erased from storage first (profile photo, dog photos, practice-log and pod
  media, pack chat photos); if any erase fails nothing is deleted and the member is retried on the next run;
- the sign-in account at Clerk is deleted;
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
import os

import httpx
from django.db import transaction
from django.db.models import Q
from django.utils import timezone

from apps.accounts.members import erase_files, remove_objects
from apps.data.models import ContactMessage, DeletionLog, Dog, File, PackMessagePhoto, User, WaitlistEntry

logger = logging.getLogger(__name__)
BATCH = 500


class Deferred(Exception):
    """Storage could not be erased; the member is left untouched and retried next run."""


def delete_clerk_user(user_id: str) -> None:
    key = os.environ.get("CLERK_SECRET_KEY")
    if not key:
        return
    r = httpx.delete(f"https://api.clerk.com/v1/users/{user_id}", timeout=15,
                     headers={"Authorization": f"Bearer {key}", "User-Agent": "wild-hound-club"})
    if r.status_code not in (200, 404):
        r.raise_for_status()


def _stored_paths(uid: str, dog_paths: list) -> set:
    files = File.objects.filter(owner_id=uid).values_list("storage_path", flat=True)
    pack_photos = PackMessagePhoto.objects.filter(message__user_id=uid).values_list("path", flat=True)
    return {*dog_paths, *files, *pack_photos} | set(User.objects.filter(user_id=uid).values_list("photo_path", flat=True))


def purge_member(uid: str, now=None) -> bool:
    """True when the member was removed. The member row stays locked throughout, so a restore can't slip in between."""
    now = now or timezone.now()
    try:
        with transaction.atomic():
            user = User.objects.select_for_update().filter(user_id=uid, deletion_scheduled_for__lte=now).first()
            if user is None:
                return False  # restored in the meantime, or already gone
            dogs = list(Dog.objects.filter(owner_id=uid).values_list("id", "photo_path"))
            failed = remove_objects(_stored_paths(uid, [p for _, p in dogs]))
            if failed:
                raise Deferred(f"{len(failed)} stored file(s) could not be erased")
            try:
                delete_clerk_user(uid)
            except Exception as exc:  # keep going; log so the sign-in account can be removed by hand
                logger.error("purge: Clerk delete failed for %s: %s", uid, exc.__class__.__name__)
            email = (user.email or "").strip()
            audit = {"dogs": len(dogs), "files_erased": len(_stored_paths(uid, [p for _, p in dogs]))}
            if email:  # entries made with the same email but not linked to the account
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
    removed = sum(purge_member(uid, now) for uid in due)
    retried = retry_unerased_files()
    from apps.commerce.retention import anonymise_financial
    financial = anonymise_financial(now)
    if removed or len(due) != removed:
        logger.info("purge: removed %d of %d due account(s)", removed, len(due))
    return {"due": len(due), "removed": removed, "files_retried": retried, **financial}
