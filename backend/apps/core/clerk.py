"""Clerk session verification + the /api/clerk/config and /api/__clerk/* (production Frontend API proxy) views.

Works with any Clerk application: development instance (pk_test_/sk_test_) locally, production (pk_live_/sk_live_)
on your server. Tokens come from `Authorization: Bearer` (frontend getToken()) or Clerk's `__session` cookie."""
import os
from functools import lru_cache

import jwt
import requests
from django.http import HttpResponse
from django.views.decorators.csrf import csrf_exempt
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

from apps.core.api import ApiError

CLERK_FRONTEND_API = "https://frontend-api.clerk.dev"
CLERK_BACKEND_API = "https://api.clerk.com/v1"
PROXY_PATH = "/api/__clerk"
USER_AGENT = "wild-hound-club"
_HOP_HEADERS = {"host", "connection", "keep-alive", "content-length", "transfer-encoding", "te", "trailer", "upgrade",
                "proxy-authorization", "proxy-authenticate", "content-encoding"}
_http = requests.Session()
_http.mount("https://", HTTPAdapter(pool_maxsize=40, max_retries=Retry(
    total=2, connect=2, read=2, status=0, backoff_factor=0.1, allowed_methods=frozenset({"GET", "HEAD", "OPTIONS"}))))


def publishable_key() -> str:
    return os.environ.get("CLERK_PUBLISHABLE_KEY", "")


def secret_key() -> str:
    return os.environ.get("CLERK_SECRET_KEY", "")


def is_production() -> bool:
    return publishable_key().startswith("pk_live_")


def clerk_config_payload() -> dict:
    key = publishable_key()
    return {"enabled": bool(key and secret_key()), "publishable_key": key,
            "proxy_url": PROXY_PATH if is_production() else ""}


@lru_cache(maxsize=4)
def _jwks_client(key: str) -> jwt.PyJWKClient:
    return jwt.PyJWKClient(f"{CLERK_BACKEND_API}/jwks", lifespan=3600, timeout=10,
                           headers={"Authorization": f"Bearer {key}", "User-Agent": USER_AGENT})


def signing_key(token: str):
    return _jwks_client(secret_key()).get_signing_key_from_jwt(token).key


def verify_session_token(token: str) -> dict:
    """Verified claims of a Clerk session token, or 401. `iss` is not pinned (dev host vs your proxy domain)."""
    try:
        return jwt.decode(token, key=signing_key(token), algorithms=["RS256"], leeway=5)
    except jwt.PyJWTError:
        raise ApiError(401, "Invalid or expired session")


def require_user(request) -> dict:
    if not secret_key():
        raise ApiError(503, "Clerk is not configured")
    auth = request.headers.get("authorization", "")
    token = auth[7:] if auth.lower().startswith("bearer ") else request.COOKIES.get("__session", "")
    if not token:
        raise ApiError(401, "Not signed in")
    claims = verify_session_token(token)
    return {"user_id": claims["sub"], "session_id": claims.get("sid"), "claims": claims}


def clerk_user(user_id: str) -> dict:
    """One Clerk Backend API lookup on first sign-in (never per request)."""
    r = requests.get(f"{CLERK_BACKEND_API}/users/{user_id}", timeout=10,
                     headers={"Authorization": f"Bearer {secret_key()}", "User-Agent": USER_AGENT})
    r.raise_for_status()
    return r.json()


def _client_ip(request) -> str:
    fwd = request.headers.get("x-forwarded-for", "")
    return fwd.split(",")[0].strip() if fwd else request.META.get("REMOTE_ADDR", "")


@csrf_exempt
def clerk_proxy(request, path: str):
    """Relay Clerk's Frontend API through this site's own domain (production instances only)."""
    if not is_production():
        return HttpResponse('{"detail":"Not Found"}', status=404, content_type="application/json")
    host = request.headers.get("x-forwarded-host") or request.headers.get("host", "")
    headers = {k: v for k, v in request.headers.items() if k.lower() not in _HOP_HEADERS}
    headers.update({"Clerk-Proxy-Url": f"https://{host.split(',')[0].strip()}{PROXY_PATH}",
                    "Clerk-Secret-Key": secret_key(), "X-Forwarded-For": _client_ip(request), "Accept-Encoding": "gzip"})
    kwargs = dict(params=list(request.GET.lists()), headers=headers, data=request.body, allow_redirects=False, timeout=30)
    try:
        try:
            upstream = _http.request(request.method, f"{CLERK_FRONTEND_API}/{path}", **kwargs)
        except requests.exceptions.ConnectionError:
            upstream = requests.request(request.method, f"{CLERK_FRONTEND_API}/{path}", **kwargs)
    except requests.RequestException:
        return HttpResponse(status=502)
    response = HttpResponse(upstream.content, status=upstream.status_code)
    raw = upstream.raw.headers
    for name in {n.lower() for n in raw.keys()} - _HOP_HEADERS:
        values = raw.getlist(name)
        if name == "set-cookie":
            for v in values:  # several cookies: Django emits one Set-Cookie line per cookie
                response.cookies.load(v)
        else:
            response.headers[name] = ", ".join(values)
    return response
