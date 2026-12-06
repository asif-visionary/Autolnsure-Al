"""FastAPI routes for the Motor Insurance Claims Officer Assessment System."""

from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.exceptions import AppError
from app.modules.motor.assessments.models import MotorClaimAssessment
from app.modules.motor.assessments.schemas import (
    AdminMotorAssessmentsOverviewResponse,
    AssessmentAmendmentCreateRequest,
    AssessmentAmendmentResponse,
    AssessmentDraftCreateRequest,
    AssessmentEvidenceCreateRequest,
    AssessmentEvidenceResponse,
    AssessmentSubmitRequest,
    MotorClaimAssessmentItemResponse,
    MotorClaimAssessmentWorkspaceResponse,
    SupervisorReturnAssessmentRequest,
)
from app.modules.motor.assessments.service import MotorClaimAssessmentService
from app.modules.staff.rbac import StaffPrincipal, require_staff_permissions

router = APIRouter(tags=["Motor Claims Officer Assessments"])


@router.get(
    "/staff/motor/claims/{claim_id}/assessment",
    response_model=MotorClaimAssessmentWorkspaceResponse,
)
async def get_motor_claim_assessment_workspace(
    claim_id: UUID,
    staff: StaffPrincipal = Depends(require_staff_permissions("claims.read")),
    db: AsyncSession = Depends(get_db),
) -> MotorClaimAssessmentWorkspaceResponse:
    return await MotorClaimAssessmentService(db).get_workspace(staff, claim_id)


@router.get(
    "/staff/motor/claims/{claim_id}/assessment/history",
    response_model=list[MotorClaimAssessmentItemResponse],
)
async def get_motor_claim_assessment_history(
    claim_id: UUID,
    staff: StaffPrincipal = Depends(require_staff_permissions("claims.read")),
    db: AsyncSession = Depends(get_db),
) -> list[MotorClaimAssessmentItemResponse]:
    return await MotorClaimAssessmentService(db).get_history(staff, claim_id)


@router.post(
    "/staff/motor/claims/{claim_id}/assessment/draft",
    response_model=MotorClaimAssessmentItemResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_motor_claim_assessment_draft(
    claim_id: UUID,
    payload: AssessmentDraftCreateRequest,
    staff: StaffPrincipal = Depends(require_staff_permissions("claims.read")),
    db: AsyncSession = Depends(get_db),
) -> MotorClaimAssessmentItemResponse:
    return await MotorClaimAssessmentService(db).create_or_update_draft(staff, claim_id, payload)


@router.patch(
    "/staff/motor/assessments/{assessment_id}/draft",
    response_model=MotorClaimAssessmentItemResponse,
)
async def update_motor_claim_assessment_draft(
    assessment_id: UUID,
    payload: AssessmentDraftCreateRequest,
    staff: StaffPrincipal = Depends(require_staff_permissions("claims.read")),
    db: AsyncSession = Depends(get_db),
) -> MotorClaimAssessmentItemResponse:
    assess = await db.scalar(
        select(MotorClaimAssessment).where(MotorClaimAssessment.id == assessment_id)
    )
    if assess is None:
        raise AppError("ASSESSMENT_NOT_FOUND", "Assessment not found.", status.HTTP_404_NOT_FOUND)
    return await MotorClaimAssessmentService(db).create_or_update_draft(
        staff, assess.claim_id, payload, assessment_id=assessment_id
    )


@router.post(
    "/staff/motor/assessments/{assessment_id}/submit",
    response_model=MotorClaimAssessmentItemResponse,
)
async def submit_motor_claim_assessment(
    assessment_id: UUID,
    payload: AssessmentSubmitRequest,
    staff: StaffPrincipal = Depends(require_staff_permissions("claims.read")),
    db: AsyncSession = Depends(get_db),
) -> MotorClaimAssessmentItemResponse:
    return await MotorClaimAssessmentService(db).submit_assessment(staff, assessment_id, payload)


@router.post(
    "/staff/motor/assessments/{assessment_id}/amendments",
    response_model=AssessmentAmendmentResponse,
    status_code=status.HTTP_201_CREATED,
)
async def add_motor_claim_assessment_amendment(
    assessment_id: UUID,
    payload: AssessmentAmendmentCreateRequest,
    staff: StaffPrincipal = Depends(require_staff_permissions("claims.read")),
    db: AsyncSession = Depends(get_db),
) -> AssessmentAmendmentResponse:
    return await MotorClaimAssessmentService(db).add_amendment(staff, assessment_id, payload)


@router.post(
    "/staff/motor/assessments/{assessment_id}/evidence",
    response_model=AssessmentEvidenceResponse,
    status_code=status.HTTP_201_CREATED,
)
async def add_motor_claim_assessment_evidence(
    assessment_id: UUID,
    payload: AssessmentEvidenceCreateRequest,
    staff: StaffPrincipal = Depends(require_staff_permissions("claims.read")),
    db: AsyncSession = Depends(get_db),
) -> AssessmentEvidenceResponse:
    return await MotorClaimAssessmentService(db).add_evidence(staff, assessment_id, payload)


@router.get("/admin/motor/assessments", response_model=AdminMotorAssessmentsOverviewResponse)
async def list_admin_motor_assessments(
    status_filter: str | None = Query(default=None),
    _staff: StaffPrincipal = Depends(require_staff_permissions("admin.staff.manage")),
    db: AsyncSession = Depends(get_db),
) -> AdminMotorAssessmentsOverviewResponse:
    return await MotorClaimAssessmentService(db).admin_list_assessments(status_filter=status_filter)


@router.get(
    "/admin/motor/assessments/{assessment_id}",
    response_model=MotorClaimAssessmentItemResponse,
)
async def get_admin_motor_assessment_detail(
    assessment_id: UUID,
    _staff: StaffPrincipal = Depends(require_staff_permissions("admin.staff.manage")),
    db: AsyncSession = Depends(get_db),
) -> MotorClaimAssessmentItemResponse:
    return await MotorClaimAssessmentService(db).admin_get_assessment(assessment_id)


@router.post(
    "/admin/motor/assessments/{assessment_id}/return",
    response_model=MotorClaimAssessmentItemResponse,
)
async def return_admin_motor_assessment(
    assessment_id: UUID,
    payload: SupervisorReturnAssessmentRequest,
    staff: StaffPrincipal = Depends(require_staff_permissions("admin.staff.manage")),
    db: AsyncSession = Depends(get_db),
) -> MotorClaimAssessmentItemResponse:
    return await MotorClaimAssessmentService(db).admin_return_assessment(staff, assessment_id, payload)
