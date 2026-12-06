"""Schemas for Motor Fraud Risk Assessment adapter."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class FraudAssessmentAdapterResult:
    execution_status: str  # "COMPLETED" | "FAILED" | "UNAVAILABLE" | "DATA_PENDING"
    score_type: str
    risk_score: float | None
    risk_category: str  # "LOW" | "MEDIUM" | "HIGH" | "CRITICAL"
    risk_indicators: list[str]
    explanation_metadata: dict[str, Any]
    model_version: str
    error_message: str | None = None
