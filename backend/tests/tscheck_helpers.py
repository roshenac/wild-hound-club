import time
import uuid
import httpx

BASE = "http://localhost:8001/api"


def tok(name):
    return open(f"/tmp/tok_{name}").read().strip()


def mk(name):
    return httpx.Client(base_url=BASE, timeout=30, headers={"Authorization": "Bearer " + tok(name)})


def uniq(slug):
    return f"tscheck-{slug}-{uuid.uuid4().hex[:6]}"


def future(days=10):
    return time.strftime("%Y-%m-%dT10:00:00Z", time.gmtime(time.time() + days * 86400))
