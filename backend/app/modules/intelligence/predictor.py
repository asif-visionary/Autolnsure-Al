"""Model-Serving Abstraction & SHAP Attribution Engine (Module B — Stages N & O)."""

import math
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from app.core.config import Settings
from app.core.logging import get_logger
from app.modules.intelligence.features import (
    ALL_MODEL_FEATURES,
    CUSTOMER_FRIENDLY_FACTOR_NAMES,
    MANDATORY_PREDICTION_DISCLAIMER,
    features_to_dataframe,
)

logger = get_logger(__name__)


@dataclass(frozen=True)
class FeatureContribution:
    feature_name: str
    customer_label: str
    direction: str  # "increases_estimate" | "decreases_estimate" | "neutral"
    magnitude_inr: float


@dataclass(frozen=True)
class PredictionOutcome:
    available: bool
    status: str  # "completed" | "unavailable" | "failed"
    model_name: str | None
    model_version: str | None
    algorithm: str | None
    predicted_amount_paise: int | None
    lower_estimate_paise: int | None
    upper_estimate_paise: int | None
    explanation_method: str
    explanation_status: str  # "completed" | "fallback" | "failed"
    contributions: list[FeatureContribution]
    customer_summary: str
    disclaimer: str
    reason: str | None = None


class ClaimPredictionService:
    """Isolated ML inference service loading versioned joblib bundles and computing SHAP attributions."""

    def __init__(self, settings: Settings) -> None:
        self.enabled = settings.ml_inference_enabled
        self.models_dir = Path(settings.ml_models_dir)
        if not self.models_dir.is_absolute():
            # Resolve relative to backend root
            self.models_dir = Path(__file__).resolve().parents[3] / self.models_dir

    def find_latest_bundle_path(self, explicit_path: str | None = None) -> Path | None:
        base_dir = self.models_dir.resolve()
        if explicit_path:
            # P5-AUD-04: Reject path traversal / arbitrary joblib paths outside ml_models_dir
            candidate = (base_dir / explicit_path).resolve()
            if not str(candidate).startswith(str(base_dir)) or candidate.parent != base_dir:
                logger.warning("ml_invalid_artifact_path_blocked")
                return None
            return candidate if candidate.is_file() else None
        if not base_dir.is_dir():
            return None
        candidates = sorted(base_dir.glob("claim_amount_*.joblib"))
        return candidates[-1] if candidates else None

    def get_model_health(self, explicit_path: str | None = None) -> dict[str, Any]:
        if not self.enabled:
            return {"available": False, "reason": "ML inference is disabled by configuration."}
        path = self.find_latest_bundle_path(explicit_path)
        if path is None:
            return {"available": False, "reason": "No deployed claim prediction model artifact found."}
        try:
            import joblib

            bundle = joblib.load(path)
            return {
                "available": True,
                "model_name": bundle.get("model_name"),
                "version": bundle.get("version"),
                "algorithm": bundle.get("algorithm"),
                "feature_schema_version": bundle.get("feature_schema_version"),
                "dataset_reference": bundle.get("dataset_reference"),
                "trained_at": bundle.get("trained_at"),
            }
        except Exception as exc:  # noqa: BLE001
            logger.warning("ml_bundle_load_error", err=type(exc).__name__)
            return {"available": False, "reason": "Model artifact could not be loaded."}

    def predict(
        self,
        *,
        features: dict[str, Any],
        explicit_artifact_path: str | None = None,
    ) -> PredictionOutcome:
        if not self.enabled:
            return self._unavailable("ML inference is currently disabled.")

        for req_col in ALL_MODEL_FEATURES:
            if req_col not in features:
                return self._unavailable(f"Missing required model feature '{req_col}'.")

        bundle_path = self.find_latest_bundle_path(explicit_artifact_path)
        if bundle_path is None:
            return self._unavailable("No validated claim prediction model is currently deployed.")

        try:
            import joblib

            bundle = joblib.load(bundle_path)
            pipe = bundle["pipeline"]
            model_name = str(bundle.get("model_name", "claim_amount_predictor"))
            model_ver = str(bundle.get("version", "unknown"))
            algorithm = str(bundle.get("algorithm", "unknown"))
            q_low = float(bundle.get("conformal_q10_inr", 0.0))
            q_high = float(bundle.get("conformal_q90_inr", 0.0))
        except Exception as exc:  # noqa: BLE001
            logger.warning("ml_artifact_corrupt", err=type(exc).__name__)
            return self._unavailable("Model artifact failed integrity loading.")

        try:
            df = features_to_dataframe(features)
            raw_pred = float(pipe.predict(df)[0])
        except Exception as exc:  # noqa: BLE001
            logger.warning("ml_inference_error", err=type(exc).__name__)
            return self._unavailable("Model inference failed on provided claim inputs.", status_str="failed")

        # Strict output validation: reject NaN, Inf, negative, or absurdly large outputs
        if not math.isfinite(raw_pred) or raw_pred < 0.0 or raw_pred > 100_000_000.0:
            return self._unavailable(
                "Model output failed numerical sanity bounds.",
                status_str="failed",
            )

        pred_paise = int(round(raw_pred * 100))
        if q_low != 0.0 or q_high != 0.0:
            lower_inr = max(0.0, raw_pred + q_low)
            upper_inr = max(lower_inr, raw_pred + q_high)
            lower_paise: int | None = int(round(lower_inr * 100))
            upper_paise: int | None = int(round(upper_inr * 100))
        else:
            lower_paise = None
            upper_paise = None

        contributions, expl_method, expl_status = self._compute_shap_contributions(pipe, df, algorithm)
        summary = self._build_customer_summary(contributions, features)

        return PredictionOutcome(
            available=True,
            status="completed",
            model_name=model_name,
            model_version=model_ver,
            algorithm=algorithm,
            predicted_amount_paise=pred_paise,
            lower_estimate_paise=lower_paise,
            upper_estimate_paise=upper_paise,
            explanation_method=expl_method,
            explanation_status=expl_status,
            contributions=contributions,
            customer_summary=summary,
            disclaimer=MANDATORY_PREDICTION_DISCLAIMER,
        )

    def _compute_shap_contributions(
        self,
        pipe: Any,
        df: Any,
        algorithm: str,
    ) -> tuple[list[FeatureContribution], str, str]:
        """Compute SHAP feature attributions aggregated to original features; fall back safely if SHAP fails."""
        try:
            import numpy as np
            import shap

            prep = pipe.named_steps["prep"]
            est = pipe.named_steps["model"]
            transformed = prep.transform(df)
            encoded_names: list[str] = list(prep.get_feature_names_out())

            if algorithm in ("xgboost", "random_forest", "gradient_boosting"):
                explainer = shap.TreeExplainer(est)
                shap_vals = explainer.shap_values(transformed)
                method = "shap_tree"
            else:
                # Linear coefficients * transformed feature values as linear attribution
                coefs = getattr(est, "coef_", None)
                if coefs is None:
                    raise RuntimeError("No linear coefficients")
                shap_vals = np.asarray(transformed) * np.asarray(coefs)
                method = "linear_coeff"

            vals_1d = np.asarray(shap_vals).reshape(-1)
            grouped: dict[str, float] = {f: 0.0 for f in ALL_MODEL_FEATURES}
            for enc_name, val in zip(encoded_names, vals_1d, strict=True):
                # ColumnTransformer prefixes 'num__' or 'cat__'
                raw_part = enc_name.split("__", 1)[-1]
                matched_orig = next((f for f in ALL_MODEL_FEATURES if raw_part == f or raw_part.startswith(f"{f}_")), None)
                if matched_orig is not None:
                    grouped[matched_orig] += float(val)

            contribs: list[FeatureContribution] = []
            for fname, s_val in sorted(grouped.items(), key=lambda kv: abs(kv[1]), reverse=True)[:5]:
                direction = (
                    "increases_estimate"
                    if s_val > 250.0
                    else ("decreases_estimate" if s_val < -250.0 else "neutral")
                )
                contribs.append(
                    FeatureContribution(
                        feature_name=fname,
                        customer_label=CUSTOMER_FRIENDLY_FACTOR_NAMES.get(fname, fname.replace("_", " ").title()),
                        direction=direction,
                        magnitude_inr=round(abs(s_val), 2),
                    )
                )
            return contribs, method, "completed"
        except Exception as exc:  # noqa: BLE001
            logger.warning("shap_explanation_fallback", err=type(exc).__name__)
            fallback_contribs = [
                FeatureContribution(
                    feature_name=f,
                    customer_label=CUSTOMER_FRIENDLY_FACTOR_NAMES.get(f, f),
                    direction="neutral",
                    magnitude_inr=0.0,
                )
                for f in ("accident_type", "vehicle_category", "damage_count", "policy_idv_inr")
            ]
            return fallback_contribs, "input_summary_fallback", "fallback"

    @staticmethod
    def _build_customer_summary(contributions: list[FeatureContribution], features: dict[str, Any]) -> str:
        top_labels = [c.customer_label.lower() for c in contributions[:3]]
        factors_str = ", ".join(top_labels) if top_labels else "vehicle category, policy coverage, and reported damage"
        base = (
            f"Your indicative estimate considers {factors_str} based on the information currently supplied."
        )
        if features.get("has_customer_estimate") == 0:
            base += " Providing an itemized garage repair estimate may refine future estimates."
        return base

    @staticmethod
    def _unavailable(reason: str, *, status_str: str = "unavailable") -> PredictionOutcome:
        return PredictionOutcome(
            available=False,
            status=status_str,
            model_name=None,
            model_version=None,
            algorithm=None,
            predicted_amount_paise=None,
            lower_estimate_paise=None,
            upper_estimate_paise=None,
            explanation_method="none",
            explanation_status="failed",
            contributions=[],
            customer_summary=(
                "An AI estimate is currently unavailable for this claim. "
                "Your claim can continue through the normal review process."
            ),
            disclaimer=MANDATORY_PREDICTION_DISCLAIMER,
            reason=reason,
        )
