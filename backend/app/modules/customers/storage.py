"""Private object storage adapter for customer profile avatars (Supabase Storage / Local Dev)."""

import hashlib
import hmac
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Protocol
from urllib.parse import quote
from uuid import UUID

import httpx
from fastapi import status

from app.core.config import Settings
from app.core.exceptions import AppError


@dataclass(frozen=True)
class SignedUploadTarget:
    upload_url: str
    expires_at: datetime
    required_headers: dict[str, str]


@dataclass(frozen=True)
class SignedReadTarget:
    url: str
    expires_at: datetime


class AvatarStorageBackend(Protocol):
    async def create_signed_upload(
        self,
        *,
        upload_id: UUID,
        customer_id: UUID,
        object_key: str,
        mime_type: str,
        max_bytes: int,
        ttl_seconds: int,
    ) -> SignedUploadTarget: ...

    async def read_quarantined_or_object(self, *, object_key: str) -> bytes: ...

    async def store_verified_object(self, *, object_key: str, data: bytes, mime_type: str) -> None: ...

    async def create_signed_read_url(
        self, *, customer_id: UUID, object_key: str, ttl_seconds: int
    ) -> SignedReadTarget: ...

    async def delete_object(self, *, object_key: str) -> None: ...


def _sign_hmac(secret: str, payload: str) -> str:
    return hmac.new(secret.encode("utf-8"), payload.encode("utf-8"), hashlib.sha256).hexdigest()


def verify_hmac(secret: str, payload: str, signature: str) -> bool:
    expected = _sign_hmac(secret, payload)
    return hmac.compare_digest(expected, signature)


class UnavailableAvatarStorage:
    """Fail-closed storage adapter when object storage is disabled or experiencing an outage."""

    def _raise_unavailable(self) -> None:
        raise AppError(
            code="STORAGE_UNAVAILABLE",
            message="Profile picture storage service is currently unavailable. Please try again later.",
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
        )

    async def create_signed_upload(
        self,
        *,
        upload_id: UUID,
        customer_id: UUID,
        object_key: str,
        mime_type: str,
        max_bytes: int,
        ttl_seconds: int,
    ) -> SignedUploadTarget:
        self._raise_unavailable()
        raise AssertionError("unreachable")

    async def read_quarantined_or_object(self, *, object_key: str) -> bytes:
        self._raise_unavailable()
        raise AssertionError("unreachable")

    async def store_verified_object(self, *, object_key: str, data: bytes, mime_type: str) -> None:
        self._raise_unavailable()

    async def create_signed_read_url(
        self, *, customer_id: UUID, object_key: str, ttl_seconds: int
    ) -> SignedReadTarget:
        self._raise_unavailable()
        raise AssertionError("unreachable")

    async def delete_object(self, *, object_key: str) -> None:
        return None


