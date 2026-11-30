"""Reproducible Claim Amount Model Training, Candidate Comparison, Evaluation & Versioning Pipeline (Stages J–M)."""

import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import joblib
import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import GradientBoostingRegressor, RandomForestRegressor
from sklearn.linear_model import Ridge
from sklearn.metrics import (
    mean_absolute_error,
    median_absolute_error,
    r2_score,
    root_mean_squared_error,
)
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler
from xgboost import XGBRegressor

from app.modules.intelligence.features import (
    CATEGORICAL_FEATURES,
    FEATURE_SCHEMA_VERSION,
    NUMERIC_FEATURES,
    SUPPORTED_ACCIDENT_TYPES,
    SUPPORTED_FUEL_TYPES,
    SUPPORTED_POLICY_TYPES,
    SUPPORTED_VEHICLE_CATEGORIES,
)

DATASET_REFERENCE = "indian_motor_claims_synth_v1"
MODEL_NAME = "claim_amount_predictor"


def generate_reproducible_motor_claims_dataset(
    *, n_rows: int = 3600, seed: int = 42
) -> pd.DataFrame:
    """Generate a reproducible, temporal synthetic Indian motor claim severity dataset.

    NOTE: Synthetic data is used strictly for local/dev pipeline validation and unit tests.
    It is NEVER represented as real-world insurer loss experience.
    """
    rng = np.random.default_rng(seed)

    dates = pd.date_range("2024-01-01", periods=n_rows, freq="3h")
    vehicle_cats = rng.choice(SUPPORTED_VEHICLE_CATEGORIES, size=n_rows, p=[0.42, 0.25, 0.20, 0.05, 0.08])
    fuel_types = rng.choice(SUPPORTED_FUEL_TYPES, size=n_rows, p=[0.55, 0.25, 0.10, 0.07, 0.03])
    policy_types = rng.choice(SUPPORTED_POLICY_TYPES, size=n_rows, p=[0.55, 0.30, 0.05, 0.10])
    accident_types = rng.choice(
        SUPPORTED_ACCIDENT_TYPES,
        size=n_rows,
        p=[0.42, 0.15, 0.12, 0.04, 0.02, 0.06, 0.12, 0.07],
    )
    vehicle_ages = rng.integers(0, 16, size=n_rows)
    damage_counts = rng.integers(1, 7, size=n_rows)
    has_structural = rng.binomial(1, 0.22, size=n_rows)
    third_party = rng.binomial(1, 0.18, size=n_rows)

    base_idv_map = {
        "two_wheeler": 85_000.0,
        "hatchback": 480_000.0,
        "sedan": 820_000.0,
        "suv": 1_350_000.0,
        "commercial": 1_100_000.0,
    }
    idv_vals = np.array(
        [
            max(30_000.0, base_idv_map[c] * (0.93 ** age) * rng.uniform(0.85, 1.15))
            for c, age in zip(vehicle_cats, vehicle_ages, strict=True)
        ]
    )
    deductibles = np.where(vehicle_cats == "two_wheeler", 200.0, np.where(idv_vals > 1_000_000, 2000.0, 1000.0))

    acc_mult_map = {
        "windshield_glass": 12_000.0,
        "single_vehicle": 28_000.0,
        "collision": 38_000.0,
        "multi_vehicle": 58_000.0,
        "flood_natural_event": 95_000.0,
        "fire": 140_000.0,
        "theft": 220_000.0,
        "other_covered": 25_000.0,
    }
    acc_base = np.array([acc_mult_map[a] for a in accident_types])
    cat_mult = np.array(
        [0.35 if c == "two_wheeler" else (1.45 if c == "suv" else (1.25 if c == "sedan" else 1.0)) for c in vehicle_cats]
    )
    true_cost = (
        acc_base * cat_mult
        + damage_counts * 6_500.0
        + has_structural * 32_000.0
        + third_party * 14_000.0
        + (idv_vals * 0.015)
        - (deductibles * 0.5)
        + rng.normal(0.0, 6_500.0, size=n_rows)
    )
    true_cost = np.clip(true_cost, 2_500.0, idv_vals * 0.95)

    has_est = rng.binomial(1, 0.65, size=n_rows)
    est_noise = true_cost * rng.uniform(0.88, 1.18, size=n_rows)
    cust_est = np.where(has_est == 1, np.round(est_noise, 2), 0.0)

    return pd.DataFrame(
        {
            "accident_date": dates,
            "vehicle_age_years": vehicle_ages,
            "damage_count": damage_counts,
            "has_engine_or_structural_damage": has_structural,
            "third_party_involved": third_party,
            "has_customer_estimate": has_est,
            "customer_estimated_amount_inr": cust_est,
            "policy_deductible_inr": deductibles,
            "policy_idv_inr": np.round(idv_vals, 2),
            "vehicle_category": vehicle_cats,
            "fuel_type": fuel_types,
            "policy_type": policy_types,
            "accident_type": accident_types,
            "target_repair_cost_inr": np.round(true_cost, 2),
        }
    )


def _make_preprocessor() -> ColumnTransformer:
    return ColumnTransformer(
        transformers=[
            ("num", StandardScaler(), NUMERIC_FEATURES),
            ("cat", OneHotEncoder(handle_unknown="ignore", sparse_output=False), CATEGORICAL_FEATURES),
        ]
    )


