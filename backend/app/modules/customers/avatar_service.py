"""Profile Avatar validation, EXIF-stripping re-encoding, and upload lifecycle service."""

from datetime import UTC, datetime
from io import BytesIO
from pathlib import Path
from uuid import UUID, uuid4

from fastapi import status
from PIL import Image, ImageOps, UnidentifiedImageError
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings, get_settings
from app.core.exceptions import AppError
from app.core.logging import get_logger
from app.core.security import CurrentPrincipal
from app.modules.customers.schemas import (
    AvatarUploadUrlRequest,
    AvatarUploadUrlResponse,
    CustomerProfileResponse,
)
from app.modules.customers.storage import (
    AvatarStorageBackend,
    LocalDevAvatarStorage,
    get_avatar_storage,
    verify_hmac,
)
from app.modules.dashboard.models import AvatarUploadSession, CustomerActivityEvent
from app.modules.identity.models import CustomerProfile
from app.modules.identity.repository import IdentityRepository

logger = get_logger(__name__)
# Fixed module-level pixel ceiling avoids race-prone mutation of global Pillow state
Image.MAX_IMAGE_PIXELS = 4096 * 4096

ALLOWED_AVATAR_MIME_BY_EXT: dict[str, str] = {
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".png": "image/png",
    ".webp": "image/webp",
}

EXPECTED_PIL_FORMAT_BY_MIME: dict[str, str] = {
    "image/jpeg": "JPEG",
    "image/png": "PNG",
    "image/webp": "WEBP",
}

CANONICAL_EXT_BY_MIME: dict[str, str] = {
    "image/jpeg": "jpg",
    "image/png": "png",
    "image/webp": "webp",
}


def sanitize_extension(filename: str, declared_mime: str) -> str:
    """Validate filename extension against allowed image MIME without trusting filename contents."""
    cleaned_name = Path(filename.strip()).name
    if not cleaned_name or ".." in filename or "/" in filename or "\\" in filename:
        raise AppError("INVALID_FILENAME", "Invalid image filename.", status.HTTP_422_UNPROCESSABLE_ENTITY)

    ext = Path(cleaned_name).suffix.lower()
    if ext not in ALLOWED_AVATAR_MIME_BY_EXT:
        raise AppError(
            code="UNSUPPORTED_AVATAR_FORMAT",
            message="Only JPEG, PNG, and WebP images are permitted. SVG and other formats are rejected.",
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
        )
    if ALLOWED_AVATAR_MIME_BY_EXT[ext] != declared_mime:
        raise AppError(
            code="MIME_EXTENSION_MISMATCH",
            message="File extension does not match declared image content type.",
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
        )
    return CANONICAL_EXT_BY_MIME[declared_mime]


def _check_magic_bytes(raw: bytes, declared_mime: str) -> None:
    if declared_mime == "image/jpeg":
        valid = raw.startswith(b"\xff\xd8\xff")
    elif declared_mime == "image/png":
        valid = raw.startswith(b"\x89PNG\r\n\x1a\n")
    elif declared_mime == "image/webp":
        valid = len(raw) >= 12 and raw[:4] == b"RIFF" and raw[8:12] == b"WEBP"
    else:
        valid = False

    if not valid:
        raise AppError(
            code="MIME_SPOOFING_DETECTED",
            message="Uploaded file signature does not match a valid JPEG, PNG, or WebP image.",
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
        )


