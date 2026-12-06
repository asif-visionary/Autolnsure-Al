"""Deterministic Reserve Estimation preserving the repository's operational planning rule."""

from __future__ import annotations

from typing import Any

from app.modules.motor.ml.output_validation import validate_reserve_output
from app.modules.motor.ml.reserve_estimation.schemas import ReserveEstimationAdapterResult

BASELINE_UNASSESSED_RESERVE_PAISE = 2_500_000  # ₹25,000


def run_deterministic_reserve_estimator(
    *,
    inputs: dict[str, Any],
    predicted_claim_amount_paise: int | None,
    methodology_version: str = "deterministic_reserve_v1",
) -> ReserveEstimationAdapterResult:
    cust_est = inputs.get("customer_estimated_amount_paise")
    ocr_est = inputs.get("ocr_repair_estimate_paise")

    if predicted_claim_amount_paise is not None and predicted_claim_amount_paise >= 0:
        est_paise = int(predicted_claim_amount_paise)
        basis = "ml_claim_prediction"
    elif isinstance(cust_est, int) and cust_est > 0:
        est_paise = cust_est
        basis = "customer_repair_estimate"
    elif isinstance(ocr_est, int) and ocr_est > 0:
        est_paise = ocr_est
        basis = "ocr_repair_estimate"
    else:
        est_paise = BASELINE_UNASSESSED_RESERVE_PAISE
        basis = "baseline_unassessed_reserve"

    lower_paise = int(est_paise * 0.8)
    upper_paise = int(est_paise * 1.2)

    val = validate_reserve_output(
        estimated_reserve_paise=est_paise,
        lower_bound_paise=lower_paise,
        upper_bound_paise=upper_paise,
    )
    if not val.valid:
        return ReserveEstimationAdapterResult(
            execution_status="FAILED",
            estimated_reserve_paise=None,
            lower_bound_paise=None,
            upper_bound_paise=None,
            currency="INR",
            estimation_method="deterministic_rule",
            methodology_version=methodology_version,
            assumptions=[],
            input_reference={"basis": basis},
            error_message="; ".join(val.reasons),
        )

    return ReserveEstimationAdapterResult(
        execution_status="COMPLETED",
        estimated_reserve_paise=est_paise,
        lower_bound_paise=lower_paise,
        upper_bound_paise=upper_paise,
        currency="INR",
        estimation_method="deterministic_rule",
        methodology_version=methodology_version,
        assumptions=[
            "Deterministic operational reserve rule (not a trained ML model or certified actuarial valuation).",
            f"Reserve basis selected: {basis}.",
            "Applies a ±20% planning band around the selected basis.",
        ],
        input_reference={
            "basis": basis,
            "predicted_claim_amount_paise": predicted_claim_amount_paise,
            "customer_estimated_amount_paise": cust_est,
            "ocr_repair_estimate_paise": ocr_est,
        },
    )
