"""Stage 5: merch shop (catalogue with per-size stock, member orders, admin products/orders/delivery). Same rules and
answers as routers/shop.py + lib/shop_repo.py. Stock moves with conditional UPDATEs (product total and size row in one
transaction), so concurrent checkouts can never take stock below zero."""
import uuid
from typing import Iterable, Optional

from django.db import transaction
from django.db.models import F
from django.utils import timezone

from apps.accounts import members as m
from apps.content.views import get_file_row
from apps.core.api import ApiError, api_path, endpoint, row
from apps.core.notify import notify
from apps.data.models import ShopOrder, ShopOrderLine, ShopProduct, ShopProductSize, SkillPass
from apps.training.catalogue import get_skill, set_config
from models.payments import DeliveryIn, Order, OrderUpdate, Product, ProductIn

SIZE_ORDER = ("XS", "S", "M", "L", "XL", "XXL")


# ---------- products (lib/shop_repo.py) ----------
def products(ids: Optional[Iterable[str]] = None, active_only: bool = False) -> list[dict]:
    qs = ShopProduct.objects.filter(is_deleted=False)
    if active_only:
        qs = qs.filter(active=True)
    if ids is not None:
        qs = qs.filter(id__in=list(ids))
    rows = [row(p) for p in qs.order_by("created_at")[:500]]
    sizes: dict[str, dict[str, int]] = {r["id"]: {} for r in rows}
    for z in ShopProductSize.objects.filter(product_id__in=list(sizes)).order_by("position"):
        sizes[z.product_id][z.size] = z.stock
    return [{**r, "sizes": sizes[r["id"]]} for r in rows]


def get_product(product_id: str) -> Optional[dict]:
    rows = products(ids=[product_id])
    return rows[0] if rows else None


def save_product(product_id: str, fields: dict, create: bool = False) -> bool:
    sizes: dict[str, int] = fields.get("sizes") or {}
    data = {k: v for k, v in fields.items() if k != "sizes"}
    data["image_file_id"], data["requires_skill_id"] = data.pop("image_file_id"), data.pop("requires_skill")
    with transaction.atomic():
        if create:
            ShopProduct.objects.create(id=product_id, **data)
        elif not ShopProduct.objects.filter(id=product_id, is_deleted=False).update(**data):
            return False
        ShopProductSize.objects.filter(product_id=product_id).delete()
        ShopProductSize.objects.bulk_create([ShopProductSize(product_id=product_id, size=k, stock=n, position=SIZE_ORDER.index(k))
                                             for k, n in sizes.items()])
    return True


def take_stock(product_id: str, size: str, qty: int) -> bool:
    """Take `qty` off the product (and its size). False, and nothing changed, if there isn't enough."""
    with transaction.atomic():
        ok = ShopProduct.objects.filter(id=product_id, stock__gte=qty).update(stock=F("stock") - qty)
        if ok and size:
            ok = ShopProductSize.objects.filter(product_id=product_id, size=size, stock__gte=qty).update(stock=F("stock") - qty)
        if not ok:
            transaction.set_rollback(True)
        return bool(ok)


def restore_stock(product_id: str, size: str, qty: int) -> None:
    with transaction.atomic():
        ShopProduct.objects.filter(id=product_id).update(stock=F("stock") + qty)
        if size:
            ShopProductSize.objects.filter(product_id=product_id, size=size).update(stock=F("stock") + qty)


# ---------- orders ----------
def _order(o: dict, lines: list) -> dict:
    return {**o, "user_id": o["user_id"] or "",
            "lines": [{"product_id": x.product_id or "", "size": x.size, "name": x.name, "quantity": x.quantity,
                       "unit_gbp": x.unit_pence / 100} for x in lines],
            "subtotal_gbp": o["subtotal_pence"] / 100, "delivery_gbp": o["delivery_pence"] / 100, "total_gbp": o["total_pence"] / 100}


def orders(user_id=None, order_id=None, session_id=None, limit: int = 1000) -> list[dict]:
    qs = ShopOrder.objects.all()
    if user_id is not None:
        qs = qs.filter(user_id=user_id)
    if order_id is not None:
        if not m.is_uuid(order_id):
            return []
        qs = qs.filter(id=order_id)
    if session_id is not None:
        qs = qs.filter(session_id=session_id)
    found = [row(o) for o in qs.order_by("-created_at")[:limit]]
    lines: dict[str, list] = {o["id"]: [] for o in found}
    for x in ShopOrderLine.objects.filter(order_id__in=list(lines)).order_by("position"):
        lines[x.order_id].append(x)
    return [_order(o, lines[o["id"]]) for o in found]


def get_order(order_id: str) -> Optional[dict]:
    rows = orders(order_id=order_id, limit=1)
    return rows[0] if rows else None


def order_by_session(session_id: str) -> Optional[dict]:
    rows = orders(session_id=session_id, limit=1)
    return rows[0] if rows else None


