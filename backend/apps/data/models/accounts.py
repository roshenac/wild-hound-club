"""Account models. Django migrations track database schema changes."""
from django.contrib.postgres.fields import ArrayField  # noqa: F401
from django.conf import settings
from django.db import models
from django.utils import timezone  # noqa: F401

from apps.core.db.constraints import RawCheck  # noqa: F401
from apps.core.db.fields import BigSerialField, CascadeUpdateForeignKey, DB_CASCADE, DB_SET_NULL, DbSQL, RestrictForeignKey, UUIDStrField, new_uuid  # noqa: F401


class User(models.Model):
    access_state = models.CharField(max_length=24, default="active", db_default="active")
    user_id = models.TextField(primary_key=True)
    email = models.TextField(default='', db_default=DbSQL("''"), blank=True)
    first_name = models.TextField(default='', db_default=DbSQL("''"), blank=True)
    last_name = models.TextField(default='', db_default=DbSQL("''"), blank=True)
    phone = models.TextField(default='', db_default=DbSQL("''"), blank=True)
    country = models.TextField(default='', db_default=DbSQL("''"), blank=True)
    instagram_handle = models.CharField(max_length=30, default='', db_default=DbSQL("''"), blank=True)
    role = models.TextField(null=True, blank=True)
    env = models.TextField(null=True, blank=True)
    membership_status = models.TextField(default='none', db_default=DbSQL("'none'"), blank=True)
    membership_renews_at = models.DateTimeField(null=True, blank=True)
    membership_cancels_at_period_end = models.BooleanField(default=False, db_default=DbSQL('false'), blank=True)
    stripe_customer_id = models.TextField(null=True, blank=True)
    stripe_subscription_id = models.TextField(null=True, blank=True)
    membership_provider = models.TextField(default='none', db_default=DbSQL("'none'"), blank=True)
    apple_app_account_token = models.UUIDField(null=True, blank=True, unique=True)
    apple_original_transaction_id = models.TextField(null=True, blank=True, unique=True)
    subscription_status = models.TextField(null=True, blank=True)
    terms_version = models.TextField(null=True, blank=True)
    terms_accepted_at = models.DateTimeField(null=True, blank=True)
    welcome_sent = models.BooleanField(default=False, db_default=DbSQL('false'), blank=True)
    pack_waiting_since = models.TextField(null=True, blank=True)
    pack_waiting_notified = models.TextField(null=True, blank=True)
    photo_path = models.TextField(null=True, blank=True)
    delete_club_identity = models.BooleanField(default=False, db_default=False, editable=False)
    deletion_requested_at = models.DateTimeField(null=True, blank=True)
    deletion_scheduled_for = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(default=timezone.now, db_default=DbSQL('now()'), blank=True)

    class Meta:
        db_table = 'users'
        constraints = [
            RawCheck(sql="membership_status IN ('none','active','past_due','cancelled','expired')", name='ck_users_membership_status'),
        ]
        indexes = [
            models.Index(fields=['deletion_scheduled_for'], name='ix_users_deletion_scheduled_for'),
            models.Index(fields=['env', '-created_at'], name='ix_users_env_created'),
            models.Index(fields=['stripe_subscription_id'], name='ix_users_stripe_subscription_id'),
        ]


class AuthentikIdentity(models.Model):
    """Stable Authentik subject to local Django account mapping."""
    subject = models.TextField(primary_key=True)
    issuer = models.TextField(default="", blank=True, editable=False)
    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="authentik_identity")
    created_at = models.DateTimeField(default=timezone.now, db_default=DbSQL('now()'), blank=True)

    class Meta:
        db_table = 'authentik_identities'


class Dog(models.Model):
    id = UUIDStrField(primary_key=True, default=new_uuid, db_default=DbSQL('gen_random_uuid()'))
    owner = models.ForeignKey('data.User', on_delete=DB_CASCADE, db_column='owner_id', related_name='+', db_index=False)
    name = models.TextField()
    breed = models.TextField(default='', db_default=DbSQL("''"), blank=True)
    date_of_birth = models.DateField(null=True, blank=True)
    photo_path = models.TextField(null=True, blank=True)
    is_deleted = models.BooleanField(default=False, db_default=DbSQL('false'), blank=True)
    created_at = models.DateTimeField(default=timezone.now, db_default=DbSQL('now()'), blank=True)

    class Meta:
        db_table = 'dogs'
        indexes = [
            models.Index(fields=['owner', 'created_at'], name='ix_dogs_owner_created'),
        ]


class File(models.Model):
    id = UUIDStrField(primary_key=True, default=new_uuid, db_default=DbSQL('gen_random_uuid()'))
    owner = models.ForeignKey('data.User', on_delete=DB_SET_NULL, db_column='owner_id', related_name='+', db_index=False, null=True, blank=True)
    dog = models.ForeignKey('data.Dog', on_delete=DB_SET_NULL, db_column='dog_id', related_name='+', db_index=False, null=True, blank=True)
    log = models.ForeignKey('data.TrainingLog', on_delete=DB_SET_NULL, db_column='log_id', related_name='+', db_index=False, null=True, blank=True)
    pod = models.ForeignKey('data.Pod', on_delete=DB_SET_NULL, db_column='pod_id', related_name='+', db_index=False, null=True, blank=True)
    storage_path = models.TextField()
    original_filename = models.TextField(default='', db_default=DbSQL("''"), blank=True)
    content_type = models.TextField()
    size = models.BigIntegerField(db_default=DbSQL('0'))
    is_deleted = models.BooleanField(default=False, db_default=DbSQL('false'), blank=True)
    purged = models.BooleanField(default=False, db_default=DbSQL('false'), blank=True)
    created_at = models.DateTimeField(default=timezone.now, db_default=DbSQL('now()'), blank=True)

    class Meta:
        db_table = 'files'
        indexes = [
            models.Index(fields=['dog'], name='ix_files_dog_id'),
            models.Index(fields=['log'], name='ix_files_log_id'),
            models.Index(fields=['owner'], name='ix_files_owner_id'),
            models.Index(fields=['pod'], name='ix_files_pod_id'),
            models.Index(fields=['storage_path'], name='ix_files_storage_path'),
        ]


class DeletionLog(models.Model):
    id = BigSerialField(primary_key=True)
    purged_at = models.DateTimeField(default=timezone.now, db_default=DbSQL('now()'), blank=True)
    dogs = models.IntegerField(db_default=DbSQL('0'))

    class Meta:
        db_table = 'deletion_log'


class AccountAccess(models.Model):
    """Minimal, time-limited security events. Never store bodies, credentials or query strings."""
    actor = models.CharField(max_length=150, blank=True)
    target = models.CharField(max_length=150, blank=True)
    event = models.CharField(max_length=80)
    status = models.PositiveSmallIntegerField()
    created_at = models.DateTimeField(default=timezone.now, db_index=True)

    class Meta:
        db_table = "account_access"
        ordering = ["-created_at"]
