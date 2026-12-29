"""Commerce models. Django migrations track database schema changes."""
from django.contrib.postgres.fields import ArrayField  # noqa: F401
from django.db import models
from django.utils import timezone  # noqa: F401

from apps.core.db.constraints import RawCheck  # noqa: F401
from apps.core.db.fields import BigSerialField, CascadeUpdateForeignKey, DB_CASCADE, DB_SET_NULL, DbSQL, RestrictForeignKey, UUIDStrField, new_uuid  # noqa: F401


class PaymentTransaction(models.Model):
    id = UUIDStrField(primary_key=True, default=new_uuid, db_default=DbSQL('gen_random_uuid()'))
    session_id = models.TextField()
    user = models.ForeignKey('data.User', on_delete=DB_SET_NULL, db_column='user_id', related_name='+', db_index=False, null=True, blank=True)
    kind = models.TextField()
    description = models.TextField(default='', db_default=DbSQL("''"), blank=True)
    dog = models.ForeignKey('data.Dog', on_delete=DB_SET_NULL, db_column='dog_id', related_name='+', db_index=False, null=True, blank=True)
    skill_slug = CascadeUpdateForeignKey('data.Skill', on_delete=DB_SET_NULL, db_column='skill_slug', related_name='+', db_index=False, null=True, blank=True)
    booking = models.ForeignKey('data.EventBooking', on_delete=DB_SET_NULL, db_column='booking_id', related_name='+', db_index=False, null=True, blank=True)
    amount_cents = models.IntegerField(db_default=DbSQL('0'))
    amount_paid_cents = models.IntegerField(null=True, blank=True)
    currency = models.TextField(default='gbp', db_default=DbSQL("'gbp'"), blank=True)
    status = models.TextField(default='initiated', db_default=DbSQL("'initiated'"), blank=True)
    payment_status = models.TextField(default='pending', db_default=DbSQL("'pending'"), blank=True)
    fulfilled = models.BooleanField(default=False, db_default=DbSQL('false'), blank=True)
    fulfilled_at = models.DateTimeField(null=True, blank=True)
    fulfil_attempts = models.IntegerField(db_default=DbSQL('0'))
    fulfil_error = models.BooleanField(default=False, db_default=DbSQL('false'), blank=True)
    fulfil_error_message = models.TextField(default='', db_default=DbSQL("''"), blank=True)
    fulfil_claimed_until = models.DateTimeField(null=True, blank=True)
    admin_free = models.BooleanField(default=False, db_default=DbSQL('false'), blank=True)
    subtotal_pence = models.IntegerField(null=True, blank=True)
    delivery_pence = models.IntegerField(null=True, blank=True)
    stock_taken = models.BooleanField(default=False, db_default=DbSQL('false'), blank=True)
    stock_issue = models.BooleanField(default=False, db_default=DbSQL('false'), blank=True)
    stripe_subscription_id = models.TextField(null=True, blank=True)
    stripe_payment_intent_id = models.TextField(null=True, blank=True)
    stripe_customer_id = models.TextField(null=True, blank=True)
    subscription_status = models.TextField(null=True, blank=True)
    paid_at = models.DateTimeField(null=True, blank=True)
    receipt_due = models.DateTimeField(null=True, blank=True, db_index=True)
    receipt_sent = models.DateTimeField(null=True, blank=True)
    receipt_attempts = models.PositiveSmallIntegerField(default=0, db_default=0)
    refunded = models.BooleanField(default=False, db_default=DbSQL('false'), blank=True)
    refunded_pence = models.IntegerField(null=True, blank=True)
    refunded_at = models.DateTimeField(null=True, blank=True)
    meta = models.JSONField(db_default=DbSQL("'{}'::jsonb"), blank=True)
    created_at = models.DateTimeField(default=timezone.now, db_default=DbSQL('now()'), blank=True)
    updated_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = 'payment_transactions'
        constraints = [
            RawCheck(sql="kind IN ('membership','skill_unlock','shop','walk','assessment','workshop')", name='ck_payment_transactions_kind'),
            models.UniqueConstraint(fields=['session_id'], name='uq_payment_transactions_session_id'),
        ]
        indexes = [
            models.Index(fields=['stripe_payment_intent_id'], name='ix_payment_transactions_stripe_payment_intent_id'),
            models.Index(fields=['stripe_subscription_id'], name='ix_payment_transactions_stripe_subscription_id'),
            models.Index(fields=['user', '-created_at'], name='ix_payment_transactions_user_created'),
        ]


