"""python manage.py retention_hold <session_id> --reason "..." | --release

Places (or lifts) a legal hold on a payment and its shop order, so the six-year anonymisation skips them."""
from django.core.management.base import BaseCommand, CommandError

from apps.commerce.retention import set_hold


class Command(BaseCommand):
    help = "Place or lift a retention hold on a payment (and its shop order)."

    def add_arguments(self, parser):
        parser.add_argument("session_id", help="The Stripe checkout session id of the payment")
        parser.add_argument("--reason", default="", help="Why it must be kept, e.g. 'chargeback dispute'")
        parser.add_argument("--release", action="store_true", help="Lift the hold")

    def handle(self, session_id, reason="", release=False, **options):
        if not release and not reason.strip():
            raise CommandError("give a --reason for the hold (it is recorded)")
        if not set_hold(session_id, reason.strip(), release):
            raise CommandError(f"no payment with session id {session_id}")
        self.stdout.write(f"hold {'lifted' if release else 'placed'} on {session_id}")
