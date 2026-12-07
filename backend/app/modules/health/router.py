"""FastAPI routes for the Health Insurance Management Module."""

from typing import Any
from uuid import UUID

from fastapi import APIRouter, Depends, Header, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.logging import hash_ip
from app.core.rate_limit import rate_limiter
from app.core.security import CurrentPrincipal, require_roles
from app.modules.health.schemas import (
    AdminHealthProductUpsertRequest,
    HealthAssistantChatRequest,
    HealthAssistantChatResponse,
    HealthClaimCreateRequest,
    HealthClaimDocumentResponse,
    HealthClaimDocumentUploadRequest,
    HealthClaimResponse,
    HealthCompareRequest,
    HealthPolicyApplyRequest,
    HealthPolicyResponse,
    HealthProductResponse,
    HealthQuoteEstimateRequest,
    HealthQuoteEstimateResponse,
    HealthTaxEstimateRequest,
    HealthTaxEstimateResponse,
)
from app.modules.health.service import HealthInsuranceService

router = APIRouter(tags=["Health Insurance"])


@router.get("/health/products", response_model=list[HealthProductResponse])
async def list_health_products(
    product_type: str | None = None,
    db: AsyncSession = Depends(get_db),
) -> list[HealthProductResponse]:
    return await HealthInsuranceService(db).list_products(product_type=product_type)


@router.get("/health/products/{product_id}", response_model=HealthProductResponse)
async def get_health_product(
    product_id: UUID,
    db: AsyncSession = Depends(get_db),
) -> HealthProductResponse:
    return await HealthInsuranceService(db).get_product(product_id)


@router.post("/health/quotes/estimate", response_model=HealthQuoteEstimateResponse)
async def estimate_health_quotes(
    payload: HealthQuoteEstimateRequest,
    db: AsyncSession = Depends(get_db),
) -> HealthQuoteEstimateResponse:
    return await HealthInsuranceService(db).estimate_and_recommend(payload)


@router.post("/health/plans/compare", response_model=list[HealthProductResponse])
async def compare_health_plans(
    payload: HealthCompareRequest,
    db: AsyncSession = Depends(get_db),
) -> list[HealthProductResponse]:
    return await HealthInsuranceService(db).compare_plans(payload.product_ids)


@router.post(
    "/health/policies/apply",
    response_model=HealthPolicyResponse,
    status_code=status.HTTP_201_CREATED,
)
async def apply_health_policy(
    payload: HealthPolicyApplyRequest,
    idempotency_key: str = Header(..., alias="Idempotency-Key"),
    principal: CurrentPrincipal = Depends(require_roles("customer")),
    db: AsyncSession = Depends(get_db),
) -> HealthPolicyResponse:
    rate_limiter.check_and_consume(f"health-apply:{principal.user_id}", limit=15, window_seconds=600)
    return await HealthInsuranceService(db).apply_policy(
        principal, payload, idempotency_key=idempotency_key
    )


@router.get("/health/policies", response_model=list[HealthPolicyResponse])
async def list_my_health_policies(
    principal: CurrentPrincipal = Depends(require_roles("customer")),
    db: AsyncSession = Depends(get_db),
) -> list[HealthPolicyResponse]:
    return await HealthInsuranceService(db).list_policies(principal)


@router.get("/health/policies/{policy_id}", response_model=HealthPolicyResponse)
async def get_my_health_policy(
    policy_id: UUID,
    principal: CurrentPrincipal = Depends(require_roles("customer")),
    db: AsyncSession = Depends(get_db),
) -> HealthPolicyResponse:
    return await HealthInsuranceService(db).get_policy(principal, policy_id)


@router.post("/health/policies/{policy_id}/renew", response_model=HealthPolicyResponse)
async def renew_my_health_policy(
    policy_id: UUID,
    principal: CurrentPrincipal = Depends(require_roles("customer")),
    db: AsyncSession = Depends(get_db),
) -> HealthPolicyResponse:
    return await HealthInsuranceService(db).renew_policy(principal, policy_id)


