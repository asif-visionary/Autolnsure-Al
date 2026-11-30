"""Private document storage & magic-byte validation for vehicle and policy documents (PDF/JPEG/PNG/WebP)."""

import hashlib
import hmac
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from io import BytesIO
from pathlib import Path
from typing import Protocol
from urllib.parse import quote
from uuid import UUID

import httpx
from fastapi import status
from PIL import Image, UnidentifiedImageError

from app.core.config import Settings
from app.core.exceptions import AppError

ALLOWED_DOC_EXT_BY_MIME: dict[str, tuple[str, ...]] = {
    "application/pdf": (".pdf",),
    "image/jpeg": (".jpg", ".jpeg"),
    "image/png": (".png",),
    "image/webp": (".webp",),
}

CANONICAL_DOC_EXT: dict[str, str] = {
    "application/pdf": "pdf",
    "image/jpeg": "jpg",
    "image/png": "png",
    "image/webp": "webp",
}


@dataclass(frozen=True)
class DocumentUploadTarget:
    upload_url: str
    expires_at: datetime
    required_headers: dict[str, str]


@dataclass(frozen=True)
class DocumentDownloadTarget:
    download_url: str
    expires_at: datetime


class DocumentStorageBackend(Protocol):
    async def create_signed_upload(
        self,
        *,
        doc_id: UUID,
        customer_id: UUID,
        object_key: str,
        mime_type: str,
        max_bytes: int,
        ttl_seconds: int,
        resource_type: str = "vehicle",
    ) -> DocumentUploadTarget: ...

    async def read_object_bytes(self, *, object_key: str) -> bytes: ...

    async def promote_to_verified(self, *, object_key: str, data: bytes, mime_type: str) -> None: ...

    async def create_signed_download_url(
        self, *, customer_id: UUID, doc_id: UUID, object_key: str, ttl_seconds: int, resource_type: str = "vehicle"
    ) -> DocumentDownloadTarget: ...

    async def delete_object(self, *, object_key: str) -> None: ...


def sanitize_doc_filename(filename: str, mime_type: str) -> tuple[str, str]:
    clean = Path(filename.strip()).name
    if not clean or ".." in filename or "/" in filename or "\\" in filename:
        raise AppError("INVALID_FILENAME", "Invalid document filename.", status.HTTP_422_UNPROCESSABLE_ENTITY)

    allowed_exts = ALLOWED_DOC_EXT_BY_MIME.get(mime_type)
    if not allowed_exts:
        raise AppError(
            "UNSUPPORTED_DOCUMENT_TYPE",
            "Only PDF, JPEG, PNG, and WebP files are allowed. Executables and SVG files are rejected.",
            status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
        )
    ext = Path(clean).suffix.lower()
    if ext not in allowed_exts:
        raise AppError(
            "MIME_EXTENSION_MISMATCH",
            "Document filename extension does not match its declared MIME type.",
            status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
        )
    safe_display = "".join(ch if ch.isalnum() or ch in "._- " else "_" for ch in clean)[:200]
    return safe_display, CANONICAL_DOC_EXT[mime_type]


MAX_DOC_IMAGE_PIXELS = 25_000_000


def sanitize_header_filename(filename: str) -> str:
    clean = "".join(ch if ch.isalnum() or ch in "._- " else "_" for ch in filename).strip()
    return (clean or "document")[:200]


