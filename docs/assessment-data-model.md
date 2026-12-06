# AutoInsure AI — Motor Claim Assessment Data Model

- `motor_claim_assessments`: Unique `assessment_reference` (`MTR-ASM-...`), `claim_id`, `author_user_id`, `assigned_staff_assignment_id`, `assessment_version`, `assessment_status` (`DRAFT`, `IN_PROGRESS`, `SUBMITTED`, `ADDITIONAL_INFORMATION_REQUIRED`, `RETURNED_FOR_REVISION`, `COMPLETED`, `SUPERSEDED`), `assessment_outcome`, structured narrative fields, `recommended_assessment_paise`, `submitted_at`.
- `motor_claim_assessment_reviews`: Per-category review status (`VERIFIED`, `NOT_VERIFIED`, `ADDITIONAL_INFORMATION_REQUIRED`, `NOT_APPLICABLE`, `REQUIRES_SPECIALIST_REVIEW`), findings, and checklist.
- `motor_claim_assessment_evidence`: Links to `documents.id`, `ml_result_id`, and `motor_fraud_investigations.id`.
- `motor_claim_assessment_events`: Immutable transition & submission log.
- `motor_claim_assessment_amendments`: Formal post-submission addenda preserving original submitted content.
