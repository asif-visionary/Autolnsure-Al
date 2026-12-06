"""FastAPI routes for the Fraud Analyst Investigation & Review System."""

from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.modules.fraud.schemas import (
    AdminFraudAssignRequest,
    FraudAssistantDraftResponse,
    FraudCompleteRequest,
    FraudDraftUpdateRequest,
    FraudEscalateRequest,
    FraudEvidenceCreateRequest,
    FraudEvidenceResponse,
    FraudInvestigationDashboardResponse,
    FraudInvestigationDetailResponse,
    FraudInvestigationSummaryItem,
    FraudNoteCreateRequest,
    FraudNoteResponse,
    FraudOutcomeResponse,
    FraudStatusUpdateRequest,
)
from app.modules.fraud.service import FraudInvestigationService
from app.modules.staff.rbac import StaffPrincipal, require_staff_permissions

router = APIRouter(tags=["Fraud Investigations"])


@router.get("/staff/fraud/investigations", response_model=FraudInvestigationDashboardResponse)
async def list_staff_fraud_investigations(
    status_filter: str | None = Query(default=None),
    risk_category: str | None = Query(default=None),
    priority: str | None = Query(default=None),
    claim_reference: str | None = Query(default=None),
    staff: StaffPrincipal = Depends(require_staff_permissions("fraud.read")),
    db: AsyncSession = Depends(get_db),
) -> FraudInvestigationDashboardResponse:
    return await FraudInvestigationService(db).get_dashboard(
        staff,
        status_filter=status_filter,
        risk_category=risk_category,
        priority=priority,
        claim_reference=claim_reference,
    )


@router.get(
    "/staff/fraud/investigations/{investigation_id}",
    response_model=FraudInvestigationDetailResponse,
)
async def get_staff_fraud_investigation_detail(
    investigation_id: UUID,
    staff: StaffPrincipal = Depends(require_staff_permissions("fraud.read")),
    db: AsyncSession = Depends(get_db),
) -> FraudInvestigationDetailResponse:
    return await FraudInvestigationService(db).get_detail(staff, investigation_id)


