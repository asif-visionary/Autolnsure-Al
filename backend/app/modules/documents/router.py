"""Phase 5 Document Management, OCR Processing, Extraction, Verification, Checklists & Internal Worker Routes."""

import hmac
from datetime import UTC, datetime
from uuid import UUID

from fastapi import APIRouter, BackgroundTasks, Depends, Header, Query, Request, Response, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.database import get_db
from app.core.exceptions import AppError
from app.core.logging import hash_ip
from app.core.rate_limit import rate_limiter
from app.core.security import CurrentPrincipal, require_roles
from app.modules.documents.models import Document
from app.modules.documents.schemas import (
    ClaimDocumentChecklistResponse,
    DocumentCorrectionCreateRequest,
    DocumentCorrectionResponse,
    DocumentExtractedDataResponse,
    DocumentListResponse,
    DocumentProcessingJobResponse,
    DocumentSignedUrlResponse,
    DocumentSummaryResponse,
    DocumentUploadCompleteRequest,
    DocumentUploadCompleteResponse,
    DocumentUploadUrlRequest,
    DocumentUploadUrlResponse,
    DocumentVerificationStatusResponse,
)
from app.modules.documents.service import DocumentsService, run_document_job_in_background
from app.modules.vehicles.document_storage import (
    LocalDevDocumentStorage,
    sanitize_header_filename,
    verify_doc_hmac,
)

router = APIRouter(tags=["Phase 5 Document Intelligence"])


def _origin(request: Request) -> str:
    return str(request.base_url).rstrip("/")


def _verify_internal_token(x_internal_service_token: str = Header(default="", alias="X-Internal-Service-Token")) -> None:
    expected = get_settings().internal_service_token
    if not x_internal_service_token or not hmac.compare_digest(x_internal_service_token, expected):
        raise AppError("FORBIDDEN_INTERNAL_ENDPOINT", "Internal service authorization required.", status.HTTP_403_FORBIDDEN)


@router.get("/customer/documents", response_model=DocumentListResponse)
async def list_documents(
    claim_id: UUID | None = Query(default=None),
    vehicle_id: UUID | None = Query(default=None),
    policy_id: UUID | None = Query(default=None),
    document_type: str | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=50),
    principal: CurrentPrincipal = Depends(require_roles("customer")),
    db: AsyncSession = Depends(get_db),
) -> DocumentListResponse:
    return await DocumentsService(db).list_documents(
        principal,
        claim_id=claim_id,
        vehicle_id=vehicle_id,
        policy_id=policy_id,
        document_type=document_type,
        page=page,
        page_size=page_size,
    )


@router.post("/customer/documents/upload-url", response_model=DocumentUploadUrlResponse, status_code=status.HTTP_201_CREATED)
async def create_document_upload_url(
    request: Request,
    payload: DocumentUploadUrlRequest,
    principal: CurrentPrincipal = Depends(require_roles("customer")),
    db: AsyncSession = Depends(get_db),
) -> DocumentUploadUrlResponse:
    rate_limiter.check_and_consume(f"doc_up:{principal.user_id}", limit=30, window_seconds=600)
    client_ip = request.client.host if request.client else "unknown"
    return await DocumentsService(db, api_origin=_origin(request)).create_upload_url(
        principal, payload, ip_hash=hash_ip(client_ip)
    )


