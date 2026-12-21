"""Middleware matching the FastAPI app: per-IP rate limits (shared through Redis), security headers,
`Cache-Control: no-store` on /api, and CORS from CORS_ORIGINS."""
import json
import os
import threading
import time
import uuid
from collections import deque

from django.http import HttpResponse

GLOBAL = ("all", 600, 60)  # (name, limit, window seconds)
WRITES = ("write", 120, 60)
UPLOADS = ("upload", 40, 600)
UPLOAD_SUFFIXES = ("/media", "/photo", "/photos", "/admin/files")
_redis = None
_mem: dict[str, deque] = {}
_lock = threading.Lock()


def client_ip(request) -> str:
    """CF-Connecting-IP (Cloudflare), else X-Forwarded-For counted from the right. RATE_LIMIT_PROXY_HOPS = proxies
    in front of Django that append to X-Forwarded-For (1 = the nginx container). The left-most entry is
    client-supplied and never trusted on its own.
    RATE_LIMIT_TRUST_CLOUDFLARE (default true, as the hosted app sits behind Cloudflare): set false when the server
    is not behind Cloudflare, or any visitor could send CF-Connecting-IP themselves and dodge the limits."""
    trust_cf = os.environ.get("RATE_LIMIT_TRUST_CLOUDFLARE", "true").strip().lower() not in ("0", "false", "no")
    cf = request.headers.get("cf-connecting-ip", "").strip() if trust_cf else ""
    if cf:
        return cf
    fwd = [p.strip() for p in request.headers.get("x-forwarded-for", "").split(",") if p.strip()]
    hops = int(os.environ.get("RATE_LIMIT_PROXY_HOPS", "0"))
    if hops and len(fwd) >= hops:
        return fwd[-hops]
    if len(fwd) >= 3:  # client, CDN, load balancer: take the hop the CDN saw
        return fwd[-3]
    return request.META.get("REMOTE_ADDR", "unknown")


def _redis_client():
    global _redis
    url = os.environ.get("REDIS_URL", "")
    if not url:
        return None
    if _redis is None:
        import redis
        _redis = redis.Redis.from_url(url, socket_timeout=0.5, socket_connect_timeout=0.5)
    return _redis


def _hit(key: str, limit: int, window: int) -> int:
    """Sliding window. Records a hit; returns seconds to wait if over the limit, else 0."""
    now = time.time()
    r = _redis_client()
    if r is not None:
        try:
            k = f"rl:{key}"
            p = r.pipeline()
            p.zremrangebyscore(k, 0, now - window)
            p.zcard(k)
            p.zrange(k, 0, 0, withscores=True)
            _, count, oldest = p.execute()
            if count >= limit:
                return int(oldest[0][1] + window - now) + 1 if oldest else 1
            p = r.pipeline()
            p.zadd(k, {uuid.uuid4().hex: now})
            p.expire(k, window)
            p.execute()
            return 0
        except Exception:  # Redis down: fall back to this process's own counters rather than block the site
            pass
    with _lock:
        q = _mem.setdefault(key, deque())
        while q and q[0] <= now - window:
            q.popleft()
        if len(q) >= limit:
            return int(q[0] + window - now) + 1
        q.append(now)
        if len(_mem) > 20000:
            for k in [k for k, v in _mem.items() if not v or v[-1] < now - 600]:
                _mem.pop(k, None)
    return 0


def check_rate(request) -> int:
    path, method = request.path, request.method
    if not path.startswith("/api/") or method == "OPTIONS":
        return 0
    ip = client_ip(request)
    rules = [GLOBAL]
    if method in ("POST", "PUT", "PATCH", "DELETE"):
        rules.append(WRITES)
        if method == "POST" and path.rstrip("/").endswith(UPLOAD_SUFFIXES):
            rules.append(UPLOADS)
    for name, limit, window in rules:
        wait = _hit(f"{name}:{ip}", limit, window)
        if wait:
            return wait
    return 0


def _origins() -> list[str]:
    return [o.strip() for o in os.environ.get("CORS_ORIGINS", "*").split(",") if o.strip()]


ALL_METHODS = "DELETE, GET, HEAD, OPTIONS, PATCH, POST, PUT, QUERY"
PREFLIGHT_VARY = "Origin, Access-Control-Request-Method, Access-Control-Request-Headers, Access-Control-Request-Private-Network"


def _add_vary(resp, value: str) -> None:
    vary = resp.get("Vary")
    resp["Vary"] = f"{vary}, {value}" if vary else value


class ApiMiddleware:
    """CORS here reproduces Starlette's CORSMiddleware (allow_methods/headers "*", credentials unless origins is "*")."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        origins = _origins()
        allow_all = "*" in origins
        credentials = not allow_all
        origin = request.headers.get("origin")
        allowed = origin is not None and (allow_all or origin in origins)
        if request.method == "OPTIONS" and origin is not None and request.headers.get("access-control-request-method"):
            return self._preflight(request, origin, allowed, allow_all, credentials)
        wait = check_rate(request)
        if wait:
            resp = HttpResponse(json.dumps({"detail": "Too many requests. Please wait a moment and try again."}),
                                status=429, content_type="application/json")
            resp["Retry-After"] = str(wait)
            resp["Cache-Control"] = "no-store"
        else:
            resp = self.get_response(request)
        for h, v in (("X-Content-Type-Options", "nosniff"), ("X-Frame-Options", "DENY"),
                     ("Referrer-Policy", "strict-origin-when-cross-origin"),
                     ("Permissions-Policy", "camera=(), microphone=(), geolocation=(self), payment=(self)"),
                     ("Strict-Transport-Security", "max-age=31536000; includeSubDomains")):
            resp.headers.setdefault(h, v)
        if request.path.startswith("/api/") and "Cache-Control" not in resp:
            resp["Cache-Control"] = "no-store"
            resp["Vary"] = "Authorization, Cookie"
        if origin is not None:
            if allow_all:
                resp["Access-Control-Allow-Origin"] = "*"
            if credentials:
                resp["Access-Control-Allow-Credentials"] = "true"
        if origin is not None and not allow_all and allowed:
            resp["Access-Control-Allow-Origin"] = origin
        _add_vary(resp, "Origin")
        return resp

    @staticmethod
    def _preflight(request, origin, allowed, allow_all, credentials):
        failures = [] if allowed else ["origin"]
        if request.headers["access-control-request-method"] not in ALL_METHODS.split(", "):
            failures.append("method")
        resp = HttpResponse("Disallowed CORS " + ", ".join(failures) if failures else "OK",
                            status=400 if failures else 200, content_type="text/plain; charset=utf-8")
        resp["Vary"] = PREFLIGHT_VARY
        if allow_all and not credentials:
            resp["Access-Control-Allow-Origin"] = "*"
        elif allowed:
            resp["Access-Control-Allow-Origin"] = origin
        resp["Access-Control-Allow-Methods"] = ALL_METHODS
        resp["Access-Control-Max-Age"] = "600"
        if credentials:
            resp["Access-Control-Allow-Credentials"] = "true"
        if request.headers.get("access-control-request-headers") is not None:
            resp["Access-Control-Allow-Headers"] = request.headers["access-control-request-headers"]
        return resp
