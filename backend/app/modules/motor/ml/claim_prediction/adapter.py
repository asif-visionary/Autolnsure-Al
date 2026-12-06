"""Adapter isolating Claim Amount Prediction input validation, loading, and failure handling."""

from __future__ import annotations

from typing import Any

from app.core.config import Settings
from app.core.logging import get_logger
from app.modules.intelligence.features import (
    FEATURE_SCHEMA_VERSION,
    MANDATORY_PREDICTION_DISCLAIMER,
)
from app.modules.motor.ml.claim_prediction.predictor import run_claim_prediction_model
from app.modules.motor.ml.claim_prediction.schemas import ClaimPredictionAdapterResult
from app.modules.motor.ml.input_validation import validate_claim_prediction_input
from app.modules.motor.ml.model_loader import resolve_models_dir
from app.modules.motor.ml.models import MotorMLModelRegistry

logger = get_logger(__name__)


class ClaimPredictionAdapter:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings

    def execute(
        self,
        *,
        features: dict[str, Any],
        registry_entry: MotorMLModelRegistry | None,
    ) -> ClaimPredictionAdapterResult:
        if not self.settings.ml_inference_enabled:
            return ClaimPredictionAdapterResult(
                execution_status="UNAVAILABLE",
                predicted_claim_amount_paise=None,
                lower_estimate_paise=None,
                upper_estimate_paise=None,
                currency="INR",
                model_version="disabled",
                feature_schema_version=FEATURE_SCHEMA_VERSION,
                uncertainty_metadata={},
                disclaimer=MANDATORY_PREDICTION_DISCLAIMER,
                error_message="ML inference is disabled by configuration.",
            )

        if registry_entry is None or not registry_entry.artifact_reference:
            return ClaimPredictionAdapterResult(
                execution_status="UNAVAILABLE",
                predicted_claim_amount_paise=None,
                lower_estimate_paise=None,
                upper_estimate_paise=None,
                currency="INR",
                model_version="none",
                feature_schema_version=FEATURE_SCHEMA_VERSION,
                uncertainty_metadata={},
                disclaimer=MANDATORY_PREDICTION_DISCLAIMER,
                error_message="No active claim prediction model is deployed in registry.",
            )

        val_in = validate_claim_prediction_input(features)
        if not val_in.valid:
            return ClaimPredictionAdapterResult(
                execution_status="DATA_PENDING",
                predicted_claim_amount_paise=None,
                lower_estimate_paise=None,
                upper_estimate_paise=None,
                currency="INR",
                model_version=registry_entry.model_version,
                feature_schema_version=registry_entry.feature_schema_version,
                uncertainty_metadata={},
                disclaimer=MANDATORY_PREDICTION_DISCLAIMER,
                error_message="; ".join(val_in.reasons),
            )

        try:
            return run_claim_prediction_model(
                features=features,
                models_dir=resolve_models_dir(self.settings.ml_models_dir),
                artifact_reference=registry_entry.artifact_reference,
                expected_checksum=registry_entry.artifact_checksum,
                model_version=registry_entry.model_version,
            )
        except Exception as exc:  # noqa: BLE001
            logger.warning("motor_claim_prediction_failed", err=type(exc).__name__)
            return ClaimPredictionAdapterResult(
                execution_status="FAILED",
                predicted_claim_amount_paise=None,
                lower_estimate_paise=None,
                upper_estimate_paise=None,
                currency="INR",
                model_version=registry_entry.model_version,
                feature_schema_version=registry_entry.feature_schema_version,
                uncertainty_metadata={},
                disclaimer=MANDATORY_PREDICTION_DISCLAIMER,
                error_message=f"Claim prediction failed: {type(exc).__name__}",
            )