def validate_document_bytes(*, raw_bytes: bytes, declared_mime: str, max_bytes: int) -> str:
    """Validate signature, corrupt/encrypted PDF guards, image bounds, and return SHA-256."""
    if len(raw_bytes) == 0:
        raise AppError("EMPTY_DOCUMENT", "Uploaded document is empty.", status.HTTP_422_UNPROCESSABLE_ENTITY)
    if len(raw_bytes) > max_bytes:
        raise AppError(
            "DOCUMENT_TOO_LARGE",
            f"Document exceeds maximum allowed size of {max_bytes // (1024 * 1024)} MB.",
            status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
        )

    if declared_mime == "application/pdf":
        if not raw_bytes.lstrip().startswith(b"%PDF-"):
            raise AppError(
                "MIME_SPOOFING_DETECTED",
                "File signature does not match a valid PDF document.",
                status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            )
        if b"%%EOF" not in raw_bytes[-2048:]:
            raise AppError(
                "CORRUPT_DOCUMENT",
                "PDF document appears truncated or corrupted.",
                status.HTTP_422_UNPROCESSABLE_ENTITY,
            )
        if b"/Encrypt" in raw_bytes:
            raise AppError(
                "ENCRYPTED_PDF_REJECTED",
                "Password-protected or encrypted PDFs are not supported. Upload an unlocked PDF.",
                status.HTTP_422_UNPROCESSABLE_ENTITY,
            )
    elif declared_mime in ("image/jpeg", "image/png", "image/webp"):
        expected_magic = (
            raw_bytes.startswith(b"\xff\xd8\xff")
            if declared_mime == "image/jpeg"
            else (
                raw_bytes.startswith(b"\x89PNG\r\n\x1a\n")
                if declared_mime == "image/png"
                else (len(raw_bytes) >= 12 and raw_bytes[:4] == b"RIFF" and raw_bytes[8:12] == b"WEBP")
            )
        )
        if not expected_magic:
            raise AppError(
                "MIME_SPOOFING_DETECTED",
                "Uploaded image bytes do not match declared MIME type.",
                status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            )
        prev_max = Image.MAX_IMAGE_PIXELS
        Image.MAX_IMAGE_PIXELS = MAX_DOC_IMAGE_PIXELS
        try:
            with Image.open(BytesIO(raw_bytes)) as img:
                width, height = img.size
                if width <= 0 or height <= 0 or (width * height) > MAX_DOC_IMAGE_PIXELS:
                    raise AppError(
                        "IMAGE_TOO_LARGE",
                        "Document image dimensions exceed safe processing bounds.",
                        status.HTTP_422_UNPROCESSABLE_ENTITY,
                    )
                img.verify()
        except AppError:
            raise
        except (Image.DecompressionBombError, UnidentifiedImageError, OSError, SyntaxError, ValueError) as exc:
            raise AppError(
                "CORRUPT_DOCUMENT",
                "Image document is damaged or unreadable.",
                status.HTTP_422_UNPROCESSABLE_ENTITY,
            ) from exc
        finally:
            Image.MAX_IMAGE_PIXELS = prev_max
    else:
        raise AppError(
            "UNSUPPORTED_DOCUMENT_TYPE",
            "Unsupported document format.",
            status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
        )

    return hashlib.sha256(raw_bytes).hexdigest()


def _sign_hmac(secret: str, payload: str) -> str:
    return hmac.new(secret.encode("utf-8"), payload.encode("utf-8"), hashlib.sha256).hexdigest()


def verify_doc_hmac(secret: str, payload: str, sig: str) -> bool:
    return hmac.compare_digest(_sign_hmac(secret, payload), sig)


class UnavailableDocumentStorage:
    def _fail(self) -> None:
        raise AppError(
            "DOCUMENT_STORAGE_UNAVAILABLE",
            "Private document storage service is currently unavailable.",
            status.HTTP_503_SERVICE_UNAVAILABLE,
        )

    async def create_signed_upload(
        self,
        *,
        doc_id: UUID,
        customer_id: UUID,
        object_key: str,
        mime_type: str,
        max_bytes: int,
        ttl_seconds: int,
        resource_type: str = "vehicle",
    ) -> DocumentUploadTarget:
        self._fail()
        raise AssertionError("unreachable")

    async def read_object_bytes(self, *, object_key: str) -> bytes:
        self._fail()
        raise AssertionError("unreachable")

    async def promote_to_verified(self, *, object_key: str, data: bytes, mime_type: str) -> None:
        self._fail()

    async def create_signed_download_url(
        self, *, customer_id: UUID, doc_id: UUID, object_key: str, ttl_seconds: int, resource_type: str = "vehicle"
    ) -> DocumentDownloadTarget:
        self._fail()
        raise AssertionError("unreachable")

    async def delete_object(self, *, object_key: str) -> None:
        return None


