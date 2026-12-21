"""python manage.py purge_accounts [--dry-run]: remove accounts whose 30-day deletion grace period has ended.
Safe to run any number of times (idempotent); scheduled every 6 hours, as the FastAPI app did."""
from django.core.management.base import BaseCommand
from django.utils import timezone

from apps.accounts.purge import purge_due
from apps.data.models import File, User


class Command(BaseCommand):
    help = "Remove accounts whose deletion grace period has ended, and retry file erasures that failed earlier."

    def add_arguments(self, parser):
        parser.add_argument("--dry-run", action="store_true", help="Only report what would be removed.")

    def handle(self, *args, dry_run=False, **options):
        if dry_run:
            due = User.objects.filter(deletion_scheduled_for__lte=timezone.now()).count()
            files = File.objects.filter(is_deleted=True, purged=False).count()
            self.stdout.write(f"due accounts: {due}; files waiting for erasure: {files} (dry run, nothing changed)")
            return
        self.stdout.write(str(purge_due()))
