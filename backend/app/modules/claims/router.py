"""Customer Claims Submission, Tracking, Evidence, Timeline, Info Requests, Assessments & Settlements Routes."""

import json
from datetime import UTC, datetime
from uuid import UUID

from fastapi import APIRouter, Depends, Header, Query, Request, Response, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.database import get_db
from app.core.exceptions import AppError
from app.core.logging import hash_ip
from app.core.rate_limit import rate_limiter
from app.core.security import CurrentPrincipal, require_roles
from app.modules.claims.models import ClaimDocument
from app.modules.claims.schemas import (
    ClaimAssessmentResponse,
    ClaimCorrectionCreateRequest,
    ClaimCorrectionResponse,
    ClaimDecisionResponse,
    ClaimDocumentCompleteRequest,
    ClaimDocumentDownloadResponse,
    ClaimDocumentResponse,
    ClaimDocumentUploadUrlRequest,
    ClaimDocumentUploadUrlResponse,
    ClaimDraftCreateRequest,
    ClaimDraftUpdateRequest,
    ClaimEventResponse,
    ClaimInfoRequestResponse,
    ClaimInfoResponseCreateRequest,
    ClaimSettlementResponse,
    ClaimStatusProjectionResponse,
    ClaimSubmitRequest,
    ClaimWithdrawRequest,
    CustomerClaimDetailResponse,
    CustomerClaimListResponse,
    MotorClaimDirectSubmitRequest,
)
from app.modules.claims.service import ClaimsService
from app.modules.vehicles.document_storage import (
    LocalDevDocumentStorage,
    sanitize_header_filename,
    verify_doc_hmac,
)

router = APIRouter(tags=["Customer Claims & Lifecycle"])


def _origin(request: Request) -> str:
    return str(request.base_url).rstrip("/")


@router.get("/customer/claims", response_model=CustomerClaimListResponse)
async def list_claims(
    include_drafts: bool = Query(default=False),
    status_filter: str | None = Query(default=None, alias="status"),
    vehicle_id: UUID | None = Query(default=None),
    search: str | None = Query(default=None, max_length=100),
    date_from: datetime | None = Query(default=None),
    date_to: datetime | None = Query(default=None),
    sort: str = Query(default="-updated_at"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=50),
    principal: CurrentPrincipal = Depends(require_roles("customer")),
    db: AsyncSession = Depends(get_db),
) -> CustomerClaimListResponse:
    return await ClaimsService(db).list_claims(
        principal,
        include_drafts=include_drafts,
        status_filter=status_filter,
        vehicle_id=vehicle_id,
        search=search,
        date_from=date_from,
        date_to=date_to,
        sort=sort,
        page=page,
        page_size=page_size,
    )


@router.get("/customer/claims/drafts", response_model=CustomerClaimListResponse)
async def list_claim_drafts(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=50),
    principal: CurrentPrincipal = Depends(require_roles("customer")),
    db: AsyncSession = Depends(get_db),
) -> CustomerClaimListResponse:
    return await ClaimsService(db).list_claims(
        principal, only_drafts=True, page=page, page_size=page_size
    )


@router.post("/customer/claims", response_model=CustomerClaimDetailResponse, status_code=status.HTTP_201_CREATED)
async def create_claim_draft(
    request: Request,
    payload: ClaimDraftCreateRequest,
    principal: CurrentPrincipal = Depends(require_roles("customer")),
    db: AsyncSession = Depends(get_db),
) -> CustomerClaimDetailResponse:
    rate_limiter.check_and_consume(f"clm_draft:{principal.user_id}", limit=20, window_seconds=600)
    client_ip = request.client.host if request.client else "unknown"
    return await ClaimsService(db, api_origin=_origin(request)).create_draft(
        principal, payload, ip_hash=hash_ip(client_ip)
    )


