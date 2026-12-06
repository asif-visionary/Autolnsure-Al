"""Fraud Risk Assessment detector preserving the repo's IsolationForest + rule indicator methodology."""

from __future__ import annotations

from typing import Any

from app.modules.motor.ml.fraud_detection.schemas import FraudAssessmentAdapterResult
from app.modules.motor.ml.output_validation import validate_fraud_output


def run_fraud_risk_detector(
    *,
    features: dict[str, Any],
    peer_feature_rows: list[list[float]],
    model_version: str,
) -> FraudAssessmentAdapterResult:
    ratio = float(features.get("claim_to_idv_ratio", 0.0))
    days_from_start = float(features.get("days_from_policy_inception", 30.0))
    cust_freq = float(features.get("claim_frequency", 1))
    est_paise = float(features.get("estimated_amount_paise", 0))
    flagged = bool(features.get("fraud_review_flagged", False))

    indicators: list[str] = []
    rule_score = 0.1
    if ratio >= 0.7:
        indicators.append(f"High claim-to-IDV ratio ({ratio:.0%})")
        rule_score += 0.35
    if days_from_start <= 14.0:
        indicators.append(f"Incident occurred within {int(days_from_start)} days of policy inception")
        rule_score += 0.25
    if cust_freq >= 3.0:
        indicators.append(f"Multiple claims ({int(cust_freq)}) recorded for policyholder")
        rule_score += 0.2
    if flagged:
        indicators.append("Flagged for manual investigator review")
        rule_score += 0.2
    rule_score = min(0.95, rule_score)

    score_type = "rule_based_indicator"
    final_score = round(rule_score, 2)
    iso_score: float | None = None

    target_row = [ratio, days_from_start, cust_freq, est_paise / 100.0]
    batch = peer_feature_rows + [target_row]
    if len(batch) >= 4:
        try:
            from sklearn.ensemble import IsolationForest

            model = IsolationForest(contamination=0.2, random_state=42)
            model.fit(batch)
            raw_dec = float(model.decision_function([target_row])[0])
            iso_score = max(0.0, min(1.0, 0.5 - raw_dec))
            final_score = round(min(0.99, (rule_score * 0.65) + (iso_score * 0.35)), 2)
            score_type = "anomaly_and_rule_indicator"
        except Exception:
            iso_score = None

    if final_score >= 0.8:
        category = "CRITICAL"
    elif final_score >= 0.6:
        category = "HIGH"
    elif final_score >= 0.35:
        category = "MEDIUM"
    else:
        category = "LOW"

    val = validate_fraud_output(risk_score=final_score, risk_category=category)
    if not val.valid:
        return FraudAssessmentAdapterResult(
            execution_status="FAILED",
            score_type=score_type,
            risk_score=None,
            risk_category="LOW",
            risk_indicators=indicators,
            explanation_metadata={},
            model_version=model_version,
            error_message="; ".join(val.reasons),
        )

    return FraudAssessmentAdapterResult(
        execution_status="COMPLETED",
        score_type=score_type,
        risk_score=final_score,
        risk_category=category,
        risk_indicators=indicators or ["No elevated rule anomalies detected"],
        explanation_metadata={
            "rule_score": round(rule_score, 3),
            "isolation_forest_anomaly_score": round(iso_score, 3) if iso_score is not None else None,
            "is_calibrated_probability": False,
            "advisory_notice": "Investigation indicator only; never proof of fraud.",
        },
        model_version=model_version,
    )