@router.put("/customer/documents/storage-upload/{doc_id}", status_code=status.HTTP_204_NO_CONTENT)
async def local_doc_storage_put(
    doc_id: UUID,
    request: Request,
    exp: int = Query(...),
    sig: str = Query(..., min_length=16, max_length=128),
    db: AsyncSession = Depends(get_db),
) -> Response:
    body = await request.body()
    content_type = request.headers.get("content-type", "")
    await DocumentsService(db, api_origin=_origin(request)).handle_local_doc_upload(
        doc_id=doc_id, exp=exp, sig=sig, content_type=content_type, raw_bytes=body
    )
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/customer/documents/storage-file")
async def local_doc_storage_file(
    uid: UUID = Query(...),
    doc_id: UUID = Query(...),
    key: str = Query(..., min_length=5, max_length=300),
    exp: int = Query(...),
    sig: str = Query(..., min_length=16, max_length=128),
    disposition: str = Query(default="attachment"),
    db: AsyncSession = Depends(get_db),
) -> Response:
    settings = get_settings()
    if settings.document_storage_backend != "local_dev":
        raise AppError("UNSUPPORTED_STORAGE_MODE", "Local document proxy disabled.", status.HTTP_404_NOT_FOUND)
    if int(datetime.now(UTC).timestamp()) > exp:
        raise AppError("DOCUMENT_URL_EXPIRED", "Signed document URL expired.", status.HTTP_403_FORBIDDEN)
    if not key.startswith(f"{uid}/"):
        raise AppError("FORBIDDEN_STORAGE_PATH", "Forbidden document path.", status.HTTP_403_FORBIDDEN)
    if not verify_doc_hmac(settings.document_signing_secret, f"doc-dl:{uid}:{doc_id}:{key}:{exp}", sig):
        raise AppError("INVALID_SIGNATURE", "Invalid signed document URL.", status.HTTP_403_FORBIDDEN)

    doc = (
        await db.execute(
            select(Document).where(
                Document.id == doc_id,
                Document.customer_id == uid,
                Document.storage_object_key == key,
                Document.deleted_at.is_(None),
            )
        )
    ).scalar_one_or_none()
    if doc is None:
        raise AppError("DOCUMENT_NOT_FOUND", "Document not found.", status.HTTP_404_NOT_FOUND)
    if doc.malware_scan_status == "infected" or doc.processing_status == "quarantined":
        raise AppError("DOCUMENT_QUARANTINED", "Quarantined file cannot be downloaded.", status.HTTP_403_FORBIDDEN)

    data = LocalDevDocumentStorage(settings).read_verified_bytes(object_key=key)
    safe_name = sanitize_header_filename(doc.original_filename)
    disp_mode = "inline" if disposition == "inline" else "attachment"
    return Response(
        content=data,
        media_type=doc.content_type,
        headers={
            "Cache-Control": "private, no-store",
            "X-Content-Type-Options": "nosniff",
            "Content-Disposition": f'{disp_mode}; filename="{safe_name}"',
        },
    )


@router.post(
    "/customer/documents/{document_id}/upload-complete",
    response_model=DocumentUploadCompleteResponse,
    status_code=status.HTTP_202_ACCEPTED,
)
async def complete_document_upload(
    document_id: UUID,
    request: Request,
    background_tasks: BackgroundTasks,
    payload: DocumentUploadCompleteRequest = DocumentUploadCompleteRequest(),
    principal: CurrentPrincipal = Depends(require_roles("customer")),
    db: AsyncSession = Depends(get_db),
) -> DocumentUploadCompleteResponse:
    client_ip = request.client.host if request.client else "unknown"
    res = await DocumentsService(db, api_origin=_origin(request)).complete_upload_and_enqueue(
        principal, document_id, payload, ip_hash=hash_ip(client_ip)
    )
    if res.job.processing_status == "queued":
        background_tasks.add_task(run_document_job_in_background, res.job.id, payload.language)
    return res


@router.get("/customer/documents/{document_id}", response_model=DocumentSummaryResponse)
async def get_document(
    document_id: UUID,
    principal: CurrentPrincipal = Depends(require_roles("customer")),
    db: AsyncSession = Depends(get_db),
) -> DocumentSummaryResponse:
    return await DocumentsService(db).get_document(principal, document_id)


@router.get("/customer/documents/{document_id}/preview", response_model=DocumentSignedUrlResponse)
async def get_document_preview(
    document_id: UUID,
    request: Request,
    principal: CurrentPrincipal = Depends(require_roles("customer")),
    db: AsyncSession = Depends(get_db),
) -> DocumentSignedUrlResponse:
    client_ip = request.client.host if request.client else "unknown"
    return await DocumentsService(db, api_origin=_origin(request)).get_signed_url(
        principal, document_id, purpose="preview", ip_hash=hash_ip(client_ip)
    )


@router.get("/customer/documents/{document_id}/download", response_model=DocumentSignedUrlResponse)
async def get_document_download(
    document_id: UUID,
    request: Request,
    principal: CurrentPrincipal = Depends(require_roles("customer")),
    db: AsyncSession = Depends(get_db),
) -> DocumentSignedUrlResponse:
    client_ip = request.client.host if request.client else "unknown"
    return await DocumentsService(db, api_origin=_origin(request)).get_signed_url(
        principal, document_id, purpose="download", ip_hash=hash_ip(client_ip)
    )


@router.get("/customer/documents/{document_id}/processing-status", response_model=DocumentProcessingJobResponse)
async def get_document_processing_status(
    document_id: UUID,
    principal: CurrentPrincipal = Depends(require_roles("customer")),
    db: AsyncSession = Depends(get_db),
) -> DocumentProcessingJobResponse:
    return await DocumentsService(db).get_processing_status(principal, document_id)


@router.get("/customer/documents/{document_id}/extracted-data", response_model=DocumentExtractedDataResponse)
async def get_document_extracted_data(
    document_id: UUID,
    principal: CurrentPrincipal = Depends(require_roles("customer")),
    db: AsyncSession = Depends(get_db),
) -> DocumentExtractedDataResponse:
    return await DocumentsService(db).get_extracted_data(principal, document_id)


