"""Output validation for Motor ML predictions, fraud assessments, and reserve estimates."""

from __future__ import annotations

import math

from app.modules.motor.ml.input_validation import ValidationOutcome


def validate_claim_prediction_output(
    *,
    predicted_amount_paise: int | None,
    lower_estimate_paise: int | None,
    upper_estimate_paise: int | None,
) -> ValidationOutcome:
    reasons: list[str] = []
    if predicted_amount_paise is None:
        reasons.append("Predicted claim amount is None.")
    elif predicted_amount_paise < 0 or predicted_amount_paise > 10_000_000_000:
        reasons.append("Predicted claim amount is outside business bounds.")
    if (
        lower_estimate_paise is not None
        and upper_estimate_paise is not None
        and lower_estimate_paise > upper_estimate_paise
    ):
        reasons.append("Prediction lower interval exceeds upper interval.")
    return ValidationOutcome(valid=len(reasons) == 0, reasons=reasons)


def validate_fraud_output(
    *,
    risk_score: float | None,
    risk_category: str,
) -> ValidationOutcome:
    reasons: list[str] = []
    if risk_score is None or not math.isfinite(risk_score):
        reasons.append("Fraud risk score must be finite.")
    elif risk_score < 0.0 or risk_score > 1.0:
        reasons.append("Fraud risk score must lie in [0.0, 1.0].")
    if risk_category not in ("LOW", "MEDIUM", "HIGH", "CRITICAL"):
        reasons.append(f"Unsupported risk category: {risk_category}")
    return ValidationOutcome(valid=len(reasons) == 0, reasons=reasons)


def validate_reserve_output(
    *,
    estimated_reserve_paise: int | None,
    lower_bound_paise: int | None,
    upper_bound_paise: int | None,
) -> ValidationOutcome:
    reasons: list[str] = []
    if estimated_reserve_paise is None or estimated_reserve_paise < 0:
        reasons.append("Estimated reserve must be non-negative.")
    if (
        lower_bound_paise is not None
        and upper_bound_paise is not None
        and lower_bound_paise > upper_bound_paise
    ):
        reasons.append("Reserve lower bound exceeds upper bound.")
    return ValidationOutcome(valid=len(reasons) == 0, reasons=reasons)
