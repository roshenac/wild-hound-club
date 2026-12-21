import io, httpx
from PIL import Image
API = "http://localhost:8001/api"

def hdr():
    return {"Authorization": "Bearer " + open("/tmp/tok_member").read().strip()}

def img(color):
    b = io.BytesIO(); Image.new("RGB", (200, 150), color).save(b, "JPEG"); return b.getvalue()

def test_profile_photo_flow():
    with httpx.Client(base_url=API, timeout=60, headers=hdr()) as c:
        try:
            a, b = img((200, 30, 30)), img((30, 30, 200))
            r = c.post("/me/photo", files={"file": ("a.jpg", a, "image/jpeg")}); assert r.status_code == 200, r.text
            assert c.get("/me").json()["has_photo"] is True
            g = c.get("/me/photo"); assert g.status_code == 200
            assert "no-cache" in g.headers.get("cache-control", ""), g.headers
            c.post("/me/photo", files={"file": ("b.jpg", b, "image/jpeg")})
            g2 = c.get("/me/photo"); assert g2.content != g.content
            assert c.post("/me/photo", files={"file": ("t.jpg", b"text"*50, "image/jpeg")}).status_code == 415
        finally:
            assert c.delete("/me/photo").status_code == 200
        assert c.get("/me").json()["has_photo"] is False
    assert httpx.get(API + "/me/photo").status_code == 401

def test_dog_photo_cache_header():
    with httpx.Client(base_url=API, timeout=60, headers=hdr()) as c:
        r = c.post("/dogs", json={"name": "TEST_tscheck-cache", "breed": "Collie"}); d = r.json()
        try:
            c.post(f"/dogs/{d['id']}/photo", files={"file": ("a.jpg", img((1, 2, 3)), "image/jpeg")})
            g = c.get(f"/dogs/{d['id']}/photo")
            assert g.headers.get("cache-control") == "private, no-cache", g.headers
        finally:
            c.delete(f"/dogs/{d['id']}")
