"""File storage, chosen with STORAGE_BACKEND:

- `local` (default for development): files under STORAGE_LOCAL_DIR (default backend/var/storage).
- `s3`: any S3-compatible service: Cloudflare R2, AWS S3, or MinIO (the Docker Compose dev stack).
  Settings: S3_ENDPOINT_URL, S3_BUCKET, S3_ACCESS_KEY_ID, S3_SECRET_ACCESS_KEY, S3_REGION (R2: "auto"),
  S3_ADDRESSING_STYLE (default "path"). For an R2 endpoint the region is always "auto". Keep the bucket private; files are served through the API with access checks.

- `emergent`: Emergent Object Storage (the hosted preview/app's existing files; needs EMERGENT_STORAGE_KEY). It has
  no delete call, so a delete is a no-op there (the file's database row is what removes access).

Object paths are unchanged from the old storage ("wild-hound-club/<area>/<id>.<ext>").
"""
import json
import os
from functools import lru_cache
from pathlib import Path

APP_NAME = "wild-hound-club"
IMAGE_TYPES = {"jpg": "image/jpeg", "jpeg": "image/jpeg", "png": "image/png", "webp": "image/webp", "heic": "image/heic"}
BACKEND_DIR = Path(__file__).resolve().parents[2]


class StorageError(Exception):
    pass


def _backend() -> str:
    return os.environ.get("STORAGE_BACKEND", "local").strip().lower()


def _local_root() -> Path:
    return Path(os.environ.get("STORAGE_LOCAL_DIR") or BACKEND_DIR / "var" / "storage")


def _local_path(path: str) -> Path:
    root = _local_root().resolve()
    p = (root / path).resolve()
    if root not in p.parents:
        raise StorageError("invalid storage path")
    return p


@lru_cache(maxsize=4)
def _s3(endpoint: str, key_id: str, region: str, style: str):
    import boto3
    from botocore.config import Config
    return boto3.client("s3", endpoint_url=endpoint or None, aws_access_key_id=key_id,
                        aws_secret_access_key=os.environ["S3_SECRET_ACCESS_KEY"], region_name=region,
                        config=Config(signature_version="s3v4", s3={"addressing_style": style},
                                      connect_timeout=10, read_timeout=120, retries={"max_attempts": 3}))


def s3_client():
    for name in ("S3_BUCKET", "S3_ACCESS_KEY_ID", "S3_SECRET_ACCESS_KEY"):
        if not os.environ.get(name):
            raise StorageError(f"{name} is not set")
    endpoint = os.environ.get("S3_ENDPOINT_URL", "").strip()
    region = os.environ.get("S3_REGION", "").strip() or "auto"
    if "r2.cloudflarestorage.com" in endpoint:
        region = "auto"  # Cloudflare R2 always takes "auto" (its dashboard's location label is not a region)
    return _s3(endpoint, os.environ["S3_ACCESS_KEY_ID"], region, os.environ.get("S3_ADDRESSING_STYLE", "path"))


def _emergent_url(path: str) -> tuple[str, dict]:
    key = os.environ.get("EMERGENT_STORAGE_KEY")
    if not key:
        raise StorageError("EMERGENT_STORAGE_KEY is not set")
    base = (os.environ.get("INTEGRATION_PROXY_URL") or "").strip() or "https://integrations.emergentagent.com"
    return f"{base.rstrip('/')}/objstore/api/v1/storage/objects/{path}", {"X-Storage-Key": key}


def put_object(path: str, data: bytes, content_type: str) -> dict:
    """Store (overwrites silently). Returns {"path", "size"}."""
    if _backend() == "emergent":
        import httpx
        url, headers = _emergent_url(path)
        httpx.put(url, headers={**headers, "Content-Type": content_type}, content=data, timeout=120).raise_for_status()
    elif _backend() == "s3":
        s3_client().put_object(Bucket=os.environ["S3_BUCKET"], Key=path, Body=data, ContentType=content_type)
    else:
        p = _local_path(path)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(data)
        p.with_name(p.name + ".meta.json").write_text(json.dumps({"content_type": content_type}))
    return {"path": path, "size": len(data)}


def get_object(path: str) -> tuple[bytes, str]:
    """Returns (bytes, content_type). Raises StorageError if missing."""
    if _backend() == "emergent":
        import httpx
        url, headers = _emergent_url(path)
        try:
            r = httpx.get(url, headers=headers, timeout=60)
            r.raise_for_status()
        except httpx.HTTPError as exc:
            raise StorageError(f"object unavailable: {exc.__class__.__name__}") from exc
        return r.content, r.headers.get("Content-Type", "application/octet-stream")
    if _backend() == "s3":
        try:
            obj = s3_client().get_object(Bucket=os.environ["S3_BUCKET"], Key=path)
        except Exception as exc:
            raise StorageError(f"object unavailable: {exc.__class__.__name__}") from exc
        return obj["Body"].read(), obj.get("ContentType", "application/octet-stream")
    p = _local_path(path)
    if not p.exists():
        raise StorageError("object not found")
    meta = p.with_name(p.name + ".meta.json")
    ctype = json.loads(meta.read_text()).get("content_type") if meta.exists() else "application/octet-stream"
    return p.read_bytes(), ctype


def delete_object(path: str) -> None:
    if _backend() == "emergent":
        return
    if _backend() == "s3":
        s3_client().delete_object(Bucket=os.environ["S3_BUCKET"], Key=path)
        return
    p = _local_path(path)
    for f in (p, p.with_name(p.name + ".meta.json")):
        f.unlink(missing_ok=True)
