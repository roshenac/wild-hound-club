"""Stage 5b (PostgreSQL): payment records, shop stock and orders — stock never goes below zero under concurrent
checkouts, a paid shop checkout is fulfilled exactly once (one order, stock taken once), and a full refund restores
stock exactly once."""
import asyncio
import os
import subprocess
import sys
import uuid
from pathlib import Path

import pytest

BACKEND = Path(__file__).resolve().parent.parent
TEST_URL = os.environ.get("TEST_MEMBERS_DATABASE_URL", "postgresql+asyncpg://wildhound:wildhound@localhost:5432/wildhound_test_members")
os.environ["DATABASE_URL"] = TEST_URL
sys.path.insert(0, str(BACKEND))


@pytest.fixture(scope="module", autouse=True)
def schema():
    env = {**os.environ, "DATABASE_URL": TEST_URL}
    for args in (["-m", "alembic", "upgrade", "head"], ["seed.py"]):
        out = subprocess.run([sys.executable, *args], cwd=BACKEND, env=env, capture_output=True, text=True)
        assert out.returncode == 0, out.stderr[-1500:]


def run(coro_fn):
    from lib.pg import database_url, engine
    assert database_url() == TEST_URL

    async def wrapper():
        try:
            return await coro_fn()
        finally:
            await engine.dispose()
    return asyncio.run(wrapper())


def test_stock_never_oversold():
    from lib import shop_repo

    async def body():
        pid = f"test-{uuid.uuid4().hex[:8]}"
        await shop_repo.save_product(pid, {"name": "TEST tee", "price_pence": 1000, "stock": 3, "sizes": {"S": 1, "M": 2}}, create=True)
        p = await shop_repo.get_product(pid)
        assert p["sizes"] == {"S": 1, "M": 2} and p["stock"] == 3
        # five buyers race for the single S
        got = await asyncio.gather(*[shop_repo.take_stock(pid, "S", 1) for _ in range(5)])
        assert sorted(got) == [False, False, False, False, True]
        # total has stock left (2) but size S is empty: nothing changes
        assert await shop_repo.take_stock(pid, "S", 1) is False
        p = await shop_repo.get_product(pid)
        assert p["stock"] == 2 and p["sizes"] == {"S": 0, "M": 2}
        await shop_repo.restore_stock(pid, "S", 1)
        p = await shop_repo.get_product(pid)
        assert p["stock"] == 3 and p["sizes"]["S"] == 1
        assert await shop_repo.soft_delete_product(pid) and await shop_repo.get_product(pid) is None
    run(body)


