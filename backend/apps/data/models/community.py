"""Community models. Django migrations track database schema changes."""
from django.contrib.postgres.fields import ArrayField  # noqa: F401
from django.db import models
from django.utils import timezone  # noqa: F401

from apps.core.db.constraints import RawCheck  # noqa: F401
from apps.core.db.fields import BigSerialField, CascadeUpdateForeignKey, DB_CASCADE, DB_SET_NULL, DbSQL, RestrictForeignKey, UUIDStrField, new_uuid  # noqa: F401
from apps.data.private import PrivateTextField


class PackProfile(models.Model):
    user = models.OneToOneField('data.User', on_delete=DB_CASCADE, db_column='user_id', related_name='+', primary_key=True)
    opted_in = models.BooleanField(default=False, db_default=DbSQL('false'), blank=True)
    postcode = models.TextField(default='', db_default=DbSQL("''"), blank=True)
    included_dog_ids = ArrayField(models.TextField(), db_default=DbSQL("'{}'"), blank=True)
    availability = ArrayField(models.TextField(), db_default=DbSQL("'{}'"), blank=True)
    interests = ArrayField(models.TextField(), db_default=DbSQL("'{}'"), blank=True)
    temperament = models.TextField(default='calm', db_default=DbSQL("'calm'"), blank=True)
    good_with_dogs = models.BooleanField(default=True, db_default=DbSQL('true'), blank=True)
    behaviour_notes = models.TextField(default='', db_default=DbSQL("''"), blank=True)
    share_behaviour = models.BooleanField(default=False, db_default=DbSQL('false'), blank=True)
    bio = models.TextField(default='', db_default=DbSQL("''"), blank=True)
    updated_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = 'pack_profiles'
        constraints = [
            RawCheck(sql="temperament IN ('calm','some_reactivity','reactive')", name='ck_pack_profiles_temperament'),
        ]


class Pack(models.Model):
    id = UUIDStrField(primary_key=True, default=new_uuid, db_default=DbSQL('gen_random_uuid()'))
    name = models.TextField()
    month = models.TextField()
    status = models.TextField(default='draft', db_default=DbSQL("'draft'"), blank=True)
    reasons = ArrayField(models.TextField(), db_default=DbSQL("'{}'"), blank=True)
    meeting_point = models.JSONField(null=True, blank=True)
    meeting_point_sig = models.TextField(null=True, blank=True)
    decided_at = models.DateTimeField(null=True, blank=True)
    decided_by = models.ForeignKey('data.User', on_delete=DB_SET_NULL, db_column='decided_by', related_name='+', db_index=False, null=True, blank=True)
    created_at = models.DateTimeField(default=timezone.now, db_default=DbSQL('now()'), blank=True)

    class Meta:
        db_table = 'packs'
        constraints = [
            RawCheck(sql="status IN ('draft','approved','rejected','superseded')", name='ck_packs_status'),
        ]
        indexes = [
            models.Index(fields=['month', 'status'], name='ix_packs_month_status'),
        ]


class PackMember(models.Model):
    pk = models.CompositePrimaryKey('pack', 'user')
    pack = models.ForeignKey('data.Pack', on_delete=DB_CASCADE, db_column='pack_id', related_name='+', db_index=False)
    user = models.ForeignKey('data.User', on_delete=DB_CASCADE, db_column='user_id', related_name='+', db_index=False)
    position = models.SmallIntegerField(db_default=DbSQL('0'))
    added_at = models.DateTimeField(default=timezone.now, db_default=DbSQL('now()'), blank=True)

    class Meta:
        db_table = 'pack_members'
        indexes = [
            models.Index(fields=['user'], name='ix_pack_members_user_id'),
        ]


class PackMessage(models.Model):
    id = UUIDStrField(primary_key=True, default=new_uuid, db_default=DbSQL('gen_random_uuid()'))
    pack = models.ForeignKey('data.Pack', on_delete=DB_CASCADE, db_column='pack_id', related_name='+', db_index=False)
    user = models.ForeignKey('data.User', on_delete=DB_CASCADE, db_column='user_id', related_name='+', db_index=False)
    text = models.TextField(default='', db_default=DbSQL("''"), blank=True)
    walk_title = models.TextField(default='', db_default=DbSQL("''"), blank=True)
    is_deleted = models.BooleanField(default=False, db_default=DbSQL('false'), blank=True)
    created_at = models.DateTimeField(default=timezone.now, db_default=DbSQL('now()'), blank=True)

    class Meta:
        db_table = 'pack_messages'
        indexes = [
            models.Index(fields=['pack', 'is_deleted', '-created_at'], name='ix_pack_messages_pack_created'),
        ]


