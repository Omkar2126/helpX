"""Private object storage with short-lived signed URLs (local filesystem or S3-compatible).

Upload flow:
  1. API creates a ticket: PUT <signed_url> with the exact Content-Type.
  2. Client uploads bytes directly (never through the JSON API).
  3. Client calls the "complete" endpoint; the API HEADs the object, validates
     size/type and runs (or schedules) the malware scan.

No document is ever publicly readable.
"""

from __future__ import annotations

import hashlib
import hmac
import logging
import mimetypes
import re
import socket
import time
import uuid
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path
from urllib.parse import quote, urlencode

from app.core.config import Settings, get_settings
from app.core.errors import BadRequestError, NotFoundError
from app.models.enums import ScanStatus

logger = logging.getLogger(__name__)

DOCUMENT_CONTENT_TYPES = frozenset({"image/jpeg", "image/png", "application/pdf"})
PROOF_CONTENT_TYPES = frozenset({"image/jpeg", "image/png", "image/webp"})
LOCAL_KEY_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_\-/\.]{0,400}$")


@dataclass(frozen=True)
class StoredObject:
    size_bytes: int
    content_type: str


@dataclass(frozen=True)
class UploadTicket:
    url: str
    method: str
    headers: dict[str, str] = field(default_factory=dict)
    key: str = ""
    expires_in: int = 0


class StorageBackend:
    def create_upload_url(self, key: str, content_type: str, ttl: int) -> UploadTicket:
        raise NotImplementedError

    def create_download_url(self, key: str, ttl: int, filename: str | None = None) -> str:
        raise NotImplementedError

    def head(self, key: str) -> StoredObject | None:
        raise NotImplementedError

    def read_bytes(self, key: str) -> bytes:
        raise NotImplementedError

    def delete(self, key: str) -> None:
        raise NotImplementedError


def _validate_key(key: str) -> None:
    if not LOCAL_KEY_PATTERN.match(key) or ".." in key or "//" in key:
        raise BadRequestError("Invalid storage key.", code="INVALID_STORAGE_KEY")


class LocalStorageBackend(StorageBackend):
    """Development/test backend. Serves signed PUT/GET through the API itself."""

    def __init__(self, root: str, public_base_url: str, secret: str) -> None:
        self.root = Path(root).resolve()
        self.root.mkdir(parents=True, exist_ok=True)
        self.public_base_url = public_base_url.rstrip("/")
        self.secret = secret.encode("utf-8")

    # ── signing ────────────────────────────────────────────
    def _signature(self, action: str, key: str, expires: int, extra: str = "") -> str:
        message = f"{action}:{key}:{expires}:{extra}".encode()
        return hmac.new(self.secret, message, hashlib.sha256).hexdigest()

    def verify_signature(self, action: str, key: str, expires: int, signature: str, extra: str = "") -> None:
        if int(time.time()) > expires:
            raise BadRequestError("The signed URL has expired.", code="SIGNED_URL_EXPIRED")
        expected = self._signature(action, key, expires, extra)
        if not hmac.compare_digest(expected, signature or ""):
            raise BadRequestError("Invalid signed URL.", code="INVALID_SIGNATURE")

    def _path_for(self, key: str) -> Path:
        _validate_key(key)
        path = (self.root / key).resolve()
        if self.root not in path.parents:
            raise BadRequestError("Invalid storage key.", code="INVALID_STORAGE_KEY")
        return path

    # ── backend API ────────────────────────────────────────
    def create_upload_url(self, key: str, content_type: str, ttl: int) -> UploadTicket:
        _validate_key(key)
        expires = int(time.time()) + ttl
        sig = self._signature("upload", key, expires, content_type)
        query = urlencode({"expires": expires, "sig": sig, "content_type": content_type})
        url = f"{self.public_base_url}/api/v1/storage/local/{quote(key)}?{query}"
        return UploadTicket(url=url, method="PUT", headers={"Content-Type": content_type}, key=key, expires_in=ttl)

    def create_download_url(self, key: str, ttl: int, filename: str | None = None) -> str:
        _validate_key(key)
        expires = int(time.time()) + ttl
        sig = self._signature("download", key, expires)
        query = urlencode({"expires": expires, "sig": sig})
        return f"{self.public_base_url}/api/v1/storage/local/{quote(key)}?{query}"

    def head(self, key: str) -> StoredObject | None:
        path = self._path_for(key)
        if not path.is_file():
            return None
        content_type = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
        return StoredObject(size_bytes=path.stat().st_size, content_type=content_type)

    def read_bytes(self, key: str) -> bytes:
        path = self._path_for(key)
        if not path.is_file():
            raise NotFoundError("Stored object not found.", code="OBJECT_NOT_FOUND")
        return path.read_bytes()

    def write_bytes(self, key: str, data: bytes) -> None:  # used by the signed PUT endpoint and tests
        path = self._path_for(key)
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(path.suffix + f".{uuid.uuid4().hex}.tmp")
        tmp.write_bytes(data)
        tmp.replace(path)

    def delete(self, key: str) -> None:
        path = self._path_for(key)
        path.unlink(missing_ok=True)


