"""Schemas for Motor Claim Amount Prediction adapter."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class ClaimPredictionAdapterResult:
    execution_status: str  # "COMPLETED" | "FAILED" | "UNAVAILABLE" | "DATA_PENDING"
    predicted_claim_amount_paise: int | None
    lower_estimate_paise: int | None
    upper_estimate_paise: int | None
    currency: str
    model_version: str
    feature_schema_version: str
    uncertainty_metadata: dict[str, Any]
    disclaimer: str
    error_message: str | None = None
