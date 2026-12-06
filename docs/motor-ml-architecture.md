# AutoInsure AI — Motor Insurance ML Architecture & Phase 0 Audit

## 1. Phase 0 — Existing ML Inventory (Observed in Repository)

| Component | Status in Repo | Implementation / Artifact | Methodology / Algorithm | Validation & Metrics |
| :--- | :--- | :--- | :--- | :--- |
| **Claim Amount Prediction** | **Trained Model Present** | `backend/ml_artifacts/claim_amount_v1.0.0-synth.joblib` + `claim_amount_v1.0.0-synth_eval.json`; `backend/app/modules/intelligence/` (`predictor.py`, `features.py`, `service.py`) | `XGBRegressor` (`xgboost`) wrapped in scikit-learn `Pipeline` (`StandardScaler` + `OneHotEncoder`), `v1.0.0-synth`, synthetic baseline `indian_motor_claims_synth_v1` | Unseen test (`n=720`): MAE `₹5,591.35`, RMSE `₹7,337.95`, MedAE `₹4,338.68`, R² `0.9824`, empirical 80% conformal interval coverage `0.8028` |
| **Fraud Risk Assessment** | **Inline Rule + IsolationForest** | `StaffPortalService.list_fraud_assessments` (`backend/app/modules/staff/service.py`) | Deterministic rule indicators (claim-to-IDV ratio, days since inception, claim frequency, manual flag) + `IsolationForest(contamination=0.2, random_state=42)` when batch `>= 4` | No labeled fraud dataset or supervised fraud classifier artifact exists. Scores are **anomaly/rule indicators**, NOT probabilities of fraud |
| **Reserve Estimation** | **Deterministic Business Rule** | `StaffPortalService.get_finance_reserves` (`backend/app/modules/staff/service.py`) | Hierarchical deterministic basis: `ml_claim_prediction` -> `customer_repair_estimate` -> `₹25,000` (`2_500_000` paise) baseline, with `±20%` band | Deterministic operational planning rule (`deterministic_reserve_v1`), NOT an ML prediction model |

## 2. Target Architecture (`backend/app/modules/motor/ml/`)

```text
backend/app/modules/motor/ml/
├── model_registry.py      # Trusted artifact path check, SHA-256 checksum, DB registry sync
├── model_loader.py        # Cached artifact loader (rejects untrusted paths)
├── feature_pipeline.py    # Authoritative claim/policy/vehicle/OCR feature assembly + provenance
├── input_validation.py    # Schema & range validation (DATA_PENDING on missing required data)
├── output_validation.py   # Finite/bounds validation per model
├── model_monitoring.py    # Execution metrics, error counts, duration aggregation for Admin
├── orchestrator.py        # MotorClaimMLOrchestrator (idempotent job lifecycle, partial-success)
├── claim_prediction/
│   ├── adapter.py
│   ├── predictor.py
│   └── schemas.py
├── fraud_detection/
│   ├── adapter.py
│   ├── detector.py
│   └── schemas.py
└── reserve_estimation/
    ├── adapter.py
    ├── estimator.py
    └── schemas.py
```

## 3. Hard Safety & Governance Guarantees
1. **No Fabricated Outputs:** Failed or unavailable models never emit random/dummy numbers; partial success (`PARTIALLY_COMPLETED`) preserves valid model outputs while recording individual component failures.
2. **No Autonomous Decisions:** Predicted claim amounts are indicative only (never approved settlements); fraud anomaly/rule scores are investigation indicators only (never proof of fraud); reserve estimates are operational planning figures (never certified actuarial reserves).
3. **Zero Customer Leakage:** Customer endpoints never expose fraud scores, investigator notes, or internal ML review events.
4. **Trusted Artifacts Only:** Model artifacts must reside inside `settings.ml_models_dir`, pass path-traversal checks, and match SHA-256 checksums in `motor_ml_model_registry`.
