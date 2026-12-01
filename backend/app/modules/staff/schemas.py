"""Pydantic v2 schemas for Staff, Fraud Risk, Reserve Estimation, and Admin endpoints."""

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class StaffClaimQueueItem(BaseModel):
    id: UUID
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


class StaffClaimDecisionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    decision: str = Field(pattern="^(approved|rejected|additional_info_required)$")
    reason: str = Field(min_length=5, max_length=1000)
    approved_amount_paise: int | None = Field(default=None, ge=0)


class StaffClaimDecisionResponse(BaseModel):
    claim_id: UUID
    decision: str
    internal_status: str
    customer_status: str
    decided_by: UUID
    decided_at: datetime


class FraudRiskAssessmentItem(BaseModel):
    claim_id: UUID
    claim_reference: str
    risk_score: float
    risk_category: str
    scoring_method: str
    detected_anomalies: list[str]
    recommended_investigation_steps: list[str]
    disclaimer: str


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


class AdminOverviewResponse(BaseModel):
    users_by_role: dict[str, int]
    total_policies: int
    total_claims: int
    model_versions: list[dict[str, str]]
