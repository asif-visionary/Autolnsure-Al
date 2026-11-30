"""Customer Profile, Avatar Storage, Onboarding, Consents, and Security Settings Routes (/api/v1/customer/*)."""

from datetime import UTC, datetime
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.database import get_db
from app.core.exceptions import AppError
from app.core.logging import hash_ip
from app.core.rate_limit import rate_limiter
from app.core.security import CurrentPrincipal, require_roles
from app.modules.customers.avatar_service import (
    AvatarService,
    get_completed_avatar_profile_response,
)
from app.modules.customers.schemas import (
    AvatarCompleteRequest,
    AvatarUploadUrlRequest,
    AvatarUploadUrlResponse,
    ConsentItemInput,
    ConsentRecordResponse,
    CustomerProfileResponse,
    CustomerProfileUpdateRequest,
    OnboardingCompleteRequest,
    OnboardingStatusResponse,
    OnboardingStepRequest,
    SecuritySettingsResponse,
)
from app.modules.customers.service import CustomerService
from app.modules.customers.storage import LocalDevAvatarStorage, verify_hmac
from app.modules.identity.repository import IdentityRepository
from app.modules.identity.schemas import AuthAuditEventResponse, SecurityActivityResponse

router = APIRouter(prefix="/customer", tags=["Customer Profile & Onboarding"])


def _api_origin(request: Request) -> str:
    return str(request.base_url).rstrip("/")


@router.get("/profile", response_model=CustomerProfileResponse)
async def get_customer_profile(
    request: Request,
    principal: CurrentPrincipal = Depends(require_roles("customer")),
    db: AsyncSession = Depends(get_db),
) -> CustomerProfileResponse:
    return await CustomerService(db, api_origin=_api_origin(request)).get_profile(principal)


@router.patch("/profile", response_model=CustomerProfileResponse)
async def update_customer_profile(
    request: Request,
    payload: CustomerProfileUpdateRequest,
    principal: CurrentPrincipal = Depends(require_roles("customer")),
    db: AsyncSession = Depends(get_db),
) -> CustomerProfileResponse:
    client_ip = request.client.host if request.client else "unknown"
    return await CustomerService(db, api_origin=_api_origin(request)).update_profile(
        principal, payload, ip_hash=hash_ip(client_ip)
    )


@router.post("/profile/avatar/upload-url", response_model=AvatarUploadUrlResponse)
async def create_avatar_upload_url(
    request: Request,
    payload: AvatarUploadUrlRequest,
    principal: CurrentPrincipal = Depends(require_roles("customer")),
    db: AsyncSession = Depends(get_db),
) -> AvatarUploadUrlResponse:
    rate_limiter.check_and_consume(f"avatar_upload:{principal.user_id}", limit=15, window_seconds=300)
    client_ip = request.client.host if request.client else "unknown"
    service = AvatarService(db, api_origin=_api_origin(request))
    return await service.create_upload_url(principal, payload, ip_hash=hash_ip(client_ip))


@router.post("/profile/avatar/complete", response_model=CustomerProfileResponse)
async def complete_avatar_upload(
    request: Request,
    payload: AvatarCompleteRequest,
    principal: CurrentPrincipal = Depends(require_roles("customer")),
    db: AsyncSession = Depends(get_db),
) -> CustomerProfileResponse:
    client_ip = request.client.host if request.client else "unknown"
    service = AvatarService(db, api_origin=_api_origin(request))
    profile, avatar_url, avatar_expires = await service.complete_upload(
        principal, payload.upload_id, ip_hash=hash_ip(client_ip)
    )
    return get_completed_avatar_profile_response(profile, principal, avatar_url, avatar_expires)


@router.delete("/profile/avatar", response_model=CustomerProfileResponse)
async def delete_customer_avatar(
    request: Request,
    principal: CurrentPrincipal = Depends(require_roles("customer")),
    db: AsyncSession = Depends(get_db),
) -> CustomerProfileResponse:
    client_ip = request.client.host if request.client else "unknown"
    service = AvatarService(db, api_origin=_api_origin(request))
    profile = await service.delete_avatar(principal, ip_hash=hash_ip(client_ip))
    return get_completed_avatar_profile_response(profile, principal, None, None)


