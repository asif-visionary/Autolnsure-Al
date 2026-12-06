"""Role-and-permission-restricted Staff Portal API routes (/api/v1/staff/*)."""

from typing import Any, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.exceptions import AppError
from app.modules.staff.assignment_service import StaffAssignmentService
from app.modules.staff.copilot import StaffCopilotOrchestrator
from app.modules.staff.rbac import (
    StaffPrincipal,
    get_current_staff_principal,
    require_staff_permissions,
)
from app.modules.staff.schemas import (
    AdminOverviewResponse,
    FinanceReserveOverviewResponse,
    FraudCaseItem,
    FraudCaseUpdateRequest,
    FraudRiskAssessmentItem,
    StaffActivityItem,
    StaffApplicationDetailResponse,
    StaffApplicationSummary,
    StaffClaimDecisionRequest,
    StaffClaimDecisionResponse,
    StaffClaimDetailResponse,
    StaffClaimQueueItem,
    StaffCopilotApprovalRequest,
    StaffCopilotChatRequest,
    StaffCopilotChatResponse,
    StaffCustomerSearchItem,
    StaffDashboardOverviewResponse,
    StaffDocumentCorrectionRequest,
    StaffDocumentDetailResponse,
    StaffDocumentFieldReviewRequest,
    StaffDocumentFieldReviewResponse,
    StaffDocumentQueueItem,
    StaffDocumentReviewResponse,
    StaffDocumentVerifyRequest,
    StaffEscalateRequest,
    StaffInternalNoteCreateRequest,
    StaffInternalNoteItem,
    StaffInvitationResponse,
    StaffInviteCreateRequest,
    StaffMemberItem,
    StaffMemberStatusUpdateRequest,
    StaffNotificationItem,
    StaffProfileResponse,
    StaffRefundApproveRequest,
    StaffRefundItem,
    StaffSupportTicketItem,
    StaffSupportTicketUpdateRequest,
    StaffTaskCreateRequest,
    StaffTaskDetailResponse,
    StaffTaskItem,
    StaffTaskStatusUpdateRequest,
    StaffTransactionItem,
    SupervisorOverviewResponse,
    UnderwritingDecisionRequest,
    UnderwritingDecisionResponse,
)
from app.modules.staff.service import StaffPortalService

router = APIRouter(prefix="/staff", tags=["Staff Portal"])


# ---------------------------------------------------------------------------
# 1. Profile, Dashboard & Notifications
# ---------------------------------------------------------------------------


@router.get("/profile", response_model=StaffProfileResponse)
async def get_staff_profile(
    staff: StaffPrincipal = Depends(get_current_staff_principal),
    db: AsyncSession = Depends(get_db),
) -> StaffProfileResponse:
    return await StaffPortalService(db).get_staff_profile(staff)


@router.get("/dashboard", response_model=StaffDashboardOverviewResponse)
async def get_staff_dashboard(
    staff: StaffPrincipal = Depends(require_staff_permissions("staff.dashboard.view")),
    db: AsyncSession = Depends(get_db),
) -> StaffDashboardOverviewResponse:
    return await StaffPortalService(db).get_dashboard_overview(staff)


@router.get("/notifications", response_model=list[StaffNotificationItem])
async def list_staff_notifications(
    limit: int = Query(default=30, ge=1, le=100),
    staff: StaffPrincipal = Depends(get_current_staff_principal),
    db: AsyncSession = Depends(get_db),
) -> list[StaffNotificationItem]:
    return await StaffPortalService(db).list_notifications(staff, limit=limit)


@router.post("/notifications/{notification_id}/read", response_model=StaffNotificationItem)
async def mark_staff_notification_read(
    notification_id: UUID,
    staff: StaffPrincipal = Depends(get_current_staff_principal),
    db: AsyncSession = Depends(get_db),
) -> StaffNotificationItem:
    return await StaffPortalService(db).mark_notification_read(staff, notification_id)


# ---------------------------------------------------------------------------
# 2. Task Management
# ---------------------------------------------------------------------------


