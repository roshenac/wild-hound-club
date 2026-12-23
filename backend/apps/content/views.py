"""About page, admin file library, published files and sign-up status (ported from routers/content.py and
routers/waitlist.py signup-status; same paths, access rules, responses and errors)."""
import uuid

from django.http import HttpResponse
from django.utils import timezone

from apps.core.access import signups_open
from apps.core.api import ApiError, api_path, endpoint, row
from apps.core.storage import APP_NAME, get_object, put_object
from apps.data.models import AdminFile as AdminFileRow, SiteContent
from models.ops import AboutContent, AboutIn, AboutSection, AdminFile
from models.waitlist import SignupStatus
from apps.data.catalogue.content_defaults import DEFAULT_SECTIONS, FILE_TYPES, MAX_FILE_BYTES


def _is_uuid(v: str) -> bool:
    try:
        uuid.UUID(str(v))
        return True
    except ValueError:
        return False


def get_file_row(file_id, image_only: bool = False):
    if not file_id or not _is_uuid(file_id):
        return None
    qs = AdminFileRow.objects.filter(id=file_id, is_deleted=False)
    if image_only:
        qs = qs.filter(content_type__startswith="image/")
    f = qs.first()
    return row(f) if f else None


def get_content(key: str):
    d = SiteContent.objects.filter(key=key).first()
    return {**d.data, "updated_at": d.updated_at} if d else None


def _file_out(d: dict) -> AdminFile:
    return AdminFile(**d, url=f"/api/files/{d['id']}")


@endpoint("GET", response=AboutContent)
def get_about(request):
    doc = get_content("about")
    if not doc:
        return AboutContent(sections=[AboutSection(**s) for s in DEFAULT_SECTIONS])
    return AboutContent(**doc)


@endpoint("PUT", access="admin", body=AboutIn, response=AboutContent)
def save_about(request):
    body = request.payload
    ids = [s.id for s in body.sections]
    if len(ids) != len(set(ids)):
        raise ApiError(422, "Each section needs a unique id")
    sections = []
    for s in body.sections:
        data = s.model_dump()
        if s.file_id:
            f = get_file_row(s.file_id)
            if not f:
                raise ApiError(422, f"The file attached to “{s.title}” no longer exists")
            data.update(file_name=f["name"], file_type=f["content_type"])
        else:
            data.update(file_name="", file_type="")
        sections.append(data)
    now = timezone.now()
    SiteContent.objects.update_or_create(key="about", defaults={"data": {"sections": sections}, "updated_at": now})
    doc = get_content("about") or {}
    return AboutContent(sections=[AboutSection(**s) for s in sections], updated_at=doc.get("updated_at"))


@endpoint("GET", access="admin", response=list[AdminFile])
def list_files(request):
    rows = AdminFileRow.objects.filter(is_deleted=False).order_by("-created_at")[:500]
    return [_file_out(row(f)) for f in rows]


@endpoint("POST", access="admin", response=AdminFile, status=201, file="file")
def upload_file(request):
    file = request.FILES["file"]
    ext = FILE_TYPES.get(file.content_type or "")
    if not ext:
        raise ApiError(422, "Upload a JPG, PNG, WebP image or a PDF")
    data = file.read(MAX_FILE_BYTES + 1)
    if len(data) > MAX_FILE_BYTES:
        raise ApiError(413, "Files must be 20 MB or smaller")
    if not data:
        raise ApiError(422, "That file is empty")
    if ext != "pdf":
        from apps.core.photos import clean_photo
        data, ext = clean_photo(data, ext, limit=MAX_FILE_BYTES)
    elif not data.startswith(b"%PDF-"):
        raise ApiError(415, "Invalid PDF")
    fid = str(uuid.uuid4())
    path = f"{APP_NAME}/admin/{fid}.{ext}"
    try:
        put_object(path, data, file.content_type)
    except Exception:
        raise ApiError(502, "Upload failed. Please try again.")
    name = (file.name or f"file.{ext}").strip()[:120]
    doc = {"id": fid, "name": name, "content_type": file.content_type, "size": len(data), "storage_path": path,
           "is_deleted": False, "uploaded_by": request.member["user_id"], "created_at": timezone.now()}
    AdminFileRow.objects.create(id=fid, name=name, content_type=file.content_type, size=len(data), storage_path=path,
                                is_deleted=False, uploaded_by_id=request.member["user_id"], created_at=doc["created_at"])
    return _file_out(doc)


@endpoint("DELETE", access="admin", status=204)
def delete_file(request, file_id: str):
    if not _is_uuid(file_id) or not AdminFileRow.objects.filter(id=file_id, is_deleted=False).update(is_deleted=True):
        raise ApiError(404, "File not found")


@endpoint("GET", access="member")
def get_file(request, file_id: str):
    """Admin-published files: any signed-in member may view or download them."""
    rec = get_file_row(file_id)
    if not rec:
        raise ApiError(404, "File not found")
    try:
        data, _ctype = get_object(rec["storage_path"])
    except Exception:
        raise ApiError(502, "File unavailable right now")
    disposition = "inline" if rec["content_type"].startswith("image/") else "attachment"
    resp = HttpResponse(data, content_type=rec["content_type"])
    resp["Content-Disposition"] = f'{disposition}; filename="{rec["name"].replace(chr(34), "")}"'
    return resp


@endpoint("GET", response=SignupStatus)
def signup_status(request):
    return SignupStatus(open=signups_open())


urlpatterns = [
    api_path("content/about", get_about),
    api_path("admin/content/about", save_about),
    api_path("admin/files", list_files, upload_file),
    api_path("admin/files/<str:file_id>", delete_file),
    api_path("files/<str:file_id>", get_file),
    api_path("signup-status", signup_status),
]
