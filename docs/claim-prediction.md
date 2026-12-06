# Motor Insurance Claim Amount Prediction

- **Artifact:** `backend/ml_artifacts/claim_amount_v1.0.0-synth.joblib` (evaluated in `claim_amount_v1.0.0-synth_eval.json`).
- **Algorithm & Version:** `XGBRegressor` (`xgboost`) wrapped in `ColumnTransformer` (`StandardScaler` + `OneHotEncoder`), version `v1.0.0-synth`, synthetic dataset `indian_motor_claims_synth_v1` (2160 train / 720 val / 720 test).
- **Metrics (Test `n=720`):** MAE `₹5,591.35`, RMSE `₹7,337.95`, MedAE `₹4,338.68`, R² `0.9824`, 80% conformal interval coverage `0.8028`.
- **Feature Schema (`v1`):** `vehicle_age_years`, `damage_count`, `has_engine_or_structural_damage`, `third_party_involved`, `has_customer_estimate`, `customer_estimated_amount_inr`, `policy_deductible_inr`, `policy_idv_inr`, `vehicle_category`, `fuel_type`, `policy_type`, `accident_type`.
- **Adapter & Persistence:** `ClaimPredictionAdapter` (`backend/app/modules/motor/ml/claim_prediction/adapter.py`) persists results to `motor_claim_predictions`. Outputs are indicative only and never presented as approved settlements.
