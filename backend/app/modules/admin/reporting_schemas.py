from __future__ import annotations

from datetime import datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel


class AdminReportMetricBucket(BaseModel):
    key: str
    label: str
    count: int
    percentage: float


class AdminCategoryBreakdownItem(BaseModel):
    insurance_type: str
    label: str
    total_claims: int
    percentage: float
    open_claims: int
    approved_claims: int
    rejected_claims: int
    settled_claims: int


class AdminOperationalAttentionItem(BaseModel):
    claim_id: UUID
    claim_reference: str
    insurance_type: str
    canonical_status: str
    status_label: str
    attention_reason: str
    submitted_at: datetime
    assigned_staff_name: str | None = None


class AdminReportsOverviewResponse(BaseModel):
    generated_at: datetime
    filters_applied: dict[str, Any]
    total_claims: int
    new_claims: int
    unassigned_claims: int
    in_progress_claims: int
    awaiting_documents_claims: int
    awaiting_assessment_claims: int
    decision_pending_claims: int
    approved_claims: int
    rejected_claims: int
    settlement_processing_claims: int
    settled_claims: int
    total_claimed_amount_paise: int
    total_approved_amount_paise: int
    total_settled_amount_paise: int
    category_breakdown: list[AdminCategoryBreakdownItem]
    status_distribution: list[AdminReportMetricBucket]
    attention_items: list[AdminOperationalAttentionItem]


class AdminClaimReportItem(BaseModel):
    claim_id: UUID
    claim_reference: str
    insurance_type: str
    customer_id: UUID
    customer_name: str
    policy_reference: str
    claim_type: str
    raw_status: str
    canonical_status: str
    status_label: str
    assignment_status: str
    assigned_staff_id: UUID | None = None
    assigned_staff_name: str | None = None
    claimed_amount_paise: int | None = None
    approved_amount_paise: int | None = None
    settled_amount_paise: int | None = None
    assessment_status: str | None = None
    decision_reference: str | None = None
    decision_status: str | None = None
    settlement_status: str | None = None
    submitted_at: datetime
    updated_at: datetime


class AdminClaimsReportListResponse(BaseModel):
    generated_at: datetime
    total: int
    page: int
    page_size: int
    items: list[AdminClaimReportItem]


class AdminStatusDistributionResponse(BaseModel):
    generated_at: datetime
    total_claims: int
    buckets: list[AdminReportMetricBucket]


class AdminSubmissionTrendPoint(BaseModel):
    period: str
    total: int
    motor: int
    health: int
    life: int


class AdminSubmissionTrendsResponse(BaseModel):
    generated_at: datetime
    granularity: str
    points: list[AdminSubmissionTrendPoint]


class AdminDecisionReportItem(BaseModel):
    decision_id: UUID
    decision_reference: str
    claim_id: UUID
    claim_reference: str
    insurance_type: str
    decision_type: str
    decision_status: str
    approved_amount_paise: int | None = None
    authority_reference: str | None = None
    reviewer_role: str
    reviewer_name: str | None = None
    submitted_at: datetime | None = None
    created_at: datetime


class AdminDecisionsReportResponse(BaseModel):
    generated_at: datetime
    total: int
    approved_count: int
    rejected_count: int
    pending_or_returned_count: int
    total_approved_amount_paise: int
    items: list[AdminDecisionReportItem]


class AdminSettlementReportItem(BaseModel):
    settlement_id: UUID
    settlement_reference: str
    claim_id: UUID
    claim_reference: str
    insurance_type: str
    settlement_status: str
    net_payable_paise: int
    paid_at: datetime | None = None
    created_at: datetime


class AdminSettlementsReportResponse(BaseModel):
    generated_at: datetime
    total: int
    paid_count: int
    processing_count: int
    total_paid_amount_paise: int
    items: list[AdminSettlementReportItem]
