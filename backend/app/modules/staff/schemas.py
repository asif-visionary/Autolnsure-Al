"""Pydantic v2 schemas for the AutoInsure AI Staff Portal (RBAC, Tasks, Claims, Underwriting, OCR, Fraud, Copilot, Support, Finance, Supervisor, Admin)."""

from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, EmailStr, Field

# ---------------------------------------------------------------------------
# 1. Staff Profile, RBAC & Notifications
# ---------------------------------------------------------------------------


class StaffProfileResponse(BaseModel):
    user_id: UUID
    employee_code: str
    full_name: str
    work_email: str | None
    role: str
    role_display_name: str
    department_id: UUID | None
    department_name: str | None
    designation_title: str | None
    insurance_scope: str
    employment_status: str
    account_status: str
    underwriting_authority_limit_paise: int
    claims_authority_limit_paise: int
    mfa_required: bool
    mfa_enrolled: bool
    aal: str
    permissions: list[str]
    allowed_modules: list[str]
    last_login_at: datetime | None


class StaffNotificationItem(BaseModel):
    id: UUID
    category: str
    title: str
    body: str
    severity: str
    related_entity_type: str | None
    related_entity_id: UUID | None
    is_read: bool
    created_at: datetime


# ---------------------------------------------------------------------------
# 2. Dashboard Overview
# ---------------------------------------------------------------------------


class StaffDashboardKpis(BaseModel):
    assigned_tasks: int
    pending_reviews: int
    escalated_cases: int
    completed_today: int


class StaffDashboardDeadlineItem(BaseModel):
    task_id: UUID
    task_reference: str
    title: str
    insurance_type: str
    priority: str
    status: str
    due_at: datetime


class StaffActivityItem(BaseModel):
    id: UUID
    actor_id: UUID
    actor_role: str
    action: str
    resource_type: str
    resource_id: str
    outcome: str
    created_at: datetime


class StaffDashboardOverviewResponse(BaseModel):
    kpis: StaffDashboardKpis
    assigned_tasks: list["StaffTaskItem"]
    pending_applications: list["StaffApplicationSummary"]
    recent_claims: list["StaffClaimQueueItem"]
    urgent_cases: list["StaffTaskItem"]
    document_queue: list["StaffDocumentQueueItem"]
    fraud_alerts: list["FraudRiskAssessmentItem"]
    recent_activity: list[StaffActivityItem]
    upcoming_deadlines: list[StaffDashboardDeadlineItem]


# ---------------------------------------------------------------------------
# 3. Staff Task Management
# ---------------------------------------------------------------------------


class StaffTaskItem(BaseModel):
    id: UUID
    task_reference: str
    assigned_to_id: UUID | None
    assigned_to_name: str | None = None
    supervisor_id: UUID | None
    insurance_type: str
    task_category: str
    related_entity_type: str
    related_entity_id: UUID | None
    related_reference: str
    priority: str
    title: str
    description: str
    status: str
    assigned_at: datetime | None
    due_at: datetime | None
    completed_at: datetime | None
    created_at: datetime
    updated_at: datetime


class StaffTaskEventItem(BaseModel):
    id: UUID
    actor_id: UUID
    event_type: str
    from_status: str | None
    to_status: str | None
    note: str
    created_at: datetime


class StaffInternalNoteItem(BaseModel):
    id: UUID
    entity_type: str
    entity_id: UUID
    author_id: UUID
    visibility: str
    note_text: str
    created_at: datetime


class StaffTaskDetailResponse(BaseModel):
    task: StaffTaskItem
    events: list[StaffTaskEventItem]
    notes: list[StaffInternalNoteItem]


class StaffTaskCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    assigned_to_id: UUID | None = None
    supervisor_id: UUID | None = None
    insurance_type: Literal["motor", "health", "life", "general"] = "general"
    task_category: str = Field(default="general", min_length=2, max_length=48)
    related_entity_type: str = Field(default="general", min_length=2, max_length=32)
    related_entity_id: UUID | None = None
    related_reference: str = Field(default="", max_length=64)
    priority: Literal["low", "medium", "high", "urgent"] = "medium"
    title: str = Field(min_length=3, max_length=180)
    description: str = Field(default="", max_length=2000)
    due_at: datetime | None = None


class StaffTaskStatusUpdateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: Literal[
        "new",
        "assigned",
        "in_progress",
        "waiting_for_documents",
        "escalated",
        "completed",
        "cancelled",
    ]
    note: str = Field(default="", max_length=1000)


class StaffInternalNoteCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    note_text: str = Field(min_length=2, max_length=2000)
    visibility: Literal["staff_only", "supervisor_only", "fraud_restricted"] = "staff_only"


class StaffEscalateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    reason: str = Field(min_length=5, max_length=1000)
    supervisor_id: UUID | None = None


# ---------------------------------------------------------------------------
# 4. Claims Management (Motor, Health, Life)
# ---------------------------------------------------------------------------


class StaffClaimQueueItem(BaseModel):
    id: UUID
    insurance_type: str = "motor"
    claim_reference: str
    customer_id: UUID
    policy_id: UUID
    accident_type: str
    internal_status: str
    customer_status: str
    customer_estimated_amount_paise: int | None
    latest_prediction_paise: int | None
    fraud_review_flagged: bool
    submitted_at: datetime | None
    created_at: datetime


class StaffClaimDetailResponse(BaseModel):
    id: UUID
    insurance_type: Literal["motor", "health", "life"]
    claim_reference: str
    customer_id: UUID
    customer_name: str | None = None
    policy_id: UUID
    policy_number_masked: str | None = None
    internal_status: str
    customer_status: str
    summary_details: dict[str, Any]
    financial_details: dict[str, Any]
    advisory_ai_estimate: dict[str, Any] | None = None
    fraud_indicator: dict[str, Any] | None = None
    documents: list[dict[str, Any]]
    timeline: list[dict[str, Any]]
    notes: list[StaffInternalNoteItem]
    audit_trail: list[StaffActivityItem]


class StaffClaimDecisionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    decision: str = Field(pattern="^(approved|rejected|additional_info_required)$")
    reason: str = Field(min_length=5, max_length=1000)
    approved_amount_paise: int | None = Field(default=None, ge=0)
    insurance_type: Literal["motor", "health", "life"] = "motor"


class StaffClaimDecisionResponse(BaseModel):
    claim_id: UUID
    insurance_type: str = "motor"
    decision: str
    internal_status: str
    customer_status: str
    decided_by: UUID
    decided_at: datetime


# ---------------------------------------------------------------------------
# 5. Applications & Underwriting
# ---------------------------------------------------------------------------


class StaffApplicationSummary(BaseModel):
    id: UUID
    application_reference: str
    customer_id: UUID
    customer_name: str | None = None
    insurance_type: Literal["motor", "health", "life"]
    product_name: str
    coverage_amount_paise: int
    application_date: datetime
    status: str
    assigned_underwriter_id: UUID | None = None


class StaffApplicationDetailResponse(BaseModel):
    application: StaffApplicationSummary
    declared_details: dict[str, Any]
    documents: list[dict[str, Any]]
    underwriting_history: list[dict[str, Any]]
    notes: list[StaffInternalNoteItem]


class UnderwritingDecisionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    decision: Literal[
        "info_requested",
        "recommended_approve",
        "approved",
        "rejected",
        "escalated",
    ]
    risk_rating: Literal["standard", "substandard", "high_risk", "declined"] = "standard"
    observations: str = Field(min_length=5, max_length=2000)
    recommendation: str = Field(min_length=3, max_length=1000)
    conditions: list[str] = Field(default_factory=list, max_length=10)


class UnderwritingDecisionResponse(BaseModel):
    id: UUID
    application_id: UUID
    insurance_type: str
    decision: str
    risk_rating: str
    within_delegated_authority: bool
    underwriter_id: UUID
    created_at: datetime


# ---------------------------------------------------------------------------
# 6. Document Verification & PaddleOCR
# ---------------------------------------------------------------------------


class StaffDocumentQueueItem(BaseModel):
    id: UUID
    customer_id: UUID
    claim_id: UUID | None
    policy_id: UUID | None
    document_type: str
    original_filename: str
    mime_type: str
    verification_status: str
    ocr_status: str
    ocr_confidence: float | None = None
    duplicate_alert: bool = False
    inconsistency_alert: bool = False
    created_at: datetime


class StaffDocumentDetailResponse(BaseModel):
    document: StaffDocumentQueueItem
    extracted_fields: dict[str, Any]
    missing_fields: list[str]
    inconsistency_reasons: list[str]
    corrections: list[dict[str, Any]]
    notes: list[StaffInternalNoteItem]


class StaffDocumentVerifyRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: Literal[
        "under_review",
        "verified",
        "rejected",
        "additional_information_required",
    ]
    note: str = Field(min_length=3, max_length=1000)


class StaffDocumentCorrectionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    field_name: str = Field(min_length=2, max_length=64)
    corrected_value: str = Field(min_length=1, max_length=500)
    reason: str = Field(min_length=3, max_length=500)


class StaffDocumentReviewFieldItem(BaseModel):
    id: UUID
    field_name: str
    extracted_value: str | None
    data_type: str
    confidence: float
    page_number: int
    extraction_method: str
    validation_status: str
    review_status: str


class StaffDocumentReviewResponse(BaseModel):
    document: StaffDocumentQueueItem
    raw_ocr_text_redacted: str | None = None
    ocr_provider: str | None = None
    ocr_model_version: str | None = None
    page_count: int | None = None
    processing_duration_ms: int | None = None
    fields: list[StaffDocumentReviewFieldItem]
    missing_fields: list[str]
    inconsistency_reasons: list[str]
    corrections: list[dict[str, Any]]
    notes: list[StaffInternalNoteItem]


class StaffDocumentFieldReviewRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    review_status: Literal["accepted", "corrected", "rejected"]
    corrected_value: str | None = Field(default=None, max_length=500)
    reason: str = Field(default="Reviewed by staff", min_length=3, max_length=500)


class StaffDocumentFieldReviewResponse(BaseModel):
    field: StaffDocumentReviewFieldItem
    correction_recorded: bool
    message: str


# ---------------------------------------------------------------------------
# 7. Fraud & Risk Workspace
# ---------------------------------------------------------------------------


class FraudRiskAssessmentItem(BaseModel):
    claim_id: UUID
    claim_reference: str
    insurance_type: str = "motor"
    risk_score: float
    risk_category: str
    model_version: str = "iforest-rules-v1"
    scoring_method: str
    detected_anomalies: list[str]
    recommended_investigation_steps: list[str]
    disclaimer: str


class FraudCaseItem(BaseModel):
    id: UUID
    case_reference: str
    claim_id: UUID | None
    insurance_type: str
    claim_reference: str
    risk_score: float
    risk_category: str
    model_version: str
    scoring_method: str
    indicators: list[str]
    explanation_summary: str
    status: str
    assigned_investigator_id: UUID | None
    outcome_summary: str | None
    created_at: datetime
    updated_at: datetime
    disclaimer: str = "Advisory risk indicator only — never proof of fraud or an automatic rejection."


class FraudCaseUpdateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: Literal[
        "new_alert",
        "under_investigation",
        "additional_evidence_required",
        "escalated",
        "closed",
        "no_concern_identified",
    ]
    outcome_summary: str = Field(min_length=5, max_length=1500)


# ---------------------------------------------------------------------------
# 8. InsureMate AI Staff Copilot
# ---------------------------------------------------------------------------


class StaffCopilotChatRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    assistant_domain: Literal["claims", "document", "motor", "health", "life", "fraud"]
    prompt: str = Field(min_length=2, max_length=2000)
    model_name: Literal["qwen3.5:4b", "qwen3:4b", "gemma3:4b"] = "qwen3.5:4b"
    compare_with_model: Literal["qwen3:4b", "qwen3.5:4b", "gemma3:4b"] | None = None
    related_entity_type: str | None = Field(default=None, max_length=32)
    related_entity_id: UUID | None = None


class StaffCopilotToolTrace(BaseModel):
    tool_name: str
    status: str
    summary: str


class StaffCopilotChatResponse(BaseModel):
    run_id: UUID
    assistant_domain: str
    model_name: str
    model_provider: str
    response_summary: str
    comparison_model_name: str | None = None
    comparison_summary: str | None = None
    tools_executed: list[StaffCopilotToolTrace]
    source_references: list[str]
    requires_human_approval: bool
    human_approval_status: str
    latency_ms: int
    safety_notice: str


class StaffCopilotApprovalRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    decision: Literal["approved", "rejected"]
    note: str = Field(default="", max_length=500)


# ---------------------------------------------------------------------------
# 9. Customers & Support Workspace
# ---------------------------------------------------------------------------