@router.put("/profile/avatar/storage-upload/{upload_id}", status_code=status.HTTP_204_NO_CONTENT)
async def local_storage_upload_put(
    upload_id: UUID,
    request: Request,
    exp: int = Query(...),
    sig: str = Query(..., min_length=16, max_length=128),
    db: AsyncSession = Depends(get_db),
) -> Response:
    """Signed private upload target for local/test runs (disabled in Supabase/production modes)."""
    body = await request.body()
    content_type = request.headers.get("content-type", "")
    service = AvatarService(db, api_origin=_api_origin(request))
    await service.handle_local_upload(
        upload_id=upload_id,
        exp=exp,
        sig=sig,
        content_type=content_type,
        raw_bytes=body,
    )
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/profile/avatar/storage-file")
async def local_storage_signed_read(
    uid: UUID = Query(...),
    key: str = Query(..., min_length=5, max_length=255),
    exp: int = Query(...),
    sig: str = Query(..., min_length=16, max_length=128),
    db: AsyncSession = Depends(get_db),
) -> Response:
    """Short-lived HMAC-signed private image download for local/test storage adapter."""
    settings = get_settings()
    if settings.avatar_storage_backend != "local_dev":
        raise AppError("UNSUPPORTED_STORAGE_MODE", "Local file proxy disabled.", status.HTTP_404_NOT_FOUND)
    if int(datetime.now(UTC).timestamp()) > exp:
        raise AppError("AVATAR_URL_EXPIRED", "Signed avatar URL has expired.", status.HTTP_403_FORBIDDEN)
    if not key.startswith(f"{uid}/"):
        raise AppError("FORBIDDEN_STORAGE_PATH", "Forbidden avatar object key.", status.HTTP_403_FORBIDDEN)
    payload = f"read:{uid}:{key}:{exp}"
    if not verify_hmac(settings.avatar_signing_secret, payload, sig):
        raise AppError("INVALID_SIGNATURE", "Invalid signed avatar URL.", status.HTTP_403_FORBIDDEN)

    profile = await IdentityRepository(db).get_profile(uid)
    if profile is None or profile.avatar_path != key:
        raise AppError("AVATAR_NOT_FOUND", "Avatar no longer exists.", status.HTTP_404_NOT_FOUND)

    storage = LocalDevAvatarStorage(settings)
    data = storage.read_verified_bytes(object_key=key)
    media_type = profile.avatar_mime_type or "image/png"
    return Response(
        content=data,
        media_type=media_type,
        headers={
            "Cache-Control": "private, no-store",
            "X-Content-Type-Options": "nosniff",
        },
    )


@router.get("/onboarding/status", response_model=OnboardingStatusResponse)
async def get_onboarding_status(
    request: Request,
    principal: CurrentPrincipal = Depends(require_roles("customer")),
    db: AsyncSession = Depends(get_db),
) -> OnboardingStatusResponse:
    return await CustomerService(db, api_origin=_api_origin(request)).get_onboarding_status(principal)


@router.put("/onboarding/step", response_model=OnboardingStatusResponse)
async def save_onboarding_step(
    request: Request,
    payload: OnboardingStepRequest,
    principal: CurrentPrincipal = Depends(require_roles("customer")),
    db: AsyncSession = Depends(get_db),
) -> OnboardingStatusResponse:
    client_ip = request.client.host if request.client else "unknown"
    return await CustomerService(db, api_origin=_api_origin(request)).save_onboarding_step(
        principal, payload, ip_hash=hash_ip(client_ip)
    )


@router.post("/onboarding/complete", response_model=OnboardingStatusResponse)
async def complete_onboarding(
    request: Request,
    payload: OnboardingCompleteRequest,
    principal: CurrentPrincipal = Depends(require_roles("customer")),
    db: AsyncSession = Depends(get_db),
) -> OnboardingStatusResponse:
    client_ip = request.client.host if request.client else "unknown"
    return await CustomerService(db, api_origin=_api_origin(request)).complete_onboarding(
        principal, payload, ip_hash=hash_ip(client_ip)
    )


@router.post("/consents", response_model=ConsentRecordResponse, status_code=status.HTTP_201_CREATED)
async def record_consent(
    request: Request,
    payload: ConsentItemInput,
    principal: CurrentPrincipal = Depends(require_roles("customer")),
    db: AsyncSession = Depends(get_db),
) -> ConsentRecordResponse:
    client_ip = request.client.host if request.client else "unknown"
    return await CustomerService(db, api_origin=_api_origin(request)).record_consent(
        principal, payload, ip_hash=hash_ip(client_ip)
    )


@router.get("/security/settings", response_model=SecuritySettingsResponse)
async def get_security_settings(
    principal: CurrentPrincipal = Depends(require_roles("customer")),
    db: AsyncSession = Depends(get_db),
) -> SecuritySettingsResponse:
    return await CustomerService(db).get_security_settings(principal)


@router.get("/security/activity", response_model=SecurityActivityResponse)
async def get_security_activity(
    limit: int = Query(default=25, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    principal: CurrentPrincipal = Depends(require_roles("customer")),
    db: AsyncSession = Depends(get_db),
) -> SecurityActivityResponse:
    repo = IdentityRepository(db)
    events, total = await repo.list_customer_audit_events(
        principal.user_id, limit=limit, offset=offset
    )
    return SecurityActivityResponse(
        items=[
            AuthAuditEventResponse(
                id=e.id,
                event_type=e.event_type,
                provider=e.provider,
                event_time=e.event_time,
                outcome=e.outcome,
                safe_metadata=e.safe_metadata,
            )
            for e in events
        ],
        total_items=total,
    )