@router.get("/tasks", response_model=list[StaffTaskItem])
async def list_staff_tasks(
    insurance_type: str | None = Query(default=None),
    status_filter: str | None = Query(default=None, alias="status"),
    priority: str | None = Query(default=None),
    search: str | None = Query(default=None),
    scope: str = Query(default="mine"),
    limit: int = Query(default=50, ge=1, le=200),
    staff: StaffPrincipal = Depends(require_staff_permissions("tasks.read.own")),
    db: AsyncSession = Depends(get_db),
) -> list[StaffTaskItem]:
    return await StaffPortalService(db).list_tasks(
        staff,
        insurance_type=insurance_type,
        status_filter=status_filter,
        priority=priority,
        search=search,
        scope=scope,
        limit=limit,
    )


@router.post("/tasks", response_model=StaffTaskItem, status_code=status.HTTP_201_CREATED)
async def create_staff_task(
    payload: StaffTaskCreateRequest,
    staff: StaffPrincipal = Depends(require_staff_permissions("tasks.write.own")),
    db: AsyncSession = Depends(get_db),
) -> StaffTaskItem:
    return await StaffPortalService(db).create_task(staff, payload)


@router.get("/tasks/{task_id}", response_model=StaffTaskDetailResponse)
async def get_staff_task_detail(
    task_id: UUID,
    staff: StaffPrincipal = Depends(require_staff_permissions("tasks.read.own")),
    db: AsyncSession = Depends(get_db),
) -> StaffTaskDetailResponse:
    return await StaffPortalService(db).get_task_detail(staff, task_id)


@router.patch("/tasks/{task_id}/status", response_model=StaffTaskItem)
async def update_staff_task_status(
    task_id: UUID,
    payload: StaffTaskStatusUpdateRequest,
    staff: StaffPrincipal = Depends(require_staff_permissions("tasks.write.own")),
    db: AsyncSession = Depends(get_db),
) -> StaffTaskItem:
    return await StaffPortalService(db).update_task_status(staff, task_id, payload)


@router.post("/tasks/{task_id}/notes", response_model=StaffInternalNoteItem, status_code=status.HTTP_201_CREATED)
async def add_staff_task_note(
    task_id: UUID,
    payload: StaffInternalNoteCreateRequest,
    staff: StaffPrincipal = Depends(require_staff_permissions("tasks.write.own")),
    db: AsyncSession = Depends(get_db),
) -> StaffInternalNoteItem:
    return await StaffPortalService(db).add_internal_note(
        staff, entity_type="task", entity_id=task_id, payload=payload
    )


@router.post("/tasks/{task_id}/escalate", response_model=StaffTaskItem)
async def escalate_staff_task(
    task_id: UUID,
    payload: StaffEscalateRequest,
    staff: StaffPrincipal = Depends(require_staff_permissions("tasks.write.own")),
    db: AsyncSession = Depends(get_db),
) -> StaffTaskItem:
    return await StaffPortalService(db).escalate_task(staff, task_id, payload)


# ---------------------------------------------------------------------------
# 3. Claims Management (Motor, Health, Life)
# ---------------------------------------------------------------------------


@router.get("/claims", response_model=list[StaffClaimQueueItem])
async def list_staff_claims(
    insurance_type: Literal["motor", "health", "life"] | None = Query(default=None),
    status_filter: str | None = Query(default=None, alias="status"),
    search: str | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    _staff: StaffPrincipal = Depends(require_staff_permissions("claims.read")),
    db: AsyncSession = Depends(get_db),
) -> list[StaffClaimQueueItem]:
    return await StaffPortalService(db).list_claims_queue(
        limit=limit,
        insurance_type=insurance_type,
        status_filter=status_filter,
        search=search,
    )


@router.get("/claims/{claim_id}", response_model=StaffClaimDetailResponse)
async def get_staff_claim_detail(
    claim_id: UUID,
    insurance_type: Literal["motor", "health", "life"] = Query(default="motor"),
    staff: StaffPrincipal = Depends(require_staff_permissions("claims.read")),
    db: AsyncSession = Depends(get_db),
) -> StaffClaimDetailResponse:
    return await StaffPortalService(db).get_claim_detail(staff, claim_id, insurance_type=insurance_type)


@router.post("/claims/{claim_id}/notes", response_model=StaffInternalNoteItem, status_code=status.HTTP_201_CREATED)
async def add_claim_internal_note(
    claim_id: UUID,
    payload: StaffInternalNoteCreateRequest,
    staff: StaffPrincipal = Depends(require_staff_permissions("claims.read")),
    db: AsyncSession = Depends(get_db),
) -> StaffInternalNoteItem:
    return await StaffPortalService(db).add_internal_note(
        staff, entity_type="claim", entity_id=claim_id, payload=payload
    )


