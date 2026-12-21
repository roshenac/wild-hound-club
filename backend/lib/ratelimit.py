"""In-process sliding-window rate limiting for /api (per client IP)."""
import time
from collections import deque

# (name, limit, window_seconds) — first matching rule set applies alongside the global rule.
GLOBAL = ("all", 600, 60)
WRITES = ("write", 120, 60)
UPLOADS = ("upload", 40, 600)
UPLOAD_SUFFIXES = ("/media", "/photo", "/photos", "/admin/files")

_hits: dict[str, deque] = {}


def client_ip(request) -> str:
    # Cloudflare sets CF-Connecting-IP to the real visitor (clients can't override it through Cloudflare).
    # The left-most X-Forwarded-For entry is client-supplied, so it is never trusted.
    cf = request.headers.get("cf-connecting-ip", "").strip()
    if cf:
        return cf
    fwd = [p.strip() for p in request.headers.get("x-forwarded-for", "").split(",") if p.strip()]
    if len(fwd) >= 3:  # client, CDN, load balancer — take the hop the CDN saw
        return fwd[-3]
    return request.client.host if request.client else "unknown"


def _hit(key: str, limit: int, window: int, now: float) -> int:
    """Records a hit; returns seconds to wait if over the limit, else 0."""
    q = _hits.setdefault(key, deque())
    while q and q[0] <= now - window:
        q.popleft()
    if len(q) >= limit:
        return int(q[0] + window - now) + 1
    q.append(now)
    return 0


def _prune(now: float) -> None:
    if len(_hits) < 20000:
        return
    for k in [k for k, q in _hits.items() if not q or q[-1] < now - 600]:
        _hits.pop(k, None)


def check(request) -> int:
    path, method = request.url.path, request.method
    if not path.startswith("/api/") or method == "OPTIONS":
        return 0
    now = time.monotonic()
    _prune(now)
    ip = client_ip(request)
    rules = [GLOBAL]
    if method in ("POST", "PUT", "PATCH", "DELETE"):
        rules.append(WRITES)
        if method == "POST" and path.rstrip("/").endswith(UPLOAD_SUFFIXES):
            rules.append(UPLOADS)
    for name, limit, window in rules:
        wait = _hit(f"{name}:{ip}", limit, window, now)
        if wait:
            return wait
    return 0
