from io import BytesIO

import pytest
from cryptography.fernet import Fernet
from django.core.exceptions import ImproperlyConfigured
from django.db import connection
from django.test import override_settings
from PIL import Image

from apps.accounts.tests.test_stage2 import new_dog
from apps.core.api import ApiError
from apps.core.photos import clean_photo
from apps.core.tests.photos import picture
from apps.core.tests.test_stage1 import H, fakes
from apps.data.models import AccountAccess, EmergencyPlan, MedicalCard
from apps.data.private import cipher, decrypt, encrypt


def test_images_strip_metadata_and_fix_rotation():
    jpeg = picture("JPEG", True)
    clean, ext = clean_photo(jpeg, "jpeg")
    assert ext == "jpg" and b"private location" not in clean
    with Image.open(BytesIO(clean)) as img:
        assert not img.getexif() and img.size == (24, 32)
    with pytest.raises(ApiError):
        clean_photo(jpeg[:14])
    with pytest.raises(ApiError):
        clean_photo(jpeg, "png")
    too_wide = BytesIO()
    Image.new("RGB", (10001, 1)).save(too_wide, "PNG")
    with pytest.raises(ApiError) as exc:
        clean_photo(too_wide.getvalue())
    assert exc.value.status == 413


def test_no_plaintext_or_wrong_key_fallback():
    token = encrypt("test value")
    assert token != encrypt("test value")
    with pytest.raises(ImproperlyConfigured):
        decrypt("test value")
    try:
        with override_settings(MEMBER_DATA_KEY=Fernet.generate_key()):
            cipher.cache_clear()
            with pytest.raises(ImproperlyConfigured):
                decrypt(token)
    finally:
        cipher.cache_clear()


@pytest.mark.django_db
@pytest.mark.usefixtures("fakes")
def test_private_storage_and_audit(client):
    dog = new_dog(client, "user_member")
    url = "/api/guide/medical-card/" + dog["id"]
    body = {"policy_no": "private-policy", "microchip": "123456789123456", "vet_phone": "123456"}
    assert client.put(url, body, content_type="application/json", **H("user_member")).status_code == 200
    assert client.get(url, **H("user_admin")).status_code == 404
    assert client.get(url, **H("user_member")).json()["policy_no"] == "private-policy"
    assert AccountAccess.objects.filter(event="medical_card.get", status=404, actor="user_admin").exists()
    assert "private-policy" not in str(list(AccountAccess.objects.values()))
    with connection.cursor() as cur:
        cur.execute("SELECT microchip, policy_no FROM medical_cards")
        assert all(x.startswith("whc1:") for x in cur.fetchone())
        cur.execute("SELECT vet_phone FROM emergency_plans")
        assert cur.fetchone()[0].startswith("whc1:")
    assert EmergencyPlan.objects.get().vet_phone == "123456"
    assert MedicalCard.objects.get().microchip == body["microchip"]


@pytest.mark.django_db(transaction=True)
def test_migrate_legacy_private_data_and_reverse():
    from django.core.management import call_command
    from django.db.migrations.executor import MigrationExecutor
    from apps.data.private import verify_key
    call_command("migrate", "data", "0006", verbosity=0)
    try:
        old = MigrationExecutor(connection).loader.project_state([("data", "0006_member_access")]).apps
        user = old.get_model("data", "User").objects.create(user_id="medical-test")
        old.get_model("data", "EmergencyPlan").objects.create(user=user, ice_phone="01234", dog_notes="whc1:legacy")
        call_command("migrate", "data", verbosity=0)
        verify_key()
        plan = EmergencyPlan.objects.get()
        assert (plan.ice_phone, plan.dog_notes) == ("01234", "whc1:legacy")
        call_command("migrate", "data", "0006", verbosity=0)
        assert old.get_model("data", "EmergencyPlan").objects.get().ice_phone == "01234"
    finally:
        call_command("migrate", "data", verbosity=0)


def test_request_logs_omit_private_values():
    import logging
    from types import SimpleNamespace
    from apps.core.request_log import RequestSummary
    try:
        raise ValueError("private-value")
    except ValueError as exc:
        record = logging.LogRecord("django.request", logging.ERROR, "", 0, "GET %s", ("/private-value",),
                                   (ValueError, exc, exc.__traceback__))
    record.status_code = 500
    record.request = SimpleNamespace(whc_request_id="safe-correlation-id")
    assert RequestSummary().filter(record)
    message = logging.Formatter().format(record)
    assert "ValueError request error (status 500, request_id=safe-correlation-id," in message
    assert "test_request_logs_omit_private_values" in message
    assert "private-value" not in message
