"""Shop on Postgres: sized stock, admin product CRUD, validation, admin free order drops stock and shows in orders."""
from tests.tscheck_helpers import mk, uniq

O = "http://localhost:3000"


def test_shop_cycle():
    a, m = mk("admin"), mk("member")
    pid = None
    try:
        prods = {p["id"]: p for p in m.get("/shop/products").json()}
        hood = prods["whc-hoodie"]
        assert list(hood["sizes"])[:1] == ["XS"] and "XXL" in hood["sizes"]
        assert "whc-mug" in prods and "whc-sticker" in prods
        name = uniq("prod").replace("tscheck", "TEST_tscheck")
        r = a.post("/admin/shop/products", json={"name": name, "price_gbp": 5, "stock": 5, "sizes": {"S": 2, "M": 3}})
        assert r.status_code == 201, r.text
        pid = r.json()["id"]
        assert m.post("/admin/shop/products", json={"name": "x", "price_gbp": 1, "stock": 1}).status_code == 403
        # validation: size required / too many
        assert a.post("/payments/checkout", json={"kind": "shop", "origin_url": O, "admin_free": True,
                      "items": [{"product_id": pid, "quantity": 1}]}).status_code == 422
        assert a.post("/payments/checkout", json={"kind": "shop", "origin_url": O, "admin_free": True,
                      "items": [{"product_id": pid, "size": "S", "quantity": 3}]}).status_code == 409
        r = a.post("/payments/checkout", json={"kind": "shop", "origin_url": O, "admin_free": True,
                   "items": [{"product_id": pid, "size": "S", "quantity": 1}]})
        assert r.status_code == 200, r.text
        after = next(p for p in a.get("/admin/shop/products").json() if p["id"] == pid)
        assert after["sizes"]["S"] == 1 and after["stock"] == 4 and after["sizes"]["M"] == 3
        assert any(name in str(o) for o in a.get("/shop/orders").json())
        assert any(name in str(o) for o in a.get("/admin/shop/orders").json())
    finally:
        if pid:
            a.delete(f"/admin/shop/products/{pid}")