class LocalDevAvatarStorage:
    """Private filesystem-backed storage for local/test runs with quarantine->verified separation."""

    def __init__(self, settings: Settings, api_origin: str = "") -> None:
        self.root = Path(settings.avatar_local_storage_dir).resolve()
        self.quarantine_root = self.root / "quarantine"
        self.verified_root = self.root / "verified"
        self.quarantine_root.mkdir(parents=True, exist_ok=True)
        self.verified_root.mkdir(parents=True, exist_ok=True)
        self.secret = settings.avatar_signing_secret
        self.api_origin = api_origin.rstrip("/")

    def _safe_resolve(self, base: Path, object_key: str) -> Path:
        clean_key = object_key.lstrip("/").replace("\\", "/")
        if ".." in clean_key.split("/") or not clean_key:
            raise AppError("INVALID_STORAGE_PATH", "Invalid storage path.", status.HTTP_400_BAD_REQUEST)
        target = (base / clean_key).resolve()
        if not str(target).startswith(str(base.resolve())):
            raise AppError("INVALID_STORAGE_PATH", "Invalid storage path.", status.HTTP_400_BAD_REQUEST)
        return target

    async def create_signed_upload(
        self,
        *,
        upload_id: UUID,
        customer_id: UUID,
        object_key: str,
        mime_type: str,
        max_bytes: int,
        ttl_seconds: int,
    ) -> SignedUploadTarget:
        expires_at = datetime.now(UTC) + timedelta(seconds=min(ttl_seconds, 300))
        exp_ts = int(expires_at.timestamp())
        payload = f"upload:{upload_id}:{customer_id}:{object_key}:{max_bytes}:{exp_ts}"
        sig = _sign_hmac(self.secret, payload)
        path = f"/api/v1/customer/profile/avatar/storage-upload/{upload_id}?exp={exp_ts}&sig={sig}"
        url = f"{self.api_origin}{path}" if self.api_origin else path
        return SignedUploadTarget(
            upload_url=url,
            expires_at=expires_at,
            required_headers={"Content-Type": mime_type},
        )

    def write_quarantine_bytes(self, *, object_key: str, data: bytes) -> None:
        target = self._safe_resolve(self.quarantine_root, object_key)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)

    async def read_quarantined_or_object(self, *, object_key: str) -> bytes:
        q_target = self._safe_resolve(self.quarantine_root, object_key)
        if q_target.is_file():
            return q_target.read_bytes()
        v_target = self._safe_resolve(self.verified_root, object_key)
        if v_target.is_file():
            return v_target.read_bytes()
        raise AppError(
            code="AVATAR_UPLOAD_NOT_FOUND",
            message="Uploaded image file was not found in storage. Please upload again.",
            status_code=status.HTTP_404_NOT_FOUND,
        )

    def read_verified_bytes(self, *, object_key: str) -> bytes:
        v_target = self._safe_resolve(self.verified_root, object_key)
        if not v_target.is_file():
            raise AppError("AVATAR_NOT_FOUND", "Avatar not found.", status.HTTP_404_NOT_FOUND)
        return v_target.read_bytes()

    async def store_verified_object(self, *, object_key: str, data: bytes, mime_type: str) -> None:
        v_target = self._safe_resolve(self.verified_root, object_key)
        v_target.parent.mkdir(parents=True, exist_ok=True)
        v_target.write_bytes(data)
        q_target = self._safe_resolve(self.quarantine_root, object_key)
        if q_target.is_file():
            q_target.unlink(missing_ok=True)

    async def create_signed_read_url(
        self, *, customer_id: UUID, object_key: str, ttl_seconds: int
    ) -> SignedReadTarget:
        ttl = max(30, min(ttl_seconds, 300))
        expires_at = datetime.now(UTC) + timedelta(seconds=ttl)
        exp_ts = int(expires_at.timestamp())
        payload = f"read:{customer_id}:{object_key}:{exp_ts}"
        sig = _sign_hmac(self.secret, payload)
        path = (
            f"/api/v1/customer/profile/avatar/storage-file"
            f"?uid={customer_id}&key={quote(object_key)}&exp={exp_ts}&sig={sig}"
        )
        url = f"{self.api_origin}{path}" if self.api_origin else path
        return SignedReadTarget(url=url, expires_at=expires_at)

    async def delete_object(self, *, object_key: str) -> None:
        for base in (self.quarantine_root, self.verified_root):
            target = self._safe_resolve(base, object_key)
            if target.is_file():
                target.unlink(missing_ok=True)


