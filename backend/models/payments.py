"""Payments (Stripe Checkout): membership, single skill unlocks and the merch shop."""
from typing import Literal, Optional

from pydantic import BaseModel, Field, StrictBool, field_validator

from models.core import UTCDateTime

CheckoutKind = Literal["membership", "skill_unlock", "shop"]
OrderStatus = Literal["paid", "processing", "dispatched", "fulfilled", "cancelled", "refunded"]


SIZES = ("XS", "S", "M", "L", "XL", "XXL")


class CartItem(BaseModel):
    product_id: str
    quantity: int = Field(1, ge=1, le=20)
    size: Optional[str] = Field(None, max_length=5)


class CheckoutIn(BaseModel):
    kind: CheckoutKind
    origin_url: str = Field(max_length=300)
    dog_id: Optional[str] = None
    skill_slug: Optional[str] = None
    items: list[CartItem] = Field(default_factory=list, max_length=30)
    terms_version: str = Field("", max_length=20)
    immediate_service: StrictBool = False
    digital_consent: StrictBool = False
    admin_free: bool = False  # admins only: skip Stripe and fulfil straight away (testing / comps)


class CheckoutOut(BaseModel):
    checkout_url: str
    session_id: str


class PaymentStatus(BaseModel):
    confirmation: Optional[str] = None
    session_id: str
    kind: str
    status: str
    payment_status: str
    fulfilled: bool = False  # what was bought has been handed over (membership, unlock, booking, order)


class StuckPayment(BaseModel):
    session_id: str
    kind: str
    description: str = ""
    amount_gbp: float
    member_email: str = ""
    member_name: str = ""
    attempts: int = 0
    error: str = ""
    paid_at: Optional[UTCDateTime] = None


class PortalIn(BaseModel):
    origin_url: str = Field(max_length=300)


class PortalOut(BaseModel):
    url: str


class Pricing(BaseModel):
    membership_gbp: float
    skill_unlock_gbp: float
    delivery_gbp: float
    payments_ready: bool


# ---------- Shop ----------
class Product(BaseModel):
    id: str
    name: str
    description: str = ""
    price_gbp: float
    stock: int
    active: bool = True
    image_file_id: Optional[str] = None
    sizes: dict[str, int] = Field(default_factory=dict)  # size -> stock; empty = one size
    members_only: bool = False
    requires_skill: Optional[str] = None  # sew-on patches: buyable once one of your dogs has passed this skill
    can_buy: bool = True  # for the signed-in member (skill patches)


class ProductIn(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    description: str = Field("", max_length=1000)
    price_gbp: float = Field(gt=0, le=1000)
    stock: int = Field(ge=0, le=100000)
    active: bool = True
    image_file_id: Optional[str] = None
    sizes: dict[str, int] = Field(default_factory=dict)
    members_only: bool = False
    requires_skill: Optional[str] = Field(None, max_length=80)

    @field_validator("sizes")
    @classmethod
    def _sizes(cls, v: dict[str, int]) -> dict[str, int]:
        for k, n in v.items():
            if k not in SIZES or not 0 <= n <= 100000:
                raise ValueError(f"Sizes must be {', '.join(SIZES)} with stock 0 or more")
        return {k: v[k] for k in SIZES if k in v}  # keep XS..XXL order

    @field_validator("name", "description")
    @classmethod
    def _strip(cls, v: str) -> str:
        return v.strip()


class OrderLine(BaseModel):
    product_id: str
    size: str = ""
    name: str
    quantity: int
    unit_gbp: float


class Order(BaseModel):
    id: str
    user_id: str
    customer_name: str = ""
    customer_email: str = ""
    lines: list[OrderLine]
    subtotal_gbp: float
    delivery_gbp: float
    total_gbp: float
    address: str = ""
    status: OrderStatus
    note: str = ""
    stock_issue: bool = False
    created_at: UTCDateTime


class OrderUpdate(BaseModel):
    status: OrderStatus
    note: str = Field("", max_length=500)


class DeliveryIn(BaseModel):
    delivery_gbp: float = Field(ge=0, le=100)
