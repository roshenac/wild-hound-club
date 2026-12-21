"""Club logo, bundled in backend/assets/brand (no external host), for PWA icons, canvas, PDFs and emails."""
import os
from pathlib import Path

ASSETS = Path(__file__).resolve().parents[2] / "assets" / "brand"


def logo_bytes(size: int = 512) -> bytes | None:
    p = ASSETS / f"logo-{192 if size <= 192 else 512}.png"
    return p.read_bytes() if p.exists() else None


def email_logo_url() -> str:
    """Absolute https URL for emails: BRAND_LOGO_192_URL, else this site's own /api/brand/logo-192.png."""
    explicit = os.environ.get("BRAND_LOGO_192_URL", "")
    if explicit:
        return explicit
    app = (os.environ.get("APP_URL") or "").rstrip("/")
    return f"{app}/api/brand/logo-192.png" if app.startswith("https://") else ""


def email_logo_html() -> str:
    url = email_logo_url()
    if not url:  # local development (http): emails go without the logo (email links must be https)
        return ""
    return (f'<div style="text-align:center;margin:0 0 20px"><img src="{url}" width="96" height="96" '
            'alt="Wild Hound Club" style="display:inline-block;border:0;border-radius:16px;width:96px;height:96px"></div>')
