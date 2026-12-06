"""Pydantic v2 DTOs for the Fraud Analyst Investigation & Review System."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

NoteCategoryLiteral = Literal[
    "Initial Review",
    "Document Review",
    "Policy Verification",
    "Claim Information Review",
    "Vehicle Information Review",
    "Evidence Analysis",
    "Risk Indicator Analysis",
    "Additional Information Request",
    "Investigation Update",
    "Final Investigation Summary",
]

InvestigationStatusLiteral = Literal[
    "NEW",
    "ASSIGNED",
    "UNDER_INVESTIGATION",
    "ADDITIONAL_EVIDENCE_REQUIRED",
    "AWAITING_SUPERVISOR_REVIEW",
    "ESCALATED",
    "COMPLETED",
    "CLOSED",
]

InvestigationOutcomeLiteral = Literal[
    "NO_SIGNIFICANT_CONCERN_IDENTIFIED",
    "INCONSISTENCY_REQUIRES_CLARIFICATION",
    "ADDITIONAL_EVIDENCE_REQUIRED",
    "FURTHER_INVESTIGATION_RECOMMENDED",
    "REFERRED_FOR_AUTHORISED_REVIEW",
    "INSUFFICIENT_INFORMATION",
]


class FraudInvestigationSummaryItem(BaseModel):
    id: UUID
    investigation_reference: str
    claim_id: UUID
    claim_reference: str
    fraud_assessment_id: UUID | None
    assigned_analyst_id: UUID | None
    assigned_analyst_name: str | None = None
    risk_category: str
    score_type: str
    risk_score: float | None
    model_version: str
    investigation_priority: str
    investigation_status: str
    assignment_status: str
    trigger_type: str
    created_at: datetime
    updated_at: datetime
    completed_at: datetime | None


class FraudInvestigationMetrics(BaseModel):
    my_active: int
    new_count: int
    under_investigation: int
    additional_evidence_required: int
    escalated: int
    completed: int
    unassigned: int = 0


class FraudInvestigationDashboardResponse(BaseModel):
    metrics: FraudInvestigationMetrics
    investigations: list[FraudInvestigationSummaryItem]


class FraudNoteResponse(BaseModel):
    id: UUID
    investigation_id: UUID
    claim_reference: str
    author_user_id: UUID
    note_category: str
    investigation_summary: str
    observations: str
    evidence_reviewed: str
    identified_inconsistencies: str
    potential_risk_indicators: str
    supporting_document_refs: list[str]
    additional_evidence_required: str
    recommended_next_action: str
    note_status: str
    parent_note_id: UUID | None
    is_ai_assisted_draft: bool
    save_status: str = "persisted"
    created_at: datetime
    updated_at: datetime


class FraudEvidenceResponse(BaseModel):
    id: UUID
    investigation_id: UUID
    claim_id: UUID
    document_id: UUID | None
    evidence_category: str
    description: str
    source_type: str
    source_reference: str
    added_by: UUID
    created_at: datetime


class FraudEventResponse(BaseModel):
    id: UUID
    investigation_id: UUID
    actor_user_id: UUID
    event_type: str
    previous_status: str | None
    new_status: str | None
    reason: str
    metadata: dict[str, Any]
    created_at: datetime


class FraudOutcomeResponse(BaseModel):
    id: UUID
    investigation_id: UUID
    analyst_user_id: UUID
    outcome_type: str
    outcome_summary: str
    final_note_id: UUID | None
    submitted_at: datetime


class FraudInvestigationDetailResponse(BaseModel):
    investigation: FraudInvestigationSummaryItem
    advisory_label: str = "AI-generated fraud indicators — Investigation required."
    claim_info: dict[str, Any]
    ml_fraud_assessment: dict[str, Any] | None
    prediction_and_reserve: dict[str, Any]
    supporting_documents: list[dict[str, Any]]
    evidence: list[FraudEvidenceResponse]
    notes: list[FraudNoteResponse]
    events: list[FraudEventResponse]
    outcomes: list[FraudOutcomeResponse]


class FraudNoteCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    note_category: NoteCategoryLiteral
    investigation_summary: str = Field(min_length=5, max_length=4000)
    observations: str = Field(default="", max_length=6000)
    evidence_reviewed: str = Field(default="", max_length=4000)
    identified_inconsistencies: str = Field(default="", max_length=4000)
    potential_risk_indicators: str = Field(default="", max_length=4000)
    supporting_document_refs: list[UUID] = Field(default_factory=list, max_length=25)
    additional_evidence_required: str = Field(default="", max_length=2000)
    recommended_next_action: str = Field(default="", max_length=2000)
    note_status: Literal["draft", "submitted", "addendum"] = "submitted"
    parent_note_id: UUID | None = None
    is_ai_assisted_draft: bool = False


class FraudDraftUpdateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    note_category: NoteCategoryLiteral | None = None
    investigation_summary: str = Field(min_length=5, max_length=4000)
    observations: str = Field(default="", max_length=6000)
    evidence_reviewed: str = Field(default="", max_length=4000)
    identified_inconsistencies: str = Field(default="", max_length=4000)
    potential_risk_indicators: str = Field(default="", max_length=4000)
    supporting_document_refs: list[UUID] = Field(default_factory=list, max_length=25)
    additional_evidence_required: str = Field(default="", max_length=2000)
    recommended_next_action: str = Field(default="", max_length=2000)
    submit: bool = False


class FraudEvidenceCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    document_id: UUID | None = None
    evidence_category: str = Field(min_length=2, max_length=64)
    description: str = Field(min_length=5, max_length=2000)
    source_type: Literal[
        "original_document",
        "ocr_extracted",
        "policy_record",
        "vehicle_record",
        "claim_record",
        "ai_indicator",
        "analyst_observation",
        "external_verified",
    ]
    source_reference: str = Field(default="", max_length=255)


class FraudStatusUpdateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    new_status: InvestigationStatusLiteral
    reason: str = Field(min_length=3, max_length=1000)


class FraudCompleteRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    outcome_type: InvestigationOutcomeLiteral
    outcome_summary: str = Field(min_length=10, max_length=4000)
    final_note_id: UUID | None = None


class FraudEscalateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    reason: str = Field(min_length=5, max_length=1000)


class AdminFraudAssignRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    analyst_user_id: UUID
    reason: str = Field(default="Assigned by supervisor", min_length=3, max_length=500)


class FraudAssistantDraftResponse(BaseModel):
    investigation_id: UUID
    advisory_label: str = "AI-generated draft assistance — human review required."
    provider: str
    draft_summary: str
    checklist: list[str]
    clarification_questions: list[str]