class SupabaseAvatarStorage:
    """Private Supabase Storage REST API adapter (zero service-role key exposure to browser)."""

    def __init__(self, settings: Settings) -> None:
        self.base_url = settings.supabase_url.rstrip("/")
        self.service_key = settings.supabase_service_role_key
        self.bucket = settings.avatar_storage_bucket

    def _headers(self) -> dict[str, str]:
        if not self.service_key:
            raise AppError(
                code="STORAGE_NOT_CONFIGURED",
                message="Supabase Storage service key is not configured.",
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            )
        return {
            "Authorization": f"Bearer {self.service_key}",
            "apikey": self.service_key,
        }

    async def create_signed_upload(
        self,
        *,
        upload_id: UUID,
        customer_id: UUID,
        object_key: str,
        mime_type: str,
        max_bytes: int,
        ttl_seconds: int,
    ) -> SignedUploadTarget:
        url = f"{self.base_url}/storage/v1/object/upload/sign/{self.bucket}/{object_key}"
        try:
            async with httpx.AsyncClient(timeout=10.0) as client:
                resp = await client.post(url, headers=self._headers(), json={})
        except httpx.HTTPError as exc:
            raise AppError(
                "STORAGE_UNAVAILABLE",
                "Could not reach private avatar storage.",
                status.HTTP_503_SERVICE_UNAVAILABLE,
            ) from exc
        if resp.status_code >= 400:
            raise AppError(
                "STORAGE_UNAVAILABLE",
                "Could not initialize avatar upload.",
                status.HTTP_503_SERVICE_UNAVAILABLE,
            )
        data = resp.json()
        signed_path = str(data.get("url", ""))
        full_url = signed_path if signed_path.startswith("http") else f"{self.base_url}/storage/v1{signed_path}"
        return SignedUploadTarget(
            upload_url=full_url,
            expires_at=datetime.now(UTC) + timedelta(seconds=min(ttl_seconds, 300)),
            required_headers={"Content-Type": mime_type},
        )

    async def read_quarantined_or_object(self, *, object_key: str) -> bytes:
        url = f"{self.base_url}/storage/v1/object/{self.bucket}/{object_key}"
        try:
            async with httpx.AsyncClient(timeout=10.0) as client:
                resp = await client.get(url, headers=self._headers())
        except httpx.HTTPError as exc:
            raise AppError(
                "STORAGE_UNAVAILABLE",
                "Could not verify uploaded avatar.",
                status.HTTP_503_SERVICE_UNAVAILABLE,
            ) from exc
        if resp.status_code == 404:
            raise AppError("AVATAR_UPLOAD_NOT_FOUND", "Uploaded image not found.", status.HTTP_404_NOT_FOUND)
        if resp.status_code >= 400:
            raise AppError("STORAGE_UNAVAILABLE", "Storage error while verifying avatar.", status.HTTP_503_SERVICE_UNAVAILABLE)
        return resp.content

    async def store_verified_object(self, *, object_key: str, data: bytes, mime_type: str) -> None:
        url = f"{self.base_url}/storage/v1/object/{self.bucket}/{object_key}"
        headers = {**self._headers(), "Content-Type": mime_type, "x-upsert": "true"}
        try:
            async with httpx.AsyncClient(timeout=10.0) as client:
                resp = await client.post(url, headers=headers, content=data)
        except httpx.HTTPError as exc:
            raise AppError("STORAGE_UNAVAILABLE", "Failed to save sanitized avatar.", status.HTTP_503_SERVICE_UNAVAILABLE) from exc
        if resp.status_code >= 400:
            raise AppError("STORAGE_UNAVAILABLE", "Failed to save sanitized avatar.", status.HTTP_503_SERVICE_UNAVAILABLE)

    async def create_signed_read_url(
        self, *, customer_id: UUID, object_key: str, ttl_seconds: int
    ) -> SignedReadTarget:
        ttl = max(30, min(ttl_seconds, 300))
        url = f"{self.base_url}/storage/v1/object/sign/{self.bucket}/{object_key}"
        try:
            async with httpx.AsyncClient(timeout=10.0) as client:
                resp = await client.post(url, headers=self._headers(), json={"expiresIn": ttl})
        except httpx.HTTPError as exc:
            raise AppError("STORAGE_UNAVAILABLE", "Could not generate avatar download URL.", status.HTTP_503_SERVICE_UNAVAILABLE) from exc
        if resp.status_code >= 400:
            raise AppError("STORAGE_UNAVAILABLE", "Could not generate avatar download URL.", status.HTTP_503_SERVICE_UNAVAILABLE)
        data = resp.json()
        signed_path = str(data.get("signedURL") or data.get("url") or "")
        full_url = signed_path if signed_path.startswith("http") else f"{self.base_url}/storage/v1{signed_path}"
        return SignedReadTarget(url=full_url, expires_at=datetime.now(UTC) + timedelta(seconds=ttl))

    async def delete_object(self, *, object_key: str) -> None:
        url = f"{self.base_url}/storage/v1/object/{self.bucket}"
        try:
            async with httpx.AsyncClient(timeout=10.0) as client:
                await client.request("DELETE", url, headers=self._headers(), json={"prefixes": [object_key]})
        except httpx.HTTPError:
            return None


def get_avatar_storage(settings: Settings, api_origin: str = "") -> AvatarStorageBackend:
    if settings.avatar_storage_backend == "unavailable":
        return UnavailableAvatarStorage()
    if settings.avatar_storage_backend == "supabase_storage":
        return SupabaseAvatarStorage(settings)
    return LocalDevAvatarStorage(settings, api_origin=api_origin)
