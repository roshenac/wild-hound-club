"""Members and dogs: data access shared by the API views, the data export and the account purge.

Rows come back as plain dicts keyed by column name (the shape the FastAPI data layer returned)."""
import logging
import uuid
from typing import Any, Iterable, Optional

from django.db.models import Q

from apps.core.access import env_name
from apps.core.api import ApiError, row
from apps.core.storage import APP_NAME, IMAGE_TYPES, delete_object, put_object
from apps.data.models import Dog, File, PodMember

logger = logging.getLogger(__name__)
MAX_DOGS = 10
MAX_PHOTO_BYTES = 15 * 1024 * 1024
BUSY_STATUSES = {402, 429, 439, 500, 502, 503, 504}


def is_uuid(v: Any) -> bool:
    try:
        uuid.UUID(str(v))
        return True
    except ValueError:
        return False


def in_env() -> Q:
    """Members of this Clerk instance (live or preview); rows from before the split have no env."""
    return Q(env=env_name()) | Q(env__isnull=True)


# ---------- dogs ----------
def dog_out(d: dict) -> dict:
    return {**d, "has_photo": bool(d.get("photo_path"))}


def get_dog(dog_id: str, owner_id: Optional[str] = None) -> Optional[dict]:
    if not is_uuid(dog_id):  # a malformed id is simply "not found"
        return None
    qs = Dog.objects.filter(id=dog_id)
    if owner_id is not None:
        qs = qs.filter(owner_id=owner_id)
    d = qs.first()
    return row(d) if d else None


def dogs_of(owner_id: str, limit: Optional[int] = None) -> list[dict]:
    qs = Dog.objects.filter(owner_id=owner_id).order_by("created_at")
    return [row(d) for d in (qs[:limit] if limit else qs)]


def shares_pod(user_id: str, dog_id: str) -> bool:
    """True when user_id is an active member of a pod that dog_id is also active in."""
    if not is_uuid(dog_id):
        return False
    theirs = PodMember.objects.filter(dog_id=dog_id, status="active").values("pod_id")
    return PodMember.objects.filter(pod_id__in=theirs, user_id=user_id, status="active").exists()


# ---------- photos ----------
def sniff_image(data: bytes) -> str:
    """Phones often send names without an extension, so the file's own bytes decide the type."""
    if data[:3] == b"\xff\xd8\xff":
        return "jpg"
    if data[:8] == b"\x89PNG\r\n\x1a\n":
        return "png"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "webp"
    if data[4:8] == b"ftyp" and data[8:12] in (b"heic", b"heix", b"mif1", b"msf1", b"hevc", b"heim", b"heis"):
        return "heic"
    return ""


def read_photo(request, field: str = "file") -> tuple[bytes, str]:
    data = request.FILES[field].read()
    if len(data) > MAX_PHOTO_BYTES:
        raise ApiError(413, "Photo is too large (max 15 MB)")
    ext = sniff_image(data)
    if ext not in IMAGE_TYPES:
        raise ApiError(415, "Please upload a JPG, PNG, WEBP or HEIC photo")
    return data, ext


def _busy(exc: Exception) -> bool:
    status = (getattr(exc, "response", None) or {}).get("ResponseMetadata", {}).get("HTTPStatusCode") \
        if isinstance(getattr(exc, "response", None), dict) else None
    return status in BUSY_STATUSES or "Connect" in exc.__class__.__name__ or "Timeout" in exc.__class__.__name__


def store_photo(area: str, owner_id: str, data: bytes, ext: str, failed: str, busy: Optional[str] = None) -> dict:
    path = f"{APP_NAME}/{area}/{owner_id}/{uuid.uuid4()}.{ext}"
    try:
        return put_object(path, data, IMAGE_TYPES[ext])
    except Exception as exc:
        logger.error("photo upload failed: %s", exc.__class__.__name__)
        raise ApiError(502, busy if busy and _busy(exc) else failed)


def remove_objects(paths: Iterable[Optional[str]]) -> list[str]:
    """Erase stored objects (a missing object counts as erased). Returns the paths that could not be erased."""
    failed = []
    for p in sorted({p for p in paths if p}):
        try:
            delete_object(p)
        except Exception as exc:
            logger.error("storage erase failed (%s): %s", exc.__class__.__name__, p)
            failed.append(p)
    return failed


def erase_files(file_ids: Iterable[str]) -> None:
    """Retention rule for files a member removes or replaces: hidden at once (is_deleted), then the stored object
    is erased and the row marked purged. A row whose object can't be erased stays unpurged; the purge job retries."""
    ids = list(file_ids)
    if not ids:
        return
    File.objects.filter(id__in=ids).update(is_deleted=True)
    for fid, path in File.objects.filter(id__in=ids, purged=False).values_list("id", "storage_path"):
        if not remove_objects([path]):
            File.objects.filter(id=fid).update(purged=True)