@router.get("/customer/documents/{document_id}/verification-status", response_model=DocumentVerificationStatusResponse)
async def get_document_verification_status(
    document_id: UUID,
    principal: CurrentPrincipal = Depends(require_roles("customer")),
    db: AsyncSession = Depends(get_db),
) -> DocumentVerificationStatusResponse:
    return await DocumentsService(db).get_verification_status(principal, document_id)


@router.post(
    "/customer/documents/{document_id}/correction-requests",
    response_model=DocumentCorrectionResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_document_correction(
    document_id: UUID,
    payload: DocumentCorrectionCreateRequest,
    principal: CurrentPrincipal = Depends(require_roles("customer")),
    db: AsyncSession = Depends(get_db),
) -> DocumentCorrectionResponse:
    return await DocumentsService(db).create_correction_request(principal, document_id, payload)


@router.delete("/customer/documents/{document_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_document(
    document_id: UUID,
    principal: CurrentPrincipal = Depends(require_roles("customer")),
    db: AsyncSession = Depends(get_db),
) -> None:
    await DocumentsService(db).delete_document(principal, document_id)


@router.get("/customer/document-jobs/{job_id}", response_model=DocumentProcessingJobResponse)
async def get_document_job(
    job_id: UUID,
    principal: CurrentPrincipal = Depends(require_roles("customer")),
    db: AsyncSession = Depends(get_db),
) -> DocumentProcessingJobResponse:
    return await DocumentsService(db).get_job_status(principal, job_id)


@router.get("/customer/claims/{claim_id}/document-checklist", response_model=ClaimDocumentChecklistResponse)
async def get_claim_document_checklist(
    claim_id: UUID,
    principal: CurrentPrincipal = Depends(require_roles("customer")),
    db: AsyncSession = Depends(get_db),
) -> ClaimDocumentChecklistResponse:
    return await DocumentsService(db).get_claim_document_checklist(principal, claim_id)


@router.get("/customer/claims/{claim_id}/document-requirements", response_model=ClaimDocumentChecklistResponse)
async def get_claim_document_requirements(
    claim_id: UUID,
    principal: CurrentPrincipal = Depends(require_roles("customer")),
    db: AsyncSession = Depends(get_db),
) -> ClaimDocumentChecklistResponse:
    return await DocumentsService(db).get_claim_document_checklist(principal, claim_id)


@router.post(
    "/internal/document-jobs/{job_id}/execute",
    response_model=DocumentProcessingJobResponse,
    dependencies=[Depends(_verify_internal_token)],
    tags=["Internal Document Workers"],
)
async def internal_execute_document_job(
    job_id: UUID,
    language: str = Query(default="en"),
    db: AsyncSession = Depends(get_db),
) -> DocumentProcessingJobResponse:
    return await DocumentsService(db).process_document_job(job_id, language=language)


@router.post(
    "/documents/{document_id}/process",
    response_model=DocumentUploadCompleteResponse,
    status_code=status.HTTP_202_ACCEPTED,
)
async def trigger_document_processing(
    document_id: UUID,
    request: Request,
    background_tasks: BackgroundTasks,
    payload: DocumentUploadCompleteRequest = DocumentUploadCompleteRequest(),
    principal: CurrentPrincipal = Depends(require_roles("customer")),
    db: AsyncSession = Depends(get_db),
) -> DocumentUploadCompleteResponse:
    client_ip = request.client.host if request.client else "unknown"
    res = await DocumentsService(db, api_origin=_origin(request)).complete_upload_and_enqueue(
        principal, document_id, payload, ip_hash=hash_ip(client_ip)
    )
    if res.job.processing_status == "queued":
        background_tasks.add_task(run_document_job_in_background, res.job.id, payload.language)
    return res


@router.get("/documents/{document_id}/processing-status", response_model=DocumentProcessingJobResponse)
async def get_document_processing_status_alias(
    document_id: UUID,
    principal: CurrentPrincipal = Depends(require_roles("customer")),
    db: AsyncSession = Depends(get_db),
) -> DocumentProcessingJobResponse:
    return await DocumentsService(db).get_processing_status(principal, document_id)


@router.get("/documents/{document_id}/ocr-results", response_model=DocumentExtractedDataResponse)
async def get_document_ocr_results(
    document_id: UUID,
    principal: CurrentPrincipal = Depends(require_roles("customer")),
    db: AsyncSession = Depends(get_db),
) -> DocumentExtractedDataResponse:
    return await DocumentsService(db).get_extracted_data(principal, document_id)


@router.get("/documents/{document_id}/extracted-fields")
async def get_document_extracted_fields_alias(
    document_id: UUID,
    principal: CurrentPrincipal = Depends(require_roles("customer")),
    db: AsyncSession = Depends(get_db),
) -> list[dict[str, object]]:
    data = await DocumentsService(db).get_extracted_data(principal, document_id)
    return [f.model_dump(mode="json") for f in data.fields]
