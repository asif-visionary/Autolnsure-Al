# AutoInsure AI — Authorised Claim Decision Architecture

- **Module:** `backend/app/modules/motor/decisions/` (`models.py`, `schemas.py`, `service.py`, `router.py`).
- **Database Migration:** `20261206_0022_motor_claim_decisions_and_audit.py` creating `motor_claim_decisions`, `motor_claim_decision_evidence`, `motor_claim_decision_events`, `motor_claim_decision_approvals`, and `insurer_decision_records` with PostgreSQL RLS.
- **Separation of Concerns:** Internal reviewer decisions (`motor_claim_decisions`) are kept separate from Claims Officer assessments (`motor_claim_assessments`), Fraud Analyst notes (`fraud_investigation_notes`), ML outputs, and external insurer decisions (`insurer_decision_records`).