class StaffCustomerSearchItem(BaseModel):
    id: UUID
    display_name: str | None
    city: str | None
    state: str | None
    preferred_language: str
    account_status: str
    policies_count: int
    open_tickets_count: int


class StaffSupportTicketItem(BaseModel):
    id: UUID
    ticket_reference: str
    customer_id: UUID
    category: str
    subject: str
    status: str
    priority: str
    assigned_to_id: UUID | None
    created_at: datetime
    updated_at: datetime


class StaffSupportTicketUpdateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: Literal["open", "in_progress", "waiting_customer", "escalated", "resolved", "closed"]
    resolution_note: str = Field(min_length=3, max_length=1500)


# ---------------------------------------------------------------------------
# 10. Finance Workspace (Maker-Checker & Reserves)
# ---------------------------------------------------------------------------


class IndividualReserveItem(BaseModel):
    claim_id: UUID
    claim_reference: str
    internal_status: str
    estimated_reserve_paise: int
    lower_bound_paise: int
    upper_bound_paise: int
    basis: str


class FinanceReserveOverviewResponse(BaseModel):
    open_claims_count: int
    portfolio_reserve_paise: int
    portfolio_lower_bound_paise: int
    portfolio_upper_bound_paise: int
    captured_payments_count: int
    captured_payments_total_paise: int
    refunds_count: int
    items: list[IndividualReserveItem]
    assumptions: list[str]
    disclaimer: str


class StaffTransactionItem(BaseModel):
    id: UUID
    customer_id: UUID
    payment_status: str
    amount_paise: int
    currency: str
    gateway_payment_id: str | None
    method: str | None
    created_at: datetime


class StaffRefundItem(BaseModel):
    id: UUID
    payment_id: UUID
    customer_id: UUID
    refund_amount_paise: int
    refund_status: str
    reason: str
    authorized_by: str | None
    created_at: datetime


class StaffRefundApproveRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    decision: Literal["approved", "rejected"]
    note: str = Field(min_length=3, max_length=500)


# ---------------------------------------------------------------------------
# 11. Operations Supervisor & Reports
# ---------------------------------------------------------------------------


class TeamWorkloadItem(BaseModel):
    staff_id: UUID
    full_name: str
    role: str
    department_name: str | None
    open_tasks: int
    escalated_tasks: int
    overdue_tasks: int
    completed_today: int


class SupervisorOverviewResponse(BaseModel):
    department_name: str | None
    total_team_members: int
    total_open_tasks: int
    total_escalated_tasks: int
    total_overdue_tasks: int
    team_workload: list[TeamWorkloadItem]
    status_breakdown: dict[str, int]


# ---------------------------------------------------------------------------
# 12. Admin Staff Provisioning, Invitations & Audit
# ---------------------------------------------------------------------------


class AdminOverviewResponse(BaseModel):
    users_by_role: dict[str, int]
    total_policies: int
    total_claims: int
    model_versions: list[dict[str, str]]


class StaffInviteCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    email: EmailStr
    full_name: str = Field(min_length=2, max_length=150)
    role_code: Literal[
        "claims_officer",
        "underwriter",
        "document_verifier",
        "fraud_investigator",
        "customer_support",
        "finance_manager",
        "operations_supervisor",
        "admin",
        "super_admin",
    ]
    insurance_scope: Literal["all", "motor", "health", "life"] = "all"
    department_code: str | None = Field(default=None, max_length=64)
    underwriting_authority_limit_paise: int = Field(default=0, ge=0)
    claims_authority_limit_paise: int = Field(default=0, ge=0)


class StaffInvitationResponse(BaseModel):
    id: UUID
    email: str
    full_name: str
    role_code: str
    insurance_scope: str
    status: str
    expires_at: datetime
    created_at: datetime
    invite_token_preview: str | None = None


class StaffMemberItem(BaseModel):
    id: UUID
    employee_code: str
    full_name: str
    work_email: str
    role: str
    department_name: str | None
    insurance_scope: str
    employment_status: str
    account_status: str
    mfa_required: bool
    last_login_at: datetime | None


class StaffMemberStatusUpdateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    employment_status: Literal["active", "on_leave", "suspended", "terminated"] | None = None
    account_status: Literal["active", "suspended", "deactivated"] | None = None
    reason: str = Field(min_length=5, max_length=500)
