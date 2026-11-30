# Model Card — `claim_amount_predictor` (`v1.0.0-synth`)

- **Model Name:** `claim_amount_predictor`
- **Version:** `v1.0.0-synth`
- **Algorithm:** `XGBRegressor` inside scikit-learn `ColumnTransformer` + `StandardScaler` + `OneHotEncoder` pipeline
- **Intended Use:** Customer-facing **advisory indicative repair estimate** on AutoInsure AI claim detail pages (`customer_advisory` visibility only).
- **Out-of-Scope / Prohibited Uses:** Automated claim approval, automated claim rejection, fraud accusation, final settlement determination, or binding insurer pricing.
- **Training Data:** `indian_motor_claims_synth_v1` (reproducible synthetic motor claim dataset; **not** real insurer loss experience). Must be replaced with authorized historical Indian insurer claims data before production rollout.
- **Explainability:** `shap.TreeExplainer` grouped to input features, translated to neutral customer-safe labels (`CUSTOMER_FRIENDLY_FACTOR_NAMES`), with `input_summary_fallback` if SHAP fails.
- **Mandatory Customer Disclaimer:** Displayed verbatim in API responses and UI (`MANDATORY_PREDICTION_DISCLAIMER`).

## Red-Team Audit & Suitability Assessment (`docs/phase-5-audit.md`)

- **Dataset Suitability (Not Production-Ready):** Trained solely on `indian_motor_claims_synth_v1` (synthetic data). High test metrics (`R² = 0.9824`, `MAE = ₹5,591.35`, `80.28%` conformal coverage) reflect synthetic data regularity and **do not** establish real-world Indian motor claim accuracy.
- **Data Leakage Check:** Passed — temporal split used; post-submission outcomes (`actual_settled_paise`), surveyor assessments, and fraud flags are excluded from inference features.
- **Security & Inference Hardening:**
  - `P5-AUD-04` (Fixed): `find_latest_bundle_path()` enforces artifact directory containment before `joblib.load()`.
  - `P5-AUD-08` (Fixed): Duplicate model version registration returns `409 MODEL_VERSION_CONFLICT`.
- **Documented Open Limitations:**
  - `P5-AUD-10` (Medium): Auto-seeded model version in local/dev flows lacks formal approval/metrics gate; production requires explicit `/internal/claim-models/register` governance.
  - `P5-AUD-11` (Medium): `feature_snapshot_json` stores `customer_estimated_amount_inr` as float INR rather than integer paise.
- **Production Readiness Gate:** Inference pipeline is structurally ready, but **cannot** be promoted to production until retrained and calibrated on authorized historical Indian insurer claims data.
