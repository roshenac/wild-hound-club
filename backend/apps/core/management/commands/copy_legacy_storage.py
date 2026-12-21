"""python manage.py copy_legacy_storage [--dry-run]

Migration step: copies every file the database still references from the old platform storage (the one the FastAPI
app used, reached with EMERGENT_STORAGE_KEY) into this app's storage (STORAGE_BACKEND: local folder or S3/R2),
under the same paths, so existing photos and files keep working after the switch.

Safe to repeat: it only reads the database and the old storage, never changes either, and skips files already
copied. Files a member has removed (is_deleted) are not copied.
"""
import os

import httpx
from django.core.management.base import BaseCommand, CommandError

from apps.core import storage
from apps.data.models import AdminFile, Dog, File, PackMessagePhoto, User


def legacy_get(path: str) -> tuple[bytes, str]:
    base = (os.environ.get("INTEGRATION_PROXY_URL") or "").strip() or "https://integrations.emergentagent.com"
    r = httpx.get(f"{base.rstrip('/')}/objstore/api/v1/storage/objects/{path}",
                  headers={"X-Storage-Key": os.environ["EMERGENT_STORAGE_KEY"]}, timeout=60)
    r.raise_for_status()
    return r.content, r.headers.get("Content-Type", "application/octet-stream")


def referenced_paths() -> list[str]:
    paths = {*User.objects.exclude(photo_path__isnull=True).values_list("photo_path", flat=True),
             *Dog.objects.exclude(photo_path__isnull=True).values_list("photo_path", flat=True),
             *File.objects.filter(is_deleted=False).values_list("storage_path", flat=True),
             *PackMessagePhoto.objects.values_list("path", flat=True),
             *AdminFile.objects.filter(is_deleted=False).values_list("storage_path", flat=True)}
    return sorted(p for p in paths if p)


class Command(BaseCommand):
    help = "Copy files referenced in the database from the old platform storage into this app's storage."

    def add_arguments(self, parser):
        parser.add_argument("--dry-run", action="store_true", help="Only report what would be copied.")

    def handle(self, *args, dry_run=False, **options):
        if not os.environ.get("EMERGENT_STORAGE_KEY"):
            raise CommandError("EMERGENT_STORAGE_KEY (the old storage key) is not set")
        counts = {"already_there": 0, "copied": 0, "missing_in_old_storage": 0, "failed": 0}
        for path in referenced_paths():
            try:
                storage.get_object(path)
                counts["already_there"] += 1
                continue
            except storage.StorageError:
                pass
            if dry_run:
                counts["copied"] += 1
                continue
            try:
                data, ctype = legacy_get(path)
            except httpx.HTTPStatusError as exc:
                key = "missing_in_old_storage" if exc.response.status_code == 404 else "failed"
                counts[key] += 1
                self.stderr.write(f"{key}: {path}")
                continue
            except httpx.HTTPError as exc:
                counts["failed"] += 1
                self.stderr.write(f"failed ({exc.__class__.__name__}): {path}")
                continue
            storage.put_object(path, data, ctype)
            counts["copied"] += 1
        label = "would copy" if dry_run else "copied"
        self.stdout.write(f"{len(referenced_paths())} referenced files; " +
                          ", ".join(f"{k.replace('copied', label)}: {v}" for k, v in counts.items()))
        if counts["failed"]:
            raise CommandError("some files could not be copied; run again to retry them")
