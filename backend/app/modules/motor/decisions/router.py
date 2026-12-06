"""FastAPI routes for Authorised Motor Claim Decisions, Maker-Checker Approvals, Audit History & Insurer Referrals."""

from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.exceptions import AppError
from app.modules.motor.decisions.models import MotorClaimDecisionRecord
from app.modules.motor.decisions.schemas import (
    DecisionApprovalRequest,
    DecisionDraftRequest,
    DecisionQueueResponse,
    DecisionReturnRequest,
    DecisionReviewWorkspaceResponse,
    DecisionSubmitRequest,
    InsurerDecisionResponse,
    InsurerReferralRequest,
    MotorClaimDecisionResponse,
)
from app.modules.motor.decisions.service import MotorClaimDecisionService
from app.modules.staff.rbac import StaffPrincipal, require_staff_permissions

router = APIRouter(tags=["Motor Authorised Claim Decisions"])


def _req_id(request: Request) -> str | None:
    return getattr(request.state, "request_id", None)


@router.get("/staff/motor/decisions", response_model=DecisionQueueResponse)
async def list_motor_decision_queue(
    status_filter: str | None = Query(default=None),
    claim_reference: str | None = Query(default=None),
    staff: StaffPrincipal = Depends(require_staff_permissions("claims.decide")),
    db: AsyncSession = Depends(get_db),
) -> DecisionQueueResponse:
    return await MotorClaimDecisionService(db).get_decision_queue(
        staff, status_filter=status_filter, claim_reference=claim_reference
    )


@router.get(
    "/staff/motor/claims/{claim_id}/decision-review",
    response_model=DecisionReviewWorkspaceResponse,
)
async def get_motor_decision_review_workspace(
    claim_id: UUID,
    request: Request,
    staff: StaffPrincipal = Depends(require_staff_permissions("claims.decide")),
    db: AsyncSession = Depends(get_db),
) -> DecisionReviewWorkspaceResponse:
    return await MotorClaimDecisionService(db).get_review_workspace(
        staff, claim_id, request_id=_req_id(request)
    )


@router.post(
    "/staff/motor/claims/{claim_id}/decisions/draft",
    response_model=MotorClaimDecisionResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_motor_decision_draft(
    claim_id: UUID,
    payload: DecisionDraftRequest,
    request: Request,
    staff: StaffPrincipal = Depends(require_staff_permissions("claims.decide")),
    db: AsyncSession = Depends(get_db),
) -> MotorClaimDecisionResponse:
    return await MotorClaimDecisionService(db).save_draft(
        staff, claim_id, payload, request_id=_req_id(request)
    )


@router.patch(
    "/staff/motor/decisions/{decision_id}/draft",
    response_model=MotorClaimDecisionResponse,
)
async def update_motor_decision_draft(
    decision_id: UUID,
    payload: DecisionDraftRequest,
    request: Request,
    staff: StaffPrincipal = Depends(require_staff_permissions("claims.decide")),
    db: AsyncSession = Depends(get_db),
) -> MotorClaimDecisionResponse:
    dec = await db.scalar(
        select(MotorClaimDecisionRecord).where(MotorClaimDecisionRecord.id == decision_id)
    )
    if dec is None:
        raise AppError("DECISION_NOT_FOUND", "Decision record not found.", status.HTTP_404_NOT_FOUND)
    return await MotorClaimDecisionService(db).save_draft(
        staff, dec.claim_id, payload, decision_id=decision_id, request_id=_req_id(request)
    )


@router.post(
    "/staff/motor/decisions/{decision_id}/submit",
    response_model=MotorClaimDecisionResponse,
)
async def submit_motor_decision(
    decision_id: UUID,
    payload: DecisionSubmitRequest,
    request: Request,
    staff: StaffPrincipal = Depends(require_staff_permissions("claims.decide")),
    db: AsyncSession = Depends(get_db),
) -> MotorClaimDecisionResponse:
    return await MotorClaimDecisionService(db).submit_decision(
        staff, decision_id, payload, request_id=_req_id(request)
    )


@router.post(
    "/staff/motor/decisions/{decision_id}/approve",
    response_model=MotorClaimDecisionResponse,
)
async def approve_pending_motor_decision(
    decision_id: UUID,
    payload: DecisionApprovalRequest,
    request: Request,
    staff: StaffPrincipal = Depends(require_staff_permissions("claims.decide")),
    db: AsyncSession = Depends(get_db),
) -> MotorClaimDecisionResponse:
    return await MotorClaimDecisionService(db).approve_pending_decision(
        staff, decision_id, payload, request_id=_req_id(request)
    )


@router.post(
    "/staff/motor/decisions/{decision_id}/return",
    response_model=MotorClaimDecisionResponse,
)
async def return_motor_decision(
    decision_id: UUID,
    payload: DecisionReturnRequest,
    request: Request,
    staff: StaffPrincipal = Depends(require_staff_permissions("claims.decide")),
    db: AsyncSession = Depends(get_db),
) -> MotorClaimDecisionResponse:
    return await MotorClaimDecisionService(db).return_decision(
        staff, decision_id, payload, request_id=_req_id(request)
    )


@router.post(
    "/staff/motor/decisions/{decision_id}/refer-to-insurer",
    response_model=MotorClaimDecisionResponse,
)
async def refer_motor_decision_to_insurer(
    decision_id: UUID,
    payload: InsurerReferralRequest,
    request: Request,
    staff: StaffPrincipal = Depends(require_staff_permissions("claims.decide")),
    db: AsyncSession = Depends(get_db),
) -> MotorClaimDecisionResponse:
    return await MotorClaimDecisionService(db).refer_to_insurer(
        staff, decision_id, payload, request_id=_req_id(request)
    )


@router.get(
    "/motor/claims/{claim_id}/decision-history",
    response_model=list[MotorClaimDecisionResponse],
)
async def get_motor_claim_decision_history(
    claim_id: UUID,
    _staff: StaffPrincipal = Depends(require_staff_permissions("claims.read")),
    db: AsyncSession = Depends(get_db),
) -> list[MotorClaimDecisionResponse]:
    return await MotorClaimDecisionService(db).get_history(claim_id)


@router.get("/motor/decisions/{decision_id}", response_model=MotorClaimDecisionResponse)
async def get_motor_decision_detail(
    decision_id: UUID,
    _staff: StaffPrincipal = Depends(require_staff_permissions("claims.read")),
    db: AsyncSession = Depends(get_db),
) -> MotorClaimDecisionResponse:
    return await MotorClaimDecisionService(db).get_decision_detail(decision_id)


@router.get(
    "/admin/motor/claims/{claim_id}/insurer-decision",
    response_model=list[InsurerDecisionResponse],
)
async def get_admin_insurer_decision_records(
    claim_id: UUID,
    _staff: StaffPrincipal = Depends(require_staff_permissions("admin.staff.manage")),
    db: AsyncSession = Depends(get_db),
) -> list[InsurerDecisionResponse]:
    return await MotorClaimDecisionService(db).get_insurer_decision(claim_id)