class S3StorageBackend(StorageBackend):
    """Private S3 / MinIO / R2 bucket with SSE and presigned URLs."""

    def __init__(self, settings: Settings) -> None:
        import boto3
        from botocore.config import Config

        self.bucket = settings.S3_BUCKET
        self.server_side_encryption = settings.S3_SERVER_SIDE_ENCRYPTION
        client_kwargs: dict = {
            "region_name": settings.S3_REGION,
            "use_ssl": settings.S3_USE_SSL,
            "config": Config(signature_version="s3v4", retries={"max_attempts": 3, "mode": "standard"}),
        }
        if settings.S3_ENDPOINT_URL:
            client_kwargs["endpoint_url"] = settings.S3_ENDPOINT_URL
        if settings.S3_ACCESS_KEY_ID and settings.S3_SECRET_ACCESS_KEY:
            client_kwargs["aws_access_key_id"] = settings.S3_ACCESS_KEY_ID
            client_kwargs["aws_secret_access_key"] = settings.S3_SECRET_ACCESS_KEY
        self.client = boto3.client("s3", **client_kwargs)

    def create_upload_url(self, key: str, content_type: str, ttl: int) -> UploadTicket:
        _validate_key(key)
        params = {
            "Bucket": self.bucket,
            "Key": key,
            "ContentType": content_type,
        }
        headers = {"Content-Type": content_type}
        if self.server_side_encryption:
            params["ServerSideEncryption"] = self.server_side_encryption
            headers["x-amz-server-side-encryption"] = self.server_side_encryption
        url = self.client.generate_presigned_url(
            "put_object",
            Params=params,
            ExpiresIn=ttl,
            HttpMethod="PUT",
        )
        return UploadTicket(
            url=url,
            method="PUT",
            headers=headers,
            key=key,
            expires_in=ttl,
        )

    def create_download_url(self, key: str, ttl: int, filename: str | None = None) -> str:
        _validate_key(key)
        params = {"Bucket": self.bucket, "Key": key}
        if filename:
            safe_name = re.sub(r"[^A-Za-z0-9._\- ]", "_", filename)[:120] or "document"
            params["ResponseContentDisposition"] = f'attachment; filename="{safe_name}"'
        return self.client.generate_presigned_url("get_object", Params=params, ExpiresIn=ttl)

    def head(self, key: str) -> StoredObject | None:
        from botocore.exceptions import ClientError

        _validate_key(key)
        try:
            resp = self.client.head_object(Bucket=self.bucket, Key=key)
        except ClientError as exc:
            code = exc.response.get("Error", {}).get("Code", "")
            if code in ("404", "NoSuchKey", "NotFound"):
                return None
            raise
        return StoredObject(
            size_bytes=int(resp.get("ContentLength", 0)),
            content_type=resp.get("ContentType", "application/octet-stream"),
        )

    def read_bytes(self, key: str) -> bytes:
        from botocore.exceptions import ClientError

        _validate_key(key)
        try:
            resp = self.client.get_object(Bucket=self.bucket, Key=key)
        except ClientError as exc:
            code = exc.response.get("Error", {}).get("Code", "")
            if code in ("404", "NoSuchKey", "NotFound"):
                raise NotFoundError("Stored object not found.", code="OBJECT_NOT_FOUND") from exc
            raise
        return resp["Body"].read()

    def delete(self, key: str) -> None:
        _validate_key(key)
        self.client.delete_object(Bucket=self.bucket, Key=key)


