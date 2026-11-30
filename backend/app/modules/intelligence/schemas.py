"""Pydantic v2 DTOs for Phase 5 Claim Amount Predictions, SHAP Explanations & Model Registry."""

from datetime import datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class ClaimPredictionFactorResponse(BaseModel):
    feature_name: str
    customer_label: str
    direction: str
    magnitude_inr: float


class ClaimPredictionResponse(BaseModel):
    prediction_id: UUID
    claim_id: UUID
    prediction_status: str
    predicted_amount_paise: int | None
    lower_estimate_paise: int | None
    upper_estimate_paise: int | None
    currency: str
    model_version: str | None
    algorithm: str | None
    is_stale: bool
    predicted_at: datetime | None
    created_at: datetime
    customer_readable_summary: str
    disclaimer: str
    explanation_method: str | None
    explanation_status: str | None
    top_factors: list[ClaimPredictionFactorResponse]


class ClaimModelStatusResponse(BaseModel):
    available: bool
    model_name: str | None = None
    version: str | None = None
    algorithm: str | None = None
    feature_schema_version: str | None = None
    dataset_reference: str | None = None
    trained_at: str | None = None
    reason: str | None = None


class InternalModelRegisterRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    model_name: str = Field(min_length=2, max_length=64)
    version: str = Field(min_length=2, max_length=64)
    algorithm: str = Field(min_length=2, max_length=64)
    artifact_reference: str = Field(min_length=2, max_length=255)
    training_dataset_reference: str = Field(min_length=2, max_length=128)
    metrics_json: dict[str, Any] = Field(default_factory=dict)
    deployment_status: str = Field(default="deployed")


class InternalOutcomeRecordRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    actual_assessed_paise: int | None = Field(default=None, ge=0)
    actual_settled_paise: int | None = Field(default=None, ge=0)
