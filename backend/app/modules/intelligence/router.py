"""Phase 5 Claim Amount Prediction, Model Health & Internal ML Administration Routes."""

import hmac
from uuid import UUID

from fastapi import APIRouter, Depends, Header, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.database import get_db
from app.core.exceptions import AppError
from app.core.rate_limit import rate_limiter
from app.core.security import CurrentPrincipal, require_roles
from app.modules.intelligence.schemas import (
    ClaimModelStatusResponse,
    ClaimPredictionResponse,
    InternalModelRegisterRequest,
    InternalOutcomeRecordRequest,
)
from app.modules.intelligence.service import IntelligenceService

router = APIRouter(tags=["Phase 5 AI Claim Prediction"])


def _verify_internal_token(x_internal_service_token: str = Header(default="", alias="X-Internal-Service-Token")) -> None:
    expected = get_settings().internal_service_token
    if not x_internal_service_token or not hmac.compare_digest(x_internal_service_token, expected):
        raise AppError("FORBIDDEN_INTERNAL_ENDPOINT", "Internal service authorization required.", status.HTTP_403_FORBIDDEN)


@router.get("/customer/claim-models/status", response_model=ClaimModelStatusResponse)
async def get_customer_claim_model_status(
    principal: CurrentPrincipal = Depends(require_roles("customer")),
    db: AsyncSession = Depends(get_db),
) -> ClaimModelStatusResponse:
    _ = principal
    return await IntelligenceService(db).get_model_status()


@router.post(
    "/customer/claims/{claim_id}/predictions/claim-amount",
    response_model=ClaimPredictionResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_claim_amount_prediction(
    claim_id: UUID,
    request: Request,
    principal: CurrentPrincipal = Depends(require_roles("customer")),
    db: AsyncSession = Depends(get_db),
) -> ClaimPredictionResponse:
    _ = request
    rate_limiter.check_and_consume(f"clm_pred:{principal.user_id}", limit=20, window_seconds=600)
    return await IntelligenceService(db).generate_claim_prediction(principal, claim_id)


@router.get("/customer/claims/{claim_id}/predictions", response_model=list[ClaimPredictionResponse])
async def list_claim_predictions(
    claim_id: UUID,
    principal: CurrentPrincipal = Depends(require_roles("customer")),
    db: AsyncSession = Depends(get_db),
) -> list[ClaimPredictionResponse]:
    return await IntelligenceService(db).list_predictions(principal, claim_id)


@router.get(
    "/customer/claims/{claim_id}/predictions/{prediction_id}",
    response_model=ClaimPredictionResponse,
)
async def get_claim_prediction_detail(
    claim_id: UUID,
    prediction_id: UUID,
    principal: CurrentPrincipal = Depends(require_roles("customer")),
    db: AsyncSession = Depends(get_db),
) -> ClaimPredictionResponse:
    return await IntelligenceService(db).get_prediction(principal, claim_id, prediction_id)


# Protected internal ML administration & monitoring routes
@router.get(
    "/internal/claim-models/status",
    response_model=ClaimModelStatusResponse,
    dependencies=[Depends(_verify_internal_token)],
    tags=["Internal ML Registry"],
)
async def internal_claim_model_status(db: AsyncSession = Depends(get_db)) -> ClaimModelStatusResponse:
    return await IntelligenceService(db).get_model_status()


@router.post(
    "/internal/claim-models/register",
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(_verify_internal_token)],
    tags=["Internal ML Registry"],
)
async def internal_register_claim_model(
    payload: InternalModelRegisterRequest,
    db: AsyncSession = Depends(get_db),
) -> dict[str, str]:
    return await IntelligenceService(db).register_model_version_internal(payload)


@router.post(
    "/internal/claim-predictions/{prediction_id}/outcome",
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(_verify_internal_token)],
    tags=["Internal ML Registry"],
)
async def internal_record_prediction_outcome(
    prediction_id: UUID,
    payload: InternalOutcomeRecordRequest,
    db: AsyncSession = Depends(get_db),
) -> dict[str, int | str | None]:
    return await IntelligenceService(db).record_outcome_internal(prediction_id, payload)
