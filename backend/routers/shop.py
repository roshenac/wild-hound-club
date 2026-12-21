"""Merch shop: product catalogue (admin-editable, stock tracked) and orders. Data lives in Postgres (lib/shop_repo.py);
the products themselves are created by the seed step (lib/seed_pg.py), which reads the constants below."""
import uuid

from fastapi import APIRouter, Depends, HTTPException

from lib.auth import current_member, require_role
from lib import members
from lib import catalogue
from lib import content_repo
from lib import notifications
from lib import progress
from lib import shop_repo
from models.payments import DeliveryIn, Order, OrderUpdate, Product, ProductIn

router = APIRouter()

HOODIE_SIZES = {"XS": 3, "S": 6, "M": 8, "L": 8, "XL": 5, "XXL": 3}
# id, name, description, price pence, stock, sizes, members_only
MERCH_V2 = [
    ("whc-mug", "Wild Hound Enamel Mug", "PLACEHOLDER — forest green enamel camp mug with the Wild Hound mark. Built for flask tea on the summit.", 1400, 30, {}, False),
    ("whc-beanie", "Wild Hound Beanie", "PLACEHOLDER — chunky knit beanie with a woven Wild Hound patch. One size.", 1800, 25, {}, False),
    ("whc-hoodie", "Wild Hound Hoodie", "PLACEHOLDER — heavyweight hoodie with the Wild Hound mark on the chest. Choose your size.", 4500, sum(HOODIE_SIZES.values()), HOODIE_SIZES, False),
    ("whc-suncap", "Wild Hound Sun Cap", "PLACEHOLDER — lightweight cotton cap with a curved peak and an embroidered Wild Hound logo. Adjustable, one size.", 2000, 25, {}, False),
    ("whc-bottle", "Wild Hound Water Bottle", "PLACEHOLDER — insulated stainless steel bottle, keeps water cold on long summer hill days. 750 ml.", 1800, 30, {}, False),
    ("whc-sticker", "Wild Hound Sticker", "PLACEHOLDER — weatherproof vinyl sticker for bottles, flasks and car windows.", 300, 200, {}, False),
    ("whc-journal", "Dog Training Journal", "PLACEHOLDER — lay-flat hardback journal with ruled pages to log sessions, wins and walks.", 1500, 30, {}, False),
    ("whc-skills-book", "Wild Hound Skills Book", "PLACEHOLDER — printed guide to all 14 Wild Hound skills and their levels. Members only, posted to you.", 2000, 40, {}, True),
]


PATCH_PENCE, PATCH_STOCK = 600, 50


async def passed_skills(user_id: str) -> set[str]:
    dog_ids = [d["id"] for d in await members.dogs_of(user_id)]
    return {p["skill_slug"] for p in await progress.passes_for(dog_ids)}


def _fields(body: ProductIn) -> dict:
    data = body.model_dump(exclude={"price_gbp"})
    if body.sizes:
        data["stock"] = sum(body.sizes.values())  # sized products: total stock is the sum of the sizes
    data["price_pence"] = round(body.price_gbp * 100)
    return data


def _product(d: dict) -> Product:
    return Product(**d, price_gbp=d["price_pence"] / 100)


async def _check_image(file_id):
    if file_id and not await content_repo.get_file(file_id, image_only=True):
        raise HTTPException(422, "Choose an image from the file library")


async def _check_skill(slug):
    if slug and not await catalogue.get_skill(slug):
        raise HTTPException(422, "That skill doesn't exist")


@router.get("/shop/products", response_model=list[Product])
async def list_products(me: dict = Depends(current_member)):
    docs = await shop_repo.products(active_only=True)
    passed = await passed_skills(me["user_id"])
    return [_product({**d, "can_buy": not d.get("requires_skill") or d["requires_skill"] in passed}) for d in docs]


@router.get("/shop/orders", response_model=list[Order])
async def my_orders(me: dict = Depends(current_member)):
    return [Order(**d) for d in await shop_repo.orders(user_id=me["user_id"], limit=200)]


# ---------- admin ----------
@router.get("/admin/shop/products", response_model=list[Product])
async def admin_products(_: dict = Depends(require_role("admin"))):
    return [_product(d) for d in await shop_repo.products()]


@router.post("/admin/shop/products", response_model=Product, status_code=201)
async def create_product(body: ProductIn, _: dict = Depends(require_role("admin"))):
    await _check_image(body.image_file_id)
    await _check_skill(body.requires_skill)
    pid = str(uuid.uuid4())
    await shop_repo.save_product(pid, _fields(body), create=True)
    return _product(await shop_repo.get_product(pid))


@router.put("/admin/shop/products/{product_id}", response_model=Product)
async def update_product(product_id: str, body: ProductIn, _: dict = Depends(require_role("admin"))):
    await _check_image(body.image_file_id)
    await _check_skill(body.requires_skill)
    if not await shop_repo.save_product(product_id, _fields(body)):
        raise HTTPException(404, "Product not found")
    return _product(await shop_repo.get_product(product_id))


@router.delete("/admin/shop/products/{product_id}", status_code=204)
async def delete_product(product_id: str, _: dict = Depends(require_role("admin"))):
    if not await shop_repo.soft_delete_product(product_id):
        raise HTTPException(404, "Product not found")


@router.get("/admin/shop/orders", response_model=list[Order])
async def admin_orders(_: dict = Depends(require_role("admin"))):
    return [Order(**d) for d in await shop_repo.orders(limit=1000)]


@router.patch("/admin/shop/orders/{order_id}", status_code=204)
async def update_order(order_id: str, body: OrderUpdate, _: dict = Depends(require_role("admin"))):
    o = await shop_repo.get_order(order_id)
    if not o:
        raise HTTPException(404, "Order not found")
    await shop_repo.update_order(order_id, status=body.status, note=body.note.strip())
    if body.status in ("dispatched", "fulfilled") and body.status != o["status"]:
        await notifications.notify(o["user_id"], f"Your Wild Hound order is {body.status}.", "/shop/orders")


@router.put("/admin/shop/delivery", status_code=204)
async def set_delivery(body: DeliveryIn, _: dict = Depends(require_role("admin"))):
    await catalogue.set_config(**{"shop_delivery_pence": round(body.delivery_gbp * 100)})
