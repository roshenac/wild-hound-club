import pytest
from django.core import mail
from django.utils import timezone

from apps.commerce import payments, receipts, tasks
from apps.core.tests.test_stage1 import H, MEMBER, fakes
from apps.data.models import PaymentTransaction
from config.celery import app

pytestmark = [pytest.mark.django_db, pytest.mark.usefixtures("fakes")]


def purchase(settings, monkeypatch, enabled=True, kind="membership"):
    H("user_member")
    settings.RECEIPTS_ENABLED = enabled
    settings.DEFAULT_FROM_EMAIL = "billing@example.org"
    monkeypatch.setattr(payments, "fulfil", lambda *_: None)
    amount = payments.PRICE_PENCE.get(kind, 3500)
    payments.tx_create(dict(user_id="user_member", kind=kind, meta={"acceptance": payments.acceptance("booking" if kind == "walk" else kind)},
                            session_id="cs_private", amount_cents=amount))
    return {"id": "cs_private", "amount_total": amount, "payment_status": "paid"}


@pytest.mark.parametrize("kind", ["membership", "skill_unlock", "shop", "booking"])
def test_automatic_receipt(settings, monkeypatch, kind):
    data = purchase(settings, monkeypatch, kind="walk" if kind == "booking" else kind)
    assert app.conf.beat_schedule["purchase-receipts"]["task"] == tasks.send_receipts.name
    assert receipts.deliver_batch()["sent"] == 0
    assert payments.mark_paid(data)
    assert tasks.send_receipts.apply().get()["sent"] == 1
    assert not payments.mark_paid(data)
    assert receipts.deliver_batch()["sent"] == 0
    assert len(mail.outbox) == 1
    message = mail.outbox[0]
    expected = {"membership": "£15.00", "skill_unlock": "£0.99", "shop": "£35.00", "booking": "£35.00"}
    assert message.to == [MEMBER] and f"Paid {expected[kind]}" in message.body and "cs_private" not in message.body
    assert payments.PURCHASE_TERMS[kind] in message.body
    if kind in payments.IMMEDIATE:
        assert payments.IMMEDIATE[kind] in message.body
    attachment = message.attachments[0]
    assert payments.TERMS_VERSION in attachment.filename and "How to cancel" in attachment.content
    assert PaymentTransaction.objects.get().receipt_sent


def test_not_retroactive(settings, monkeypatch):
    data = purchase(settings, monkeypatch, enabled=False)
    settings.RECEIPTS_ENABLED = True
    payments.mark_paid(data)
    assert not PaymentTransaction.objects.get().receipt_due
    assert receipts.deliver_batch()["sent"] == 0


def test_failure_retry(settings, monkeypatch, caplog):
    payments.mark_paid(purchase(settings, monkeypatch))
    with monkeypatch.context() as patch:
        def offline(*args, **kwargs):
            raise OSError("private SMTP error " + MEMBER)
        patch.setattr(receipts.EmailMessage, "send", offline)
        assert receipts.deliver_batch()["retry"] == 1
        assert receipts.deliver_batch()["retry"] == 0
        assert MEMBER not in caplog.text and "private SMTP" not in caplog.text
        assert PaymentTransaction.objects.get().fulfilled
    PaymentTransaction.objects.update(receipt_due=timezone.now())
    assert receipts.deliver_batch()["sent"] == 1


@pytest.mark.parametrize("change", [{"user": None}, {"refunded": True}, {"admin_free": True}])
def test_skip_ineligible(settings, monkeypatch, change):
    payments.mark_paid(purchase(settings, monkeypatch))
    PaymentTransaction.objects.update(**change)
    assert not receipts.deliver_batch()["sent"] and not mail.outbox


def test_launch_check_does_not_print_secrets(settings, monkeypatch):
    from io import StringIO
    from django.core.management import call_command
    from django.core.management.base import CommandError
    monkeypatch.setenv("STRIPE_SECRET_KEY", "rk_live_do-not-print")
    monkeypatch.setenv("AUTHENTIK_CLIENT_SECRET", "do-not-print")
    settings.RECEIPTS_ENABLED = False
    output = StringIO()
    with pytest.raises(CommandError):
        call_command("check_launch", stdout=output)
    assert "do-not-print" not in output.getvalue()
    assert "CHECK Purchase email enabled" in output.getvalue()


def test_exhausted_receipts_stop(settings, monkeypatch):
    payments.mark_paid(purchase(settings, monkeypatch))
    monkeypatch.setattr(receipts.EmailMessage, "send", lambda *args, **kwargs: 0)
    PaymentTransaction.objects.update(receipt_attempts=len(receipts.DELAYS))
    assert receipts.deliver_batch()["exhausted"] == 1
    assert receipts.deliver_batch()["exhausted"] == 0
    item = PaymentTransaction.objects.get()
    assert not item.receipt_sent and not item.receipt_due