@router.put("/customer/claims/documents/storage-upload/{doc_id}", status_code=status.HTTP_204_NO_CONTENT)
async def local_claim_doc_storage_put(
    doc_id: UUID,
    request: Request,
    exp: int = Query(...),
    sig: str = Query(..., min_length=16, max_length=128),
    db: AsyncSession = Depends(get_db),
) -> Response:
    body = await request.body()
    content_type = request.headers.get("content-type", "")
    await ClaimsService(db, api_origin=_origin(request)).handle_local_claim_doc_upload(
        doc_id=doc_id, exp=exp, sig=sig, content_type=content_type, raw_bytes=body
    )
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/customer/claims/documents/storage-file")
async def local_claim_doc_storage_file(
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
        raise AppError("DOCUMENT_URL_EXPIRED", "Signed document URL expired.", status.HTTP_403_FORBIDDEN)
    if not key.startswith(f"{uid}/"):
        raise AppError("FORBIDDEN_STORAGE_PATH", "Forbidden document path.", status.HTTP_403_FORBIDDEN)
    if not verify_doc_hmac(settings.document_signing_secret, f"doc-dl:{uid}:{doc_id}:{key}:{exp}", sig):
        raise AppError("INVALID_SIGNATURE", "Invalid signed document URL.", status.HTTP_403_FORBIDDEN)

    doc = (
        await db.execute(
            select(ClaimDocument).where(
                ClaimDocument.id == doc_id,
                ClaimDocument.customer_id == uid,
                ClaimDocument.storage_object_key == key,
                ClaimDocument.deleted_at.is_(None),
            )
        )
    ).scalar_one_or_none()
    if doc is None:
        raise AppError("DOCUMENT_NOT_FOUND", "Claim document not found.", status.HTTP_404_NOT_FOUND)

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


@router.get("/customer/claims/{claim_id}", response_model=CustomerClaimDetailResponse)
async def get_claim_detail(
    claim_id: UUID,
    principal: CurrentPrincipal = Depends(require_roles("customer")),
    db: AsyncSession = Depends(get_db),
) -> CustomerClaimDetailResponse:
    return await ClaimsService(db).get_claim_detail(principal, claim_id)


@router.patch("/customer/claims/{claim_id}/draft", response_model=CustomerClaimDetailResponse)
async def update_claim_draft(
    claim_id: UUID,
    payload: ClaimDraftUpdateRequest,
    principal: CurrentPrincipal = Depends(require_roles("customer")),
    db: AsyncSession = Depends(get_db),
) -> CustomerClaimDetailResponse:
    return await ClaimsService(db).update_draft(principal, claim_id, payload)


@router.delete("/customer/claims/{claim_id}/draft", status_code=status.HTTP_204_NO_CONTENT)
async def delete_claim_draft(
    claim_id: UUID,
    principal: CurrentPrincipal = Depends(require_roles("customer")),
    db: AsyncSession = Depends(get_db),
) -> None:
    await ClaimsService(db).delete_draft(principal, claim_id)


@router.post("/customer/claims/{claim_id}/submit", response_model=CustomerClaimDetailResponse)
async def submit_claim(
    claim_id: UUID,
    request: Request,
    payload: ClaimSubmitRequest,
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    principal: CurrentPrincipal = Depends(require_roles("customer")),
    db: AsyncSession = Depends(get_db),
) -> CustomerClaimDetailResponse:
    rate_limiter.check_and_consume(f"clm_submit:{principal.user_id}", limit=10, window_seconds=600)
    client_ip = request.client.host if request.client else "unknown"
    return await ClaimsService(db, api_origin=_origin(request)).submit_claim(
        principal, claim_id, payload, idempotency_key=idempotency_key, ip_hash=hash_ip(client_ip)
    )


@router.get("/customer/claims/{claim_id}/timeline", response_model=list[ClaimEventResponse])
async def get_claim_timeline(
    claim_id: UUID,
    principal: CurrentPrincipal = Depends(require_roles("customer")),
    db: AsyncSession = Depends(get_db),
) -> list[ClaimEventResponse]:
    return await ClaimsService(db).get_claim_timeline(principal, claim_id)


@router.get("/customer/claims/{claim_id}/status", response_model=ClaimStatusProjectionResponse)
async def get_claim_status(
    claim_id: UUID,
    principal: CurrentPrincipal = Depends(require_roles("customer")),
    db: AsyncSession = Depends(get_db),
) -> ClaimStatusProjectionResponse:
    return await ClaimsService(db).get_claim_status(principal, claim_id)


@router.post(
    "/customer/claims/{claim_id}/documents/upload-url",
    response_model=ClaimDocumentUploadUrlResponse,
)
async def create_claim_doc_upload_url(
    claim_id: UUID,
    request: Request,
    payload: ClaimDocumentUploadUrlRequest,
    principal: CurrentPrincipal = Depends(require_roles("customer")),
    db: AsyncSession = Depends(get_db),
) -> ClaimDocumentUploadUrlResponse:
    rate_limiter.check_and_consume(f"clm_doc_up:{principal.user_id}", limit=30, window_seconds=600)
    client_ip = request.client.host if request.client else "unknown"
    return await ClaimsService(db, api_origin=_origin(request)).create_evidence_upload_url(
        principal, claim_id, payload, ip_hash=hash_ip(client_ip)
    )


@router.post("/customer/claims/{claim_id}/documents/complete", response_model=ClaimDocumentResponse)
async def complete_claim_doc_upload(
    claim_id: UUID,
    request: Request,
    payload: ClaimDocumentCompleteRequest,
    principal: CurrentPrincipal = Depends(require_roles("customer")),
    db: AsyncSession = Depends(get_db),
) -> ClaimDocumentResponse:
    client_ip = request.client.host if request.client else "unknown"
    return await ClaimsService(db, api_origin=_origin(request)).complete_evidence_upload(
        principal, claim_id, payload, ip_hash=hash_ip(client_ip)
    )


@router.get("/customer/claims/{claim_id}/documents", response_model=list[ClaimDocumentResponse])
async def list_claim_documents(
    claim_id: UUID,
    principal: CurrentPrincipal = Depends(require_roles("customer")),
    db: AsyncSession = Depends(get_db),
) -> list[ClaimDocumentResponse]:
    svc = ClaimsService(db)
    found = await svc.repo.get_customer_claim(principal.user_id, claim_id)
    if found is None:
        raise AppError("CLAIM_NOT_FOUND", "Claim not found.", status.HTTP_404_NOT_FOUND)
    docs = await svc.repo.list_documents(principal.user_id, claim_id)
    return [ClaimsService._to_doc_response(d) for d in docs]


@router.get(
    "/customer/claims/{claim_id}/documents/{document_id}/download",
    response_model=ClaimDocumentDownloadResponse,
)
async def get_claim_doc_download(
    claim_id: UUID,
    document_id: UUID,
    request: Request,
    principal: CurrentPrincipal = Depends(require_roles("customer")),
    db: AsyncSession = Depends(get_db),
) -> ClaimDocumentDownloadResponse:
    return await ClaimsService(db, api_origin=_origin(request)).get_evidence_download_url(
        principal, claim_id, document_id
    )


@router.delete("/customer/claims/{claim_id}/documents/{document_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_claim_doc(
    claim_id: UUID,
    document_id: UUID,
    principal: CurrentPrincipal = Depends(require_roles("customer")),
    db: AsyncSession = Depends(get_db),
) -> None:
    await ClaimsService(db).delete_evidence(principal, claim_id, document_id)


@router.get(
    "/customer/claims/{claim_id}/information-requests",
    response_model=list[ClaimInfoRequestResponse],
)
async def list_claim_info_requests(
    claim_id: UUID,
    principal: CurrentPrincipal = Depends(require_roles("customer")),
    db: AsyncSession = Depends(get_db),
) -> list[ClaimInfoRequestResponse]:
    return await ClaimsService(db).list_info_requests(principal, claim_id)


@router.get(
    "/customer/claims/{claim_id}/information-requests/{request_id}",
    response_model=ClaimInfoRequestResponse,
)
async def get_claim_info_request(
    claim_id: UUID,
    request_id: UUID,
    principal: CurrentPrincipal = Depends(require_roles("customer")),
    db: AsyncSession = Depends(get_db),
) -> ClaimInfoRequestResponse:
    return await ClaimsService(db).get_info_request(principal, claim_id, request_id)


@router.post(
    "/customer/claims/{claim_id}/information-requests/{request_id}/responses",
    response_model=ClaimInfoRequestResponse,
    status_code=status.HTTP_201_CREATED,
)
async def submit_claim_info_response(
    claim_id: UUID,
    request_id: UUID,
    payload: ClaimInfoResponseCreateRequest,
    principal: CurrentPrincipal = Depends(require_roles("customer")),
    db: AsyncSession = Depends(get_db),
) -> ClaimInfoRequestResponse:
    return await ClaimsService(db).submit_info_response(principal, claim_id, request_id, payload)


@router.get("/customer/claims/{claim_id}/assessments", response_model=list[ClaimAssessmentResponse])
async def get_claim_assessments(
    claim_id: UUID,
    principal: CurrentPrincipal = Depends(require_roles("customer")),
    db: AsyncSession = Depends(get_db),
) -> list[ClaimAssessmentResponse]:
    return await ClaimsService(db).get_assessments(principal, claim_id)


@router.get("/customer/claims/{claim_id}/decision", response_model=list[ClaimDecisionResponse])
async def get_claim_decision(
    claim_id: UUID,
    principal: CurrentPrincipal = Depends(require_roles("customer")),
    db: AsyncSession = Depends(get_db),
) -> list[ClaimDecisionResponse]:
    return await ClaimsService(db).get_decision(principal, claim_id)


@router.get("/customer/claims/{claim_id}/settlement", response_model=list[ClaimSettlementResponse])
async def get_claim_settlement(
    claim_id: UUID,
    principal: CurrentPrincipal = Depends(require_roles("customer")),
    db: AsyncSession = Depends(get_db),
) -> list[ClaimSettlementResponse]:
    return await ClaimsService(db).get_settlement(principal, claim_id)


@router.post("/customer/claims/{claim_id}/withdrawal-requests", response_model=CustomerClaimDetailResponse)
async def withdraw_claim(
    claim_id: UUID,
    request: Request,
    payload: ClaimWithdrawRequest,
    principal: CurrentPrincipal = Depends(require_roles("customer")),
    db: AsyncSession = Depends(get_db),
) -> CustomerClaimDetailResponse:
    client_ip = request.client.host if request.client else "unknown"
    return await ClaimsService(db).withdraw_claim(
        principal, claim_id, payload, ip_hash=hash_ip(client_ip)
    )


@router.post(
    "/customer/claims/{claim_id}/correction-requests",
    response_model=ClaimCorrectionResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_claim_correction(
    claim_id: UUID,
    payload: ClaimCorrectionCreateRequest,
    principal: CurrentPrincipal = Depends(require_roles("customer")),
    db: AsyncSession = Depends(get_db),
) -> ClaimCorrectionResponse:
    return await ClaimsService(db).create_correction_request(principal, claim_id, payload)


@router.post("/motor/claims", response_model=CustomerClaimDetailResponse, status_code=status.HTTP_201_CREATED)
async def submit_motor_claim_direct(
    request: Request,
    payload: MotorClaimDirectSubmitRequest,
    idempotency_key: str = Header(..., alias="Idempotency-Key", min_length=8, max_length=128),
    principal: CurrentPrincipal = Depends(require_roles("customer")),
    db: AsyncSession = Depends(get_db),
) -> CustomerClaimDetailResponse:
    rate_limiter.check_and_consume(f"clm_submit:{principal.user_id}", limit=10, window_seconds=600)
    client_ip = request.client.host if request.client else "unknown"
    return await ClaimsService(db, api_origin=_origin(request)).submit_direct_motor_claim(
        principal, payload, idempotency_key=idempotency_key, ip_hash=hash_ip(client_ip)
    )


@router.get("/motor/claims", response_model=CustomerClaimListResponse)
async def list_motor_claims(
    status_filter: str | None = Query(default=None, alias="status"),
    search: str | None = Query(default=None, max_length=100),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=50),
    principal: CurrentPrincipal = Depends(require_roles("customer")),
    db: AsyncSession = Depends(get_db),
) -> CustomerClaimListResponse:
    return await ClaimsService(db).list_claims(
        principal,
        include_drafts=False,
        status_filter=status_filter,
        search=search,
        page=page,
        page_size=page_size,
    )


@router.get("/motor/claims/{claim_id}", response_model=CustomerClaimDetailResponse)
async def get_motor_claim_detail(
    claim_id: UUID,
    principal: CurrentPrincipal = Depends(require_roles("customer")),
    db: AsyncSession = Depends(get_db),
) -> CustomerClaimDetailResponse:
    return await ClaimsService(db).get_claim_detail(principal, claim_id)


@router.get("/customer/claims/{claim_id}/tracking")
async def get_customer_claim_tracking(
    claim_id: UUID,
    principal: CurrentPrincipal = Depends(require_roles("customer")),
    db: AsyncSession = Depends(get_db),
) -> dict[str, object]:
    from app.modules.claims.tracking_service import CustomerClaimTrackingService

    res = await CustomerClaimTrackingService(db).get_tracking_detail(principal, claim_id)
    return res.model_dump(mode="json")


@router.get("/customer/claims/{claim_id}/tracking/history")
async def get_customer_claim_tracking_history(
    claim_id: UUID,
    principal: CurrentPrincipal = Depends(require_roles("customer")),
    db: AsyncSession = Depends(get_db),
) -> list[dict[str, object]]:
    from app.modules.claims.tracking_service import CustomerClaimTrackingService

    items = await CustomerClaimTrackingService(db).get_tracking_history(principal, claim_id)
    return [i.model_dump(mode="json") for i in items]


@router.post("/motor/claims/{claim_id}/assign")
async def trigger_motor_claim_assignment(
    claim_id: UUID,
    principal: CurrentPrincipal = Depends(require_roles("admin", "super_admin", "operations_supervisor")),
    db: AsyncSession = Depends(get_db),
) -> dict[str, str | None]:
    from app.modules.staff.assignment_service import StaffAssignmentService

    assignment = await StaffAssignmentService(db).assign_motor_claim(
        claim_id=claim_id, actor_id=principal.user_id
    )
    return {
        "assignment_id": str(assignment.id),
        "claim_id": str(assignment.claim_id),
        "claim_reference": assignment.claim_reference,
        "assignment_status": assignment.assignment_status,
        "staff_user_id": str(assignment.staff_user_id) if assignment.staff_user_id else None,
    }


@router.post("/webhooks/insurance/claims/{provider}")
async def claims_provider_webhook(
    provider: str,
    request: Request,
    x_claims_signature: str = Header(default="", alias="X-Claims-Signature"),
    db: AsyncSession = Depends(get_db),
) -> dict[str, str]:
    raw_body = await request.body()
    try:
        parsed = json.loads(raw_body.decode("utf-8"))
        if not isinstance(parsed, dict):
            parsed = {}
    except Exception:  # noqa: BLE001
        parsed = {}
    safe_dict = {str(k): str(v) for k, v in parsed.items()}
    return await ClaimsService(db).process_provider_webhook(
        provider_code=provider, raw_body=raw_body, signature=x_claims_signature, payload=safe_dict
    )
