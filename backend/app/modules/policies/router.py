"""Insurance Policy, Documents, Renewal, Change, Cancellation, Quotes & Purchase Routes (/api/v1/customer/*)."""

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
from app.core.security import CurrentPrincipal, require_roles, require_verified_email
from app.modules.insurance.models import PolicyDocument
from app.modules.policies.repository import PolicyRepository
from app.modules.policies.schemas import (
    PolicyCancellationCreateRequest,
    PolicyCancellationRequestResponse,
    PolicyChangeCreateRequest,
    PolicyChangeRequestResponse,
    PolicyCoverageResponse,
    PolicyDetailResponse,
    PolicyDocumentDownloadResponse,
    PolicyDocumentResponse,
    PolicyListResponse,
    ProposalCreateRequest,
    ProposalResponse,
    QuoteCompareRequest,
    QuoteCompareResponse,
    QuoteCreateRequest,
    QuoteListResponse,
    QuoteResponse,
    RenewalRequestResponse,
)
from app.modules.policies.service import PolicyService
from app.modules.policy_links.schemas import (
    PolicyLinkCreateRequest,
    PolicyLinkListResponse,
    PolicyLinkResponse,
)
from app.modules.policy_links.service import PolicyLinkService
from app.modules.vehicles.document_storage import (
    LocalDevDocumentStorage,
    sanitize_header_filename,
    verify_doc_hmac,
)

router = APIRouter(prefix="/customer", tags=["Insurance Policies, Quotes & Workflows"])


def _origin(request: Request) -> str:
    return str(request.base_url).rstrip("/")


@router.get("/policies", response_model=PolicyListResponse)
async def list_policies(
    status_filter: str | None = Query(default=None, alias="status"),
    verification_status: str | None = Query(default=None),
    policy_type: str | None = Query(default=None),
    vehicle_id: UUID | None = Query(default=None),
    search: str | None = Query(default=None, max_length=100),
    start_from: datetime | None = Query(default=None),
    expiry_to: datetime | None = Query(default=None),
    sort: str = Query(default="-created_at"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=50),
    principal: CurrentPrincipal = Depends(require_roles("customer")),
    db: AsyncSession = Depends(get_db),
) -> PolicyListResponse:
    return await PolicyService(db).list_policies(
        principal,
        status_filter=status_filter,
        verification_filter=verification_status,
        policy_type=policy_type,
        vehicle_id=vehicle_id,
        search=search,
        start_from=start_from,
        expiry_to=expiry_to,
        sort=sort,
        page=page,
        page_size=page_size,
    )


@router.post("/policies/link-requests", response_model=PolicyLinkResponse, status_code=status.HTTP_201_CREATED)
async def create_policy_link_alias(
    request: Request,
    payload: PolicyLinkCreateRequest,
    principal: CurrentPrincipal = Depends(require_verified_email),
    db: AsyncSession = Depends(get_db),
) -> PolicyLinkResponse:
    rate_limiter.check_and_consume(f"policy_link:{principal.user_id}", limit=10, window_seconds=600)
    client_ip = request.client.host if request.client else "unknown"
    return await PolicyLinkService(db).create_link_request(
        principal, payload, ip_hash=hash_ip(client_ip)
    )


@router.get("/policies/link-requests", response_model=PolicyLinkListResponse)
async def list_policy_link_alias(
    principal: CurrentPrincipal = Depends(require_verified_email),
    db: AsyncSession = Depends(get_db),
) -> PolicyLinkListResponse:
    return await PolicyLinkService(db).list_link_requests(principal)


