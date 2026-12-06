# AutoInsure AI — Fraud Analyst Investigation Architecture

- **Module:** `backend/app/modules/fraud/` (`models.py`, `schemas.py`, `service.py`, `router.py`, `assistant.py`).
- **Database Migration:** `20261206_0020_fraud_investigations_and_notes.py` creating `motor_fraud_investigations`, `fraud_investigation_notes`, `fraud_investigation_evidence`, `fraud_investigation_events`, and `fraud_investigation_outcomes` with PostgreSQL RLS enabled.
- **Separation of Concerns:** ML fraud indicators (`motor_fraud_assessments`) remain immutable and separate from investigation cases (`motor_fraud_investigations`), which remain separate from claim statuses (`claims`).
- **Access Control:** Fraud Analysts can only access investigations assigned to them (`assigned_analyst_id == staff.user_id`); inactive/terminated analysts are excluded; supervisors (`operations_supervisor`, `admin`, `super_admin`) have oversight and assignment permissions.
