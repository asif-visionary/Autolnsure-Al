"""Adapter isolating Fraud Risk Assessment input validation and execution."""

from __future__ import annotations

from typing import Any

from app.core.logging import get_logger
from app.modules.motor.ml.fraud_detection.detector import run_fraud_risk_detector
from app.modules.motor.ml.fraud_detection.schemas import FraudAssessmentAdapterResult
from app.modules.motor.ml.input_validation import validate_fraud_input
from app.modules.motor.ml.models import MotorMLModelRegistry

logger = get_logger(__name__)


class FraudDetectionAdapter:
    def execute(
        self,
        *,
        features: dict[str, Any],
        peer_feature_rows: list[list[float]],
        registry_entry: MotorMLModelRegistry | None,
    ) -> FraudAssessmentAdapterResult:
        if registry_entry is None:
            return FraudAssessmentAdapterResult(
                execution_status="UNAVAILABLE",
                score_type="rule_based_indicator",
                risk_score=None,
                risk_category="LOW",
                risk_indicators=[],
                explanation_metadata={},
                model_version="none",
                error_message="Fraud detection model is disabled in registry.",
            )

        val_in = validate_fraud_input(features)
        if not val_in.valid:
            return FraudAssessmentAdapterResult(
                execution_status="DATA_PENDING",
                score_type="rule_based_indicator",
                risk_score=None,
                risk_category="LOW",
                risk_indicators=[],
                explanation_metadata={},
                model_version=registry_entry.model_version,
                error_message="; ".join(val_in.reasons),
            )

        try:
            return run_fraud_risk_detector(
                features=features,
                peer_feature_rows=peer_feature_rows,
                model_version=registry_entry.model_version,
            )
        except Exception as exc:  # noqa: BLE001
            logger.warning("motor_fraud_detection_failed", err=type(exc).__name__)
            return FraudAssessmentAdapterResult(
                execution_status="FAILED",
                score_type="rule_based_indicator",
                risk_score=None,
                risk_category="LOW",
                risk_indicators=[],
                explanation_metadata={},
                model_version=registry_entry.model_version,
                error_message=f"Fraud detection failed: {type(exc).__name__}",
            )
