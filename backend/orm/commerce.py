"""Events + bookings, Stripe payment transactions, and the merch shop (products, sizes, orders)."""
from datetime import datetime
from typing import Any, Optional

from sqlalchemy import CheckConstraint, ForeignKey, Index, Integer, SmallInteger, Text, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from orm.base import Base, created_at, flag, ts, txt, uuid_pk


class Event(Base):
    """Hill walks and assessment days."""
    __tablename__ = "events"
    __table_args__ = (
        CheckConstraint("kind IN ('walk','assessment')", name="kind"),
        CheckConstraint("capacity >= 1", name="capacity"),
    )

    id: Mapped[str] = uuid_pk()
    kind: Mapped[str] = mapped_column(Text, nullable=False)
    title: Mapped[str] = mapped_column(Text, nullable=False)
    description: Mapped[str] = txt()
    location: Mapped[str] = txt()
    start_at: Mapped[datetime] = mapped_column(nullable=False, index=True)
    duration_min: Mapped[int] = mapped_column(Integer, nullable=False)
    capacity: Mapped[int] = mapped_column(Integer, nullable=False)
    skill_slug: Mapped[Optional[str]] = mapped_column(ForeignKey("skills.slug", ondelete="SET NULL", onupdate="CASCADE"))
    cancelled: Mapped[bool] = flag()
    cancelled_at: Mapped[Optional[datetime]] = ts()
    created_by: Mapped[str] = txt()
    created_at: Mapped[datetime] = created_at()


class EventBooking(Base):
    """Replaces walk_bookings + assessment_bookings (kind says which). Capacity is enforced by locking the event row."""
    __tablename__ = "event_bookings"
    __table_args__ = (
        Index("ix_event_bookings_dog_status", "dog_id", "status"),
        Index("ix_event_bookings_event_status", "event_id", "status"),
        CheckConstraint("kind IN ('walk','assessment')", name="kind"),
        CheckConstraint("status IN ('pending_payment','confirmed','cancelled')", name="status"),
        CheckConstraint("result IS NULL OR result IN ('passed','not_yet')", name="result"),
    )

    id: Mapped[str] = uuid_pk()
    kind: Mapped[str] = mapped_column(Text, nullable=False)
    event_id: Mapped[str] = mapped_column(ForeignKey("events.id", ondelete="CASCADE"), nullable=False)
    dog_id: Mapped[str] = mapped_column(ForeignKey("dogs.id", ondelete="CASCADE"), nullable=False)
    owner_id: Mapped[str] = mapped_column(ForeignKey("users.user_id", ondelete="CASCADE"), nullable=False, index=True)
    status: Mapped[str] = txt("pending_payment")
    paid: Mapped[bool] = flag()
    amount_pence: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("0"))
    refunded: Mapped[bool] = flag()
    refunded_pence: Mapped[Optional[int]] = mapped_column(Integer)
    refunded_at: Mapped[Optional[datetime]] = ts()
    attended: Mapped[Optional[bool]] = mapped_column()
    result: Mapped[Optional[str]] = mapped_column(Text)
    session_id: Mapped[Optional[str]] = mapped_column(Text, index=True)
    payment_intent: Mapped[Optional[str]] = mapped_column(Text)  # Stripe PaymentIntent, used for refunds
    cancel_reason: Mapped[str] = txt()  # member | event_cancelled | checkout_expired | refunded
    reminder_sent: Mapped[bool] = flag()
    confirmed_at: Mapped[Optional[datetime]] = ts()
    cancelled_at: Mapped[Optional[datetime]] = ts()
    created_at: Mapped[datetime] = created_at()


class PaymentTransaction(Base):
    """One Stripe Checkout session (or an admin zero-amount shortcut). session_id is the idempotency key.
    user_id is kept NULL-able so financial records survive a member's account purge."""
    __tablename__ = "payment_transactions"
    __table_args__ = (
        Index("ix_payment_transactions_user_created", "user_id", text("created_at DESC")),
        CheckConstraint("kind IN ('membership','skill_unlock','shop','walk','assessment')", name="kind"),
    )

    id: Mapped[str] = uuid_pk()
    session_id: Mapped[str] = mapped_column(Text, nullable=False, unique=True)
    user_id: Mapped[Optional[str]] = mapped_column(ForeignKey("users.user_id", ondelete="SET NULL"))
    kind: Mapped[str] = mapped_column(Text, nullable=False)
    description: Mapped[str] = txt()
    dog_id: Mapped[Optional[str]] = mapped_column(ForeignKey("dogs.id", ondelete="SET NULL"))
    skill_slug: Mapped[Optional[str]] = mapped_column(ForeignKey("skills.slug", ondelete="SET NULL", onupdate="CASCADE"))
    booking_id: Mapped[Optional[str]] = mapped_column(ForeignKey("event_bookings.id", ondelete="SET NULL"))
    amount_cents: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("0"))
    amount_paid_cents: Mapped[Optional[int]] = mapped_column(Integer)
    currency: Mapped[str] = txt("gbp")
    status: Mapped[str] = txt("initiated")
    payment_status: Mapped[str] = txt("pending")
    fulfilled: Mapped[bool] = flag()
    fulfilled_at: Mapped[Optional[datetime]] = ts()
    fulfil_attempts: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("0"))
    fulfil_error: Mapped[bool] = flag()
    fulfil_error_message: Mapped[str] = txt()
    fulfil_claimed_until: Mapped[Optional[datetime]] = ts()
    admin_free: Mapped[bool] = flag()
    # shop checkouts
    subtotal_pence: Mapped[Optional[int]] = mapped_column(Integer)
    delivery_pence: Mapped[Optional[int]] = mapped_column(Integer)
    stock_taken: Mapped[bool] = flag()
    stock_issue: Mapped[bool] = flag()
    # Stripe references
    stripe_subscription_id: Mapped[Optional[str]] = mapped_column(Text, index=True)
    stripe_payment_intent_id: Mapped[Optional[str]] = mapped_column(Text, index=True)
    stripe_customer_id: Mapped[Optional[str]] = mapped_column(Text)
    subscription_status: Mapped[Optional[str]] = mapped_column(Text)
    paid_at: Mapped[Optional[datetime]] = ts()
    refunded: Mapped[bool] = flag()
    refunded_pence: Mapped[Optional[int]] = mapped_column(Integer)
    refunded_at: Mapped[Optional[datetime]] = ts()
    # payment metadata: shop cart snapshot [{product_id, size, name, quantity, unit_gbp}] and any extra Stripe context
    meta: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, server_default=text("'{}'::jsonb"))
    created_at: Mapped[datetime] = created_at()
    updated_at: Mapped[Optional[datetime]] = ts()