def validate_and_sanitize_avatar_bytes(
    *,
    raw_bytes: bytes,
    declared_mime: str,
    max_bytes: int,
    min_dim: int,
    max_dim: int,
) -> tuple[bytes, int, int]:
    """Strictly verify magic bytes, decode image, enforce dimensions, and strip EXIF metadata."""
    if len(raw_bytes) == 0:
        raise AppError("EMPTY_IMAGE", "Uploaded image file is empty.", status.HTTP_422_UNPROCESSABLE_ENTITY)
    if len(raw_bytes) > max_bytes:
        raise AppError(
            code="AVATAR_TOO_LARGE",
            message=f"Profile picture exceeds the {max_bytes // (1024 * 1024)} MB maximum size.",
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
        )

    _check_magic_bytes(raw_bytes, declared_mime)
    expected_pil_format = EXPECTED_PIL_FORMAT_BY_MIME.get(declared_mime)
    if not expected_pil_format:
        raise AppError(
            "UNSUPPORTED_AVATAR_FORMAT",
            "Unsupported image content type.",
            status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
        )

    try:
        with Image.open(BytesIO(raw_bytes)) as probe:
            if probe.format != expected_pil_format:
                raise AppError(
                    "MIME_SPOOFING_DETECTED",
                    "Image content does not match declared image format.",
                    status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
                )
            probe.verify()

        with Image.open(BytesIO(raw_bytes)) as img:
            width, height = img.size
            if width < min_dim or height < min_dim:
                raise AppError(
                    code="IMAGE_TOO_SMALL",
                    message=f"Image must be at least {min_dim}x{min_dim} pixels.",
                    status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                )
            if width > max_dim or height > max_dim or (width * height) > (max_dim * max_dim):
                raise AppError(
                    code="IMAGE_DIMENSIONS_EXCEEDED",
                    message=f"Image dimensions must not exceed {max_dim}x{max_dim} pixels.",
                    status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                )
            img.load()
            if img.format != expected_pil_format:
                raise AppError(
                    "MIME_SPOOFING_DETECTED",
                    "Image content does not match declared image format.",
                    status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
                )

            cleaned = ImageOps.exif_transpose(img)
            out = BytesIO()
            if expected_pil_format == "JPEG":
                if cleaned.mode not in ("RGB", "L"):
                    cleaned = cleaned.convert("RGB")
                cleaned.save(out, format="JPEG", quality=90, optimize=True)
            elif expected_pil_format == "PNG":
                if cleaned.mode not in ("RGB", "RGBA", "L", "LA", "P"):
                    cleaned = cleaned.convert("RGBA")
                cleaned.save(out, format="PNG", optimize=True)
            else:
                if cleaned.mode not in ("RGB", "RGBA"):
                    cleaned = cleaned.convert("RGBA" if "A" in cleaned.getbands() else "RGB")
                cleaned.save(out, format="WEBP", quality=90, method=4)

            sanitized = out.getvalue()
            return sanitized, width, height
    except AppError:
        raise
    except (UnidentifiedImageError, Image.DecompressionBombError, OSError, SyntaxError, ValueError) as exc:
        raise AppError(
            code="CORRUPT_IMAGE",
            message="The uploaded file could not be decoded as a valid image.",
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
        ) from exc


