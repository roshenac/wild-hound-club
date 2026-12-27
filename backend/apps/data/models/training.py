"""Training models. Django migrations track database schema changes."""
from django.contrib.postgres.fields import ArrayField  # noqa: F401
from django.db import models
from django.utils import timezone  # noqa: F401

from apps.core.db.constraints import RawCheck  # noqa: F401
from apps.core.db.fields import BigSerialField, CascadeUpdateForeignKey, DB_CASCADE, DB_SET_NULL, DbSQL, RestrictForeignKey, UUIDStrField, new_uuid  # noqa: F401


class UserFavouriteSkill(models.Model):
    pk = models.CompositePrimaryKey('user', 'skill_slug')
    user = models.ForeignKey('data.User', on_delete=DB_CASCADE, db_column='user_id', related_name='+', db_index=False)
    skill_slug = CascadeUpdateForeignKey('data.Skill', on_delete=DB_CASCADE, db_column='skill_slug', related_name='+', db_index=False)
    created_at = models.DateTimeField(default=timezone.now, db_default=DbSQL('now()'), blank=True)

    class Meta:
        db_table = 'user_favourite_skills'


class Skill(models.Model):
    slug = models.TextField(primary_key=True)
    order = models.IntegerField()
    name = models.TextField()
    description = models.TextField(default='', db_default=DbSQL("''"), blank=True)
    default_unlocked = models.BooleanField(default=False, db_default=DbSQL('false'), blank=True)
    requires_all_previous = models.BooleanField(default=False, db_default=DbSQL('false'), blank=True)
    active = models.BooleanField(default=True, db_default=DbSQL('true'), blank=True)
    stages = models.JSONField(db_default=DbSQL("'[]'::jsonb"), blank=True)
    created_at = models.DateTimeField(default=timezone.now, db_default=DbSQL('now()'), blank=True)

    class Meta:
        db_table = 'skills'
        indexes = [
            models.Index(fields=['active', 'order'], name='ix_skills_active_order'),
        ]


class Milestone(models.Model):
    key = models.TextField(primary_key=True)
    order = models.IntegerField()
    title = models.TextField()
    threshold = models.IntegerField(null=True, blank=True)
    reward = models.TextField(default='', db_default=DbSQL("''"), blank=True)
    kind = models.TextField()
    active = models.BooleanField(default=True, db_default=DbSQL('true'), blank=True)
    created_at = models.DateTimeField(default=timezone.now, db_default=DbSQL('now()'), blank=True)

    class Meta:
        db_table = 'milestones'
        constraints = [
            RawCheck(sql="kind IN ('rank','special')", name='ck_milestones_kind'),
        ]


class AppConfig(models.Model):
    key = models.TextField(primary_key=True)
    value = models.JSONField(db_default=DbSQL("'{}'::jsonb"), blank=True)
    updated_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = 'app_config'


class SkillUnlock(models.Model):
    id = UUIDStrField(primary_key=True, default=new_uuid, db_default=DbSQL('gen_random_uuid()'))
    dog = models.ForeignKey('data.Dog', on_delete=DB_CASCADE, db_column='dog_id', related_name='+', db_index=False)
    owner = models.ForeignKey('data.User', on_delete=DB_CASCADE, db_column='owner_id', related_name='+', db_index=False)
    skill_slug = CascadeUpdateForeignKey('data.Skill', on_delete=DB_CASCADE, db_column='skill_slug', related_name='+', db_index=False)
    source = models.TextField(default='', db_default=DbSQL("''"), blank=True)
    granted_by = models.ForeignKey('data.User', on_delete=DB_SET_NULL, db_column='granted_by', related_name='+', db_index=False, null=True, blank=True)
    created_at = models.DateTimeField(default=timezone.now, db_default=DbSQL('now()'), blank=True)

    class Meta:
        db_table = 'skill_unlocks'
        constraints = [
            models.UniqueConstraint(fields=['dog', 'skill_slug'], name='uq_skill_unlocks_dog_id_skill_slug'),
        ]
        indexes = [
            models.Index(fields=['owner'], name='ix_skill_unlocks_owner_id'),
        ]


