"""Customer Vehicle Management, Document Vault & Verification Routes (/api/v1/customer/vehicles/*)."""

from datetime import UTC, datetime
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request, Response, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.database import get_db
from app.core.exceptions import AppError
from app.core.logging import hash_ip
from app.core.rate_limit import rate_limiter
from app.core.security import CurrentPrincipal, require_roles
from app.modules.insurance.models import VehicleDocument
from app.modules.vehicles.document_storage import (
    LocalDevDocumentStorage,
    sanitize_header_filename,
    verify_doc_hmac,
)
from app.modules.vehicles.schemas import (
    VehicleCreateRequest,
    VehicleDetailResponse,
    VehicleDocumentCompleteRequest,
    VehicleDocumentDownloadResponse,
    VehicleDocumentResponse,
    VehicleDocumentUploadUrlRequest,
    VehicleDocumentUploadUrlResponse,
    VehicleListResponse,
    VehiclePolicyLinkSummary,
    VehicleResponse,
    VehicleUpdateRequest,
    VehicleVerificationRecordResponse,
)
from app.modules.vehicles.service import VehicleService

router = APIRouter(prefix="/customer/vehicles", tags=["Customer Vehicles & Documents"])


def _origin(request: Request) -> str:
    return str(request.base_url).rstrip("/")


@router.get("", response_model=VehicleListResponse)
async def list_vehicles(
    include_archived: bool = Query(default=False),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=50),
    principal: CurrentPrincipal = Depends(require_roles("customer")),
    db: AsyncSession = Depends(get_db),
) -> VehicleListResponse:
    return await VehicleService(db).list_vehicles(
        principal, include_archived=include_archived, page=page, page_size=page_size
    )


@router.post("", response_model=VehicleResponse, status_code=status.HTTP_201_CREATED)
async def create_vehicle(
    request: Request,
    payload: VehicleCreateRequest,
    principal: CurrentPrincipal = Depends(require_roles("customer")),
    db: AsyncSession = Depends(get_db),
) -> VehicleResponse:
    rate_limiter.check_and_consume(f"veh_create:{principal.user_id}", limit=20, window_seconds=600)
    client_ip = request.client.host if request.client else "unknown"
    return await VehicleService(db, api_origin=_origin(request)).create_vehicle(
        principal, payload, ip_hash=hash_ip(client_ip)
    )


@router.get("/{vehicle_id}", response_model=VehicleDetailResponse)
async def get_vehicle_detail(
    vehicle_id: UUID,
    principal: CurrentPrincipal = Depends(require_roles("customer")),
    db: AsyncSession = Depends(get_db),
) -> VehicleDetailResponse:
    return await VehicleService(db).get_vehicle_detail(principal, vehicle_id)


@router.patch("/{vehicle_id}", response_model=VehicleResponse)
async def update_vehicle(
    vehicle_id: UUID,
    request: Request,
    payload: VehicleUpdateRequest,
    principal: CurrentPrincipal = Depends(require_roles("customer")),
    db: AsyncSession = Depends(get_db),
) -> VehicleResponse:
    client_ip = request.client.host if request.client else "unknown"
    return await VehicleService(db).update_vehicle(
        principal, vehicle_id, payload, ip_hash=hash_ip(client_ip)
    )


@router.delete("/{vehicle_id}", response_model=VehicleResponse)
async def archive_vehicle(
    vehicle_id: UUID,
    request: Request,
    principal: CurrentPrincipal = Depends(require_roles("customer")),
    db: AsyncSession = Depends(get_db),
) -> VehicleResponse:
    client_ip = request.client.host if request.client else "unknown"
    return await VehicleService(db).archive_vehicle(
        principal, vehicle_id, ip_hash=hash_ip(client_ip)
    )


@router.get("/{vehicle_id}/policies", response_model=list[VehiclePolicyLinkSummary])
async def list_vehicle_policies(
    vehicle_id: UUID,
    principal: CurrentPrincipal = Depends(require_roles("customer")),
    db: AsyncSession = Depends(get_db),
) -> list[VehiclePolicyLinkSummary]:
    return await VehicleService(db).list_vehicle_policies(principal, vehicle_id)


@router.post(
    "/{vehicle_id}/verification-requests",
    response_model=VehicleVerificationRecordResponse,
    status_code=status.HTTP_201_CREATED,
)
async def request_vehicle_verification(
    vehicle_id: UUID,
    request: Request,
    principal: CurrentPrincipal = Depends(require_roles("customer")),
    db: AsyncSession = Depends(get_db),
) -> VehicleVerificationRecordResponse:
    rate_limiter.check_and_consume(f"veh_verify:{principal.user_id}", limit=10, window_seconds=600)
    client_ip = request.client.host if request.client else "unknown"
    return await VehicleService(db).request_vehicle_verification(
        principal, vehicle_id, ip_hash=hash_ip(client_ip)
    )


@router.post(
    "/{vehicle_id}/documents/upload-url",
    response_model=VehicleDocumentUploadUrlResponse,
)
async def create_vehicle_doc_upload_url(
    vehicle_id: UUID,
    request: Request,
    payload: VehicleDocumentUploadUrlRequest,
    principal: CurrentPrincipal = Depends(require_roles("customer")),
    db: AsyncSession = Depends(get_db),
) -> VehicleDocumentUploadUrlResponse:
    rate_limiter.check_and_consume(f"veh_doc_up:{principal.user_id}", limit=20, window_seconds=600)
    client_ip = request.client.host if request.client else "unknown"
    return await VehicleService(db, api_origin=_origin(request)).create_document_upload_url(
        principal, vehicle_id, payload, ip_hash=hash_ip(client_ip)
    )


