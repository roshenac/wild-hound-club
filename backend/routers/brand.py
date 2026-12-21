from fastapi import APIRouter, HTTPException, Response
from starlette.concurrency import run_in_threadpool

from lib.brand import logo_bytes

router = APIRouter(prefix="/brand", tags=["brand"])


@router.get("/logo-{size}.png")
async def logo(size: int):
    if size not in (192, 512):
        raise HTTPException(404, "Unknown logo size")
    data = await run_in_threadpool(logo_bytes, size)
    if not data:
        raise HTTPException(503, "Logo unavailable right now")
    return Response(content=data, media_type="image/png", headers={"Cache-Control": "public, max-age=86400"})