class Event(models.Model):
    id = UUIDStrField(primary_key=True, default=new_uuid, db_default=DbSQL('gen_random_uuid()'))
    kind = models.TextField()
    source = models.TextField(default='official', db_default=DbSQL("'official'"), blank=True)
    title = models.TextField()
    description = models.TextField(default='', db_default=DbSQL("''"), blank=True)
    location = models.TextField(default='', db_default=DbSQL("''"), blank=True)
    lat = models.FloatField(null=True, blank=True)
    lng = models.FloatField(null=True, blank=True)
    start_at = models.DateTimeField()
    duration_min = models.IntegerField()
    capacity = models.IntegerField()
    distance_km = models.FloatField(null=True, blank=True)
    difficulty = models.TextField(default='', db_default=DbSQL("''"), blank=True)
    dog_suitability = models.TextField(default='', db_default=DbSQL("''"), blank=True)
    lead_requirements = models.TextField(default='', db_default=DbSQL("''"), blank=True)
    price_pence = models.IntegerField(null=True, blank=True)
    skill_slug = CascadeUpdateForeignKey('data.Skill', on_delete=DB_SET_NULL, db_column='skill_slug', related_name='+', db_index=False, null=True, blank=True)
    cancelled = models.BooleanField(default=False, db_default=DbSQL('false'), blank=True)
    cancelled_at = models.DateTimeField(null=True, blank=True)
    created_by = models.TextField(default='', db_default=DbSQL("''"), blank=True)
    created_at = models.DateTimeField(default=timezone.now, db_default=DbSQL('now()'), blank=True)

    class Meta:
        db_table = 'events'
        constraints = [
            RawCheck(sql='capacity >= 1', name='ck_events_capacity'),
            RawCheck(sql="kind IN ('walk','assessment','workshop')", name='ck_events_kind'),
            RawCheck(sql="source IN ('official','community')", name='ck_events_source'),
            RawCheck(sql='price_pence IS NULL OR price_pence >= 0', name='ck_events_price_pence'),
        ]
        indexes = [
            models.Index(fields=['start_at'], name='ix_events_start_at'),
        ]


class EventReport(models.Model):
    id = UUIDStrField(primary_key=True, default=new_uuid, db_default=DbSQL('gen_random_uuid()'))
    event = models.ForeignKey('data.Event', on_delete=DB_CASCADE, db_column='event_id', related_name='+', db_index=False)
    reporter = models.ForeignKey('data.User', on_delete=DB_CASCADE, db_column='reporter_id', related_name='+', db_index=False)
    reason = models.TextField()
    details = models.TextField(default='', db_default=DbSQL("''"), blank=True)
    status = models.TextField(default='open', db_default=DbSQL("'open'"), blank=True)
    created_at = models.DateTimeField(default=timezone.now, db_default=DbSQL('now()'), blank=True)

    class Meta:
        db_table = 'event_reports'
        constraints = [models.UniqueConstraint(fields=['event', 'reporter'], name='uq_event_report_reporter')]
        indexes = [models.Index(fields=['status', 'created_at'], name='ix_event_reports_status_created')]


