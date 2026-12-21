import httpx, pytest, time

BASE = "http://localhost:8001/api"
SLUG = "loose-lead-legends"


@pytest.fixture
def c():
    tok = open("/tmp/tok_member2").read().strip()
    with httpx.Client(base_url=BASE, timeout=30, headers={"Authorization": "Bearer " + tok}) as cl:
        dog = cl.post("/dogs", json={"name": f"tscheck-undo-{int(time.time()) % 100000}"}).json()
        cl.dog = dog["id"]
        yield cl
        cl.delete("/dogs/" + dog["id"])


def pts(c):
    return sum(r["points"] for r in c.get(f"/dogs/{c.dog}/points-history").json())


def finish(c, n):
    p = c.get(f"/dogs/{c.dog}/skills/{SLUG}/progress").json()
    st = next(s for s in p["stages"] if s["number"] == n)
    r = c.put(f"/dogs/{c.dog}/skills/{SLUG}/stages/{n}/checks", json={"checked": list(range(len(st["checklist"])))})
    assert r.status_code == 200, r.text
    return c.post(f"/dogs/{c.dog}/skills/{SLUG}/stages/{n}/complete")


def undo(c, n):
    return c.post(f"/dogs/{c.dog}/skills/{SLUG}/stages/{n}/undo")


def test_undo_flow(c):
    assert undo(c, 1).status_code == 409  # not completed
    assert finish(c, 1).status_code == 200
    p1 = pts(c)
    assert p1 > 0
    assert finish(c, 2).status_code == 200
    r = undo(c, 1)
    assert r.status_code == 409 and "later level" in r.text
    assert undo(c, 2).status_code == 200
    r = undo(c, 1)
    assert r.status_code == 200
    st = {s["number"]: s for s in r.json()["stages"]}
    assert st[1]["status"] == "in_progress" and st[2]["accessible"] is False
    assert pts(c) == 0
    assert finish(c, 1).status_code == 200 and pts(c) == p1  # no double points


def test_mastery_withdraw_and_approved_block(c):
    for n in (1, 2, 3, 4):
        assert finish(c, n).status_code == 200
    p = c.get(f"/dogs/{c.dog}/skills/{SLUG}/progress").json()
    assert next(s for s in p["stages"] if s["number"] == 4)["status"] == "pending_approval"
    r = undo(c, 4)
    assert r.status_code == 200
    assert next(s for s in r.json()["stages"] if s["number"] == 4)["status"] == "in_progress"
