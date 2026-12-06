# AutoInsure AI — Claims Officer Assessment Architecture

- **Module:** `backend/app/modules/motor/assessments/` (`models.py`, `schemas.py`, `service.py`, `router.py`).
- **Database Migration:** `20261206_0021_motor_claim_officer_assessments.py` creating `motor_claim_assessments`, `motor_claim_assessment_reviews`, `motor_claim_assessment_evidence`, `motor_claim_assessment_events`, and `motor_claim_assessment_amendments` with PostgreSQL RLS.
- **Separation of Concerns:** Internal Claims Officer assessments are strictly separated from customer-visible `claim_assessments`, `claims.internal_status`, ML outputs (`motor_claim_predictions`, `motor_fraud_assessments`, `motor_reserve_estimates`), and Fraud Analyst submitted notes (`fraud_investigation_notes`).
- **Access Control:** Claims Officers can only open and assess claims actively assigned to them (`StaffAssignment.is_current == True` and `staff_user_id == staff.user_id`); supervisors (`operations_supervisor`, `admin`, `super_admin`) have oversight and return-for-revision authority.
