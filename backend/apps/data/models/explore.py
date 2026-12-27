"""Explore models. Django migrations track database schema changes."""
from django.contrib.postgres.fields import ArrayField  # noqa: F401
from django.db import models
from django.utils import timezone
from apps.data.private import PrivateTextField  # noqa: F401

from apps.core.db.constraints import RawCheck  # noqa: F401
from apps.core.db.fields import BigSerialField, CascadeUpdateForeignKey, DB_CASCADE, DB_SET_NULL, DbSQL, RestrictForeignKey, UUIDStrField, new_uuid  # noqa: F401


class Adventure(models.Model):
    id = UUIDStrField(primary_key=True, default=new_uuid, db_default=DbSQL('gen_random_uuid()'))
    seed_key = models.TextField(null=True, blank=True)
    title = models.TextField()
    area = models.TextField(default='', db_default=DbSQL("''"), blank=True)
    terrain = models.TextField(default='', db_default=DbSQL("''"), blank=True)
    difficulty = models.TextField(default='moderate', db_default=DbSQL("'moderate'"), blank=True)
    distance_km = models.FloatField(db_default=DbSQL('0'))
    duration_hours = models.FloatField(db_default=DbSQL('0'))
    dog_suitability = models.TextField(default='', db_default=DbSQL("''"), blank=True)
    description = models.TextField(default='', db_default=DbSQL("''"), blank=True)
    map_url = models.TextField(default='', db_default=DbSQL("''"), blank=True)
    image_file = models.ForeignKey('data.AdminFile', on_delete=DB_SET_NULL, db_column='image_file_id', related_name='+', db_index=False, null=True, blank=True)
    active = models.BooleanField(default=True, db_default=DbSQL('true'), blank=True)
    lat = models.FloatField(null=True, blank=True)
    lng = models.FloatField(null=True, blank=True)
    route = models.JSONField(db_default=DbSQL("'[]'::jsonb"), blank=True)
    is_deleted = models.BooleanField(default=False, db_default=DbSQL('false'), blank=True)
    created_at = models.DateTimeField(default=timezone.now, db_default=DbSQL('now()'), blank=True)

    class Meta:
        db_table = 'adventures'
        constraints = [
            RawCheck(sql="difficulty IN ('easy','moderate','challenging')", name='ck_adventures_difficulty'),
            models.UniqueConstraint(fields=['seed_key'], name='uq_adventures_seed_key'),
        ]


class AdventureFavourite(models.Model):
    pk = models.CompositePrimaryKey('user', 'adventure')
    user = models.ForeignKey('data.User', on_delete=DB_CASCADE, db_column='user_id', related_name='+', db_index=False)
    adventure = models.ForeignKey('data.Adventure', on_delete=DB_CASCADE, db_column='adventure_id', related_name='+', db_index=False)
    created_at = models.DateTimeField(default=timezone.now, db_default=DbSQL('now()'), blank=True)

    class Meta:
        db_table = 'adventure_favourites'


class AdventureReview(models.Model):
    id = UUIDStrField(primary_key=True, default=new_uuid, db_default=DbSQL('gen_random_uuid()'))
    adventure = models.ForeignKey('data.Adventure', on_delete=DB_CASCADE, db_column='adventure_id', related_name='+', db_index=False)
    user = models.ForeignKey('data.User', on_delete=DB_CASCADE, db_column='user_id', related_name='+', db_index=False)
    dog = models.ForeignKey('data.Dog', on_delete=DB_SET_NULL, db_column='dog_id', related_name='+', db_index=False, null=True, blank=True)
    rating = models.SmallIntegerField()
    text = models.TextField(default='', db_default=DbSQL("''"), blank=True)
    tip = models.TextField(default='', db_default=DbSQL("''"), blank=True)
    status = models.TextField(default='pending', db_default=DbSQL("'pending'"), blank=True)
    admin_note = models.TextField(default='', db_default=DbSQL("''"), blank=True)
    created_at = models.DateTimeField(default=timezone.now, db_default=DbSQL('now()'), blank=True)
    updated_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = 'adventure_reviews'
        constraints = [
            RawCheck(sql='rating BETWEEN 1 AND 5', name='ck_adventure_reviews_rating'),
            RawCheck(sql="status IN ('pending','approved','rejected')", name='ck_adventure_reviews_status'),
            models.UniqueConstraint(fields=['adventure', 'user'], name='uq_adventure_reviews_adventure_id_user_id'),
        ]
        indexes = [
            models.Index(fields=['status', '-updated_at'], name='ix_adventure_reviews_status_updated'),
            models.Index(fields=['user'], name='ix_adventure_reviews_user_id'),
        ]


class EmergencyPlan(models.Model):
    user = models.OneToOneField('data.User', on_delete=DB_CASCADE, db_column='user_id', related_name='+', primary_key=True)
    vet_name = PrivateTextField(default='', db_default=DbSQL("''"), blank=True)
    vet_phone = PrivateTextField(default='', db_default=DbSQL("''"), blank=True)
    ice_name = PrivateTextField(default='', db_default=DbSQL("''"), blank=True)
    ice_phone = PrivateTextField(default='', db_default=DbSQL("''"), blank=True)
    route = PrivateTextField(default='', db_default=DbSQL("''"), blank=True)
    parking = PrivateTextField(default='', db_default=DbSQL("''"), blank=True)
    grid_ref = PrivateTextField(default='', db_default=DbSQL("''"), blank=True)
    dog_notes = PrivateTextField(default='', db_default=DbSQL("''"), blank=True)
    finish_time = PrivateTextField(default='', db_default=DbSQL("''"), blank=True)
    updated_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = 'emergency_plans'


class MedicalCard(models.Model):
    dog = models.OneToOneField('data.Dog', on_delete=DB_CASCADE, db_column='dog_id', related_name='+', primary_key=True)
    user = models.ForeignKey('data.User', on_delete=DB_CASCADE, db_column='user_id', related_name='+', db_index=False)
    microchip = PrivateTextField(default='', db_default=DbSQL("''"), blank=True)
    owner_phone = PrivateTextField(default='', db_default=DbSQL("''"), blank=True)
    insurer = PrivateTextField(default='', db_default=DbSQL("''"), blank=True)
    policy_no = PrivateTextField(default='', db_default=DbSQL("''"), blank=True)
    allergies = PrivateTextField(default='', db_default=DbSQL("''"), blank=True)
    medication = PrivateTextField(default='', db_default=DbSQL("''"), blank=True)
    conditions = PrivateTextField(default='', db_default=DbSQL("''"), blank=True)
    updated_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = 'medical_cards'
        indexes = [
            models.Index(fields=['user'], name='ix_medical_cards_user_id'),
        ]


class PackingChecklist(models.Model):
    user = models.OneToOneField('data.User', on_delete=DB_CASCADE, db_column='user_id', related_name='+', primary_key=True)
    checked = ArrayField(models.TextField(), db_default=DbSQL("'{}'"), blank=True)
    updated_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = 'packing_checklists'


class DogPackingChecklist(models.Model):
    dog = models.OneToOneField('data.Dog', on_delete=DB_CASCADE, db_column='dog_id', related_name='+', primary_key=True)
    checked = ArrayField(models.TextField(), db_default=DbSQL("'{}'"), blank=True)
    updated_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = 'dog_packing_checklists'

class MemberKeyCheck(models.Model):
    id = models.PositiveSmallIntegerField(primary_key=True)
    marker = PrivateTextField()

    class Meta:
        db_table = "member_key_check"