@router.post(
    "/health/claims",
    response_model=HealthClaimResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_health_claim(
    payload: HealthClaimCreateRequest,
    principal: CurrentPrincipal = Depends(require_roles("customer")),
    db: AsyncSession = Depends(get_db),
) -> HealthClaimResponse:
    return await HealthInsuranceService(db).submit_claim(principal, payload)


@router.get("/health/claims", response_model=list[HealthClaimResponse])
async def list_my_health_claims(
    principal: CurrentPrincipal = Depends(require_roles("customer")),
    db: AsyncSession = Depends(get_db),
) -> list[HealthClaimResponse]:
    return await HealthInsuranceService(db).list_claims(principal)


@router.get("/health/claims/{claim_id}", response_model=HealthClaimResponse)
async def get_my_health_claim(
    claim_id: UUID,
    principal: CurrentPrincipal = Depends(require_roles("customer")),
    db: AsyncSession = Depends(get_db),
) -> HealthClaimResponse:
    return await HealthInsuranceService(db).get_claim(principal, claim_id)


@router.post(
    "/health/claims/{claim_id}/documents",
    response_model=HealthClaimDocumentResponse,
    status_code=status.HTTP_201_CREATED,
)
async def upload_health_claim_document(
    claim_id: UUID,
    payload: HealthClaimDocumentUploadRequest,
    principal: CurrentPrincipal = Depends(require_roles("customer")),
    db: AsyncSession = Depends(get_db),
) -> HealthClaimDocumentResponse:
    return await HealthInsuranceService(db).upload_claim_document(
        principal,
        claim_id,
        document_category=payload.document_category,
        original_filename=payload.original_filename,
        content_type=payload.content_type,
        file_base64=payload.file_base64,
    )


@router.post("/health/tax/estimate", response_model=HealthTaxEstimateResponse)
async def estimate_health_tax(
    payload: HealthTaxEstimateRequest,
    db: AsyncSession = Depends(get_db),
) -> HealthTaxEstimateResponse:
    return HealthInsuranceService(db).estimate_tax_deduction(payload)


@router.post("/health/assistant/chat", response_model=HealthAssistantChatResponse)
async def health_assistant_chat(
    payload: HealthAssistantChatRequest,
    request: Request,
    db: AsyncSession = Depends(get_db),
) -> HealthAssistantChatResponse:
    client_ip = request.client.host if request.client else "unknown"
    rate_limiter.check_and_consume(f"health_kb_chat:{hash_ip(client_ip)}", limit=30, window_seconds=60)
    return HealthInsuranceService(db).chat_health_assistant(payload.message, payload.language)


@router.post(
    "/admin/health/products",
    response_model=HealthProductResponse,
    status_code=status.HTTP_201_CREATED,
)
async def admin_create_health_product(
    payload: AdminHealthProductUpsertRequest,
    principal: CurrentPrincipal = Depends(require_roles("admin")),
    db: AsyncSession = Depends(get_db),
) -> HealthProductResponse:
    return await HealthInsuranceService(db).admin_upsert_product(principal, payload)


@router.put("/admin/health/products/{product_id}", response_model=HealthProductResponse)
async def admin_update_health_product(
    product_id: UUID,
    payload: AdminHealthProductUpsertRequest,
    principal: CurrentPrincipal = Depends(require_roles("admin")),
    db: AsyncSession = Depends(get_db),
) -> HealthProductResponse:
    return await HealthInsuranceService(db).admin_upsert_product(principal, payload, product_id=product_id)


@router.get("/admin/health/claims")
async def admin_list_health_claims(
    _principal: CurrentPrincipal = Depends(require_roles("admin")),
    db: AsyncSession = Depends(get_db),
) -> list[dict[str, Any]]:
    return await HealthInsuranceService(db).admin_list_claims()