def _evaluate_predictions(y_true: np.ndarray, y_pred: np.ndarray) -> dict[str, float]:
    return {
        "mae_inr": round(float(mean_absolute_error(y_true, y_pred)), 2),
        "rmse_inr": round(float(root_mean_squared_error(y_true, y_pred)), 2),
        "medae_inr": round(float(median_absolute_error(y_true, y_pred)), 2),
        "r2": round(float(r2_score(y_true, y_pred)), 4),
    }


def train_and_evaluate_claim_models(
    *,
    output_dir: Path,
    version_tag: str = "v1.0.0-synth",
    df: pd.DataFrame | None = None,
) -> dict[str, Any]:
    """Train baseline & gradient-boosted candidates, compare on validation set, calibrate conformal intervals on val, evaluate on unseen test."""
    output_dir.mkdir(parents=True, exist_ok=True)
    data = df if df is not None else generate_reproducible_motor_claims_dataset()
    data = data.sort_values("accident_date").reset_index(drop=True)

    # Temporal 60 / 20 / 20 split (no future leakage)
    n = len(data)
    i_train = int(n * 0.60)
    i_val = int(n * 0.80)
    train_df = data.iloc[:i_train]
    val_df = data.iloc[i_train:i_val]
    test_df = data.iloc[i_val:]

    X_train = train_df[NUMERIC_FEATURES + CATEGORICAL_FEATURES]
    y_train = train_df["target_repair_cost_inr"].to_numpy()
    X_val = val_df[NUMERIC_FEATURES + CATEGORICAL_FEATURES]
    y_val = val_df["target_repair_cost_inr"].to_numpy()
    X_test = test_df[NUMERIC_FEATURES + CATEGORICAL_FEATURES]
    y_test = test_df["target_repair_cost_inr"].to_numpy()

    candidates: dict[str, Any] = {
        "ridge_linear": Ridge(alpha=10.0),
        "random_forest": RandomForestRegressor(n_estimators=120, max_depth=12, random_state=42, n_jobs=1),
        "gradient_boosting": GradientBoostingRegressor(n_estimators=150, max_depth=4, learning_rate=0.06, random_state=42),
        "xgboost": XGBRegressor(
            n_estimators=180,
            max_depth=5,
            learning_rate=0.06,
            subsample=0.85,
            colsample_bytree=0.85,
            random_state=42,
            n_jobs=1,
        ),
    }

    val_results: dict[str, dict[str, float]] = {}
    fitted_pipelines: dict[str, Pipeline] = {}

    for name, est in candidates.items():
        pipe = Pipeline([("prep", _make_preprocessor()), ("model", est)])
        pipe.fit(X_train, y_train)
        val_pred = pipe.predict(X_val)
        val_results[name] = _evaluate_predictions(y_val, val_pred)
        fitted_pipelines[name] = pipe

    best_name = min(val_results, key=lambda k: val_results[k]["rmse_inr"])
    best_pipe = fitted_pipelines[best_name]

    # Calibrate empirical 80% prediction interval residuals on validation set
    val_residuals = y_val - best_pipe.predict(X_val)
    q_low = float(np.quantile(val_residuals, 0.10))
    q_high = float(np.quantile(val_residuals, 0.90))

    # Final evaluation on unseen temporal test set
    test_pred = best_pipe.predict(X_test)
    test_metrics = _evaluate_predictions(y_test, test_pred)
    test_lower = np.maximum(0.0, test_pred + q_low)
    test_upper = np.maximum(test_lower, test_pred + q_high)
    empirical_coverage = float(np.mean((y_test >= test_lower) & (y_test <= test_upper)))

    # Subgroup error breakdown by vehicle_category on unseen test set
    subgroup_mae: dict[str, float] = {}
    for cat in SUPPORTED_VEHICLE_CATEGORIES:
        mask = (test_df["vehicle_category"] == cat).to_numpy()
        if np.any(mask):
            subgroup_mae[cat] = round(float(mean_absolute_error(y_test[mask], test_pred[mask])), 2)

    artifact_path = output_dir / f"claim_amount_{version_tag}.joblib"
    eval_path = output_dir / f"claim_amount_{version_tag}_eval.json"

    bundle = {
        "model_name": MODEL_NAME,
        "version": version_tag,
        "algorithm": best_name,
        "feature_schema_version": FEATURE_SCHEMA_VERSION,
        "dataset_reference": DATASET_REFERENCE,
        "pipeline": best_pipe,
        "conformal_q10_inr": round(q_low, 2),
        "conformal_q90_inr": round(q_high, 2),
        "trained_at": datetime.now(UTC).isoformat(),
    }
    joblib.dump(bundle, artifact_path)

    eval_report = {
        "model_name": MODEL_NAME,
        "version": version_tag,
        "selected_algorithm": best_name,
        "dataset_reference": DATASET_REFERENCE,
        "is_synthetic_baseline": True,
        "train_rows": len(train_df),
        "validation_rows": len(val_df),
        "test_rows": len(test_df),
        "validation_candidates": val_results,
        "unseen_test_metrics": test_metrics,
        "empirical_80pct_interval_coverage": round(empirical_coverage, 4),
        "subgroup_test_mae_by_vehicle_category": subgroup_mae,
        "artifact_path": str(artifact_path.name),
    }
    eval_path.write_text(json.dumps(eval_report, indent=2), encoding="utf-8")
    return eval_report


if __name__ == "__main__":
    out = Path(__file__).resolve().parents[3] / "ml_artifacts"
    report = train_and_evaluate_claim_models(output_dir=out)
    print(json.dumps(report, indent=2))
