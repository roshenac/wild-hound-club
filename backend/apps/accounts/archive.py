"""GDPR export as a ZIP: data.json (the same content as GET /api/me/export) plus the member's profile photo and dog
photos, and a README describing the contents."""
import io
import re
import zipfile

from django.http import HttpResponse
from django.utils import timezone

from apps.accounts.export import build_export
from apps.accounts.members import dogs_of
from apps.core.api import jsonable
from apps.core.storage import StorageError, get_object

README = """Wild Hound Club: your data
Exported {when} (UTC) for {email}.

data.json        everything the club stores about you, in sections (profile, dogs, training, bookings, payments, ...)
photos/          your profile photo and your dogs' photos
{missing}
Questions about your data: reply to any club email or use the Contact page.
"""


def _safe(name: str) -> str:
    return re.sub(r"[^A-Za-z0-9_-]+", "-", name).strip("-")[:40] or "dog"


def build_archive(member: dict) -> bytes:
    import json
    data = jsonable(build_export(member))
    photos = [("photos/profile", member.get("photo_path"))] + \
             [(f"photos/dogs/{_safe(d['name'])}-{d['id'][:8]}", d.get("photo_path")) for d in dogs_of(member["user_id"])]
    buf, missing = io.BytesIO(), []
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("data.json", json.dumps(data, indent=2, ensure_ascii=False))
        for name, path in photos:
            if not path:
                continue
            try:
                blob, _ = get_object(path)
            except StorageError:
                missing.append(name)
                continue
            z.writestr(f"{name}.{path.rsplit('.', 1)[-1]}", blob)
        note = ("Could not be included right now (try again later): " + ", ".join(missing) + "\n") if missing else ""
        z.writestr("README.txt", README.format(when=timezone.now().strftime("%d %B %Y %H:%M"),
                                               email=member.get("email", ""), missing=note))
    return buf.getvalue()


def archive_response(member: dict) -> HttpResponse:
    resp = HttpResponse(build_archive(member), content_type="application/zip")
    resp["Content-Disposition"] = 'attachment; filename="wild-hound-club-my-data.zip"'
    resp["Cache-Control"] = "no-store"
    return resp
