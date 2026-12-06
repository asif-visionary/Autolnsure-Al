# Motor Insurance Customer Claim Submission Architecture — AutoInsure AI

**Date:** 2026-12-06  
**Status:** Integrated with Phase 4 Claims & Phase 5 Private Document Storage

---

## 1. Existing Reuse & Gap Analysis

- **Reused Tables:** `customer_profiles`, `vehicles`, `policies`, `policy_vehicle_associations`, `claims`, `claim_documents`, `claim_events`, `idempotency_keys` (all protected by PostgreSQL RLS and `customer_id == principal.user_id` ownership checks).
- **Reused Storage:** Private `customer-documents` / `local_dev` quarantine-to-verified signed upload/download pipeline with magic-byte validation and ClamAV screening.
- **Enhancements Added:**
  1. Single-call transactional `POST /api/v1/motor/claims` (plus `GET /api/v1/motor/claims` and `GET /api/v1/motor/claims/{claim_id}`) backed by `ClaimsService` with `Idempotency-Key` protection.
  2. Optional driver details (`driver_name`, `driver_relationship`, `driving_licence_available`) in `ClaimCircumstancesInput` and `ClaimWizardPage.tsx`.
  3. Additional document categories (`driving_licence`, `rc_book`, `policy_document`) in `EvidenceCategoryLiteral`.
  4. Dedicated **Motor Insurance Claims** quick-action card with **"Report a New Claim"** CTA on `DashboardPage.tsx`.
  5. Explicit non-approval confirmation message and 3 navigation actions (`View Claim`, `Go to My Claims`, `Return to Dashboard`) on submission confirmation.
