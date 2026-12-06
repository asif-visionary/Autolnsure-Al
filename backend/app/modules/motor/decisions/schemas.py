"""Pydantic v2 DTOs for the Motor Authorised Claim Decision & Audit Management System."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

DecisionTypeLiteral = Literal[
    "APPROVE",
    "REJECT",
    "RETURN_FOR_CLARIFICATION",
    "REFER_TO_FRAUD_REVIEW",
    "REFER_TO_INSURER",
    "ESCALATE",
    "DEFERRED_OR_PENDING",
]


class DecisionQueueItem(BaseModel):
    decision_id: UUID | None
    decision_reference: str | None
    claim_id: UUID
    claim_reference: str
    assessment_id: UUID
    assessment_reference: str
    customer_reference: str
    policy_type: str | None
    priority: str
    assigned_reviewer_id: UUID | None
    assessment_submitted_at: datetime | None
    decision_status: str


class DecisionDashboardMetrics(BaseModel):
    pending_decisions: int
    awaiting_review: int
    returned_for_clarification: int
    referred_to_insurer: int
    decisions_recorded: int
    escalated_decisions: int


class DecisionQueueResponse(BaseModel):
    metrics: DecisionDashboardMetrics
    items: list[DecisionQueueItem]


class DecisionEvidenceInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    evidence_category: str = Field(min_length=2, max_length=64)
    document_id: UUID | None = None
    assessment_evidence_id: UUID | None = None
    fraud_investigation_reference: str | None = Field(default=None, max_length=64)
    policy_document_reference: str | None = Field(default=None, max_length=128)
    description: str = Field(min_length=5, max_length=2000)


class DecisionDraftRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    assessment_id: UUID | None = None
    decision_type: DecisionTypeLiteral = "DEFERRED_OR_PENDING"
    decision_summary: str = Field(default="", max_length=6000)
    decision_justification: str = Field(default="", max_length=6000)
    rejection_reason_category: str | None = Field(default=None, max_length=64)
    policy_clause_reference: str | None = Field(default=None, max_length=255)
    customer_facing_explanation: str | None = Field(default=None, max_length=2000)
    approved_amount_paise: int | None = Field(default=None, ge=0, le=10_000_000_000)
    deductible_paise: int | None = Field(default=None, ge=0, le=10_000_000_000)
    authority_reference: str | None = Field(default=None, max_length=128)
    evidence: list[DecisionEvidenceInput] = Field(default_factory=list)


class DecisionSubmitRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    confirm_decision: bool
    decision_type: DecisionTypeLiteral | None = None
    decision_summary: str | None = Field(default=None, max_length=6000)
    decision_justification: str | None = Field(default=None, max_length=6000)
    approved_amount_paise: int | None = Field(default=None, ge=0, le=10_000_000_000)


class DecisionApprovalRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    approval_reason: str = Field(min_length=5, max_length=1000)


class DecisionReturnRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    reason: str = Field(min_length=5, max_length=1000)


class InsurerReferralRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    insurer_reference: str | None = Field(default=None, max_length=64)
    reason: str = Field(min_length=5, max_length=1000)


class DecisionEventResponse(BaseModel):
    id: UUID
    decision_id: UUID
    claim_id: UUID
    actor_user_id: UUID
    actor_role: str
    event_type: str
    previous_status: str | None
    new_status: str | None
    reason: str
    request_id: str | None
    metadata: dict[str, Any]
    created_at: datetime


class DecisionApprovalResponse(BaseModel):
    id: UUID
    decision_id: UUID
    approver_user_id: UUID
    approval_status: str
    approval_reason: str
    approved_at: datetime


class InsurerDecisionResponse(BaseModel):
    id: UUID
    claim_id: UUID
    internal_decision_id: UUID
    insurer_reference: str
    insurer_decision_status: str
    insurer_response_reference: str | None
    received_at: datetime | None
    verified_at: datetime | None


class MotorClaimDecisionResponse(BaseModel):
    id: UUID
    decision_reference: str
    claim_id: UUID
    assessment_id: UUID
    reviewer_user_id: UUID
    reviewer_role: str
    decision_type: str
    decision_status: str
    decision_summary: str
    decision_justification: str
    rejection_reason_category: str | None
    policy_clause_reference: str | None
    customer_facing_explanation: str | None
    approved_amount_paise: int | None
    deductible_paise: int | None
    currency: str
    authority_reference: str | None
    decision_version: int
    previous_decision_id: UUID | None
    submitted_at: datetime | None
    created_at: datetime
    updated_at: datetime
    events: list[DecisionEventResponse]
    approvals: list[DecisionApprovalResponse]
    insurer_record: InsurerDecisionResponse | None


class DecisionReviewWorkspaceResponse(BaseModel):
    claim_overview: dict[str, Any]
    assessment: dict[str, Any] | None
    policy_info: dict[str, Any]
    ml_assessment: dict[str, Any]
    fraud_investigation: dict[str, Any] | None
    reviewer_authority_limit_paise: int
    maker_checker_threshold_paise: int
    current_decision: MotorClaimDecisionResponse | None
    decision_history: list[MotorClaimDecisionResponse]