@router.post(
    "/staff/fraud/investigations/{investigation_id}/notes",
    response_model=FraudNoteResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_fraud_investigation_note(
    investigation_id: UUID,
    payload: FraudNoteCreateRequest,
    staff: StaffPrincipal = Depends(require_staff_permissions("fraud.investigate")),
    db: AsyncSession = Depends(get_db),
) -> FraudNoteResponse:
    return await FraudInvestigationService(db).create_note(staff, investigation_id, payload)


@router.get(
    "/staff/fraud/investigations/{investigation_id}/notes",
    response_model=list[FraudNoteResponse],
)
async def list_fraud_investigation_notes(
    investigation_id: UUID,
    staff: StaffPrincipal = Depends(require_staff_permissions("fraud.read")),
    db: AsyncSession = Depends(get_db),
) -> list[FraudNoteResponse]:
    return await FraudInvestigationService(db).list_notes(staff, investigation_id)


@router.get("/staff/fraud/notes/{note_id}", response_model=FraudNoteResponse)
async def get_fraud_investigation_note(
    note_id: UUID,
    staff: StaffPrincipal = Depends(require_staff_permissions("fraud.read")),
    db: AsyncSession = Depends(get_db),
) -> FraudNoteResponse:
    return await FraudInvestigationService(db).get_note(staff, note_id)


@router.post(
    "/staff/fraud/investigations/{investigation_id}/drafts",
    response_model=FraudNoteResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_fraud_investigation_draft(
    investigation_id: UUID,
    payload: FraudNoteCreateRequest,
    staff: StaffPrincipal = Depends(require_staff_permissions("fraud.investigate")),
    db: AsyncSession = Depends(get_db),
) -> FraudNoteResponse:
    draft_payload = payload.model_copy(update={"note_status": "draft"})
    return await FraudInvestigationService(db).create_note(staff, investigation_id, draft_payload)


@router.put("/staff/fraud/drafts/{draft_id}", response_model=FraudNoteResponse)
async def update_fraud_investigation_draft(
    draft_id: UUID,
    payload: FraudDraftUpdateRequest,
    staff: StaffPrincipal = Depends(require_staff_permissions("fraud.investigate")),
    db: AsyncSession = Depends(get_db),
) -> FraudNoteResponse:
    return await FraudInvestigationService(db).update_draft_note(staff, draft_id, payload)


@router.post(
    "/staff/fraud/investigations/{investigation_id}/evidence",
    response_model=FraudEvidenceResponse,
    status_code=status.HTTP_201_CREATED,
)
async def add_fraud_investigation_evidence(
    investigation_id: UUID,
    payload: FraudEvidenceCreateRequest,
    staff: StaffPrincipal = Depends(require_staff_permissions("fraud.investigate")),
    db: AsyncSession = Depends(get_db),
) -> FraudEvidenceResponse:
    return await FraudInvestigationService(db).add_evidence(staff, investigation_id, payload)


@router.post(
    "/staff/fraud/investigations/{investigation_id}/status",
    response_model=FraudInvestigationSummaryItem,
)
async def update_fraud_investigation_status(
    investigation_id: UUID,
    payload: FraudStatusUpdateRequest,
    staff: StaffPrincipal = Depends(require_staff_permissions("fraud.investigate")),
    db: AsyncSession = Depends(get_db),
) -> FraudInvestigationSummaryItem:
    return await FraudInvestigationService(db).update_status(staff, investigation_id, payload)


@router.post(
    "/staff/fraud/investigations/{investigation_id}/complete",
    response_model=FraudOutcomeResponse,
)
async def complete_fraud_investigation(
    investigation_id: UUID,
    payload: FraudCompleteRequest,
    staff: StaffPrincipal = Depends(require_staff_permissions("fraud.investigate")),
    db: AsyncSession = Depends(get_db),
) -> FraudOutcomeResponse:
    return await FraudInvestigationService(db).complete_investigation(staff, investigation_id, payload)


@router.post(
    "/staff/fraud/investigations/{investigation_id}/escalate",
    response_model=FraudInvestigationSummaryItem,
)
async def escalate_fraud_investigation(
    investigation_id: UUID,
    payload: FraudEscalateRequest,
    staff: StaffPrincipal = Depends(require_staff_permissions("fraud.investigate")),
    db: AsyncSession = Depends(get_db),
) -> FraudInvestigationSummaryItem:
    return await FraudInvestigationService(db).escalate_investigation(staff, investigation_id, payload)


@router.get(
    "/staff/fraud/investigations/{investigation_id}/assistant-draft",
    response_model=FraudAssistantDraftResponse,
)
async def get_fraud_investigation_assistant_draft(
    investigation_id: UUID,
    staff: StaffPrincipal = Depends(require_staff_permissions("fraud.read")),
    db: AsyncSession = Depends(get_db),
) -> FraudAssistantDraftResponse:
    return await FraudInvestigationService(db).get_assistant_draft(staff, investigation_id)


@router.get("/admin/fraud/investigations", response_model=FraudInvestigationDashboardResponse)
async def list_admin_fraud_investigations(
    status_filter: str | None = Query(default=None),
    risk_category: str | None = Query(default=None),
    claim_reference: str | None = Query(default=None),
    staff: StaffPrincipal = Depends(require_staff_permissions("fraud.read")),
    db: AsyncSession = Depends(get_db),
) -> FraudInvestigationDashboardResponse:
    return await FraudInvestigationService(db).get_dashboard(
        staff,
        status_filter=status_filter,
        risk_category=risk_category,
        claim_reference=claim_reference,
        admin_all=True,
    )


@router.get(
    "/admin/fraud/investigations/unassigned",
    response_model=FraudInvestigationDashboardResponse,
)
async def list_admin_unassigned_fraud_investigations(
    staff: StaffPrincipal = Depends(require_staff_permissions("fraud.read")),
    db: AsyncSession = Depends(get_db),
) -> FraudInvestigationDashboardResponse:
    return await FraudInvestigationService(db).get_dashboard(
        staff,
        unassigned_only=True,
        admin_all=True,
    )


@router.post(
    "/admin/fraud/investigations/{investigation_id}/assign",
    response_model=FraudInvestigationSummaryItem,
)
async def assign_fraud_investigation(
    investigation_id: UUID,
    payload: AdminFraudAssignRequest,
    staff: StaffPrincipal = Depends(require_staff_permissions("admin.staff.manage")),
    db: AsyncSession = Depends(get_db),
) -> FraudInvestigationSummaryItem:
    return await FraudInvestigationService(db).admin_assign(
        staff, investigation_id, payload, is_reassignment=False
    )


@router.post(
    "/admin/fraud/investigations/{investigation_id}/reassign",
    response_model=FraudInvestigationSummaryItem,
)
async def reassign_fraud_investigation(
    investigation_id: UUID,
    payload: AdminFraudAssignRequest,
    staff: StaffPrincipal = Depends(require_staff_permissions("admin.staff.manage")),
    db: AsyncSession = Depends(get_db),
) -> FraudInvestigationSummaryItem:
    return await FraudInvestigationService(db).admin_assign(
        staff, investigation_id, payload, is_reassignment=True
    )