class EventBooking(models.Model):
    id = UUIDStrField(primary_key=True, default=new_uuid, db_default=DbSQL('gen_random_uuid()'))
    kind = models.TextField()
    event = models.ForeignKey('data.Event', on_delete=DB_CASCADE, db_column='event_id', related_name='+', db_index=False)
    dog = models.ForeignKey('data.Dog', on_delete=DB_CASCADE, db_column='dog_id', related_name='+', db_index=False)
    owner = models.ForeignKey('data.User', on_delete=DB_CASCADE, db_column='owner_id', related_name='+', db_index=False)
    status = models.TextField(default='pending_payment', db_default=DbSQL("'pending_payment'"), blank=True)
    paid = models.BooleanField(default=False, db_default=DbSQL('false'), blank=True)
    amount_pence = models.IntegerField(db_default=DbSQL('0'))
    refunded = models.BooleanField(default=False, db_default=DbSQL('false'), blank=True)
    refunded_pence = models.IntegerField(null=True, blank=True)
    refunded_at = models.DateTimeField(null=True, blank=True)
    attended = models.BooleanField(null=True, blank=True)
    result = models.TextField(null=True, blank=True)
    session_id = models.TextField(null=True, blank=True)
    payment_intent = models.TextField(null=True, blank=True)
    cancel_reason = models.TextField(default='', db_default=DbSQL("''"), blank=True)
    reminder_sent = models.BooleanField(default=False, db_default=DbSQL('false'), blank=True)
    confirmed_at = models.DateTimeField(null=True, blank=True)
    cancelled_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(default=timezone.now, db_default=DbSQL('now()'), blank=True)

    class Meta:
        db_table = 'event_bookings'
        constraints = [
            RawCheck(sql="kind IN ('walk','assessment','workshop')", name='ck_event_bookings_kind'),
            RawCheck(sql="result IS NULL OR result IN ('passed','not_yet')", name='ck_event_bookings_result'),
            RawCheck(sql="status IN ('pending_payment','confirmed','cancelled')", name='ck_event_bookings_status'),
        ]
        indexes = [
            models.Index(fields=['dog', 'status'], name='ix_event_bookings_dog_status'),
            models.Index(fields=['event', 'status'], name='ix_event_bookings_event_status'),
            models.Index(fields=['owner'], name='ix_event_bookings_owner_id'),
            models.Index(fields=['session_id'], name='ix_event_bookings_session_id'),
        ]


class AssessmentWaitlistEntry(models.Model):
    id = UUIDStrField(primary_key=True, default=new_uuid, db_default=DbSQL('gen_random_uuid()'))
    dog = models.ForeignKey('data.Dog', on_delete=DB_CASCADE, db_column='dog_id', related_name='+', db_index=False)
    owner = models.ForeignKey('data.User', on_delete=DB_CASCADE, db_column='owner_id', related_name='+', db_index=False)
    skill_slug = CascadeUpdateForeignKey('data.Skill', on_delete=DB_CASCADE, db_column='skill_slug', related_name='+', db_index=False)
    created_at = models.DateTimeField(default=timezone.now, db_default=DbSQL('now()'), blank=True)

    class Meta:
        db_table = 'assessment_waitlist_entries'
        constraints = [models.UniqueConstraint(fields=['dog', 'skill_slug'], name='uq_assess_waitlist_dog_skill')]
        indexes = [models.Index(fields=['skill_slug', 'created_at'], name='ix_assess_waitlist_skill_at')]


class ShopProduct(models.Model):
    id = models.TextField(primary_key=True)
    name = models.TextField()
    description = models.TextField(default='', db_default=DbSQL("''"), blank=True)
    price_pence = models.IntegerField()
    stock = models.IntegerField(db_default=DbSQL('0'))
    active = models.BooleanField(default=True, db_default=DbSQL('true'), blank=True)
    image_file = models.ForeignKey('data.AdminFile', on_delete=DB_SET_NULL, db_column='image_file_id', related_name='+', db_index=False, null=True, blank=True)
    members_only = models.BooleanField(default=False, db_default=DbSQL('false'), blank=True)
    requires_skill = CascadeUpdateForeignKey('data.Skill', on_delete=DB_SET_NULL, db_column='requires_skill', related_name='+', db_index=False, null=True, blank=True)
    sort_order = models.IntegerField(db_default=DbSQL('0'))
    is_deleted = models.BooleanField(default=False, db_default=DbSQL('false'), blank=True)
    created_at = models.DateTimeField(default=timezone.now, db_default=DbSQL('now()'), blank=True)

    class Meta:
        db_table = 'shop_products'
        constraints = [
            RawCheck(sql='price_pence > 0', name='ck_shop_products_price'),
            RawCheck(sql='stock >= 0', name='ck_shop_products_stock'),
        ]


