"""Club logo (public asset) fetched once and cached in memory, served same-origin for PWA icons, canvas and PDFs."""

import os
import threading

import httpx

_BASE = "https://customer-assets-lqy194kg.emergentagent.net/job_wild-hound-club--9rnevj3g/artifacts/"
LOGO_URLS = {
    192: os.environ.get("BRAND_LOGO_192_URL", _BASE + "0f96ef08e5635fe4_icon-192-v3.png"),
    512: os.environ.get("BRAND_LOGO_512_URL", _BASE + "fb06582a89c29871_icon-512-v3.png"),
}
_cache: dict[int, bytes] = {}
_lock = threading.Lock()


def logo_bytes(size: int = 512) -> bytes | None:
    """PNG bytes of the logo, or None if it can't be fetched (callers fall back)."""
    size = 192 if size <= 192 else 512
    with _lock:
        if size in _cache:
            return _cache[size]
    try:
        r = httpx.get(LOGO_URLS[size], timeout=8, follow_redirects=True)
        r.raise_for_status()
        if not r.headers.get("content-type", "").startswith("image/"):
            return None
    except httpx.HTTPError:
        return None
    with _lock:
        _cache[size] = r.content
    return r.content


def email_logo_html() -> str:
    """Centred logo block for the top of club emails (absolute public URL, works in every mail client)."""
    return (f'<div style="text-align:center;margin:0 0 20px"><img src="{LOGO_URLS[192]}" width="96" height="96" '
            'alt="Wild Hound Club" style="display:inline-block;border:0;border-radius:16px;width:96px;height:96px"></div>')
