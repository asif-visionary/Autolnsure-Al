# Model Evaluation Report — `claim_amount_predictor` (`v1.0.0-synth`)

**Artifact:** `backend/ml_artifacts/claim_amount_v1.0.0-synth.joblib`  
**Evaluation JSON:** `backend/ml_artifacts/claim_amount_v1.0.0-synth_eval.json`  
**Dataset:** `indian_motor_claims_synth_v1` (Synthetic Baseline — Pipeline Validation Only)  
**Last Updated:** 2026-11-30

---

## 1. Candidate Model Comparison (Validation Split, `n = 720`)

| Candidate Algorithm | MAE (INR) | RMSE (INR) | MedAE (INR) | R² |
| :--- | ---: | ---: | ---: | ---: |
| `ridge_linear` | 9,146.41 | 15,534.95 | 5,885.27 | 0.8986 |
| `random_forest` | 6,720.24 | 8,952.80 | 5,355.44 | 0.9663 |
| `gradient_boosting` | 6,168.65 | 8,231.92 | 4,927.80 | 0.9715 |
| **`xgboost` (Selected)** | **5,723.24** | **7,432.19** | **4,525.51** | **0.9768** |

Selection criterion: Lowest validation RMSE (`7,432.19 INR`).

---

## 2. Unseen Temporal Test Set Evaluation (`n = 720`)

- **MAE:** `5,591.35 INR`
- **RMSE:** `7,337.95 INR`
- **MedAE:** `4,338.68 INR`
- **R²:** `0.9824`
- **Empirical 80% Conformal Interval Coverage:** `80.28%` (`0.8028`, calibrated via validation residual quantiles `q10`, `q90`)

### Subgroup MAE by Vehicle Category (Unseen Test Set)
| Vehicle Category | Test MAE (INR) |
| :--- | ---: |
| `two_wheeler` | 4,528.03 |
| `hatchback` | 4,804.33 |
| `suv` | 5,883.27 |
| `sedan` | 6,525.98 |
| `commercial` | 8,302.44 |