@router.post("/claims/{claim_id}/decision", response_model=StaffClaimDecisionResponse)
async def decide_staff_claim(
    claim_id: UUID,
    payload: StaffClaimDecisionRequest,
    staff: StaffPrincipal = Depends(require_staff_permissions("claims.decide")),
    db: AsyncSession = Depends(get_db),
) -> StaffClaimDecisionResponse:
    return await StaffPortalService(db).record_claim_decision(claim_id, payload, staff.principal)


# ---------------------------------------------------------------------------
# 4. Applications & Underwriting
# ---------------------------------------------------------------------------


@router.get("/applications", response_model=list[StaffApplicationSummary])
async def list_staff_applications(
    insurance_type: Literal["motor", "health", "life"] | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    _staff: StaffPrincipal = Depends(require_staff_permissions("applications.read")),
    db: AsyncSession = Depends(get_db),
) -> list[StaffApplicationSummary]:
    return await StaffPortalService(db).list_applications(insurance_type=insurance_type, limit=limit)


@router.get("/applications/{insurance_type}/{application_id}", response_model=StaffApplicationDetailResponse)
async def get_staff_application_detail(
    insurance_type: Literal["motor", "health", "life"],
    application_id: UUID,
    _staff: StaffPrincipal = Depends(require_staff_permissions("applications.read")),
    db: AsyncSession = Depends(get_db),
) -> StaffApplicationDetailResponse:
    return await StaffPortalService(db).get_application_detail(insurance_type, application_id)


@router.post(
    "/applications/{insurance_type}/{application_id}/underwrite",
    response_model=UnderwritingDecisionResponse,
)
async def underwrite_application(
    insurance_type: Literal["motor", "health", "life"],
    application_id: UUID,
    payload: UnderwritingDecisionRequest,
    staff: StaffPrincipal = Depends(require_staff_permissions("applications.underwrite")),
    db: AsyncSession = Depends(get_db),
) -> UnderwritingDecisionResponse:
    return await StaffPortalService(db).record_underwriting_decision(
        staff, insurance_type, application_id, payload
    )


# ---------------------------------------------------------------------------
# 5. Document Verification & PaddleOCR
# ---------------------------------------------------------------------------


@router.get("/documents", response_model=list[StaffDocumentQueueItem])
async def list_staff_documents(
    verification_status: str | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    _staff: StaffPrincipal = Depends(require_staff_permissions("documents.read")),
    db: AsyncSession = Depends(get_db),
) -> list[StaffDocumentQueueItem]:
    return await StaffPortalService(db).list_document_queue(
        verification_status=verification_status, limit=limit
    )


@router.get("/documents/verification-queue", response_model=list[StaffDocumentQueueItem])
async def list_staff_document_verification_queue(
    verification_status: str | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    _staff: StaffPrincipal = Depends(require_staff_permissions("documents.read")),
    db: AsyncSession = Depends(get_db),
) -> list[StaffDocumentQueueItem]:
    return await StaffPortalService(db).list_document_queue(
        verification_status=verification_status, limit=limit
    )


@router.get("/documents/{document_id}", response_model=StaffDocumentDetailResponse)
async def get_staff_document_detail(
    document_id: UUID,
    _staff: StaffPrincipal = Depends(require_staff_permissions("documents.read")),
    db: AsyncSession = Depends(get_db),
) -> StaffDocumentDetailResponse:
    return await StaffPortalService(db).get_document_detail(document_id)


@router.get("/documents/{document_id}/review", response_model=StaffDocumentReviewResponse)
async def get_staff_document_review(
    document_id: UUID,
    _staff: StaffPrincipal = Depends(require_staff_permissions("documents.read")),
    db: AsyncSession = Depends(get_db),
) -> StaffDocumentReviewResponse:
    return await StaffPortalService(db).get_document_review_detail(document_id)


