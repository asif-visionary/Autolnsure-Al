"""FastAPI routes for the Life Insurance Management Module."""

from typing import Any
from uuid import UUID

from fastapi import APIRouter, Depends, Header, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.logging import hash_ip
from app.core.rate_limit import rate_limiter
from app.core.security import CurrentPrincipal, require_roles
from app.modules.life.schemas import (
    AdminLifeProductUpsertRequest,
    LifeApplicationCreateRequest,
    LifeAssistantChatRequest,
    LifeAssistantChatResponse,
    LifeClaimCreateRequest,
    LifeClaimDocumentResponse,
    LifeClaimDocumentUploadRequest,
    LifeClaimResponse,
    LifeCompareRequest,
    LifeCoverCalcRequest,
    LifeCoverCalcResponse,
    LifeNomineeInput,
    LifeNomineeResponse,
    LifePolicyResponse,
    LifeProductResponse,
    LifeTaxEstimateRequest,
    LifeTaxEstimateResponse,
    TermPremiumCalcRequest,
    TermPremiumCalcResponse,
)
from app.modules.life.service import LifeInsuranceService

router = APIRouter(tags=["Life Insurance"])


@router.get("/life/products", response_model=list[LifeProductResponse])
async def list_life_products(
    product_category: str | None = None,
    db: AsyncSession = Depends(get_db),
) -> list[LifeProductResponse]:
    return await LifeInsuranceService(db).list_products(product_category=product_category)


@router.get("/life/products/{product_id}", response_model=LifeProductResponse)
async def get_life_product(
    product_id: UUID,
    db: AsyncSession = Depends(get_db),
) -> LifeProductResponse:
    return await LifeInsuranceService(db).get_product(product_id)


@router.post("/life/calculator/premium", response_model=TermPremiumCalcResponse)
async def calculate_term_premium(
    payload: TermPremiumCalcRequest,
    db: AsyncSession = Depends(get_db),
) -> TermPremiumCalcResponse:
    return await LifeInsuranceService(db).calculate_term_premium(payload)


@router.post("/life/calculator/coverage", response_model=LifeCoverCalcResponse)
async def calculate_life_cover(
    payload: LifeCoverCalcRequest,
    db: AsyncSession = Depends(get_db),
) -> LifeCoverCalcResponse:
    return LifeInsuranceService(db).calculate_life_cover(payload)


@router.post("/life/plans/compare", response_model=list[LifeProductResponse])
async def compare_life_plans(
    payload: LifeCompareRequest,
    db: AsyncSession = Depends(get_db),
) -> list[LifeProductResponse]:
    return await LifeInsuranceService(db).compare_plans(payload.product_ids)


