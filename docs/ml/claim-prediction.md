# Claim Amount Prediction Architecture — AutoInsure AI (Phase 5)

**Module:** `backend/app/modules/intelligence/`  
**Model Name:** `claim_amount_predictor`  
**Schema Version:** `v1`  
**Last Updated:** 2026-11-30

---

## 1. Purpose & Advisory Boundary
`ClaimPredictionService` provides an **indicative** repair/claim amount estimate (`predicted_amount_paise`) with an empirically calibrated 80% conformal prediction interval (`lower_estimate_paise`, `upper_estimate_paise`) and SHAP-based feature attribution (`shap_tree` / `linear_coeff` with safe fallback).

- **Strictly Advisory:** Predictions never approve, reject, or settle claims, and never replace surveyor assessments.
- **No Fabricated Fallbacks:** If the model is disabled, missing, or inputs are out-of-distribution (`build_features_from_claim_records`), the API persists `prediction_status='unavailable'` and surfaces a clear unavailable message.
- **Historical Preservation & Staleness:** Earlier predictions are marked `superseded` when refreshed (never overwritten). If `claim.version` increases after a prediction, `is_stale=true` is returned.

## 2. Prediction-Time Feature Contract (`v1`)
All features are strictly available at prediction time (zero target leakage, zero customer PII):
- Numeric: `vehicle_age_years`, `damage_count`, `has_engine_or_structural_damage`, `third_party_involved`, `has_customer_estimate`, `customer_estimated_amount_inr`, `policy_deductible_inr`, `policy_idv_inr`
- Categorical: `vehicle_category`, `fuel_type`, `policy_type`, `accident_type`
