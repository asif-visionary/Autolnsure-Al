# Motor Insurance Claim Reserve Estimation

- **Methodology:** Deterministic operational planning rule (`deterministic_reserve_v1`) implemented in `ReserveEstimationAdapter` & `run_deterministic_reserve_estimator` (`backend/app/modules/motor/ml/reserve_estimation/`).
- **Basis Hierarchy:** `ml_claim_prediction` -> `customer_repair_estimate` -> `ocr_repair_estimate` -> `₹25,000` (`2_500_000` paise) `baseline_unassessed_reserve`, with a `±20%` planning band.
- **Governance:** Explicitly persisted in `motor_reserve_estimates` with `estimation_method = "deterministic_rule"` and `model_registry_id = NULL` so it is never misrepresented as an ML model or certified actuarial reserve.
