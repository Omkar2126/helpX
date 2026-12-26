"""Signed local-storage PUT/GET endpoints (development/test backend only)."""


import mimetypes
import re

from fastapi import APIRouter, Query, Request
from fastapi.responses import Response

from app.core.config import get_settings
from app.core.errors import BadRequestError, NotFoundError
from app.services.storage import LocalStorageBackend, get_storage, sanitise_filename

router = APIRouter(prefix="/storage/local", tags=["storage"])

_MAX_LOCAL_UPLOAD_BYTES = 10 * 1024 * 1024


def _local_backend() -> LocalStorageBackend:
    storage = get_storage()
    if not isinstance(storage, LocalStorageBackend):
        raise NotFoundError("Local storage endpoints are disabled.", code="LOCAL_STORAGE_DISABLED")
    return storage


@router.put("/{key:path}", summary="Upload a file to a signed local-storage URL")
async def local_upload(
    key: str,
    request: Request,
    expires: int = Query(...),
    sig: str = Query(...),
    content_type: str = Query(..., alias="content_type"),
) -> dict:
    storage = _local_backend()
    storage.verify_signature("upload", key, expires, sig, content_type)
    settings = get_settings()
    limit = max(settings.MAX_DOCUMENT_SIZE_BYTES, _MAX_LOCAL_UPLOAD_BYTES)
    declared = request.headers.get("content-length")
    if declared is not None:
        try:
            if int(declared) > limit:
                raise BadRequestError(
                    "Uploaded file is too large.", code="FILE_TOO_LARGE", status_code=413
                )
        except ValueError:
            pass
    body = await request.body()
    if len(body) == 0:
        raise BadRequestError("Uploaded file is empty.", code="EMPTY_FILE")
    if len(body) > limit:
        raise BadRequestError("Uploaded file is too large.", code="FILE_TOO_LARGE", status_code=413)
    actual_type = (request.headers.get("content-type") or "").split(";")[0].strip().lower()
    if actual_type and actual_type != content_type.lower():
        raise BadRequestError("Content-Type does not match the signed upload URL.", code="CONTENT_TYPE_MISMATCH")
    storage.write_bytes(key, body)
    return {"message": "Uploaded", "key": key, "size_bytes": len(body)}


@router.get("/{key:path}", summary="Download a file from a signed local-storage URL")
def local_download(key: str, expires: int = Query(...), sig: str = Query(...)) -> Response:
    storage = _local_backend()
    storage.verify_signature("download", key, expires, sig)
    data = storage.read_bytes(key)
    filename = sanitise_filename(key.rsplit("/", 1)[-1]) or "document"
    filename = re.sub(r"[^A-Za-z0-9._\- ]", "_", filename)
    media_type = mimetypes.guess_type(filename)[0] or "application/octet-stream"
    return Response(
        content=data,
        media_type=media_type,
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
            "Cache-Control": "private, no-store",
        },
    )
