import io, httpx, pytest
from PIL import Image
API_URL = "http://localhost:8001/api"

def hdr():
    return {"Authorization": "Bearer " + open("/tmp/tok_member").read().strip()}

def img(fmt="JPEG", size=(200, 150), color=(200, 30, 30)):
    b = io.BytesIO(); Image.new("RGB", size, color).save(b, fmt); return b.getvalue()

@pytest.fixture
def dog():
    with httpx.Client(base_url=API_URL, timeout=60, headers=hdr()) as c:
        r = c.post("/dogs", json={"name": "TEST_tscheck-photo", "breed": "Collie"})
        assert r.status_code == 201, r.text
        d = r.json()
        yield c, d
        c.delete(f"/dogs/{d['id']}")

def up(c, d, name, data, ctype):
    return c.post(f"/dogs/{d['id']}/photo", files={"file": (name, data, ctype)})

def test_phone_style_files(dog):
    c, d = dog
    jpg = img()
    for name, data, ct in [("image", jpg, "image/jpeg"), ("IMG_1234.HEIC", jpg, "image/heic"), ("x.png", img("PNG"), "image/png"), ("noext", jpg, "application/octet-stream")]:
        r = up(c, d, name, data, ct)
        assert r.status_code == 200, (name, r.status_code, r.text)
        assert r.json()["has_photo"] is True
    g = c.get(f"/dogs/{d['id']}/photo")
    assert g.status_code == 200 and len(g.content) > 100

def test_text_renamed_jpg_rejected(dog):
    c, d = dog
    r = up(c, d, "fake.jpg", b"this is just text" * 10, "image/jpeg")
    assert r.status_code == 415, r.text

def test_too_large_rejected(dog):
    c, d = dog
    big = img() + b"\0" * (15 * 1024 * 1024 + 10)
    r = up(c, d, "big.jpg", big, "image/jpeg")
    assert r.status_code == 413, r.status_code