@lru_cache(maxsize=4)
def _cached_storage(
    backend: str, local_dir: str, public_base_url: str, secret: str,
    endpoint: str, region: str, bucket: str, access_key: str, secret_key: str, use_ssl: bool,
) -> StorageBackend:
    if backend == "s3":
        settings = get_settings()
        return S3StorageBackend(settings)
    return LocalStorageBackend(local_dir, public_base_url, secret)


def get_storage() -> StorageBackend:
    s = get_settings()
    return _cached_storage(
        s.STORAGE_BACKEND,
        s.LOCAL_STORAGE_DIR,
        s.PUBLIC_BASE_URL,
        s.JWT_SECRET,
        s.S3_ENDPOINT_URL,
        s.S3_REGION,
        s.S3_BUCKET,
        s.S3_ACCESS_KEY_ID,
        s.S3_SECRET_ACCESS_KEY,
        s.S3_USE_SSL,
    )


def clear_storage_cache() -> None:
    _cached_storage.cache_clear()


# ── Malware scanning ──────────────────────────────────────────
@dataclass(frozen=True)
class ScanResult:
    status: ScanStatus
    details: str | None = None


def sanitise_filename(name: str | None) -> str | None:
    if not name:
        return None
    cleaned = re.sub(r"[^A-Za-z0-9._\- ]", "_", Path(name).name)[:200]
    return cleaned or None


def scan_bytes(data: bytes) -> ScanResult:
    """Run the configured malware scanner. ClamAV uses the INSTREAM protocol."""
    settings = get_settings()
    if settings.MALWARE_SCANNER == "none":
        # Development only: production config validation forbids scanner=none.
        return ScanResult(ScanStatus.UNSCANNED, "scanner disabled (development mode)")
    try:
        with socket.create_connection(
            (settings.CLAMAV_HOST, settings.CLAMAV_PORT), timeout=settings.CLAMAV_TIMEOUT_SECONDS
        ) as sock:
            sock.settimeout(settings.CLAMAV_TIMEOUT_SECONDS)
            sock.sendall(b"zINSTREAM\x00")
            chunk_size = 64 * 1024
            for offset in range(0, len(data), chunk_size):
                chunk = data[offset : offset + chunk_size]
                sock.sendall(len(chunk).to_bytes(4, "big") + chunk)
            sock.sendall((0).to_bytes(4, "big"))
            response = b""
            while True:
                part = sock.recv(4096)
                if not part:
                    break
                response += part
                if b"\x00" in part:
                    break
        text = response.decode("utf-8", errors="replace").strip("\x00 \r\n")
        if text.endswith("OK"):
            return ScanResult(ScanStatus.CLEAN, text)
        if "FOUND" in text:
            return ScanResult(ScanStatus.INFECTED, text[:240])
        return ScanResult(ScanStatus.FAILED, f"unexpected scanner response: {text[:200]}")
    except OSError as exc:
        logger.warning("malware scanner unavailable: %s", exc)
        return ScanResult(ScanStatus.FAILED, f"scanner unavailable: {exc}")


def scan_stored_object(storage: StorageBackend, key: str, max_bytes: int) -> ScanResult:
    settings = get_settings()
    if settings.MALWARE_SCANNER == "none":
        return ScanResult(ScanStatus.UNSCANNED, "scanner disabled (development mode)")
    try:
        meta = storage.head(key)
        if meta is None:
            return ScanResult(ScanStatus.FAILED, "object missing at scan time")
        if meta.size_bytes > max_bytes:
            return ScanResult(ScanStatus.FAILED, "object exceeds scan size limit")
        return scan_bytes(storage.read_bytes(key))
    except Exception as exc:  # never let a scanner failure crash the upload complete flow
        logger.warning("malware scan failed for %s: %s", key, exc)
        return ScanResult(ScanStatus.FAILED, "scan failed")


def build_storage_key(prefix: str, owner_id: uuid.UUID, *parts: str) -> str:
    safe_parts = [re.sub(r"[^A-Za-z0-9_\-]", "_", p) for p in parts]
    return "/".join([prefix, str(owner_id), *safe_parts])
