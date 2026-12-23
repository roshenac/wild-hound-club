"""Encryption for non-searchable, optional medical and emergency fields."""
import os
from functools import lru_cache
from pathlib import Path
from tempfile import NamedTemporaryFile

from cryptography.fernet import Fernet, InvalidToken
from django.conf import settings
from django.core.exceptions import ImproperlyConfigured
from django.db import models

PREFIX = "whc1:"
CHECK = "Wild Hound Club member data v1"
ERROR = "Member encryption key missing or incorrect. Restore the matching key before starting Wild Hound."


@lru_cache(maxsize=1)
def cipher():
    try:
        key = settings.MEMBER_DATA_KEY or Path(settings.MEMBER_KEY_FILE).read_bytes().strip()
        return Fernet(key)
    except (ValueError, OSError, TypeError):
        raise ImproperlyConfigured(ERROR) from None


def initialise_key():
    """Only called by the first encryption migration. Never replace a lost key on normal startup."""
    if not settings.MEMBER_DATA_KEY and settings.MEMBER_KEY_FILE:
        path = Path(settings.MEMBER_KEY_FILE)
        if not path.exists():
            with NamedTemporaryFile(dir=path.parent) as tmp:
                tmp.write(Fernet.generate_key())
                tmp.flush()
                os.fsync(tmp.fileno())
                try:
                    os.link(tmp.name, path)
                except FileExistsError:
                    pass
    cipher()


def encrypt(value):
    return PREFIX + cipher().encrypt(value.encode()).decode() if value else value


def decrypt(value):
    if not value:
        return value
    if value.startswith(PREFIX):
        try:
            return cipher().decrypt(value[len(PREFIX):].encode()).decode()
        except InvalidToken:
            pass
    raise ImproperlyConfigured(ERROR)


class PrivateTextField(models.TextField):
    def get_prep_value(self, value):
        return encrypt(super().get_prep_value(value))

    def from_db_value(self, value, expression, connection):
        return decrypt(value)


def verify_key():
    from apps.data.models import MemberKeyCheck
    if MemberKeyCheck.objects.filter(pk=1).values_list("marker", flat=True).first() != CHECK:
        raise ImproperlyConfigured(ERROR)