ORDER_FIELDS = {f.column for f in ShopOrder._meta.concrete_fields}


def create_order(doc: dict, lines: list[dict]) -> Optional[str]:
    """Insert once per checkout session (session_id is unique). Returns the new id, or None if it already existed."""
    from django.db import connection
    data = {k: v for k, v in doc.items() if k in ORDER_FIELDS}
    cols = list(data)
    with transaction.atomic(), connection.cursor() as cur:
        cur.execute(f"INSERT INTO shop_orders ({', '.join(cols)}) VALUES ({', '.join(['%s'] * len(cols))}) "
                    "ON CONFLICT (session_id) DO NOTHING RETURNING id", [data[c] for c in cols])
        got = cur.fetchone()
        oid = str(got[0]) if got else None
        if oid and lines:
            ShopOrderLine.objects.bulk_create([
                ShopOrderLine(order_id=oid, product_id=x["product_id"] or None, size=x.get("size") or "", name=x["name"],
                              quantity=x["quantity"], unit_pence=round(x["unit_gbp"] * 100), position=i)
                for i, x in enumerate(lines)])
    return oid


def update_order(order_id: str, status_not: Optional[str] = None, **changes) -> int:
    qs = ShopOrder.objects.filter(id=order_id)
    if status_not is not None:
        qs = qs.exclude(status=status_not)
    return qs.update(**changes, updated_at=timezone.now())


# ---------- views (routers/shop.py) ----------
def passed_skills(user_id: str) -> set[str]:
    dog_ids = [d["id"] for d in m.dogs_of(user_id)]
    return set(SkillPass.objects.filter(dog_id__in=dog_ids).values_list("skill_slug_id", flat=True))


def _fields(body: ProductIn) -> dict:
    data = body.model_dump(exclude={"price_gbp"})
    if body.sizes:
        data["stock"] = sum(body.sizes.values())  # sized products: total stock is the sum of the sizes
    data["price_pence"] = round(body.price_gbp * 100)
    return data


def _product(d: dict) -> Product:
    return Product(**d, price_gbp=d["price_pence"] / 100)


def _check(body: ProductIn) -> None:
    if body.image_file_id and not get_file_row(body.image_file_id, image_only=True):
        raise ApiError(422, "Choose an image from the file library")
    if body.requires_skill and not get_skill(body.requires_skill):
        raise ApiError(422, "That skill doesn't exist")


@endpoint("GET", access="member", response=list[Product])
def list_products(request):
    passed = passed_skills(request.member["user_id"])
    return [_product({**d, "can_buy": not d.get("requires_skill") or d["requires_skill"] in passed}) for d in products(active_only=True)]


@endpoint("GET", access="member", response=list[Order])
def my_orders(request):
    return [Order(**d) for d in orders(user_id=request.member["user_id"], limit=200)]


@endpoint("GET", access="admin", response=list[Product])
def admin_products(request):
    return [_product(d) for d in products()]


@endpoint("POST", access="admin", body=ProductIn, response=Product, status=201)
def create_product(request):
    _check(request.payload)
    pid = str(uuid.uuid4())
    save_product(pid, _fields(request.payload), create=True)
    return _product(get_product(pid))


@endpoint("PUT", access="admin", body=ProductIn, response=Product)
def update_product(request, product_id: str):
    _check(request.payload)
    if not save_product(product_id, _fields(request.payload)):
        raise ApiError(404, "Product not found")
    return _product(get_product(product_id))


@endpoint("DELETE", access="admin", status=204)
def delete_product(request, product_id: str):
    if not ShopProduct.objects.filter(id=product_id).update(is_deleted=True, active=False):
        raise ApiError(404, "Product not found")


@endpoint("GET", access="admin", response=list[Order])
def admin_orders(request):
    return [Order(**d) for d in orders(limit=1000)]


@endpoint("PATCH", access="admin", body=OrderUpdate, status=204)
def admin_update_order(request, order_id: str):
    body = request.payload
    o = get_order(order_id)
    if not o:
        raise ApiError(404, "Order not found")
    update_order(order_id, status=body.status, note=body.note.strip())
    if body.status in ("dispatched", "fulfilled") and body.status != o["status"]:
        notify(o["user_id"], f"Your Wild Hound order is {body.status}.", "/shop/orders")


@endpoint("PUT", access="admin", body=DeliveryIn, status=204)
def set_delivery(request):
    set_config(shop_delivery_pence=round(request.payload.delivery_gbp * 100))


urlpatterns = [
    api_path("shop/products", list_products),
    api_path("shop/orders", my_orders),
    api_path("admin/shop/products", admin_products, create_product),
    api_path("admin/shop/products/<str:product_id>", update_product, delete_product),
    api_path("admin/shop/orders", admin_orders),
    api_path("admin/shop/orders/<str:order_id>", admin_update_order),
    api_path("admin/shop/delivery", set_delivery),
]
