"""Editable About page + admin file library (images / PDFs published to members)."""
import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, File, HTTPException, Response, UploadFile
from starlette.concurrency import run_in_threadpool

from lib.auth import current_member, require_role
from lib import content_repo
from models.ops import AboutContent, AboutIn, AboutSection, AdminFile
from storage import APP_NAME, get_object, put_object

router = APIRouter()
MAX_FILE_BYTES = 20 * 1024 * 1024
FILE_TYPES = {"image/jpeg": "jpg", "image/png": "png", "image/webp": "webp", "application/pdf": "pdf"}

DEFAULT_SECTIONS = [
    {"id": "what", "title": "What Wild Hound Is", "body": "PLACEHOLDER — content to be supplied by Wild Hound Club."},
    {"id": "how", "title": "How It Works", "body": "PLACEHOLDER — content to be supplied by Wild Hound Club."},
    {"id": "progression", "title": "How Progression Works",
     "body": "Every skill has four formal levels: Level 1 – Foundation, Level 2 – Developing, Level 3 – Advanced and Level 4 – Mastery. "
             "You complete Levels 1–3 by ticking each checklist; Mastery is reviewed and approved by the Wild Hound team. "
             "Completing all four earns the Skill Master badge. Each skill also has an optional Stretch Goal for a special badge — it never blocks progression."},
    {"id": "points", "title": "Points",
     "body": "Unlock a skill: +10 pts. Buy membership: +20 pts. Book a walk: +12 pts. Plus level points as you progress."},
    {"id": "rewards", "title": "Rewards",
     "body": "Trail ranks start at Trail Dog Starter (75 pts) and run to Trail Dog Master (1250 pts), with digital badges, app titles, stickers and physical milestone rewards."},
    {"id": "packing", "title": "Free Trail Packing Guide", "body": "PLACEHOLDER — an admin can attach the downloadable guide here."},
    {"id": "contact", "title": "Contact", "body": "PLACEHOLDER — content to be supplied by Wild Hound Club."},
]


def _file_out(d: dict) -> AdminFile:
    return AdminFile(**d, url=f"/api/files/{d['id']}")


@router.get("/content/about", response_model=AboutContent)
async def get_about():
    doc = await content_repo.get_content("about")
    if not doc:
        return AboutContent(sections=[AboutSection(**s) for s in DEFAULT_SECTIONS])
    return AboutContent(**doc)


@router.put("/admin/content/about", response_model=AboutContent)
async def save_about(body: AboutIn, _: dict = Depends(require_role("admin"))):
    ids = [s.id for s in body.sections]
    if len(ids) != len(set(ids)):
        raise HTTPException(422, "Each section needs a unique id")
    sections = []
    for s in body.sections:
        data = s.model_dump()
        if s.file_id:
            f = await content_repo.get_file(s.file_id)
            if not f:
                raise HTTPException(422, f"The file attached to “{s.title}” no longer exists")
            data.update(file_name=f["name"], file_type=f["content_type"])
        else:
            data.update(file_name="", file_type="")
        sections.append(data)
    await content_repo.set_content("about", {"sections": sections})
    doc = await content_repo.get_content("about") or {}
    return AboutContent(sections=[AboutSection(**s) for s in sections], updated_at=doc.get("updated_at"))


@router.get("/admin/files", response_model=list[AdminFile])
async def list_files(_: dict = Depends(require_role("admin"))):
    return [_file_out(d) for d in await content_repo.list_files()]


@router.post("/admin/files", response_model=AdminFile, status_code=201)
async def upload_file(file: UploadFile = File(...), admin: dict = Depends(require_role("admin"))):
    ext = FILE_TYPES.get(file.content_type or "")
    if not ext:
        raise HTTPException(422, "Upload a JPG, PNG, WebP image or a PDF")
    data = await file.read(MAX_FILE_BYTES + 1)
    if len(data) > MAX_FILE_BYTES:
        raise HTTPException(413, "Files must be 20 MB or smaller")
    if not data:
        raise HTTPException(422, "That file is empty")
    fid = str(uuid.uuid4())
    path = f"{APP_NAME}/admin/{fid}.{ext}"
    try:
        await run_in_threadpool(put_object, path, data, file.content_type)
    except Exception:
        raise HTTPException(502, "Upload failed. Please try again.")
    name = (file.filename or f"file.{ext}").strip()[:120]
    doc = {"id": fid, "name": name, "content_type": file.content_type, "size": len(data), "storage_path": path,
           "is_deleted": False, "uploaded_by": admin["user_id"], "created_at": datetime.now(timezone.utc)}
    await content_repo.add_file(doc)
    return _file_out(doc)


@router.delete("/admin/files/{file_id}", status_code=204)
async def delete_file(file_id: str, _: dict = Depends(require_role("admin"))):
    if not await content_repo.delete_file(file_id):
        raise HTTPException(404, "File not found")


@router.get("/files/{file_id}")
async def get_file(file_id: str, _: dict = Depends(current_member)):
    """Admin-published files: any signed-in member may view or download them."""
    rec = await content_repo.get_file(file_id)
    if not rec:
        raise HTTPException(404, "File not found")
    try:
        data, ctype = await run_in_threadpool(get_object, rec["storage_path"])
    except Exception:
        raise HTTPException(502, "File unavailable right now")
    disposition = "inline" if rec["content_type"].startswith("image/") else "attachment"
    safe = rec["name"].replace('"', "")
    return Response(content=data, media_type=rec["content_type"],
                    headers={"Content-Disposition": f'{disposition}; filename="{safe}"'})