class StageProgress(models.Model):
    id = UUIDStrField(primary_key=True, default=new_uuid, db_default=DbSQL('gen_random_uuid()'))
    dog = models.ForeignKey('data.Dog', on_delete=DB_CASCADE, db_column='dog_id', related_name='+', db_index=False)
    owner = models.ForeignKey('data.User', on_delete=DB_CASCADE, db_column='owner_id', related_name='+', db_index=False)
    skill_slug = CascadeUpdateForeignKey('data.Skill', on_delete=DB_CASCADE, db_column='skill_slug', related_name='+', db_index=False)
    stage = models.SmallIntegerField()
    status = models.TextField(default='available', db_default=DbSQL("'available'"), blank=True)
    checked = ArrayField(models.SmallIntegerField(), db_default=DbSQL("'{}'"), blank=True)
    submission_method = models.TextField(default='', db_default=DbSQL("''"), blank=True)
    video_url = models.TextField(default='', db_default=DbSQL("''"), blank=True)
    feedback = models.TextField(default='', db_default=DbSQL("''"), blank=True)
    submitted_at = models.DateTimeField(null=True, blank=True)
    completed_at = models.DateTimeField(null=True, blank=True)
    approved_by = models.ForeignKey('data.User', on_delete=DB_SET_NULL, db_column='approved_by', related_name='+', db_index=False, null=True, blank=True)
    updated_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = 'stage_progress'
        constraints = [
            RawCheck(sql="status IN ('available','in_progress','pending_approval','completed')", name='ck_stage_progress_status'),
            models.UniqueConstraint(fields=['dog', 'skill_slug', 'stage'], name='uq_stage_progress_dog_id_skill_slug_stage'),
        ]
        indexes = [
            models.Index(fields=['stage', 'status'], name='ix_stage_progress_stage_status'),
        ]


class SkillPass(models.Model):
    id = UUIDStrField(primary_key=True, default=new_uuid, db_default=DbSQL('gen_random_uuid()'))
    dog = models.ForeignKey('data.Dog', on_delete=DB_CASCADE, db_column='dog_id', related_name='+', db_index=False)
    skill_slug = CascadeUpdateForeignKey('data.Skill', on_delete=DB_CASCADE, db_column='skill_slug', related_name='+', db_index=False)
    source = models.TextField(default='', db_default=DbSQL("''"), blank=True)
    created_at = models.DateTimeField(default=timezone.now, db_default=DbSQL('now()'), blank=True)

    class Meta:
        db_table = 'skill_passes'
        constraints = [
            models.UniqueConstraint(fields=['dog', 'skill_slug'], name='uq_skill_passes_dog_id_skill_slug'),
        ]


class TrainingLog(models.Model):
    id = UUIDStrField(primary_key=True, default=new_uuid, db_default=DbSQL('gen_random_uuid()'))
    owner = models.ForeignKey('data.User', on_delete=DB_CASCADE, db_column='owner_id', related_name='+', db_index=False)
    dog = models.ForeignKey('data.Dog', on_delete=DB_CASCADE, db_column='dog_id', related_name='+', db_index=False)
    pod = models.ForeignKey('data.Pod', on_delete=DB_SET_NULL, db_column='pod_id', related_name='+', db_index=False, null=True, blank=True)
    skill_slug = CascadeUpdateForeignKey('data.Skill', on_delete=DB_SET_NULL, db_column='skill_slug', related_name='+', db_index=False, null=True, blank=True)
    stage = models.SmallIntegerField(null=True, blank=True)
    owner_name = models.TextField(default='', db_default=DbSQL("''"), blank=True)
    dog_name = models.TextField(default='', db_default=DbSQL("''"), blank=True)
    date = models.DateField()
    duration_min = models.IntegerField()
    outcome = models.TextField()
    location = models.TextField(default='', db_default=DbSQL("''"), blank=True)
    notes = models.TextField(default='', db_default=DbSQL("''"), blank=True)
    video_url = models.TextField(default='', db_default=DbSQL("''"), blank=True)
    is_deleted = models.BooleanField(default=False, db_default=DbSQL('false'), blank=True)
    created_at = models.DateTimeField(default=timezone.now, db_default=DbSQL('now()'), blank=True)

    class Meta:
        db_table = 'training_logs'
        constraints = [
            RawCheck(sql='duration_min BETWEEN 1 AND 600', name='ck_training_logs_duration'),
            RawCheck(sql="outcome IN ('great','good','tough')", name='ck_training_logs_outcome'),
        ]
        indexes = [
            models.Index(fields=['dog', 'date'], name='ix_training_logs_dog_date'),
            models.Index(fields=['owner', '-date'], name='ix_training_logs_owner_date'),
            models.Index(fields=['pod', 'owner'], name='ix_training_logs_pod_owner'),
        ]


