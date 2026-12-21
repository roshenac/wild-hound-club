"""Merch shop: product catalogue (admin-editable, stock tracked) and orders."""
import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException

from lib.auth import current_member, require_role
from lib.db import db
from models.payments import DeliveryIn, Order, OrderUpdate, Product, ProductIn

router = APIRouter()

PLACEHOLDER_PRODUCTS = [
    ("whc-tee", "Wild Hound Trail Tee", "PLACEHOLDER — organic cotton tee with the Wild Hound mountain mark.", 2400, 25),
    ("whc-bandana", "Trail Dog Bandana", "PLACEHOLDER — forest green bandana for dogs, one size.", 1200, 40),
    ("whc-treat-pouch", "Treat Pouch", "PLACEHOLDER — clip-on training treat pouch.", 1800, 15),
]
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
    dog_ids = [d["id"] for d in await db.dogs.find({"owner_id": user_id}, {"_id": 0, "id": 1}).to_list(100)]
    return {p["skill_slug"] for p in await db.skill_passes.find({"dog_id": {"$in": dog_ids}}, {"_id": 0, "skill_slug": 1}).to_list(500)}


async def seed_shop() -> None:
    now = datetime.now(timezone.utc)
    # one sew-on patch per skill badge (inserted once; admin edits kept)
    for s in await db.skills.find({}, {"_id": 0, "slug": 1, "name": 1, "order": 1}).sort("order", 1).to_list(50):
        await db.shop_products.update_one({"id": f"whc-patch-{s['slug']}"}, {"$setOnInsert": {
            "id": f"whc-patch-{s['slug']}", "name": f"{s['name']} Patch",
            "description": f"Embroidered sew-on patch of the {s['name']} skill badge. Unlocks when one of your dogs passes {s['name']}.",
            "price_pence": PATCH_PENCE, "stock": PATCH_STOCK, "sizes": {}, "members_only": False, "requires_skill": s["slug"],
            "active": True, "image_file_id": None, "created_at": now.replace(microsecond=100 + s["order"])}}, upsert=True)
    # new merch range: inserted once by id (never overwrites admin edits or revives a deleted product)
    for i, (pid, name, desc, pence, stock, sizes, members_only) in enumerate(MERCH_V2):
        await db.shop_products.update_one({"id": pid}, {"$setOnInsert": {
            "id": pid, "name": name, "description": desc, "price_pence": pence, "stock": stock, "sizes": sizes,
            "members_only": members_only, "active": True, "image_file_id": None, "created_at": now.replace(microsecond=i)}}, upsert=True)
    if await db.shop_products.count_documents({"id": {"$nin": [m[0] for m in MERCH_V2]}}):
        return
    for pid, name, desc, pence, stock in PLACEHOLDER_PRODUCTS:
        await db.shop_products.update_one({"id": pid}, {"$setOnInsert": {
            "id": pid, "name": name, "description": desc, "price_pence": pence, "stock": stock,
            "active": True, "image_file_id": None, "order": len(PLACEHOLDER_PRODUCTS), "created_at": now}}, upsert=True)


def _fields(body: ProductIn) -> dict:
    data = body.model_dump(exclude={"price_gbp"})
    if body.sizes:
        data["stock"] = sum(body.sizes.values())  # sized products: total stock is the sum of the sizes
    return data


def _product(d: dict) -> Product:
    return Product(**d, price_gbp=d["price_pence"] / 100)


async def _check_image(file_id):
    if file_id and not await db.admin_files.find_one({"id": file_id, "is_deleted": False, "content_type": {"$regex": "^image/"}}):
        raise HTTPException(422, "Choose an image from the file library")


@router.get("/shop/products", response_model=list[Product])
async def list_products(me: dict = Depends(current_member)):
    docs = await db.shop_products.find({"active": True, "is_deleted": {"$ne": True}}, {"_id": 0}).sort("created_at", 1).to_list(200)
    passed = await passed_skills(me["user_id"])
    return [_product({**d, "can_buy": not d.get("requires_skill") or d["requires_skill"] in passed}) for d in docs]


@router.get("/shop/orders", response_model=list[Order])
async def my_orders(me: dict = Depends(current_member)):
    docs = await db.shop_orders.find({"user_id": me["user_id"]}, {"_id": 0}).sort("created_at", -1).to_list(200)
    return [Order(**d) for d in docs]


# ---------- admin ----------
@router.get("/admin/shop/products", response_model=list[Product])
async def admin_products(_: dict = Depends(require_role("admin"))):
    docs = await db.shop_products.find({"is_deleted": {"$ne": True}}, {"_id": 0}).sort("created_at", 1).to_list(500)
    return [_product(d) for d in docs]


@router.post("/admin/shop/products", response_model=Product, status_code=201)
async def create_product(body: ProductIn, _: dict = Depends(require_role("admin"))):
    await _check_image(body.image_file_id)
    doc = {"id": str(uuid.uuid4()), **_fields(body), "price_pence": round(body.price_gbp * 100),
           "created_at": datetime.now(timezone.utc)}
    await db.shop_products.insert_one(doc.copy())
    return _product(doc)


@router.put("/admin/shop/products/{product_id}", response_model=Product)
async def update_product(product_id: str, body: ProductIn, _: dict = Depends(require_role("admin"))):
    await _check_image(body.image_file_id)
    changes = {**_fields(body), "price_pence": round(body.price_gbp * 100)}
    res = await db.shop_products.update_one({"id": product_id, "is_deleted": {"$ne": True}}, {"$set": changes})
    if not res.matched_count:
        raise HTTPException(404, "Product not found")
    return _product(await db.shop_products.find_one({"id": product_id}, {"_id": 0}))


@router.delete("/admin/shop/products/{product_id}", status_code=204)
async def delete_product(product_id: str, _: dict = Depends(require_role("admin"))):
    res = await db.shop_products.update_one({"id": product_id}, {"$set": {"is_deleted": True, "active": False}})
    if not res.matched_count:
        raise HTTPException(404, "Product not found")


@router.get("/admin/shop/orders", response_model=list[Order])
async def admin_orders(_: dict = Depends(require_role("admin"))):
    docs = await db.shop_orders.find({}, {"_id": 0}).sort("created_at", -1).to_list(1000)
    return [Order(**d) for d in docs]


@router.patch("/admin/shop/orders/{order_id}", status_code=204)
async def update_order(order_id: str, body: OrderUpdate, _: dict = Depends(require_role("admin"))):
    o = await db.shop_orders.find_one({"id": order_id}, {"_id": 0})
    if not o:
        raise HTTPException(404, "Order not found")
    await db.shop_orders.update_one({"id": order_id}, {"$set": {"status": body.status, "note": body.note.strip(),
                                                                "updated_at": datetime.now(timezone.utc)}})
    if body.status in ("dispatched", "fulfilled") and body.status != o["status"]:
        await db.notifications.insert_one({"id": str(uuid.uuid4()), "user_id": o["user_id"],
                                           "text": f"Your Wild Hound order is {body.status}.", "link": "/shop/orders",
                                           "read": False, "created_at": datetime.now(timezone.utc)})


@router.put("/admin/shop/delivery", status_code=204)
async def set_delivery(body: DeliveryIn, _: dict = Depends(require_role("admin"))):
    await db.app_config.update_one({"key": "main"}, {"$set": {"shop_delivery_pence": round(body.delivery_gbp * 100)}})