class AvatarService:
    def __init__(self, db: AsyncSession, settings: Settings | None = None, api_origin: str = "") -> None:
        self.db = db
        self.settings = settings or get_settings()
        self.repo = IdentityRepository(db)
        self.storage: AvatarStorageBackend = get_avatar_storage(self.settings, api_origin=api_origin)

    async def create_upload_url(
        self,
        principal: CurrentPrincipal,
        payload: AvatarUploadUrlRequest,
        ip_hash: str | None = None,
    ) -> AvatarUploadUrlResponse:
        if payload.file_size_bytes > self.settings.avatar_max_bytes:
            raise AppError(
                code="AVATAR_TOO_LARGE",
                message=f"Maximum allowed profile picture size is {self.settings.avatar_max_bytes // (1024 * 1024)} MB.",
                status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            )

        ext = sanitize_extension(payload.filename, payload.mime_type)
        now = datetime.now(UTC)

        # Clean up expired pending sessions & orphaned storage objects cleanly
        expired_keys = list(
            (
                await self.db.execute(
                    select(AvatarUploadSession.object_key).where(
                        AvatarUploadSession.customer_id == principal.user_id,
                        AvatarUploadSession.status == "upload_pending",
                        AvatarUploadSession.expires_at <= now,
                    )
                )
            )
            .scalars()
            .all()
        )
        if expired_keys:
            await self.db.execute(
                update(AvatarUploadSession)
                .where(
                    AvatarUploadSession.customer_id == principal.user_id,
                    AvatarUploadSession.status == "upload_pending",
                    AvatarUploadSession.expires_at <= now,
                )
                .values(status="expired")
            )
            for expired_key in expired_keys:
                try:
                    await self.storage.delete_object(object_key=expired_key)
                except Exception:  # noqa: BLE001
                    logger.warning("avatar_orphan_cleanup_failed", user_id=str(principal.user_id))

        upload_id = uuid4()
        # Private key scoped strictly under authenticated user ID prefix
        object_key = f"{principal.user_id}/{uuid4().hex}.{ext}"

        signed = await self.storage.create_signed_upload(
            upload_id=upload_id,
            customer_id=principal.user_id,
            object_key=object_key,
            mime_type=payload.mime_type,
            max_bytes=self.settings.avatar_max_bytes,
            ttl_seconds=self.settings.avatar_upload_url_ttl_seconds,
        )

        session_row = AvatarUploadSession(
            id=upload_id,
            customer_id=principal.user_id,
            object_key=object_key,
            declared_mime_type=payload.mime_type,
            expected_size_bytes=payload.file_size_bytes,
            status="upload_pending",
            expires_at=signed.expires_at,
        )
        self.db.add(session_row)
        await self.repo.add_audit_event(
            user_id=principal.user_id,
            event_type="customer.avatar_upload_initiated",
            outcome="success",
            ip_hash=ip_hash,
            safe_metadata={"mime_type": payload.mime_type, "size_bytes": payload.file_size_bytes},
        )
        await self.db.commit()

        return AvatarUploadUrlResponse(
            upload_id=upload_id,
            upload_url=signed.upload_url,
            expires_at=signed.expires_at,
            max_size_bytes=self.settings.avatar_max_bytes,
            required_headers=signed.required_headers,
        )

    async def handle_local_upload(
        self,
        *,
        upload_id: UUID,
        exp: int,
        sig: str,
        content_type: str,
        raw_bytes: bytes,
    ) -> None:
        if not isinstance(self.storage, LocalDevAvatarStorage):
            raise AppError("UNSUPPORTED_STORAGE_MODE", "Direct upload proxy is disabled.", status.HTTP_404_NOT_FOUND)

        if int(datetime.now(UTC).timestamp()) > exp:
            raise AppError("UPLOAD_URL_EXPIRED", "Upload URL has expired. Please try again.", status.HTTP_410_GONE)

        row = (
            await self.db.execute(select(AvatarUploadSession).where(AvatarUploadSession.id == upload_id))
        ).scalar_one_or_none()
        if row is None:
            raise AppError("UPLOAD_SESSION_NOT_FOUND", "Upload session not found.", status.HTTP_404_NOT_FOUND)

        payload = f"upload:{row.id}:{row.customer_id}:{row.object_key}:{self.settings.avatar_max_bytes}:{exp}"
        if not verify_hmac(self.settings.avatar_signing_secret, payload, sig):
            raise AppError("INVALID_UPLOAD_SIGNATURE", "Invalid upload signature.", status.HTTP_403_FORBIDDEN)
        if row.status != "upload_pending":
            raise AppError("UPLOAD_SESSION_CONSUMED", "Upload session is no longer active.", status.HTTP_409_CONFLICT)
        if len(raw_bytes) == 0 or len(raw_bytes) > self.settings.avatar_max_bytes:
            raise AppError("AVATAR_TOO_LARGE", "Image exceeds maximum allowed size.", status.HTTP_413_REQUEST_ENTITY_TOO_LARGE)
        if content_type and content_type.split(";")[0].strip().lower() != row.declared_mime_type:
            raise AppError("MIME_MISMATCH", "Content-Type header does not match upload session.", status.HTTP_415_UNSUPPORTED_MEDIA_TYPE)

        self.storage.write_quarantine_bytes(object_key=row.object_key, data=raw_bytes)

    async def complete_upload(
        self,
        principal: CurrentPrincipal,
        upload_id: UUID,
        ip_hash: str | None = None,
    ) -> tuple[CustomerProfile, str | None, datetime | None]:
        profile = await self.repo.get_profile(principal.user_id)
        if profile is None:
            raise AppError("PROFILE_NOT_FOUND", "Customer profile not found.", status.HTTP_404_NOT_FOUND)

        row = (
            await self.db.execute(
                select(AvatarUploadSession).where(
                    AvatarUploadSession.id == upload_id,
                    AvatarUploadSession.customer_id == principal.user_id,
                )
            )
        ).scalar_one_or_none()
        if row is None:
            raise AppError("UPLOAD_SESSION_NOT_FOUND", "Avatar upload session not found.", status.HTTP_404_NOT_FOUND)

        now = datetime.now(UTC)
        exp = row.expires_at.replace(tzinfo=UTC) if row.expires_at.tzinfo is None else row.expires_at
        if row.status != "upload_pending":
            raise AppError("UPLOAD_SESSION_CONSUMED", "Upload session has already been finalized or cancelled.", status.HTTP_409_CONFLICT)
        if now > exp:
            row.status = "expired"
            await self.db.commit()
            raise AppError("UPLOAD_URL_EXPIRED", "Upload URL expired before completion.", status.HTTP_410_GONE)

        try:
            raw_bytes = await self.storage.read_quarantined_or_object(object_key=row.object_key)
            sanitized_bytes, width, height = validate_and_sanitize_avatar_bytes(
                raw_bytes=raw_bytes,
                declared_mime=row.declared_mime_type,
                max_bytes=self.settings.avatar_max_bytes,
                min_dim=self.settings.avatar_min_dimension,
                max_dim=self.settings.avatar_max_dimension,
            )
            await self.storage.store_verified_object(
                object_key=row.object_key,
                data=sanitized_bytes,
                mime_type=row.declared_mime_type,
            )
        except AppError:
            row.status = "failed"
            await self.storage.delete_object(object_key=row.object_key)
            await self.repo.add_audit_event(
                user_id=principal.user_id,
                event_type="customer.avatar_upload_rejected",
                outcome="blocked",
                ip_hash=ip_hash,
                safe_metadata={"mime_type": row.declared_mime_type},
            )
            await self.db.commit()
            raise

        # Atomic claim prevents concurrent /complete race conditions for the same upload_id
        claim_res = await self.db.execute(
            update(AvatarUploadSession)
            .where(
                AvatarUploadSession.id == upload_id,
                AvatarUploadSession.customer_id == principal.user_id,
                AvatarUploadSession.status == "upload_pending",
            )
            .values(status="verified", completed_at=now)
        )
        if (getattr(claim_res, "rowcount", 0) or 0) != 1:
            raise AppError(
                "UPLOAD_SESSION_CONSUMED",
                "Upload session has already been finalized or cancelled.",
                status.HTTP_409_CONFLICT,
            )

        previous_key = profile.avatar_path
        profile.avatar_path = row.object_key
        profile.avatar_mime_type = row.declared_mime_type
        profile.avatar_size_bytes = len(sanitized_bytes)
        profile.avatar_updated_at = now

        # Mark previous verified session replaced
        if previous_key and previous_key != row.object_key:
            await self.db.execute(
                update(AvatarUploadSession)
                .where(
                    AvatarUploadSession.customer_id == principal.user_id,
                    AvatarUploadSession.object_key == previous_key,
                    AvatarUploadSession.status == "verified",
                )
                .values(status="replaced")
            )

        self.db.add(
            CustomerActivityEvent(
                customer_id=principal.user_id,
                event_type="avatar_updated",
                description="Updated profile picture.",
                related_resource_type="profile",
                related_resource_id=principal.user_id,
                occurred_at=now,
            )
        )
        await self.repo.add_audit_event(
            user_id=principal.user_id,
            event_type="customer.avatar_updated",
            outcome="success",
            ip_hash=ip_hash,
            safe_metadata={"width": width, "height": height, "size_bytes": len(sanitized_bytes)},
        )
        await self.db.commit()
        await self.db.refresh(profile)

        # Clean up previous storage object after DB commit; never fail request if cleanup fails.
        if previous_key and previous_key != row.object_key:
            try:
                await self.storage.delete_object(object_key=previous_key)
            except Exception as exc:  # noqa: BLE001
                logger.warning("avatar_previous_cleanup_failed", user_id=str(principal.user_id), reason=type(exc).__name__)

        signed_read = await self.resolve_avatar_url(profile)
        return profile, signed_read[0], signed_read[1]

    async def delete_avatar(
        self,
        principal: CurrentPrincipal,
        ip_hash: str | None = None,
    ) -> CustomerProfile:
        profile = await self.repo.get_profile(principal.user_id)
        if profile is None:
            raise AppError("PROFILE_NOT_FOUND", "Customer profile not found.", status.HTTP_404_NOT_FOUND)

        old_key = profile.avatar_path
        now = datetime.now(UTC)

        profile.avatar_path = None
        profile.avatar_mime_type = None
        profile.avatar_size_bytes = None
        profile.avatar_updated_at = None

        if old_key:
            await self.db.execute(
                update(AvatarUploadSession)
                .where(
                    AvatarUploadSession.customer_id == principal.user_id,
                    AvatarUploadSession.object_key == old_key,
                    AvatarUploadSession.status == "verified",
                )
                .values(status="removed")
            )
            self.db.add(
                CustomerActivityEvent(
                    customer_id=principal.user_id,
                    event_type="avatar_removed",
                    description="Removed profile picture.",
                    related_resource_type="profile",
                    related_resource_id=principal.user_id,
                    occurred_at=now,
                )
            )
            await self.repo.add_audit_event(
                user_id=principal.user_id,
                event_type="customer.avatar_removed",
                outcome="success",
                ip_hash=ip_hash,
            )

        await self.db.commit()
        await self.db.refresh(profile)

        if old_key:
            try:
                await self.storage.delete_object(object_key=old_key)
            except Exception as exc:  # noqa: BLE001
                logger.warning("avatar_delete_cleanup_failed", user_id=str(principal.user_id), reason=type(exc).__name__)

        return profile

    async def resolve_avatar_url(
        self, profile: CustomerProfile
    ) -> tuple[str | None, datetime | None]:
        if not profile.avatar_path:
            return None, None
        # Ensure path prefix strictly belongs to profile.id before issuing signed URL
        expected_prefix = f"{profile.id}/"
        if not profile.avatar_path.startswith(expected_prefix):
            return None, None
        try:
            signed = await self.storage.create_signed_read_url(
                customer_id=profile.id,
                object_key=profile.avatar_path,
                ttl_seconds=self.settings.avatar_signed_url_ttl_seconds,
            )
            return signed.url, signed.expires_at
        except AppError:
            return None, None


def get_completed_avatar_profile_response(
    profile: CustomerProfile,
    principal: CurrentPrincipal,
    avatar_url: str | None,
    avatar_expires_at: datetime | None,
) -> CustomerProfileResponse:
    from app.modules.customers.service import CustomerService

    return CustomerService._to_profile_response(
        profile,
        principal,
        avatar_url=avatar_url,
        avatar_expires_at=avatar_expires_at,
    )
