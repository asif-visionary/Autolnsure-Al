"""Claim Amount Prediction execution using the trusted trained XGBoost pipeline."""

from __future__ import annotations

import math
from pathlib import Path
from typing import Any

from app.modules.intelligence.features import (
    FEATURE_SCHEMA_VERSION,
    MANDATORY_PREDICTION_DISCLAIMER,
    features_to_dataframe,
)
from app.modules.motor.ml.claim_prediction.schemas import ClaimPredictionAdapterResult
from app.modules.motor.ml.model_loader import load_trusted_bundle
from app.modules.motor.ml.output_validation import validate_claim_prediction_output


def run_claim_prediction_model(
    *,
    features: dict[str, Any],
    models_dir: Path,
    artifact_reference: str,
    expected_checksum: str | None,
    model_version: str,
) -> ClaimPredictionAdapterResult:
    bundle = load_trusted_bundle(
        models_dir=models_dir,
        artifact_reference=artifact_reference,
        expected_checksum=expected_checksum,
    )
    pipe = bundle["pipeline"]
    q_low = float(bundle.get("conformal_q10_inr", 0.0))
    q_high = float(bundle.get("conformal_q90_inr", 0.0))
    algorithm = str(bundle.get("algorithm", "xgboost"))
    schema_ver = str(bundle.get("feature_schema_version", FEATURE_SCHEMA_VERSION))

    df = features_to_dataframe(features)
    raw_pred = float(pipe.predict(df)[0])
    if not math.isfinite(raw_pred):
        return ClaimPredictionAdapterResult(
            execution_status="FAILED",
            predicted_claim_amount_paise=None,
            lower_estimate_paise=None,
            upper_estimate_paise=None,
            currency="INR",
            model_version=model_version,
            feature_schema_version=schema_ver,
            uncertainty_metadata={},
            disclaimer=MANDATORY_PREDICTION_DISCLAIMER,
            error_message="Non-finite model output rejected.",
        )

    pred_paise = int(round(raw_pred * 100))
    lower_paise: int | None = None
    upper_paise: int | None = None
    uncertainty_meta: dict[str, Any] = {"algorithm": algorithm, "interval_supported": False}
    if q_low != 0.0 or q_high != 0.0:
        lower_inr = max(0.0, raw_pred + q_low)
        upper_inr = max(lower_inr, raw_pred + q_high)
        lower_paise = int(round(lower_inr * 100))
        upper_paise = int(round(upper_inr * 100))
        uncertainty_meta = {
            "algorithm": algorithm,
            "interval_supported": True,
            "interval_method": "split_conformal_80pct",
        }

    val = validate_claim_prediction_output(
        predicted_amount_paise=pred_paise,
        lower_estimate_paise=lower_paise,
        upper_estimate_paise=upper_paise,
    )
    if not val.valid:
        return ClaimPredictionAdapterResult(
            execution_status="FAILED",
            predicted_claim_amount_paise=None,
            lower_estimate_paise=None,
            upper_estimate_paise=None,
            currency="INR",
            model_version=model_version,
            feature_schema_version=schema_ver,
            uncertainty_metadata=uncertainty_meta,
            disclaimer=MANDATORY_PREDICTION_DISCLAIMER,
            error_message="; ".join(val.reasons),
        )

    return ClaimPredictionAdapterResult(
        execution_status="COMPLETED",
        predicted_claim_amount_paise=pred_paise,
        lower_estimate_paise=lower_paise,
        upper_estimate_paise=upper_paise,
        currency="INR",
        model_version=model_version,
        feature_schema_version=schema_ver,
        uncertainty_metadata=uncertainty_meta,
        disclaimer=MANDATORY_PREDICTION_DISCLAIMER,
    )
