"""Payments (Stripe Checkout): membership, single skill unlocks and the merch shop."""
from typing import Literal, Optional

from pydantic import BaseModel, Field, field_validator

from models.core import UTCDateTime

CheckoutKind = Literal["membership", "skill_unlock", "shop"]
OrderStatus = Literal["paid", "processing", "dispatched", "fulfilled", "cancelled"]


class CartItem(BaseModel):
    product_id: str
    quantity: int = Field(1, ge=1, le=20)


class CheckoutIn(BaseModel):
    kind: CheckoutKind
    origin_url: str = Field(max_length=300)
    dog_id: Optional[str] = None
    skill_slug: Optional[str] = None
    items: list[CartItem] = Field(default_factory=list, max_length=30)
    terms_version: str = Field("", max_length=20)
    admin_free: bool = False  # admins only: skip Stripe and fulfil straight away (testing / comps)


class CheckoutOut(BaseModel):
    checkout_url: str
    session_id: str


class PaymentStatus(BaseModel):
    session_id: str
    kind: str
    status: str
    payment_status: str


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


class ProductIn(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    description: str = Field("", max_length=1000)
    price_gbp: float = Field(gt=0, le=1000)
    stock: int = Field(ge=0, le=100000)
    active: bool = True
    image_file_id: Optional[str] = None

    @field_validator("name", "description")
    @classmethod
    def _strip(cls, v: str) -> str:
        return v.strip()


class OrderLine(BaseModel):
    product_id: str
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
