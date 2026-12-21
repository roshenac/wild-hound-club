import httpx, io, xml.etree.ElementTree as ET
B = "http://localhost:8001/api"
def H(n): return {"Authorization": "Bearer " + open(f"/tmp/tok_{n}").read().strip()}

def test_walks():
    c = httpx.Client(base_url=B, timeout=60)
    assert c.get("/adventures").status_code == 401
    r = c.get("/adventures", headers=H("member")); assert r.status_code == 200
    import json
    seeds = json.load(open("/app/backend/assets/uk_walks.json"))
    seeds = seeds if isinstance(seeds, list) else list(seeds.values())[0]
    titles = {x["title"] for x in seeds}
    walks = [a for a in r.json() if a["title"] in titles and a.get("active")]
    assert len(walks) >= 30
    assert {w["difficulty"] for w in walks} >= {"easy", "moderate", "challenging"}
    for w in walks:
        for k in ("title", "area", "terrain", "dog_suitability", "description"):
            assert w.get(k), (w["title"], k)
        assert w["distance_km"] > 0 and w["duration_hours"] > 0 and w.get("lat") and w.get("lng")
        assert len(w.get("route") or []) > 50, w["title"]
    areas = " ".join(w["area"] for w in walks).lower()
    import re
    # coarse region check by coordinates: NI (lng<-5.4, lat 54-55.3), Scotland lat>55.3, Wales
    assert any(w["lat"] > 55.4 for w in walks), "no Scotland"
    assert any(54 < w["lat"] < 55.3 and w["lng"] < -5.4 for w in walks), "no NI"
    assert any(51.3 < w["lat"] < 53.4 and w["lng"] < -3.1 for w in walks), "no Wales"
    assert any(w["lat"] < 54 and w["lng"] > -2.5 for w in walks), "no England"
