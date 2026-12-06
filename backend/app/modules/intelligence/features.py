"""Validated Feature Engineering & Schema Contract for Claim Amount Prediction (Module B)."""

from dataclasses import dataclass
from datetime import UTC, datetime
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    import pandas as pd

FEATURE_SCHEMA_VERSION = "v1"

SUPPORTED_VEHICLE_CATEGORIES = ("hatchback", "sedan", "suv", "commercial", "two_wheeler")
SUPPORTED_FUEL_TYPES = ("petrol", "diesel", "cng", "electric", "hybrid")
SUPPORTED_POLICY_TYPES = ("comprehensive", "zero_depreciation", "third_party", "standalone_od")
SUPPORTED_ACCIDENT_TYPES = (
    "collision",
    "single_vehicle",
    "multi_vehicle",
    "theft",
    "fire",
    "flood_natural_event",
    "windshield_glass",
    "other_covered",
)

NUMERIC_FEATURES = [
    "vehicle_age_years",
    "damage_count",
    "has_engine_or_structural_damage",
    "third_party_involved",
    "has_customer_estimate",
    "customer_estimated_amount_inr",
    "policy_deductible_inr",
    "policy_idv_inr",
]

CATEGORICAL_FEATURES = [
    "vehicle_category",
    "fuel_type",
    "policy_type",
    "accident_type",
]

ALL_MODEL_FEATURES = NUMERIC_FEATURES + CATEGORICAL_FEATURES

CUSTOMER_FRIENDLY_FACTOR_NAMES: dict[str, str] = {
    "vehicle_age_years": "Vehicle age",
    "damage_count": "Number of reported damaged areas",
    "has_engine_or_structural_damage": "Engine or structural damage reported",
    "third_party_involved": "Third-party involvement",
    "has_customer_estimate": "Customer repair estimate provided",
    "customer_estimated_amount_inr": "Supplied repair estimate",
    "policy_deductible_inr": "Policy deductible",
    "policy_idv_inr": "Vehicle Insured Declared Value (IDV)",
    "vehicle_category": "Vehicle category",
    "fuel_type": "Fuel type",
    "policy_type": "Policy coverage type",
    "accident_type": "Reported incident category",
}

MANDATORY_PREDICTION_DISCLAIMER = (
    "This is an AI-generated indicative estimate based on the information currently provided. "
    "It is not an insurer-approved assessment, a guarantee of coverage, a claim approval or a "
    "final settlement amount. The actual amount may differ after document verification, "
    "inspection and authorized claim review."
)


@dataclass(frozen=True)
class FeatureExtractionResult:
    valid: bool
    features: dict[str, Any]
    missing_reasons: list[str]
    out_of_distribution_reasons: list[str]


def build_features_from_claim_records(
    *,
    manufacturing_year: int,
    vehicle_category: str,
    fuel_type: str,
    policy_type: str,
    policy_deductible_paise: int | None,
    policy_idv_paise: int | None,
    accident_type: str,
    damage_categories: list[str],
    third_party_involved: bool,
    customer_estimated_amount_paise: int | None,
    reference_year: int | None = None,
) -> FeatureExtractionResult:
    """Extract and strictly validate prediction-time features (zero target leakage, zero PII)."""
    missing: list[str] = []
    ood: list[str] = []

    ref_yr = reference_year or datetime.now(UTC).year
    age = ref_yr - manufacturing_year
    if age < 0 or age > 30:
        ood.append(f"Vehicle age ({age} years) is outside supported model bounds (0–30 years).")

    veh_cat = (vehicle_category or "hatchback").lower()
    if veh_cat == "private_car":
        veh_cat = "hatchback"
    elif veh_cat not in SUPPORTED_VEHICLE_CATEGORIES:
        veh_cat = "hatchback"

    fuel = (fuel_type or "petrol").lower()
    if fuel not in SUPPORTED_FUEL_TYPES:
        fuel = "petrol"

    pol_type = (policy_type or "comprehensive").lower()
    if pol_type not in SUPPORTED_POLICY_TYPES:
        ood.append(f"Policy type '{pol_type}' is not supported by the prediction model.")

    acc_type = (accident_type or "collision").lower()
    if acc_type not in SUPPORTED_ACCIDENT_TYPES:
        acc_type = "other_covered"

    deductible_inr = float(100_000 if policy_deductible_paise is None else policy_deductible_paise) / 100.0
    idv_inr = float(policy_idv_paise or 50_000_000) / 100.0
    if idv_inr <= 0 or idv_inr > 50_000_000:
        ood.append("Policy IDV is outside supported range.")

    if customer_estimated_amount_paise is not None and customer_estimated_amount_paise > 0:
        has_est = 1
        est_inr = float(customer_estimated_amount_paise) / 100.0
    else:
        has_est = 0
        est_inr = 0.0
    if est_inr > 50_000_000:
        ood.append("Supplied repair estimate exceeds supported model range.")

    structural_cats = {"engine_compartment", "undercarriage", "roof"}
    has_struct = 1 if any(c in structural_cats for c in damage_categories) else 0

    features = {
        "vehicle_age_years": max(0, min(age, 30)),
        "damage_count": len(damage_categories),
        "has_engine_or_structural_damage": has_struct,
        "third_party_involved": 1 if third_party_involved else 0,
        "has_customer_estimate": has_est,
        "customer_estimated_amount_inr": est_inr,
        "policy_deductible_inr": deductible_inr,
        "policy_idv_inr": idv_inr,
        "vehicle_category": veh_cat,
        "fuel_type": fuel,
        "policy_type": pol_type,
        "accident_type": acc_type,
    }
    return FeatureExtractionResult(
        valid=(len(missing) == 0 and len(ood) == 0),
        features=features,
        missing_reasons=missing,
        out_of_distribution_reasons=ood,
    )


def features_to_dataframe(features: dict[str, Any]) -> "pd.DataFrame":
    import pandas as pd

    row = {col: features[col] for col in ALL_MODEL_FEATURES}
    return pd.DataFrame([row])