class PackMessagePhoto(models.Model):
    id = UUIDStrField(primary_key=True, default=new_uuid, db_default=DbSQL('gen_random_uuid()'))
    message = models.ForeignKey('data.PackMessage', on_delete=DB_CASCADE, db_column='message_id', related_name='+', db_index=False)
    path = models.TextField()
    content_type = models.TextField()
    position = models.SmallIntegerField(db_default=DbSQL('0'))

    class Meta:
        db_table = 'pack_message_photos'
        indexes = [
            models.Index(fields=['message'], name='ix_pack_message_photos_message_id'),
        ]


class PackWalk(models.Model):
    id = UUIDStrField(primary_key=True, default=new_uuid, db_default=DbSQL('gen_random_uuid()'))
    pack = models.ForeignKey('data.Pack', on_delete=DB_CASCADE, db_column='pack_id', related_name='+', db_index=False)
    title = models.TextField()
    start_at = models.DateTimeField()
    meeting_point = models.TextField(default='', db_default=DbSQL("''"), blank=True)
    adventure = models.ForeignKey('data.Adventure', on_delete=DB_SET_NULL, db_column='adventure_id', related_name='+', db_index=False, null=True, blank=True)
    note = models.TextField(default='', db_default=DbSQL("''"), blank=True)
    created_by = models.ForeignKey('data.User', on_delete=DB_CASCADE, db_column='created_by', related_name='+', db_index=False)
    cancelled = models.BooleanField(default=False, db_default=DbSQL('false'), blank=True)
    created_at = models.DateTimeField(default=timezone.now, db_default=DbSQL('now()'), blank=True)

    class Meta:
        db_table = 'pack_walks'
        indexes = [
            models.Index(fields=['pack', 'start_at'], name='ix_pack_walks_pack_start'),
        ]


class PackWalkResponse(models.Model):
    pk = models.CompositePrimaryKey('walk', 'user')
    walk = models.ForeignKey('data.PackWalk', on_delete=DB_CASCADE, db_column='walk_id', related_name='+', db_index=False)
    user = models.ForeignKey('data.User', on_delete=DB_CASCADE, db_column='user_id', related_name='+', db_index=False)
    response = models.TextField()
    updated_at = models.DateTimeField(default=timezone.now, db_default=DbSQL('now()'), blank=True)

    class Meta:
        db_table = 'pack_walk_responses'
        constraints = [
            RawCheck(sql="response IN ('in','maybe','out')", name='ck_pack_walk_responses_response'),
        ]


class Notification(models.Model):
    id = UUIDStrField(primary_key=True, default=new_uuid, db_default=DbSQL('gen_random_uuid()'))
    user = models.ForeignKey('data.User', on_delete=DB_CASCADE, db_column='user_id', related_name='+', db_index=False)
    text = models.TextField()
    link = models.TextField(default='', db_default=DbSQL("''"), blank=True)
    read = models.BooleanField(default=False, db_default=DbSQL('false'), blank=True)
    created_at = models.DateTimeField(default=timezone.now, db_default=DbSQL('now()'), blank=True)

    class Meta:
        db_table = 'notifications'
        indexes = [
            models.Index(fields=['user', '-created_at'], name='ix_notifications_user_created'),
        ]


class PushSubscription(models.Model):
    id = UUIDStrField(primary_key=True, default=new_uuid, db_default=DbSQL('gen_random_uuid()'))
    user = models.ForeignKey('data.User', on_delete=DB_CASCADE, db_column='user_id', related_name='+', db_index=False)
    endpoint_hash = models.CharField(max_length=64, unique=True)
    endpoint = PrivateTextField()
    keys = PrivateTextField()
    created_at = models.DateTimeField(default=timezone.now, db_default=DbSQL('now()'), blank=True)

    class Meta:
        db_table = 'push_subscriptions'
        indexes = [
            models.Index(fields=['user'], name='ix_push_subscriptions_user'),
        ]


class GeoCache(models.Model):
    q = models.TextField(primary_key=True)
    name = models.TextField(default='', db_default=DbSQL("''"), blank=True)
    lat = models.FloatField(null=True, blank=True)
    lng = models.FloatField(null=True, blank=True)
    updated_at = models.DateTimeField(default=timezone.now, db_default=DbSQL('now()'), blank=True)

    class Meta:
        db_table = 'geo_cache'


class WeatherCache(models.Model):
    key = models.TextField(primary_key=True)
    data = models.JSONField()
    fetched_at = models.DateTimeField(default=timezone.now, db_default=DbSQL('now()'), blank=True)

    class Meta:
        db_table = 'weather_cache'
