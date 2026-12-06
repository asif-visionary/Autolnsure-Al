"""Input schema and range validation for Motor ML models."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from app.modules.intelligence.features import ALL_MODEL_FEATURES


@dataclass(frozen=True)
class ValidationOutcome:
    valid: bool
    reasons: list[str]


def validate_claim_prediction_input(features: dict[str, Any]) -> ValidationOutcome:
    reasons: list[str] = []
    for key in ALL_MODEL_FEATURES:
        if key not in features or features[key] is None:
            reasons.append(f"Missing required prediction feature: {key}")
    age = features.get("vehicle_age_years")
    if isinstance(age, (int, float)) and (age < 0 or age > 30):
        reasons.append(f"vehicle_age_years ({age}) out of supported range [0, 30].")
    idv = features.get("policy_idv_inr")
    if isinstance(idv, (int, float)) and (idv <= 0 or idv > 50_000_000):
        reasons.append("policy_idv_inr out of supported range.")
    return ValidationOutcome(valid=len(reasons) == 0, reasons=reasons)


def validate_fraud_input(features: dict[str, Any]) -> ValidationOutcome:
    reasons: list[str] = []
    if features.get("policy_idv_paise", 0) <= 0:
        reasons.append("Authoritative policy IDV is required for fraud ratio calculation.")
    if features.get("claim_frequency", 0) < 1:
        reasons.append("Invalid claim frequency.")
    return ValidationOutcome(valid=len(reasons) == 0, reasons=reasons)


def validate_reserve_input(inputs: dict[str, Any]) -> ValidationOutcome:
    reasons: list[str] = []
    if "claim_id" not in inputs:
        reasons.append("Missing claim_id for reserve estimation.")
    return ValidationOutcome(valid=len(reasons) == 0, reasons=reasons)