class PointsEntry(models.Model):
    id = UUIDStrField(primary_key=True, default=new_uuid, db_default=DbSQL('gen_random_uuid()'))
    source_key = models.TextField()
    dog = models.ForeignKey('data.Dog', on_delete=DB_SET_NULL, db_column='dog_id', related_name='+', db_index=False, null=True, blank=True)
    owner = models.ForeignKey('data.User', on_delete=DB_CASCADE, db_column='owner_id', related_name='+', db_index=False)
    points = models.IntegerField()
    reason = models.TextField(default='', db_default=DbSQL("''"), blank=True)
    created_at = models.DateTimeField(default=timezone.now, db_default=DbSQL('now()'), blank=True)

    class Meta:
        db_table = 'points_ledger'
        constraints = [
            models.UniqueConstraint(fields=['source_key'], name='uq_points_ledger_source_key'),
        ]
        indexes = [
            models.Index(fields=['owner', '-created_at'], name='ix_points_ledger_owner_created'),
        ]


class Achievement(models.Model):
    id = UUIDStrField(primary_key=True, default=new_uuid, db_default=DbSQL('gen_random_uuid()'))
    key = models.TextField()
    badge = models.TextField()
    title = models.TextField()
    detail = models.TextField(default='', db_default=DbSQL("''"), blank=True)
    user = models.ForeignKey('data.User', on_delete=DB_CASCADE, db_column='user_id', related_name='+', db_index=False)
    dog = models.ForeignKey('data.Dog', on_delete=DB_CASCADE, db_column='dog_id', related_name='+', db_index=False, null=True, blank=True)
    created_at = models.DateTimeField(default=timezone.now, db_default=DbSQL('now()'), blank=True)

    class Meta:
        db_table = 'achievements'
        constraints = [
            models.UniqueConstraint(fields=['key'], name='uq_achievements_key'),
        ]
        indexes = [
            models.Index(fields=['dog'], name='ix_achievements_dog_id'),
            models.Index(fields=['user'], name='ix_achievements_user_id'),
        ]


class RewardClaim(models.Model):
    id = UUIDStrField(primary_key=True, default=new_uuid, db_default=DbSQL('gen_random_uuid()'))
    dog = models.ForeignKey('data.Dog', on_delete=DB_SET_NULL, db_column='dog_id', related_name='+', db_index=False, null=True, blank=True)
    owner = models.ForeignKey('data.User', on_delete=DB_CASCADE, db_column='owner_id', related_name='+', db_index=False)
    milestone_key = RestrictForeignKey('data.Milestone', on_update_cascade=True, db_column='milestone_key', related_name='+', db_index=False)
    title = models.TextField()
    reward = models.TextField(default='', db_default=DbSQL("''"), blank=True)
    physical = models.BooleanField(default=False, db_default=DbSQL('false'), blank=True)
    address = models.JSONField(null=True, blank=True)
    status = models.TextField(default='requested', db_default=DbSQL("'requested'"), blank=True)
    note = models.TextField(default='', db_default=DbSQL("''"), blank=True)
    created_at = models.DateTimeField(default=timezone.now, db_default=DbSQL('now()'), blank=True)
    updated_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = 'reward_claims'
        constraints = [
            models.UniqueConstraint(fields=['owner', 'milestone_key'], name='uq_reward_claims_owner_milestone_key'),
        ]
        indexes = [
            models.Index(fields=['-created_at'], name='ix_reward_claims_created'),
            models.Index(fields=['owner'], name='ix_reward_claims_owner_id'),
        ]
