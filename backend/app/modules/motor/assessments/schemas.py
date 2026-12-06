"""Pydantic v2 DTOs for the Motor Insurance Claims Officer Assessment System."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

ReviewCategoryLiteral = Literal[
    "document_review",
    "claim_review",
    "policy_coverage_review",
    "ml_assessment_review",
    "fraud_investigation_review",
]

ReviewStatusLiteral = Literal[
    "VERIFIED",
    "NOT_VERIFIED",
    "ADDITIONAL_INFORMATION_REQUIRED",
    "NOT_APPLICABLE",
    "REQUIRES_SPECIALIST_REVIEW",
]

AssessmentOutcomeLiteral = Literal[
    "READY_FOR_AUTHORISED_DECISION",
    "ADDITIONAL_INFORMATION_REQUIRED",
    "REFER_TO_FRAUD_INVESTIGATION",
    "REFER_TO_UNDERWRITING",
    "REFER_TO_SUPERVISOR",
    "FURTHER_TECHNICAL_ASSESSMENT_REQUIRED",
    "ASSESSMENT_INCOMPLETE",
]


class AssessmentReviewSectionInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    review_category: ReviewCategoryLiteral
    review_status: ReviewStatusLiteral
    findings: str = Field(default="", max_length=4000)
    observations: str = Field(default="", max_length=4000)
    checklist: dict[str, Any] = Field(default_factory=dict)


class AssessmentReviewSectionResponse(BaseModel):
    id: UUID
    review_category: str
    review_status: str
    findings: str
    observations: str
    checklist: dict[str, Any]
    updated_at: datetime


class AssessmentEvidenceResponse(BaseModel):
    id: UUID
    assessment_id: UUID
    document_id: UUID | None
    ml_result_id: UUID | None
    fraud_investigation_id: UUID | None
    evidence_category: str
    description: str
    source_reference: str
    added_by: UUID
    created_at: datetime


class AssessmentEventResponse(BaseModel):
    id: UUID
    assessment_id: UUID
    actor_user_id: UUID
    event_type: str
    previous_status: str | None
    new_status: str | None
    reason: str
    metadata: dict[str, Any]
    created_at: datetime


class AssessmentAmendmentResponse(BaseModel):
    id: UUID
    assessment_id: UUID
    author_user_id: UUID
    amendment_reason: str
    amendment_notes: str
    recommended_outcome: str | None
    created_at: datetime


class MotorClaimAssessmentItemResponse(BaseModel):
    id: UUID
    assessment_reference: str
    claim_id: UUID
    author_user_id: UUID
    assigned_staff_assignment_id: UUID | None
    assessment_version: int
    review_category: str
    assessment_status: str
    assessment_outcome: str
    assessment_summary: str
    key_findings: str
    supporting_evidence_summary: str
    unresolved_issues: str
    missing_information: str
    risk_discrepancy_observations: str
    recommended_next_action: str
    recommended_assessment_paise: int | None
    recommended_assessment_basis: str | None
    currency: str
    submitted_at: datetime | None
    created_at: datetime
    updated_at: datetime
    reviews: list[AssessmentReviewSectionResponse]
    evidence: list[AssessmentEvidenceResponse]
    events: list[AssessmentEventResponse]
    amendments: list[AssessmentAmendmentResponse]


class MotorClaimAssessmentWorkspaceResponse(BaseModel):
    claim_overview: dict[str, Any]
    vehicle_info: dict[str, Any]
    policy_info: dict[str, Any]
    incident_details: dict[str, Any]
    documents_and_ocr: list[dict[str, Any]]
    ml_assessment: dict[str, Any]
    fraud_investigation: dict[str, Any] | None
    financial_summary: dict[str, Any]
    current_assessment: MotorClaimAssessmentItemResponse | None
    assessment_history: list[MotorClaimAssessmentItemResponse]


class AssessmentDraftCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    review_category: str = Field(default="standard_motor_review", min_length=2, max_length=64)
    assessment_outcome: AssessmentOutcomeLiteral = "ASSESSMENT_INCOMPLETE"
    assessment_summary: str = Field(default="", max_length=6000)
    key_findings: str = Field(default="", max_length=6000)
    supporting_evidence_summary: str = Field(default="", max_length=4000)
    unresolved_issues: str = Field(default="", max_length=4000)
    missing_information: str = Field(default="", max_length=4000)
    risk_discrepancy_observations: str = Field(default="", max_length=4000)
    recommended_next_action: str = Field(default="", max_length=2000)
    recommended_assessment_paise: int | None = Field(default=None, ge=0, le=10_000_000_000)
    recommended_assessment_basis: str | None = Field(default=None, max_length=128)
    reviews: list[AssessmentReviewSectionInput] = Field(default_factory=list)


class AssessmentSubmitRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    confirm_submission: bool
    assessment_outcome: AssessmentOutcomeLiteral | None = None
    assessment_summary: str | None = Field(default=None, max_length=6000)
    key_findings: str | None = Field(default=None, max_length=6000)
    recommended_next_action: str | None = Field(default=None, max_length=2000)


class AssessmentAmendmentCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    amendment_reason: str = Field(min_length=5, max_length=1000)
    amendment_notes: str = Field(min_length=10, max_length=4000)
    recommended_outcome: AssessmentOutcomeLiteral | None = None


class AssessmentEvidenceCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    document_id: UUID | None = None
    ml_result_id: UUID | None = None
    fraud_investigation_id: UUID | None = None
    evidence_category: str = Field(min_length=2, max_length=64)
    description: str = Field(min_length=5, max_length=2000)
    source_reference: str = Field(default="", max_length=255)


class SupervisorReturnAssessmentRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    reason: str = Field(min_length=5, max_length=1000)


class AdminAssessmentSummaryRow(BaseModel):
    id: UUID
    assessment_reference: str
    claim_id: UUID
    claim_reference: str
    author_user_id: UUID
    author_name: str | None
    assessment_version: int
    assessment_status: str
    assessment_outcome: str
    submitted_at: datetime | None
    updated_at: datetime


class AdminMotorAssessmentsOverviewResponse(BaseModel):
    metrics: dict[str, int]
    assessments: list[AdminAssessmentSummaryRow]