@router.get("/policies/documents/storage-file")
async def local_policy_doc_storage_file(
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
        raise AppError("DOCUMENT_URL_EXPIRED", "Signed policy document URL expired.", status.HTTP_403_FORBIDDEN)
    if not key.startswith(f"{uid}/"):
        raise AppError("FORBIDDEN_STORAGE_PATH", "Forbidden policy document path.", status.HTTP_403_FORBIDDEN)
    if not verify_doc_hmac(settings.document_signing_secret, f"doc-dl:{uid}:{doc_id}:{key}:{exp}", sig):
        raise AppError("INVALID_SIGNATURE", "Invalid signed policy document URL.", status.HTTP_403_FORBIDDEN)

    doc = (
        await db.execute(
            select(PolicyDocument).where(
                PolicyDocument.id == doc_id,
                PolicyDocument.customer_id == uid,
                PolicyDocument.private_object_key == key,
            )
        )
    ).scalar_one_or_none()
    if doc is None:
        raise AppError("POLICY_DOCUMENT_NOT_FOUND", "Policy document not found.", status.HTTP_404_NOT_FOUND)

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


@router.get("/policies/{policy_id}", response_model=PolicyDetailResponse)
async def get_policy_detail(
    policy_id: UUID,
    principal: CurrentPrincipal = Depends(require_roles("customer")),
    db: AsyncSession = Depends(get_db),
) -> PolicyDetailResponse:
    return await PolicyService(db).get_policy_detail(principal, policy_id)


@router.get("/policies/{policy_id}/coverage", response_model=PolicyCoverageResponse)
async def get_policy_coverage(
    policy_id: UUID,
    principal: CurrentPrincipal = Depends(require_roles("customer")),
    db: AsyncSession = Depends(get_db),
) -> PolicyCoverageResponse:
    return await PolicyService(db).get_policy_coverage(principal, policy_id)


@router.get("/policies/{policy_id}/documents", response_model=list[PolicyDocumentResponse])
async def list_policy_documents(
    policy_id: UUID,
    principal: CurrentPrincipal = Depends(require_roles("customer")),
    db: AsyncSession = Depends(get_db),
) -> list[PolicyDocumentResponse]:
    return await PolicyService(db).list_policy_documents(principal, policy_id)


@router.get("/policies/{policy_id}/documents/{document_id}", response_model=PolicyDocumentDownloadResponse)
async def get_policy_document_download(
    policy_id: UUID,
    document_id: UUID,
    request: Request,
    principal: CurrentPrincipal = Depends(require_roles("customer")),
    db: AsyncSession = Depends(get_db),
) -> PolicyDocumentDownloadResponse:
    client_ip = request.client.host if request.client else "unknown"
    return await PolicyService(db, api_origin=_origin(request)).get_policy_document_download(
        principal, policy_id, document_id, ip_hash=hash_ip(client_ip)
    )


@router.post(
    "/policies/{policy_id}/renewal-requests",
    response_model=RenewalRequestResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_renewal_request(
    policy_id: UUID,
    request: Request,
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    principal: CurrentPrincipal = Depends(require_roles("customer")),
    db: AsyncSession = Depends(get_db),
) -> RenewalRequestResponse:
    rate_limiter.check_and_consume(f"pol_renew:{principal.user_id}", limit=10, window_seconds=600)
    client_ip = request.client.host if request.client else "unknown"
    return await PolicyService(db).request_policy_renewal(
        principal, policy_id, idempotency_key=idempotency_key, ip_hash=hash_ip(client_ip)
    )


@router.get("/renewal-requests", response_model=list[RenewalRequestResponse])
async def list_renewal_requests(
    principal: CurrentPrincipal = Depends(require_roles("customer")),
    db: AsyncSession = Depends(get_db),
) -> list[RenewalRequestResponse]:
    rows = await PolicyRepository(db).list_renewal_requests(principal.user_id)
    return [PolicyService._to_renewal_response(r) for r in rows]


@router.get("/renewal-requests/{request_id}", response_model=RenewalRequestResponse)
async def get_renewal_request(
    request_id: UUID,
    principal: CurrentPrincipal = Depends(require_roles("customer")),
    db: AsyncSession = Depends(get_db),
) -> RenewalRequestResponse:
    row = await PolicyRepository(db).get_renewal_request(principal.user_id, request_id)
    if row is None:
        raise AppError("RENEWAL_REQUEST_NOT_FOUND", "Renewal request not found.", status.HTTP_404_NOT_FOUND)
    return PolicyService._to_renewal_response(row)


@router.post(
    "/policies/{policy_id}/change-requests",
    response_model=PolicyChangeRequestResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_change_request(
    policy_id: UUID,
    request: Request,
    payload: PolicyChangeCreateRequest,
    principal: CurrentPrincipal = Depends(require_roles("customer")),
    db: AsyncSession = Depends(get_db),
) -> PolicyChangeRequestResponse:
    rate_limiter.check_and_consume(f"pol_change:{principal.user_id}", limit=15, window_seconds=600)
    client_ip = request.client.host if request.client else "unknown"
    return await PolicyService(db).create_change_request(
        principal, policy_id, payload, ip_hash=hash_ip(client_ip)
    )


@router.get("/policies/{policy_id}/change-requests", response_model=list[PolicyChangeRequestResponse])
async def list_policy_change_requests(
    policy_id: UUID,
    principal: CurrentPrincipal = Depends(require_roles("customer")),
    db: AsyncSession = Depends(get_db),
) -> list[PolicyChangeRequestResponse]:
    rows = await PolicyRepository(db).list_change_requests(principal.user_id, policy_id)
    return [PolicyService._to_change_response(r) for r in rows]


@router.get("/change-requests/{request_id}", response_model=PolicyChangeRequestResponse)
async def get_change_request(
    request_id: UUID,
    principal: CurrentPrincipal = Depends(require_roles("customer")),
    db: AsyncSession = Depends(get_db),
) -> PolicyChangeRequestResponse:
    row = await PolicyRepository(db).get_change_request(principal.user_id, request_id)
    if row is None:
        raise AppError("CHANGE_REQUEST_NOT_FOUND", "Policy change request not found.", status.HTTP_404_NOT_FOUND)
    return PolicyService._to_change_response(row)


@router.post(
    "/policies/{policy_id}/cancellation-requests",
    response_model=PolicyCancellationRequestResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_cancellation_request(
    policy_id: UUID,
    request: Request,
    payload: PolicyCancellationCreateRequest,
    principal: CurrentPrincipal = Depends(require_roles("customer")),
    db: AsyncSession = Depends(get_db),
) -> PolicyCancellationRequestResponse:
    rate_limiter.check_and_consume(f"pol_cancel:{principal.user_id}", limit=10, window_seconds=600)
    client_ip = request.client.host if request.client else "unknown"
    return await PolicyService(db).create_cancellation_request(
        principal, policy_id, payload, ip_hash=hash_ip(client_ip)
    )


@router.get("/policies/{policy_id}/cancellation-requests", response_model=list[PolicyCancellationRequestResponse])
async def list_policy_cancellation_requests(
    policy_id: UUID,
    principal: CurrentPrincipal = Depends(require_roles("customer")),
    db: AsyncSession = Depends(get_db),
) -> list[PolicyCancellationRequestResponse]:
    rows = await PolicyRepository(db).list_cancellation_requests(principal.user_id, policy_id)
    return [PolicyService._to_cancel_response(r) for r in rows]


@router.get("/cancellation-requests/{request_id}", response_model=PolicyCancellationRequestResponse)
async def get_cancellation_request(
    request_id: UUID,
    principal: CurrentPrincipal = Depends(require_roles("customer")),
    db: AsyncSession = Depends(get_db),
) -> PolicyCancellationRequestResponse:
    row = await PolicyRepository(db).get_cancellation_request(principal.user_id, request_id)
    if row is None:
        raise AppError("CANCELLATION_REQUEST_NOT_FOUND", "Cancellation request not found.", status.HTTP_404_NOT_FOUND)
    return PolicyService._to_cancel_response(row)


@router.post("/quotes", response_model=QuoteListResponse, status_code=status.HTTP_201_CREATED)
async def create_quotes(
    request: Request,
    payload: QuoteCreateRequest,
    principal: CurrentPrincipal = Depends(require_roles("customer")),
    db: AsyncSession = Depends(get_db),
) -> QuoteListResponse:
    rate_limiter.check_and_consume(f"quotes_gen:{principal.user_id}", limit=15, window_seconds=600)
    client_ip = request.client.host if request.client else "unknown"
    return await PolicyService(db).generate_quotes(principal, payload, ip_hash=hash_ip(client_ip))


@router.get("/quotes", response_model=QuoteListResponse)
async def list_quotes(
    principal: CurrentPrincipal = Depends(require_roles("customer")),
    db: AsyncSession = Depends(get_db),
) -> QuoteListResponse:
    return await PolicyService(db).list_quotes(principal)


@router.get("/quotes/{quote_id}", response_model=QuoteResponse)
async def get_quote(
    quote_id: UUID,
    principal: CurrentPrincipal = Depends(require_roles("customer")),
    db: AsyncSession = Depends(get_db),
) -> QuoteResponse:
    return await PolicyService(db).get_quote(principal, quote_id)


@router.post("/quotes/compare", response_model=QuoteCompareResponse)
async def compare_quotes(
    payload: QuoteCompareRequest,
    principal: CurrentPrincipal = Depends(require_roles("customer")),
    db: AsyncSession = Depends(get_db),
) -> QuoteCompareResponse:
    return await PolicyService(db).compare_quotes(principal, payload)


@router.post("/quotes/{quote_id}/accept", response_model=QuoteResponse)
async def accept_quote(
    quote_id: UUID,
    principal: CurrentPrincipal = Depends(require_roles("customer")),
    db: AsyncSession = Depends(get_db),
) -> QuoteResponse:
    return await PolicyService(db).accept_quote(principal, quote_id)


@router.post("/proposals", response_model=ProposalResponse, status_code=status.HTTP_201_CREATED)
async def create_proposal(
    request: Request,
    payload: ProposalCreateRequest,
    principal: CurrentPrincipal = Depends(require_roles("customer")),
    db: AsyncSession = Depends(get_db),
) -> ProposalResponse:
    rate_limiter.check_and_consume(f"pol_proposal:{principal.user_id}", limit=15, window_seconds=600)
    client_ip = request.client.host if request.client else "unknown"
    return await PolicyService(db).create_proposal(principal, payload, ip_hash=hash_ip(client_ip))


@router.get("/proposals/{proposal_id}", response_model=ProposalResponse)
async def get_proposal(
    proposal_id: UUID,
    principal: CurrentPrincipal = Depends(require_roles("customer")),
    db: AsyncSession = Depends(get_db),
) -> ProposalResponse:
    return await PolicyService(db).get_proposal(principal, proposal_id)


@router.get("/proposals/{proposal_id}/status", response_model=ProposalResponse)
async def get_proposal_status(
    proposal_id: UUID,
    principal: CurrentPrincipal = Depends(require_roles("customer")),
    db: AsyncSession = Depends(get_db),
) -> ProposalResponse:
    return await PolicyService(db).get_proposal(principal, proposal_id)
