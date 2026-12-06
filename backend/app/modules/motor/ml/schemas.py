"""Pydantic v2 DTOs for Motor Insurance ML Inference, Staff Assessment & Admin ML Operations."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class MotorMLJobStatusResponse(BaseModel):
    id: UUID
    claim_id: UUID
    job_status: str
    claim_prediction_status: str
    fraud_assessment_status: str
    reserve_estimation_status: str
    attempt_count: int
    duration_ms: int | None
    error_code: str | None
    safe_error_message: str | None
    missing_fields: list[str]
    requested_at: datetime
    started_at: datetime | None
    completed_at: datetime | None


class MotorClaimPredictionResponse(BaseModel):
    id: UUID
    claim_id: UUID
    processing_job_id: UUID
    predicted_claim_amount_paise: int | None
    lower_estimate_paise: int | None
    upper_estimate_paise: int | None
    currency: str
    uncertainty_metadata: dict[str, Any]
    execution_status: str
    prediction_timestamp: datetime | None
    feature_schema_version: str
    model_version: str
    disclaimer: str


class MotorFraudAssessmentResponse(BaseModel):
    id: UUID
    claim_id: UUID
    processing_job_id: UUID
    score_type: str
    risk_score: float | None
    risk_category: str
    risk_indicators: list[str]
    explanation_metadata: dict[str, Any]
    execution_status: str
    assessment_timestamp: datetime | None
    human_review_status: str
    model_version: str


class MotorReserveEstimateResponse(BaseModel):
    id: UUID
    claim_id: UUID
    processing_job_id: UUID
    estimated_reserve_paise: int | None
    lower_bound_paise: int | None
    upper_bound_paise: int | None
    currency: str
    estimation_method: str
    methodology_version: str
    assumptions: list[str]
    input_reference: dict[str, Any]
    execution_status: str
    estimation_timestamp: datetime | None


class MotorMLReviewEventResponse(BaseModel):
    id: UUID
    claim_id: UUID
    ml_result_type: str
    reviewer_user_id: UUID
    review_outcome: str
    review_notes: str
    previous_result_reference: str | None
    created_at: datetime


class MotorMLCombinedResultsResponse(BaseModel):
    claim_id: UUID
    advisory_label: str = "AI-generated assessment — human review required."
    latest_job: MotorMLJobStatusResponse | None
    prediction: MotorClaimPredictionResponse | None
    fraud_assessment: MotorFraudAssessmentResponse | None
    reserve_estimate: MotorReserveEstimateResponse | None
    review_history: list[MotorMLReviewEventResponse]


class MotorMLProcessRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    force_reprocess: bool = False


class MotorMLHumanReviewRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    ml_result_type: Literal["claim_prediction", "fraud_assessment", "reserve_estimate", "combined"]
    review_outcome: Literal[
        "acknowledged",
        "verified",
        "missing_info_requested",
        "escalated_to_fraud",
        "overridden_for_assessment",
    ]
    review_notes: str = Field(min_length=3, max_length=2000)


class MotorMLRegistryStatusUpdateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    deployment_status: Literal["ACTIVE", "DISABLED", "RETIRED"]