def test_paid_shop_checkout_fulfilled_once_and_refund_restores_once(monkeypatch):
    import lib.mailers
    from lib import members, payments_repo, shop_repo
    from routers import payments
    sent = []

    async def fake_send(order):
        sent.append(order["id"])
    monkeypatch.setattr(lib.mailers, "send_order_confirmation", fake_send)

    async def body():
        uid = f"user_t5b_{uuid.uuid4().hex[:10]}"
        await members.provision_user(uid, {"role": "member", "email": f"{uid}@example.com", "first_name": "T", "last_name": "B"})
        before = await shop_repo.get_product("whc-hoodie")
        mug0 = (await shop_repo.get_product("whc-mug"))["stock"]
        sid, pi = f"cs_test_{uuid.uuid4().hex}", f"pi_test_{uuid.uuid4().hex}"
        lines = [{"product_id": "whc-hoodie", "size": "M", "name": "Wild Hound Hoodie (M)", "quantity": 2, "unit_gbp": 45.0},
                 {"product_id": "whc-mug", "size": "", "name": "Wild Hound Enamel Mug", "quantity": 1, "unit_gbp": 14.0}]
        await payments_repo.create({"session_id": sid, "user_id": uid, "kind": "shop", "description": "2× hoodie, mug",
                                    "amount_cents": 10795, "status": "initiated", "payment_status": "pending",
                                    "lines": lines, "subtotal_pence": 10400, "delivery_pence": 395})
        tx = await payments_repo.get(sid)
        assert tx["lines"] == lines and tx["meta"] == {"lines": lines}
        s = {"id": sid, "amount_total": 10795, "payment_intent": pi, "customer_details": {"email": f"{uid}@example.com"},
             "collected_information": {"shipping_details": {"name": "T B", "address": {"line1": "1 Fell Rd", "city": "Keswick", "postal_code": "CA12 5AB", "country": "GB"}}}}
        # webhook, status poll and retry loop all arrive at once
        results = await asyncio.gather(*[payments.mark_paid(s) for _ in range(4)])
        assert results.count(True) == 1
        tx = await payments_repo.get(sid)
        assert tx["fulfilled"] and tx["stock_taken"] and not tx["stock_issue"] and tx["fulfil_attempts"] == 1
        assert tx["stripe_payment_intent_id"] == pi and tx["amount_paid_cents"] == 10795
        orders = await shop_repo.orders(user_id=uid)
        assert len(orders) == 1 and sent == [orders[0]["id"]]
        o = orders[0]
        assert o["total_gbp"] == 107.95 and o["subtotal_gbp"] == 104.0 and o["delivery_gbp"] == 3.95
        assert [l["name"] for l in o["lines"]] == ["Wild Hound Hoodie (M)", "Wild Hound Enamel Mug"] and o["address"].endswith("GB")
        after = await shop_repo.get_product("whc-hoodie")
        assert after["sizes"]["M"] == before["sizes"]["M"] - 2 and after["stock"] == before["stock"] - 2
        assert (await shop_repo.get_product("whc-mug"))["stock"] == mug0 - 1
        # a retry after success changes nothing
        assert await payments.retry_fulfilment(sid) is False
        # full refund in Stripe: order refunded, stock back once even if the webhook is delivered twice
        for _ in range(2):
            rtx = await payments_repo.mark_refund(pi, "refunded", 10795)
            await payments.sync_refund(rtx, full=True, refunded_pence=10795)
        o = await shop_repo.get_order(o["id"])
        assert o["status"] == "refunded" and o["stock_restored"] and o["refunded_at"]
        restored = await shop_repo.get_product("whc-hoodie")
        assert restored["sizes"]["M"] == before["sizes"]["M"] and restored["stock"] == before["stock"]
        assert (await shop_repo.get_product("whc-mug"))["stock"] == mug0
        assert (await payments_repo.get(sid))["payment_status"] == "refunded"
        # purge keeps the financial records with no member attached
        await members.purge_user(uid)
        assert (await payments_repo.get(sid))["user_id"] is None
        assert (await shop_repo.get_order(o["id"]))["user_id"] == ""
    run(body)


def test_unpaid_or_expired_never_fulfils():
    from lib import payments_repo
    from routers import payments

    async def body():
        sid = f"cs_test_{uuid.uuid4().hex}"
        await payments_repo.create({"session_id": sid, "user_id": None, "kind": "membership", "amount_cents": 3500,
                                    "status": "initiated", "payment_status": "pending"})
        assert await payments_repo.claim_fulfilment(sid, 5) is None  # not paid
        assert await payments_repo.set_tx(sid, only_if_status_not="paid", status="expired", payment_status="expired") == 1
        await payments_repo.set_tx(sid, payment_status="paid")
        assert await payments_repo.set_tx(sid, only_if_status_not="paid", payment_status="expired") == 0  # late expiry ignored
        first = await payments_repo.claim_fulfilment(sid, 5)
        assert first and first["fulfil_attempts"] == 1
        assert await payments_repo.claim_fulfilment(sid, 5) is None  # claimed by someone else
        assert any(t["session_id"] == sid for t in await payments_repo.unfulfilled())
        assert await payments.mark_paid({"id": sid}) is False
    run(body)
