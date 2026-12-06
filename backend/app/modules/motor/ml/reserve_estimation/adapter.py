"""Adapter isolating Reserve Estimation input validation and execution."""

from __future__ import annotations

from typing import Any

from app.core.logging import get_logger
from app.modules.motor.ml.input_validation import validate_reserve_input
from app.modules.motor.ml.models import MotorMLModelRegistry
from app.modules.motor.ml.reserve_estimation.estimator import run_deterministic_reserve_estimator
from app.modules.motor.ml.reserve_estimation.schemas import ReserveEstimationAdapterResult

logger = get_logger(__name__)


class ReserveEstimationAdapter:
    def execute(
        self,
        *,
        inputs: dict[str, Any],
        predicted_claim_amount_paise: int | None,
        registry_entry: MotorMLModelRegistry | None,
    ) -> ReserveEstimationAdapterResult:
        if registry_entry is None:
            return ReserveEstimationAdapterResult(
                execution_status="UNAVAILABLE",
                estimated_reserve_paise=None,
                lower_bound_paise=None,
                upper_bound_paise=None,
                currency="INR",
                estimation_method="deterministic_rule",
                methodology_version="disabled",
                assumptions=[],
                input_reference={},
                error_message="Reserve estimation methodology is disabled in registry.",
            )

        val_in = validate_reserve_input(inputs)
        if not val_in.valid:
            return ReserveEstimationAdapterResult(
                execution_status="DATA_PENDING",
                estimated_reserve_paise=None,
                lower_bound_paise=None,
                upper_bound_paise=None,
                currency="INR",
                estimation_method="deterministic_rule",
                methodology_version=registry_entry.model_version,
                assumptions=[],
                input_reference={},
                error_message="; ".join(val_in.reasons),
            )

        try:
            return run_deterministic_reserve_estimator(
                inputs=inputs,
                predicted_claim_amount_paise=predicted_claim_amount_paise,
                methodology_version=registry_entry.model_version,
            )
        except Exception as exc:  # noqa: BLE001
            logger.warning("motor_reserve_estimation_failed", err=type(exc).__name__)
            return ReserveEstimationAdapterResult(
                execution_status="FAILED",
                estimated_reserve_paise=None,
                lower_bound_paise=None,
                upper_bound_paise=None,
                currency="INR",
                estimation_method="deterministic_rule",
                methodology_version=registry_entry.model_version,
                assumptions=[],
                input_reference={},
                error_message=f"Reserve estimation failed: {type(exc).__name__}",
            )