class ShopProduct(Base):
    """id is a readable natural key (e.g. "whc-mug", "whc-patch-<skill>"). Stock never goes below zero."""
    __tablename__ = "shop_products"
    __table_args__ = (
        CheckConstraint("stock >= 0", name="stock"),
        CheckConstraint("price_pence > 0", name="price"),
    )

    id: Mapped[str] = mapped_column(Text, primary_key=True)
    name: Mapped[str] = mapped_column(Text, nullable=False)
    description: Mapped[str] = txt()
    price_pence: Mapped[int] = mapped_column(Integer, nullable=False)
    stock: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("0"))  # = sum of sizes for sized products
    active: Mapped[bool] = flag(True)
    image_file_id: Mapped[Optional[str]] = mapped_column(ForeignKey("admin_files.id", ondelete="SET NULL"))
    members_only: Mapped[bool] = flag()
    requires_skill: Mapped[Optional[str]] = mapped_column(ForeignKey("skills.slug", ondelete="SET NULL", onupdate="CASCADE"))
    sort_order: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("0"))
    is_deleted: Mapped[bool] = flag()
    created_at: Mapped[datetime] = created_at()


class ShopProductSize(Base):
    __tablename__ = "shop_product_sizes"
    __table_args__ = (
        CheckConstraint("stock >= 0", name="stock"),
        CheckConstraint("size IN ('XS','S','M','L','XL','XXL')", name="size"),
    )

    product_id: Mapped[str] = mapped_column(ForeignKey("shop_products.id", ondelete="CASCADE"), primary_key=True)
    size: Mapped[str] = mapped_column(Text, primary_key=True)
    stock: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("0"))
    position: Mapped[int] = mapped_column(SmallInteger, nullable=False, server_default=text("0"))  # XS..XXL order


class ShopOrder(Base):
    __tablename__ = "shop_orders"
    __table_args__ = (
        Index("ix_shop_orders_user_created", "user_id", text("created_at DESC")),
        CheckConstraint("status IN ('paid','processing','dispatched','fulfilled','cancelled','refunded')", name="status"),
    )

    id: Mapped[str] = uuid_pk()
    session_id: Mapped[str] = mapped_column(Text, nullable=False, unique=True)
    user_id: Mapped[Optional[str]] = mapped_column(ForeignKey("users.user_id", ondelete="SET NULL"))
    customer_name: Mapped[str] = txt()
    customer_email: Mapped[str] = txt()
    subtotal_pence: Mapped[int] = mapped_column(Integer, nullable=False)
    delivery_pence: Mapped[int] = mapped_column(Integer, nullable=False)
    total_pence: Mapped[int] = mapped_column(Integer, nullable=False)
    address: Mapped[str] = txt()
    status: Mapped[str] = txt("paid")
    note: Mapped[str] = txt()
    stock_issue: Mapped[bool] = flag()
    stock_restored: Mapped[bool] = flag()
    refunded_at: Mapped[Optional[datetime]] = ts()
    created_at: Mapped[datetime] = created_at()
    updated_at: Mapped[Optional[datetime]] = ts()


class ShopOrderLine(Base):
    __tablename__ = "shop_order_lines"
    __table_args__ = (CheckConstraint("quantity >= 1", name="quantity"),)

    id: Mapped[str] = uuid_pk()
    order_id: Mapped[str] = mapped_column(ForeignKey("shop_orders.id", ondelete="CASCADE"), nullable=False, index=True)
    product_id: Mapped[Optional[str]] = mapped_column(ForeignKey("shop_products.id", ondelete="SET NULL"))
    size: Mapped[str] = txt()
    name: Mapped[str] = mapped_column(Text, nullable=False)  # snapshot at purchase time
    quantity: Mapped[int] = mapped_column(Integer, nullable=False)
    unit_pence: Mapped[int] = mapped_column(Integer, nullable=False)
    position: Mapped[int] = mapped_column(SmallInteger, nullable=False, server_default=text("0"))


__all__ = ["Event", "EventBooking", "PaymentTransaction", "ShopProduct", "ShopProductSize", "ShopOrder", "ShopOrderLine"]
