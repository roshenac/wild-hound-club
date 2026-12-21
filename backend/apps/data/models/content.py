"""Content tables: generated from the SQLAlchemy schema (backend/orm) so the tables, columns, keys, defaults,
checks and indexes stay exactly as they are in PostgreSQL. Edit here from now on; `makemigrations` tracks changes."""
from django.contrib.postgres.fields import ArrayField  # noqa: F401
from django.db import models
from django.utils import timezone  # noqa: F401

from apps.core.db.constraints import RawCheck  # noqa: F401
from apps.core.db.fields import BigSerialField, CascadeUpdateForeignKey, DB_CASCADE, DB_SET_NULL, DbSQL, RestrictForeignKey, UUIDStrField, new_uuid  # noqa: F401


class SiteContent(models.Model):
    key = models.TextField(primary_key=True)
    data = models.JSONField(db_default=DbSQL("'{}'::jsonb"), blank=True)
    updated_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = 'site_content'


class AdminFile(models.Model):
    id = UUIDStrField(primary_key=True, default=new_uuid, db_default=DbSQL('gen_random_uuid()'))
    name = models.TextField()
    content_type = models.TextField()
    size = models.BigIntegerField(db_default=DbSQL('0'))
    storage_path = models.TextField()
    is_deleted = models.BooleanField(default=False, db_default=DbSQL('false'), blank=True)
    uploaded_by = models.ForeignKey('data.User', on_delete=DB_SET_NULL, db_column='uploaded_by', related_name='+', db_index=False, null=True, blank=True)
    created_at = models.DateTimeField(default=timezone.now, db_default=DbSQL('now()'), blank=True)

    class Meta:
        db_table = 'admin_files'
        indexes = [
            models.Index(fields=['is_deleted', '-created_at'], name='ix_admin_files_deleted_created'),
        ]


class ContactMessage(models.Model):
    id = UUIDStrField(primary_key=True, default=new_uuid, db_default=DbSQL('gen_random_uuid()'))
    user = models.ForeignKey('data.User', on_delete=DB_CASCADE, db_column='user_id', related_name='+', db_index=False, null=True, blank=True)
    account_email = models.TextField(default='', db_default=DbSQL("''"), blank=True)
    name = models.TextField()
    email = models.TextField()
    topic = models.TextField(default='general', db_default=DbSQL("'general'"), blank=True)
    message = models.TextField()
    sent = models.BooleanField(default=False, db_default=DbSQL('false'), blank=True)
    created_at = models.DateTimeField(default=timezone.now, db_default=DbSQL('now()'), blank=True)

    class Meta:
        db_table = 'contact_messages'
        indexes = [
            models.Index(fields=['user', 'created_at'], name='ix_contact_messages_user_created'),
        ]


class WaitlistEntry(models.Model):
    id = UUIDStrField(primary_key=True, default=new_uuid, db_default=DbSQL('gen_random_uuid()'))
    name = models.TextField()
    email = models.TextField()
    postcode = models.TextField(default='', db_default=DbSQL("''"), blank=True)
    dogs = models.TextField(default='', db_default=DbSQL("''"), blank=True)
    interests = models.TextField(default='', db_default=DbSQL("''"), blank=True)
    removed = models.BooleanField(default=False, db_default=DbSQL('false'), blank=True)
    removed_at = models.DateTimeField(null=True, blank=True)
    welcome_sent_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(default=timezone.now, db_default=DbSQL('now()'), blank=True)
    updated_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = 'waitlist'
        constraints = [
            models.UniqueConstraint(fields=['email'], condition=models.Q(removed=False), name='uq_waitlist_email_live'),
        ]
        indexes = [
            models.Index(fields=['email'], name='ix_waitlist_email'),
        ]


class WaitlistAttempt(models.Model):
    id = BigSerialField(primary_key=True)
    ip = models.TextField()
    at = models.DateTimeField(default=timezone.now, db_default=DbSQL('now()'), blank=True)

    class Meta:
        db_table = 'waitlist_attempts'
        indexes = [
            models.Index(fields=['at'], name='ix_waitlist_attempts_at'),
            models.Index(fields=['ip', 'at'], name='ix_waitlist_attempts_ip_at'),
        ]