@router.patch("/documents/{document_id}/fields/{field_id}", response_model=StaffDocumentFieldReviewResponse)
async def review_staff_document_field(
    document_id: UUID,
    field_id: UUID,
    payload: StaffDocumentFieldReviewRequest,
    staff: StaffPrincipal = Depends(require_staff_permissions("documents.verify")),
    db: AsyncSession = Depends(get_db),
) -> StaffDocumentFieldReviewResponse:
    return await StaffPortalService(db).review_extracted_field(staff, document_id, field_id, payload)


@router.post("/documents/{document_id}/verify", response_model=StaffDocumentQueueItem)
async def verify_staff_document(
    document_id: UUID,
    payload: StaffDocumentVerifyRequest,
    staff: StaffPrincipal = Depends(require_staff_permissions("documents.verify")),
    db: AsyncSession = Depends(get_db),
) -> StaffDocumentQueueItem:
    return await StaffPortalService(db).verify_document(staff, document_id, payload)


@router.post("/documents/{document_id}/correct")
async def correct_staff_document_field(
    document_id: UUID,
    payload: StaffDocumentCorrectionRequest,
    staff: StaffPrincipal = Depends(require_staff_permissions("documents.verify")),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    return await StaffPortalService(db).add_document_correction(staff, document_id, payload)


# ---------------------------------------------------------------------------
# 6. Fraud & Risk Workspace
# ---------------------------------------------------------------------------


@router.get("/fraud/assessments", response_model=list[FraudRiskAssessmentItem])
async def list_fraud_assessments(
    limit: int = Query(default=50, ge=1, le=200),
    staff: StaffPrincipal = Depends(get_current_staff_principal),
    db: AsyncSession = Depends(get_db),
) -> list[FraudRiskAssessmentItem]:
    if not (staff.has_permission("fraud.read") or staff.role == "claims_officer"):
        raise AppError(
            code="FORBIDDEN_PERMISSION",
            message="Fraud risk assessments require fraud.read permission.",
            status_code=status.HTTP_403_FORBIDDEN,
        )
    return await StaffPortalService(db).list_fraud_assessments(limit=limit)


@router.get("/fraud/cases", response_model=list[FraudCaseItem])
async def list_fraud_cases(
    limit: int = Query(default=50, ge=1, le=200),
    _staff: StaffPrincipal = Depends(require_staff_permissions("fraud.read")),
    db: AsyncSession = Depends(get_db),
) -> list[FraudCaseItem]:
    return await StaffPortalService(db).list_fraud_cases(limit=limit)


@router.patch("/fraud/cases/{case_id}", response_model=FraudCaseItem)
async def update_fraud_case(
    case_id: UUID,
    payload: FraudCaseUpdateRequest,
    staff: StaffPrincipal = Depends(require_staff_permissions("fraud.investigate")),
    db: AsyncSession = Depends(get_db),
) -> FraudCaseItem:
    return await StaffPortalService(db).update_fraud_case(staff, case_id, payload)


# ---------------------------------------------------------------------------
# 7. InsureMate AI Staff Copilot
# ---------------------------------------------------------------------------


@router.post("/copilot/chat", response_model=StaffCopilotChatResponse)
async def staff_copilot_chat(
    payload: StaffCopilotChatRequest,
    staff: StaffPrincipal = Depends(require_staff_permissions("copilot.use")),
    db: AsyncSession = Depends(get_db),
) -> StaffCopilotChatResponse:
    try:
        return await StaffCopilotOrchestrator(db).run_chat(staff=staff, payload=payload)
    except PermissionError as exc:
        raise AppError(
            code="FORBIDDEN_COPILOT_DOMAIN",
            message=str(exc),
            status_code=status.HTTP_403_FORBIDDEN,
        ) from exc


@router.get("/copilot/history")
async def staff_copilot_history(
    limit: int = Query(default=20, ge=1, le=50),
    staff: StaffPrincipal = Depends(require_staff_permissions("copilot.use")),
    db: AsyncSession = Depends(get_db),
) -> list[dict[str, Any]]:
    return await StaffPortalService(db).list_copilot_history(staff, limit=limit)


@router.post("/copilot/runs/{run_id}/approve")
async def approve_staff_copilot_run(
    run_id: UUID,
    payload: StaffCopilotApprovalRequest,
    staff: StaffPrincipal = Depends(require_staff_permissions("copilot.use")),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    return await StaffPortalService(db).approve_copilot_run(
        staff, run_id, payload.decision, payload.note
    )


# ---------------------------------------------------------------------------
# 8. Customers & Support Workspace
# ---------------------------------------------------------------------------


@router.get("/customers/search", response_model=list[StaffCustomerSearchItem])
async def search_staff_customers(
    q: str = Query(default=""),
    limit: int = Query(default=25, ge=1, le=100),
    _staff: StaffPrincipal = Depends(require_staff_permissions("customers.search")),
    db: AsyncSession = Depends(get_db),
) -> list[StaffCustomerSearchItem]:
    return await StaffPortalService(db).search_customers_scoped(query=q, limit=limit)


@router.get("/support/tickets", response_model=list[StaffSupportTicketItem])
async def list_staff_support_tickets(
    limit: int = Query(default=50, ge=1, le=200),
    _staff: StaffPrincipal = Depends(require_staff_permissions("support.read")),
    db: AsyncSession = Depends(get_db),
) -> list[StaffSupportTicketItem]:
    return await StaffPortalService(db).list_support_tickets(limit=limit)


@router.patch("/support/tickets/{ticket_id}", response_model=StaffSupportTicketItem)
async def update_staff_support_ticket(
    ticket_id: UUID,
    payload: StaffSupportTicketUpdateRequest,
    staff: StaffPrincipal = Depends(require_staff_permissions("support.write")),
    db: AsyncSession = Depends(get_db),
) -> StaffSupportTicketItem:
    return await StaffPortalService(db).update_support_ticket(staff, ticket_id, payload)


# ---------------------------------------------------------------------------
# 9. Finance Workspace (Reserves, Transactions, Maker-Checker Refunds)
# ---------------------------------------------------------------------------


@router.get("/finance/reserves", response_model=FinanceReserveOverviewResponse)
async def get_finance_reserves(
    _staff: StaffPrincipal = Depends(require_staff_permissions("finance.read")),
    db: AsyncSession = Depends(get_db),
) -> FinanceReserveOverviewResponse:
    return await StaffPortalService(db).get_finance_reserves()


@router.get("/finance/transactions", response_model=list[StaffTransactionItem])
async def list_finance_transactions(
    limit: int = Query(default=50, ge=1, le=200),
    _staff: StaffPrincipal = Depends(require_staff_permissions("finance.read")),
    db: AsyncSession = Depends(get_db),
) -> list[StaffTransactionItem]:
    return await StaffPortalService(db).list_transactions(limit=limit)


@router.get("/finance/refunds", response_model=list[StaffRefundItem])
async def list_finance_refunds(
    limit: int = Query(default=50, ge=1, le=200),
    _staff: StaffPrincipal = Depends(require_staff_permissions("finance.read")),
    db: AsyncSession = Depends(get_db),
) -> list[StaffRefundItem]:
    return await StaffPortalService(db).list_refunds(limit=limit)


@router.post("/finance/refunds/{refund_id}/approve", response_model=StaffRefundItem)
async def approve_finance_refund(
    refund_id: UUID,
    payload: StaffRefundApproveRequest,
    staff: StaffPrincipal = Depends(require_staff_permissions("finance.refund.approve")),
    db: AsyncSession = Depends(get_db),
) -> StaffRefundItem:
    return await StaffPortalService(db).approve_or_reject_refund(staff, refund_id, payload)


# ---------------------------------------------------------------------------
# 10. Operations Supervisor & Reports
# ---------------------------------------------------------------------------


@router.get("/supervisor/overview", response_model=SupervisorOverviewResponse)
async def get_supervisor_overview(
    staff: StaffPrincipal = Depends(require_staff_permissions("supervisor.read")),
    db: AsyncSession = Depends(get_db),
) -> SupervisorOverviewResponse:
    return await StaffPortalService(db).get_supervisor_overview(staff)


# ---------------------------------------------------------------------------
# 11. Admin Staff Provisioning, Invitations & Audit
# ---------------------------------------------------------------------------


@router.get("/admin/overview", response_model=AdminOverviewResponse)
async def get_admin_overview(
    _staff: StaffPrincipal = Depends(require_staff_permissions("admin.staff.manage")),
    db: AsyncSession = Depends(get_db),
) -> AdminOverviewResponse:
    return await StaffPortalService(db).get_admin_overview()


@router.post("/admin/invitations", response_model=StaffInvitationResponse, status_code=status.HTTP_201_CREATED)
async def create_staff_invitation(
    payload: StaffInviteCreateRequest,
    staff: StaffPrincipal = Depends(require_staff_permissions("admin.staff.manage")),
    db: AsyncSession = Depends(get_db),
) -> StaffInvitationResponse:
    return await StaffPortalService(db).create_staff_invitation(staff, payload)


@router.get("/admin/invitations", response_model=list[StaffInvitationResponse])
async def list_staff_invitations(
    limit: int = Query(default=50, ge=1, le=200),
    _staff: StaffPrincipal = Depends(require_staff_permissions("admin.staff.manage")),
    db: AsyncSession = Depends(get_db),
) -> list[StaffInvitationResponse]:
    return await StaffPortalService(db).list_staff_invitations(limit=limit)


@router.get("/admin/staff", response_model=list[StaffMemberItem])
async def list_staff_members(
    limit: int = Query(default=100, ge=1, le=200),
    _staff: StaffPrincipal = Depends(require_staff_permissions("admin.staff.manage")),
    db: AsyncSession = Depends(get_db),
) -> list[StaffMemberItem]:
    return await StaffPortalService(db).list_staff_members(limit=limit)


@router.patch("/admin/staff/{staff_id}/status", response_model=StaffMemberItem)
async def update_staff_member_status(
    staff_id: UUID,
    payload: StaffMemberStatusUpdateRequest,
    staff: StaffPrincipal = Depends(require_staff_permissions("admin.staff.manage")),
    db: AsyncSession = Depends(get_db),
) -> StaffMemberItem:
    return await StaffPortalService(db).update_staff_member_status(staff, staff_id, payload)


@router.get("/admin/audit-logs", response_model=list[StaffActivityItem])
async def list_staff_audit_logs(
    limit: int = Query(default=100, ge=1, le=200),
    _staff: StaffPrincipal = Depends(require_staff_permissions("admin.audit.read")),
    db: AsyncSession = Depends(get_db),
) -> list[StaffActivityItem]:
    return await StaffPortalService(db).list_audit_logs(limit=limit)


# ---------------------------------------------------------------------------
# 12. Staff Claim Assignments
# ---------------------------------------------------------------------------


@router.get("/assignments")
async def list_my_assignments(
    status_filter: str | None = Query(default=None, alias="status"),
    search: str | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    staff: StaffPrincipal = Depends(require_staff_permissions("claims.read")),
    db: AsyncSession = Depends(get_db),
) -> list[dict[str, Any]]:
    return await StaffAssignmentService(db).list_staff_assignments(
        staff, status_filter=status_filter, search=search, limit=limit
    )


@router.get("/assignments/{assignment_id}")
async def get_my_assignment_detail(
    assignment_id: UUID,
    staff: StaffPrincipal = Depends(require_staff_permissions("claims.read")),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    return await StaffAssignmentService(db).get_staff_assignment_detail(staff, assignment_id)


@router.post("/assignments/{assignment_id}/accept")
async def accept_staff_assignment(
    assignment_id: UUID,
    staff: StaffPrincipal = Depends(require_staff_permissions("claims.read")),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    return await StaffAssignmentService(db).transition_assignment(staff, assignment_id, "accept")


@router.post("/assignments/{assignment_id}/start")
async def start_staff_assignment(
    assignment_id: UUID,
    staff: StaffPrincipal = Depends(require_staff_permissions("claims.read")),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    return await StaffAssignmentService(db).transition_assignment(staff, assignment_id, "start")


@router.post("/assignments/{assignment_id}/complete")
async def complete_staff_assignment(
    assignment_id: UUID,
    staff: StaffPrincipal = Depends(require_staff_permissions("claims.read")),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    return await StaffAssignmentService(db).transition_assignment(staff, assignment_id, "complete")


@router.post("/assignments/{assignment_id}/escalate")
async def escalate_staff_assignment(
    assignment_id: UUID,
    reason: str = Query(default="Escalated by staff", min_length=3, max_length=500),
    staff: StaffPrincipal = Depends(require_staff_permissions("claims.read")),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    return await StaffAssignmentService(db).transition_assignment(
        staff, assignment_id, "escalate", reason=reason
    )