class ShopProductSize(models.Model):
    pk = models.CompositePrimaryKey('product', 'size')
    product = models.ForeignKey('data.ShopProduct', on_delete=DB_CASCADE, db_column='product_id', related_name='+', db_index=False)
    size = models.TextField()
    stock = models.IntegerField(db_default=DbSQL('0'))
    position = models.SmallIntegerField(db_default=DbSQL('0'))

    class Meta:
        db_table = 'shop_product_sizes'
        constraints = [
            RawCheck(sql="size IN ('XS','S','M','L','XL','XXL')", name='ck_shop_product_sizes_size'),
            RawCheck(sql='stock >= 0', name='ck_shop_product_sizes_stock'),
        ]


class ShopOrder(models.Model):
    id = UUIDStrField(primary_key=True, default=new_uuid, db_default=DbSQL('gen_random_uuid()'))
    session_id = models.TextField()
    user = models.ForeignKey('data.User', on_delete=DB_SET_NULL, db_column='user_id', related_name='+', db_index=False, null=True, blank=True)
    customer_name = models.TextField(default='', db_default=DbSQL("''"), blank=True)
    customer_email = models.TextField(default='', db_default=DbSQL("''"), blank=True)
    subtotal_pence = models.IntegerField()
    delivery_pence = models.IntegerField()
    total_pence = models.IntegerField()
    address = models.TextField(default='', db_default=DbSQL("''"), blank=True)
    status = models.TextField(default='paid', db_default=DbSQL("'paid'"), blank=True)
    note = models.TextField(default='', db_default=DbSQL("''"), blank=True)
    stock_issue = models.BooleanField(default=False, db_default=DbSQL('false'), blank=True)
    stock_restored = models.BooleanField(default=False, db_default=DbSQL('false'), blank=True)
    refunded_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(default=timezone.now, db_default=DbSQL('now()'), blank=True)
    updated_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = 'shop_orders'
        constraints = [
            RawCheck(sql="status IN ('paid','processing','dispatched','fulfilled','cancelled','refunded')", name='ck_shop_orders_status'),
            models.UniqueConstraint(fields=['session_id'], name='uq_shop_orders_session_id'),
        ]
        indexes = [
            models.Index(fields=['user', '-created_at'], name='ix_shop_orders_user_created'),
        ]


class ShopOrderLine(models.Model):
    id = UUIDStrField(primary_key=True, default=new_uuid, db_default=DbSQL('gen_random_uuid()'))
    order = models.ForeignKey('data.ShopOrder', on_delete=DB_CASCADE, db_column='order_id', related_name='+', db_index=False)
    product = models.ForeignKey('data.ShopProduct', on_delete=DB_SET_NULL, db_column='product_id', related_name='+', db_index=False, null=True, blank=True)
    size = models.TextField(default='', db_default=DbSQL("''"), blank=True)
    name = models.TextField()
    quantity = models.IntegerField()
    unit_pence = models.IntegerField()
    position = models.SmallIntegerField(db_default=DbSQL('0'))

    class Meta:
        db_table = 'shop_order_lines'
        constraints = [
            RawCheck(sql='quantity >= 1', name='ck_shop_order_lines_quantity'),
        ]
        indexes = [
            models.Index(fields=['order'], name='ix_shop_order_lines_order_id'),
        ]
