# Motor Insurance Fraud Risk Assessment

- **Implementation:** `FraudDetectionAdapter` & `run_fraud_risk_detector` (`backend/app/modules/motor/ml/fraud_detection/`), preserving the repository's `IsolationForest(contamination=0.2, random_state=42)` + deterministic rule indicator methodology (`v1.0.0-iforest-rules`).
- **Inputs:** Authoritative `policy_idv_paise`, `claim_to_idv_ratio`, `days_from_policy_inception`, `claim_frequency`, `estimated_amount_paise`, `fraud_review_flagged`.
- **Scoring & Labels:** Persisted in `motor_fraud_assessments` with `score_type` explicitly set to `"anomaly_and_rule_indicator"` or `"rule_based_indicator"` (never labeled as a calibrated probability of fraud because no labeled fraud dataset exists).
- **Governance:** Risk scores are investigation indicators only; human review outcomes are recorded independently in `motor_ml_review_events` and never exposed to customer APIs.
