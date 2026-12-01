"""Role-restricted Staff, Fraud, Finance, and Admin API routes."""

from uuid import UUID

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.security import CurrentPrincipal, require_roles
from app.modules.staff.schemas import (
    AdminOverviewResponse,
    FinanceReserveOverviewResponse,
    FraudRiskAssessmentItem,
    StaffClaimDecisionRequest,
    StaffClaimDecisionResponse,
    StaffClaimQueueItem,
)
from app.modules.staff.service import StaffPortalService

router = APIRouter(prefix="/staff", tags=["Staff & Admin Portals"])


@router.get("/claims", response_model=list[StaffClaimQueueItem])
async def list_staff_claims(
    limit: int = Query(default=50, ge=1, le=200),
    _principal: CurrentPrincipal = Depends(require_roles("claims_officer", "admin")),
    db: AsyncSession = Depends(get_db),
) -> list[StaffClaimQueueItem]:
    return await StaffPortalService(db).list_claims_queue(limit=limit)


@router.post("/claims/{claim_id}/decision", response_model=StaffClaimDecisionResponse)
async def decide_staff_claim(
    claim_id: UUID,
    payload: StaffClaimDecisionRequest,
    principal: CurrentPrincipal = Depends(require_roles("claims_officer", "admin")),
    db: AsyncSession = Depends(get_db),
) -> StaffClaimDecisionResponse:
    return await StaffPortalService(db).record_claim_decision(claim_id, payload, principal)


@router.get("/fraud/assessments", response_model=list[FraudRiskAssessmentItem])
async def list_fraud_assessments(
    limit: int = Query(default=50, ge=1, le=200),
    _principal: CurrentPrincipal = Depends(
        require_roles("fraud_investigator", "claims_officer", "admin")
    ),
    db: AsyncSession = Depends(get_db),
) -> list[FraudRiskAssessmentItem]:
    return await StaffPortalService(db).list_fraud_assessments(limit=limit)


@router.get("/finance/reserves", response_model=FinanceReserveOverviewResponse)
async def get_finance_reserves(
    _principal: CurrentPrincipal = Depends(require_roles("finance_manager", "admin")),
    db: AsyncSession = Depends(get_db),
) -> FinanceReserveOverviewResponse:
    return await StaffPortalService(db).get_finance_reserves()


@router.get("/admin/overview", response_model=AdminOverviewResponse)
async def get_admin_overview(
    _principal: CurrentPrincipal = Depends(require_roles("admin")),
    db: AsyncSession = Depends(get_db),
) -> AdminOverviewResponse:
    return await StaffPortalService(db).get_admin_overview()