@router.post("/{vehicle_id}/documents", response_model=VehicleDocumentResponse)
async def complete_vehicle_document_upload(
    vehicle_id: UUID,
    request: Request,
    payload: VehicleDocumentCompleteRequest,
    principal: CurrentPrincipal = Depends(require_roles("customer")),
    db: AsyncSession = Depends(get_db),
) -> VehicleDocumentResponse:
    client_ip = request.client.host if request.client else "unknown"
    return await VehicleService(db, api_origin=_origin(request)).complete_document_upload(
        principal, vehicle_id, payload, ip_hash=hash_ip(client_ip)
    )


@router.get("/{vehicle_id}/documents", response_model=list[VehicleDocumentResponse])
async def list_vehicle_documents(
    vehicle_id: UUID,
    principal: CurrentPrincipal = Depends(require_roles("customer")),
    db: AsyncSession = Depends(get_db),
) -> list[VehicleDocumentResponse]:
    return await VehicleService(db).list_vehicle_documents(principal, vehicle_id)


@router.get(
    "/{vehicle_id}/documents/{document_id}/download",
    response_model=VehicleDocumentDownloadResponse,
)
async def get_vehicle_document_download(
    vehicle_id: UUID,
    document_id: UUID,
    request: Request,
    principal: CurrentPrincipal = Depends(require_roles("customer")),
    db: AsyncSession = Depends(get_db),
) -> VehicleDocumentDownloadResponse:
    client_ip = request.client.host if request.client else "unknown"
    return await VehicleService(db, api_origin=_origin(request)).get_document_download_url(
        principal, vehicle_id, document_id, ip_hash=hash_ip(client_ip)
    )


@router.delete("/{vehicle_id}/documents/{document_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_vehicle_document(
    vehicle_id: UUID,
    document_id: UUID,
    request: Request,
    principal: CurrentPrincipal = Depends(require_roles("customer")),
    db: AsyncSession = Depends(get_db),
) -> None:
    client_ip = request.client.host if request.client else "unknown"
    await VehicleService(db, api_origin=_origin(request)).delete_vehicle_document(
        principal, vehicle_id, document_id, ip_hash=hash_ip(client_ip)
    )


@router.put("/documents/storage-upload/{doc_id}", status_code=status.HTTP_204_NO_CONTENT)
async def local_doc_storage_put(
    doc_id: UUID,
    request: Request,
    exp: int = Query(...),
    sig: str = Query(..., min_length=16, max_length=128),
    db: AsyncSession = Depends(get_db),
) -> Response:
    body = await request.body()
    content_type = request.headers.get("content-type", "")
    await VehicleService(db, api_origin=_origin(request)).handle_local_doc_upload(
        doc_id=doc_id, exp=exp, sig=sig, content_type=content_type, raw_bytes=body
    )
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/documents/storage-file")
async def local_doc_storage_file(
    uid: UUID = Query(...),
    doc_id: UUID = Query(...),
    key: str = Query(..., min_length=5, max_length=300),
    exp: int = Query(...),
    sig: str = Query(..., min_length=16, max_length=128),
    db: AsyncSession = Depends(get_db),
) -> Response:
    settings = get_settings()
    if settings.document_storage_backend != "local_dev":
        raise AppError("UNSUPPORTED_STORAGE_MODE", "Local document proxy disabled.", status.HTTP_404_NOT_FOUND)
    if int(datetime.now(UTC).timestamp()) > exp:
        raise AppError("DOCUMENT_URL_EXPIRED", "Signed document URL has expired.", status.HTTP_403_FORBIDDEN)
    if not key.startswith(f"{uid}/"):
        raise AppError("FORBIDDEN_STORAGE_PATH", "Forbidden document path.", status.HTTP_403_FORBIDDEN)
    if not verify_doc_hmac(settings.document_signing_secret, f"doc-dl:{uid}:{doc_id}:{key}:{exp}", sig):
        raise AppError("INVALID_SIGNATURE", "Invalid signed document URL.", status.HTTP_403_FORBIDDEN)

    doc = (
        await db.execute(
            select(VehicleDocument).where(
                VehicleDocument.id == doc_id,
                VehicleDocument.customer_id == uid,
                VehicleDocument.storage_object_key == key,
                VehicleDocument.deleted_at.is_(None),
            )
        )
    ).scalar_one_or_none()
    if doc is None:
        raise AppError("DOCUMENT_NOT_FOUND", "Document not found.", status.HTTP_404_NOT_FOUND)

    data = LocalDevDocumentStorage(settings).read_verified_bytes(object_key=key)
    safe_name = sanitize_header_filename(doc.original_filename)
    return Response(
        content=data,
        media_type=doc.content_type,
        headers={
            "Cache-Control": "private, no-store",
            "X-Content-Type-Options": "nosniff",
            "Content-Disposition": f'attachment; filename="{safe_name}"',
        },
    )