class LocalDevDocumentStorage:
    """Private filesystem storage separating quarantine/ -> verified/ for Phase 3 dev & tests."""

    def __init__(self, settings: Settings, api_origin: str = "") -> None:
        self.root = Path(settings.document_local_storage_dir).resolve()
        self.quarantine_root = self.root / "quarantine"
        self.verified_root = self.root / "verified"
        self.quarantine_root.mkdir(parents=True, exist_ok=True)
        self.verified_root.mkdir(parents=True, exist_ok=True)
        self.secret = settings.document_signing_secret
        self.api_origin = api_origin.rstrip("/")

    def _safe_resolve(self, base: Path, key: str) -> Path:
        clean = key.lstrip("/").replace("\\", "/")
        if ".." in clean.split("/") or not clean:
            raise AppError("INVALID_STORAGE_PATH", "Invalid storage path.", status.HTTP_400_BAD_REQUEST)
        target = (base / clean).resolve()
        if not str(target).startswith(str(base.resolve())):
            raise AppError("INVALID_STORAGE_PATH", "Invalid storage path.", status.HTTP_400_BAD_REQUEST)
        return target

    async def create_signed_upload(
        self,
        *,
        doc_id: UUID,
        customer_id: UUID,
        object_key: str,
        mime_type: str,
        max_bytes: int,
        ttl_seconds: int,
        resource_type: str = "vehicle",
    ) -> DocumentUploadTarget:
        ttl = min(ttl_seconds, 300)
        expires_at = datetime.now(UTC) + timedelta(seconds=ttl)
        exp_ts = int(expires_at.timestamp())
        sig = _sign_hmac(self.secret, f"doc-up:{doc_id}:{customer_id}:{object_key}:{max_bytes}:{exp_ts}")
        prefix = (
            "/api/v1/customer/claims/documents/storage-upload"
            if resource_type == "claim"
            else (
                "/api/v1/customer/documents/storage-upload"
                if resource_type == "document"
                else "/api/v1/customer/vehicles/documents/storage-upload"
            )
        )
        path = f"{prefix}/{doc_id}?exp={exp_ts}&sig={sig}"
        url = f"{self.api_origin}{path}" if self.api_origin else path
        return DocumentUploadTarget(
            upload_url=url,
            expires_at=expires_at,
            required_headers={"Content-Type": mime_type},
        )

    def write_quarantine_bytes(self, *, object_key: str, data: bytes) -> None:
        target = self._safe_resolve(self.quarantine_root, object_key)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)

    async def read_object_bytes(self, *, object_key: str) -> bytes:
        q = self._safe_resolve(self.quarantine_root, object_key)
        if q.is_file():
            return q.read_bytes()
        v = self._safe_resolve(self.verified_root, object_key)
        if v.is_file():
            return v.read_bytes()
        raise AppError(
            "DOCUMENT_UPLOAD_NOT_FOUND",
            "Uploaded document was not found in private storage.",
            status.HTTP_404_NOT_FOUND,
        )

    async def promote_to_verified(self, *, object_key: str, data: bytes, mime_type: str) -> None:
        v = self._safe_resolve(self.verified_root, object_key)
        v.parent.mkdir(parents=True, exist_ok=True)
        v.write_bytes(data)
        q = self._safe_resolve(self.quarantine_root, object_key)
        if q.is_file():
            q.unlink(missing_ok=True)

    def read_verified_bytes(self, *, object_key: str) -> bytes:
        v = self._safe_resolve(self.verified_root, object_key)
        if not v.is_file():
            raise AppError("DOCUMENT_NOT_FOUND", "Document file missing from storage.", status.HTTP_404_NOT_FOUND)
        return v.read_bytes()

    async def create_signed_download_url(
        self, *, customer_id: UUID, doc_id: UUID, object_key: str, ttl_seconds: int, resource_type: str = "vehicle"
    ) -> DocumentDownloadTarget:
        ttl = max(30, min(ttl_seconds, 300))
        expires_at = datetime.now(UTC) + timedelta(seconds=ttl)
        exp_ts = int(expires_at.timestamp())
        sig = _sign_hmac(self.secret, f"doc-dl:{customer_id}:{doc_id}:{object_key}:{exp_ts}")
        base_route = (
            "/api/v1/customer/policies/documents/storage-file"
            if resource_type == "policy"
            else (
                "/api/v1/customer/claims/documents/storage-file"
                if resource_type == "claim"
                else (
                    "/api/v1/customer/documents/storage-file"
                    if resource_type == "document"
                    else "/api/v1/customer/vehicles/documents/storage-file"
                )
            )
        )
        path = (
            f"{base_route}"
            f"?uid={customer_id}&doc_id={doc_id}&key={quote(object_key)}&exp={exp_ts}&sig={sig}"
        )
        url = f"{self.api_origin}{path}" if self.api_origin else path
        return DocumentDownloadTarget(download_url=url, expires_at=expires_at)

    async def delete_object(self, *, object_key: str) -> None:
        for base in (self.quarantine_root, self.verified_root):
            t = self._safe_resolve(base, object_key)
            if t.is_file():
                t.unlink(missing_ok=True)


