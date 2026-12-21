"""Admin area on Postgres: pages' endpoints load; role rejection for member; TEST_ product & adventure CRUD."""
import pytest
from tests.tscheck_helpers import mk, uniq

PAGES = ["/admin/reports", "/admin/reports/summary", "/admin/shop/products", "/admin/shop/orders", "/admin/adventures",
         "/admin/signups", "/admin/payments/stuck", "/admin/packs", "/admin/reviews", "/admin/members",
         "/admin/events", "/admin/approvals", "/admin/reward-claims", "/admin/pods", "/admin/waitlist/map"]


def test_admin_endpoints_and_crud():
    a, m = mk("admin"), mk("member")
    pid = aid = None
    try:
        bad = [(p, a.get(p).status_code) for p in PAGES if a.get(p).status_code != 200]
        assert not bad, bad
        assert all(m.get(p).status_code == 403 for p in ("/admin/reports", "/admin/shop/orders", "/admin/signups"))
        r = a.post("/admin/shop/products", json={"name": uniq("p").replace("tscheck", "TEST_tscheck"), "price_gbp": 9.5,
                                                  "stock": 6, "sizes": {"S": 3, "L": 3}})
        assert r.status_code == 201, r.text
        pid = r.json()["id"]
        u = a.put(f"/admin/shop/products/{pid}", json={"name": r.json()["name"], "price_gbp": 10, "stock": 7, "sizes": {"S": 3, "L": 4}})
        assert u.status_code == 200 and u.json()["stock"] == 7
        r = a.post("/admin/adventures", json={"title": uniq("a").replace("tscheck", "TEST_tscheck"), "difficulty": "easy"})
        assert r.status_code in (200, 201), r.text
        aid = r.json()["id"]
        assert a.put(f"/admin/adventures/{aid}", json={"title": r.json()["title"], "difficulty": "challenging"}).status_code == 200
        assert a.delete(f"/admin/adventures/{aid}").status_code in (200, 204)
        aid = None
        assert a.delete(f"/admin/shop/products/{pid}").status_code in (200, 204)
        assert pid not in str(a.get("/admin/shop/products").json())
        pid = None
    finally:
        if pid:
            a.delete(f"/admin/shop/products/{pid}")
        if aid:
            a.delete(f"/admin/adventures/{aid}")
