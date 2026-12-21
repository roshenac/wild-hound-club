"""Pods tables: generated from the SQLAlchemy schema (backend/orm) so the tables, columns, keys, defaults,
checks and indexes stay exactly as they are in PostgreSQL. Edit here from now on; `makemigrations` tracks changes."""
from django.contrib.postgres.fields import ArrayField  # noqa: F401
from django.db import models
from django.utils import timezone  # noqa: F401

from apps.core.db.constraints import RawCheck  # noqa: F401
from apps.core.db.fields import BigSerialField, CascadeUpdateForeignKey, DbSQL, RestrictForeignKey, UUIDStrField, new_uuid  # noqa: F401


class Pod(models.Model):
    id = UUIDStrField(primary_key=True, default=new_uuid, db_default=DbSQL('gen_random_uuid()'))
    name = models.TextField()
    objective = models.TextField(default='', db_default=DbSQL("''"), blank=True)
    category = models.TextField()
    skill_slug = CascadeUpdateForeignKey('data.Skill', on_delete=models.DB_SET_NULL, db_column='skill_slug', related_name='+', db_index=False, null=True, blank=True)
    start_date = models.DateField()
    duration_weeks = models.SmallIntegerField()
    capacity = models.SmallIntegerField()
    weekly_target_sessions = models.SmallIntegerField()
    cancelled = models.BooleanField(default=False, db_default=DbSQL('false'), blank=True)
    cancel_reason = models.TextField(default='', db_default=DbSQL("''"), blank=True)
    auto_created = models.BooleanField(default=False, db_default=DbSQL('false'), blank=True)
    min_checked = models.BooleanField(default=False, db_default=DbSQL('false'), blank=True)
    created_by = models.TextField(default='system', db_default=DbSQL("'system'"), blank=True)
    is_deleted = models.BooleanField(default=False, db_default=DbSQL('false'), blank=True)
    deleted_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(default=timezone.now, db_default=DbSQL('now()'), blank=True)

    class Meta:
        db_table = 'pods'
        indexes = [
            models.Index(fields=['skill_slug', 'start_date'], name='ix_pods_skill_start'),
            models.Index(fields=['start_date'], name='ix_pods_start_date'),
        ]


class PodMember(models.Model):
    id = UUIDStrField(primary_key=True, default=new_uuid, db_default=DbSQL('gen_random_uuid()'))
    pod = models.ForeignKey('data.Pod', on_delete=models.DB_CASCADE, db_column='pod_id', related_name='+', db_index=False)
    user = models.ForeignKey('data.User', on_delete=models.DB_CASCADE, db_column='user_id', related_name='+', db_index=False)
    dog = models.ForeignKey('data.Dog', on_delete=models.DB_CASCADE, db_column='dog_id', related_name='+', db_index=False)
    status = models.TextField(default='active', db_default=DbSQL("'active'"), blank=True)
    share_progress = models.BooleanField(default=True, db_default=DbSQL('true'), blank=True)
    completed_at = models.DateTimeField(null=True, blank=True)
    joined_at = models.DateTimeField(default=timezone.now, db_default=DbSQL('now()'), blank=True)
    left_at = models.DateTimeField(null=True, blank=True)
    left_reason = models.TextField(default='', db_default=DbSQL("''"), blank=True)

    class Meta:
        db_table = 'pod_members'
        constraints = [
            models.UniqueConstraint(fields=['pod', 'user'], name='uq_pod_members_pod_id_user_id'),
        ]
        indexes = [
            models.Index(fields=['dog', 'status'], name='ix_pod_members_dog_status'),
            models.Index(fields=['user', 'status'], name='ix_pod_members_user_status'),
        ]


class PodCheckin(models.Model):
    id = UUIDStrField(primary_key=True, default=new_uuid, db_default=DbSQL('gen_random_uuid()'))
    pod = models.ForeignKey('data.Pod', on_delete=models.DB_CASCADE, db_column='pod_id', related_name='+', db_index=False)
    user = models.ForeignKey('data.User', on_delete=models.DB_CASCADE, db_column='user_id', related_name='+', db_index=False)
    dog = models.ForeignKey('data.Dog', on_delete=models.DB_CASCADE, db_column='dog_id', related_name='+', db_index=False)
    week = models.SmallIntegerField()
    sessions_done = models.SmallIntegerField()
    confidence = models.SmallIntegerField()
    note = models.TextField(default='', db_default=DbSQL("''"), blank=True)
    created_at = models.DateTimeField(default=timezone.now, db_default=DbSQL('now()'), blank=True)

    class Meta:
        db_table = 'pod_checkins'
        constraints = [
            RawCheck(sql='confidence BETWEEN 1 AND 5', name='ck_pod_checkins_confidence'),
            models.UniqueConstraint(fields=['pod', 'user', 'week'], name='uq_pod_checkins_pod_id_user_id_week'),
        ]


class PodMessage(models.Model):
    id = UUIDStrField(primary_key=True, default=new_uuid, db_default=DbSQL('gen_random_uuid()'))
    pod = models.ForeignKey('data.Pod', on_delete=models.DB_CASCADE, db_column='pod_id', related_name='+', db_index=False)
    user = models.ForeignKey('data.User', on_delete=models.DB_CASCADE, db_column='user_id', related_name='+', db_index=False)
    text = models.TextField(default='', db_default=DbSQL("''"), blank=True)
    media = models.ForeignKey('data.File', on_delete=models.DB_SET_NULL, db_column='media_id', related_name='+', db_index=False, null=True, blank=True)
    media_type = models.TextField(null=True, blank=True)
    is_deleted = models.BooleanField(default=False, db_default=DbSQL('false'), blank=True)
    created_at = models.DateTimeField(default=timezone.now, db_default=DbSQL('now()'), blank=True)

    class Meta:
        db_table = 'pod_messages'
        indexes = [
            models.Index(fields=['pod', 'is_deleted', '-created_at'], name='ix_pod_messages_pod_created'),
        ]


class Report(models.Model):
    id = UUIDStrField(primary_key=True, default=new_uuid, db_default=DbSQL('gen_random_uuid()'))
    kind = models.TextField()
    target_id = UUIDStrField()
    pod_id = UUIDStrField()
    reporter = models.ForeignKey('data.User', on_delete=models.DB_CASCADE, db_column='reporter_id', related_name='+', db_index=False)
    reason = models.TextField()
    status = models.TextField(default='open', db_default=DbSQL("'open'"), blank=True)
    created_at = models.DateTimeField(default=timezone.now, db_default=DbSQL('now()'), blank=True)

    class Meta:
        db_table = 'reports'
        constraints = [
            RawCheck(sql="kind IN ('pod_message','pack_message')", name='ck_reports_kind'),
            RawCheck(sql="status IN ('open','dismissed','removed')", name='ck_reports_status'),
        ]
        indexes = [
            models.Index(fields=['-created_at'], name='ix_reports_created'),
        ]
