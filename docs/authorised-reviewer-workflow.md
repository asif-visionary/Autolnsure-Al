# AutoInsure AI — Authorised Reviewer Workflow

1. **Queue:** `GET /api/v1/staff/motor/decisions` lists `SUBMITTED` Claims Officer assessments with decision metrics and statuses.
2. **Review Workspace:** `GET /api/v1/staff/motor/claims/{claim_id}/decision-review` loads Claim Overview, Assessment, Policy Info, ML Assessment, Fraud Investigation, and Reviewer Authority Limit.
3. **Draft & Submit:** `POST /api/v1/staff/motor/claims/{claim_id}/decisions/draft`, `PATCH .../decisions/{decision_id}/draft`, and `POST .../decisions/{decision_id}/submit` (requires `confirm_decision = true`).
4. **Maker-Checker & Insurer Referral:** Approvals above `₹50,000` (`5_000_000` paise) enter `PENDING_APPROVAL` and require a second different authorised reviewer (`POST .../approve`). `REFER_TO_INSURER` creates a distinct `InsurerDecisionRecord`.
