"""Merch shop on PostgreSQL: products (+ per-size stock in shop_product_sizes) and orders (+ shop_order_lines).

Product dicts keep the old shape (`sizes` = {size: stock} in XS..XXL order). Order dicts keep `lines` and the *_gbp
amounts the API returns; the database stores integer pence. Stock moves with `UPDATE ... WHERE stock >= n`, product
total and size row in one transaction, so concurrent checkouts can never take stock below zero."""
from typing import Any, Iterable, Optional

from sqlalchemy import delete, insert, select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert

from lib.members import _is_uuid
from lib.pg import session_scope
from lib.rows import execute, row, values
from orm import ShopOrder, ShopOrderLine, ShopProduct, ShopProductSize
from orm.base import utcnow

SIZE_ORDER = ("XS", "S", "M", "L", "XL", "XXL")


# ---------- products ----------
async def products(ids: Optional[Iterable[str]] = None, active_only: bool = False) -> list[dict]:
    q = select(ShopProduct).where(ShopProduct.is_deleted.is_(False)).order_by(ShopProduct.created_at).limit(500)
    if active_only:
        q = q.where(ShopProduct.active.is_(True))
    if ids is not None:
        q = q.where(ShopProduct.id.in_(list(ids)))
    async with session_scope() as s:
        rows = [row(p) for p in (await s.execute(q)).scalars()]
        sizes: dict[str, dict[str, int]] = {r["id"]: {} for r in rows}
        if rows:
            for z in (await s.execute(select(ShopProductSize).where(ShopProductSize.product_id.in_(list(sizes)))
                                      .order_by(ShopProductSize.position))).scalars():
                sizes[z.product_id][z.size] = z.stock
    return [{**r, "sizes": sizes[r["id"]]} for r in rows]


async def get_product(product_id: str) -> Optional[dict]:
    rows = await products(ids=[product_id])
    return rows[0] if rows else None


async def save_product(product_id: str, fields: dict, create: bool = False) -> bool:
    """Create or update a product and replace its size rows. Returns False if an update found no live product."""
    sizes: dict[str, int] = fields.get("sizes") or {}
    data = values(ShopProduct, fields)
    async with session_scope() as s:
        if create:
            await s.execute(insert(ShopProduct).values(id=product_id, **data))
        elif not (await s.execute(update(ShopProduct).where(ShopProduct.id == product_id, ShopProduct.is_deleted.is_(False))
                                  .values(**data))).rowcount:
            return False
        await s.execute(delete(ShopProductSize).where(ShopProductSize.product_id == product_id))
        if sizes:
            await s.execute(insert(ShopProductSize).values([
                {"product_id": product_id, "size": k, "stock": n, "position": SIZE_ORDER.index(k)} for k, n in sizes.items()]))
    return True


async def soft_delete_product(product_id: str) -> bool:
    return bool(await execute(update(ShopProduct).where(ShopProduct.id == product_id).values(is_deleted=True, active=False)))


async def take_stock(product_id: str, size: str, qty: int) -> bool:
    """Take `qty` off the product (and its size). False, and nothing changed, if there isn't enough."""
    async with session_scope() as s:
        ok = (await s.execute(update(ShopProduct).where(ShopProduct.id == product_id, ShopProduct.stock >= qty)
                              .values(stock=ShopProduct.stock - qty).returning(ShopProduct.id))).first()
        if ok and size:
            ok = (await s.execute(update(ShopProductSize).where(
                ShopProductSize.product_id == product_id, ShopProductSize.size == size, ShopProductSize.stock >= qty)
                .values(stock=ShopProductSize.stock - qty).returning(ShopProductSize.size))).first()
        if not ok:
            await s.rollback()
        return bool(ok)


async def restore_stock(product_id: str, size: str, qty: int) -> None:
    async with session_scope() as s:
        await s.execute(update(ShopProduct).where(ShopProduct.id == product_id).values(stock=ShopProduct.stock + qty))
        if size:
            await s.execute(update(ShopProductSize).where(ShopProductSize.product_id == product_id, ShopProductSize.size == size)
                            .values(stock=ShopProductSize.stock + qty))


# ---------- orders ----------
def _order(o: ShopOrder, lines: list[ShopOrderLine]) -> dict:
    d = row(o)
    return {**d, "user_id": d["user_id"] or "",
            "lines": [{"product_id": l.product_id or "", "size": l.size, "name": l.name, "quantity": l.quantity,
                       "unit_gbp": l.unit_pence / 100} for l in lines],
            "subtotal_gbp": d["subtotal_pence"] / 100, "delivery_gbp": d["delivery_pence"] / 100,
            "total_gbp": d["total_pence"] / 100}


async def orders(user_id: Optional[str] = None, order_id: Optional[str] = None, session_id: Optional[str] = None,
                 limit: int = 1000) -> list[dict]:
    q = select(ShopOrder).order_by(ShopOrder.created_at.desc()).limit(limit)
    if user_id is not None:
        q = q.where(ShopOrder.user_id == user_id)
    if order_id is not None:
        if not _is_uuid(order_id):
            return []
        q = q.where(ShopOrder.id == order_id)
    if session_id is not None:
        q = q.where(ShopOrder.session_id == session_id)
    async with session_scope() as s:
        found = list((await s.execute(q)).scalars())
        lines: dict[str, list] = {o.id: [] for o in found}
        if found:
            for l in (await s.execute(select(ShopOrderLine).where(ShopOrderLine.order_id.in_(list(lines)))
                                      .order_by(ShopOrderLine.position))).scalars():
                lines[l.order_id].append(l)
    return [_order(o, lines[o.id]) for o in found]


async def get_order(order_id: str) -> Optional[dict]:
    rows = await orders(order_id=order_id, limit=1)
    return rows[0] if rows else None


async def order_by_session(session_id: str) -> Optional[dict]:
    rows = await orders(session_id=session_id, limit=1)
    return rows[0] if rows else None


async def create_order(doc: dict, lines: list[dict]) -> Optional[str]:
    """Insert once per checkout session (session_id is unique). Returns the new id, or None if it already existed."""
    async with session_scope() as s:
        oid = (await s.execute(pg_insert(ShopOrder).values(**values(ShopOrder, doc))
                               .on_conflict_do_nothing(index_elements=["session_id"]).returning(ShopOrder.id))).scalar()
        if oid and lines:
            await s.execute(insert(ShopOrderLine).values([
                {"order_id": oid, "product_id": l["product_id"] or None, "size": l.get("size") or "", "name": l["name"],
                 "quantity": l["quantity"], "unit_pence": round(l["unit_gbp"] * 100), "position": i}
                for i, l in enumerate(lines)]))
        return oid


async def update_order(order_id: str, status_not: Optional[str] = None, **changes: Any) -> int:
    q = update(ShopOrder).where(ShopOrder.id == order_id)
    if status_not is not None:
        q = q.where(ShopOrder.status != status_not)
    return await execute(q.values(**values(ShopOrder, {**changes, "updated_at": utcnow()})))