class SupabaseDocumentStorage:
    def __init__(self, settings: Settings) -> None:
        self.base_url = settings.supabase_url.rstrip("/")
        self.service_key = settings.supabase_service_role_key
        self.bucket = settings.document_storage_bucket

    def _headers(self) -> dict[str, str]:
        if not self.service_key:
            raise AppError(
                "DOCUMENT_STORAGE_NOT_CONFIGURED",
                "Supabase Storage service key is not configured.",
                status.HTTP_503_SERVICE_UNAVAILABLE,
            )
        return {"Authorization": f"Bearer {self.service_key}", "apikey": self.service_key}

    async def create_signed_upload(
        self,
        *,
        doc_id: UUID,
        customer_id: UUID,
        object_key: str,
        mime_type: str,
        max_bytes: int,
        ttl_seconds: int,
        resource_type: str = "vehicle",
    ) -> DocumentUploadTarget:
        url = f"{self.base_url}/storage/v1/object/upload/sign/{self.bucket}/{object_key}"
        try:
            async with httpx.AsyncClient(timeout=10.0) as client:
                resp = await client.post(url, headers=self._headers(), json={})
        except httpx.HTTPError as exc:
            raise AppError("DOCUMENT_STORAGE_UNAVAILABLE", "Storage unavailable.", status.HTTP_503_SERVICE_UNAVAILABLE) from exc
        if resp.status_code >= 400:
            raise AppError("DOCUMENT_STORAGE_UNAVAILABLE", "Could not initialize document upload.", status.HTTP_503_SERVICE_UNAVAILABLE)
        signed_path = str(resp.json().get("url", ""))
        full_url = signed_path if signed_path.startswith("http") else f"{self.base_url}/storage/v1{signed_path}"
        return DocumentUploadTarget(
            upload_url=full_url,
            expires_at=datetime.now(UTC) + timedelta(seconds=min(ttl_seconds, 300)),
            required_headers={"Content-Type": mime_type},
        )

    async def read_object_bytes(self, *, object_key: str) -> bytes:
        url = f"{self.base_url}/storage/v1/object/{self.bucket}/{object_key}"
        try:
            async with httpx.AsyncClient(timeout=10.0) as client:
                resp = await client.get(url, headers=self._headers())
        except httpx.HTTPError as exc:
            raise AppError("DOCUMENT_STORAGE_UNAVAILABLE", "Storage unavailable.", status.HTTP_503_SERVICE_UNAVAILABLE) from exc
        if resp.status_code == 404:
            raise AppError("DOCUMENT_NOT_FOUND", "Uploaded document not found.", status.HTTP_404_NOT_FOUND)
        if resp.status_code >= 400:
            raise AppError("DOCUMENT_STORAGE_UNAVAILABLE", "Could not read document.", status.HTTP_503_SERVICE_UNAVAILABLE)
        return resp.content

    async def promote_to_verified(self, *, object_key: str, data: bytes, mime_type: str) -> None:
        # Supabase private bucket isolation relies on verified DB row + short-lived signed read URL
        return None

    async def create_signed_download_url(
        self, *, customer_id: UUID, doc_id: UUID, object_key: str, ttl_seconds: int, resource_type: str = "vehicle"
    ) -> DocumentDownloadTarget:
        ttl = max(30, min(ttl_seconds, 300))
        url = f"{self.base_url}/storage/v1/object/sign/{self.bucket}/{object_key}"
        try:
            async with httpx.AsyncClient(timeout=10.0) as client:
                resp = await client.post(url, headers=self._headers(), json={"expiresIn": ttl})
        except httpx.HTTPError as exc:
            raise AppError("DOCUMENT_STORAGE_UNAVAILABLE", "Could not issue signed URL.", status.HTTP_503_SERVICE_UNAVAILABLE) from exc
        if resp.status_code >= 400:
            raise AppError("DOCUMENT_STORAGE_UNAVAILABLE", "Could not issue signed URL.", status.HTTP_503_SERVICE_UNAVAILABLE)
        data = resp.json()
        signed_path = str(data.get("signedURL") or data.get("url") or "")
        full_url = signed_path if signed_path.startswith("http") else f"{self.base_url}/storage/v1{signed_path}"
        return DocumentDownloadTarget(download_url=full_url, expires_at=datetime.now(UTC) + timedelta(seconds=ttl))

    async def delete_object(self, *, object_key: str) -> None:
        url = f"{self.base_url}/storage/v1/object/{self.bucket}"
        try:
            async with httpx.AsyncClient(timeout=10.0) as client:
                await client.request("DELETE", url, headers=self._headers(), json={"prefixes": [object_key]})
        except httpx.HTTPError:
            return None


def get_document_storage(settings: Settings, api_origin: str = "") -> DocumentStorageBackend:
    if settings.document_storage_backend == "unavailable":
        return UnavailableDocumentStorage()
    if settings.document_storage_backend == "supabase_storage":
        return SupabaseDocumentStorage(settings)
    return LocalDevDocumentStorage(settings, api_origin=api_origin)