@router.post(
    "/life/applications",
    response_model=LifePolicyResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_life_application(
    payload: LifeApplicationCreateRequest,
    idempotency_key: str = Header(..., alias="Idempotency-Key"),
    principal: CurrentPrincipal = Depends(require_roles("customer")),
    db: AsyncSession = Depends(get_db),
) -> LifePolicyResponse:
    rate_limiter.check_and_consume(f"life-app:{principal.user_id}", limit=15, window_seconds=600)
    return await LifeInsuranceService(db).submit_application(
        principal, payload, idempotency_key=idempotency_key
    )


@router.get("/life/policies", response_model=list[LifePolicyResponse])
async def list_my_life_policies(
    principal: CurrentPrincipal = Depends(require_roles("customer")),
    db: AsyncSession = Depends(get_db),
) -> list[LifePolicyResponse]:
    return await LifeInsuranceService(db).list_policies(principal)


@router.get("/life/policies/{policy_id}", response_model=LifePolicyResponse)
async def get_my_life_policy(
    policy_id: UUID,
    principal: CurrentPrincipal = Depends(require_roles("customer")),
    db: AsyncSession = Depends(get_db),
) -> LifePolicyResponse:
    return await LifeInsuranceService(db).get_policy(principal, policy_id)


@router.post(
    "/life/policies/{policy_id}/nominees",
    response_model=LifeNomineeResponse,
    status_code=status.HTTP_201_CREATED,
)
async def add_life_nominee(
    policy_id: UUID,
    payload: LifeNomineeInput,
    principal: CurrentPrincipal = Depends(require_roles("customer")),
    db: AsyncSession = Depends(get_db),
) -> LifeNomineeResponse:
    return await LifeInsuranceService(db).add_or_update_nominee(principal, policy_id, payload)


@router.put("/life/policies/{policy_id}/nominees/{nominee_id}", response_model=LifeNomineeResponse)
async def update_life_nominee(
    policy_id: UUID,
    nominee_id: UUID,
    payload: LifeNomineeInput,
    principal: CurrentPrincipal = Depends(require_roles("customer")),
    db: AsyncSession = Depends(get_db),
) -> LifeNomineeResponse:
    return await LifeInsuranceService(db).add_or_update_nominee(
        principal, policy_id, payload, nominee_id=nominee_id
    )


@router.post(
    "/life/claims",
    response_model=LifeClaimResponse,
    status_code=status.HTTP_201_CREATED,
)
async def submit_life_claim(
    payload: LifeClaimCreateRequest,
    principal: CurrentPrincipal = Depends(require_roles("customer")),
    db: AsyncSession = Depends(get_db),
) -> LifeClaimResponse:
    return await LifeInsuranceService(db).submit_death_claim(principal, payload)


@router.get("/life/claims", response_model=list[LifeClaimResponse])
async def list_my_life_claims(
    principal: CurrentPrincipal = Depends(require_roles("customer")),
    db: AsyncSession = Depends(get_db),
) -> list[LifeClaimResponse]:
    return await LifeInsuranceService(db).list_claims(principal)


@router.post(
    "/life/claims/{claim_id}/documents",
    response_model=LifeClaimDocumentResponse,
    status_code=status.HTTP_201_CREATED,
)
async def upload_life_claim_document(
    claim_id: UUID,
    payload: LifeClaimDocumentUploadRequest,
    principal: CurrentPrincipal = Depends(require_roles("customer")),
    db: AsyncSession = Depends(get_db),
) -> LifeClaimDocumentResponse:
    return await LifeInsuranceService(db).upload_claim_document(
        principal,
        claim_id,
        document_category=payload.document_category,
        original_filename=payload.original_filename,
        content_type=payload.content_type,
        file_base64=payload.file_base64,
    )


@router.post("/life/tax/estimate", response_model=LifeTaxEstimateResponse)
async def estimate_life_tax(
    payload: LifeTaxEstimateRequest,
    db: AsyncSession = Depends(get_db),
) -> LifeTaxEstimateResponse:
    return LifeInsuranceService(db).estimate_life_tax(payload)


@router.post("/life/assistant/chat", response_model=LifeAssistantChatResponse)
async def life_assistant_chat(
    payload: LifeAssistantChatRequest,
    request: Request,
    db: AsyncSession = Depends(get_db),
) -> LifeAssistantChatResponse:
    client_ip = request.client.host if request.client else "unknown"
    rate_limiter.check_and_consume(f"life_kb_chat:{hash_ip(client_ip)}", limit=30, window_seconds=60)
    return LifeInsuranceService(db).chat_life_assistant(payload.message, payload.language)


@router.post(
    "/admin/life/products",
    response_model=LifeProductResponse,
    status_code=status.HTTP_201_CREATED,
)
async def admin_create_life_product(
    payload: AdminLifeProductUpsertRequest,
    principal: CurrentPrincipal = Depends(require_roles("admin")),
    db: AsyncSession = Depends(get_db),
) -> LifeProductResponse:
    return await LifeInsuranceService(db).admin_upsert_product(principal, payload)


@router.put("/admin/life/products/{product_id}", response_model=LifeProductResponse)
async def admin_update_life_product(
    product_id: UUID,
    payload: AdminLifeProductUpsertRequest,
    principal: CurrentPrincipal = Depends(require_roles("admin")),
    db: AsyncSession = Depends(get_db),
) -> LifeProductResponse:
    return await LifeInsuranceService(db).admin_upsert_product(
        principal, payload, product_id=product_id
    )


@router.get("/admin/life/claims")
async def admin_list_life_claims(
    _principal: CurrentPrincipal = Depends(require_roles("admin")),
    db: AsyncSession = Depends(get_db),
) -> list[dict[str, Any]]:
    return await LifeInsuranceService(db).admin_list_claims()
