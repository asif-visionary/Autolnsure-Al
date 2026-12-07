# Customer Portal UAT — AutoInsure AI

- **Scope:** `UAT-CUST-01` through `UAT-CUST-08` covering `/login`, `/register`, `/onboarding`, `/dashboard`, `/policies`, `/vehicles`, `/claims`, `/claims/new`, `/documents`, `/payments`, `/health`, `/life`, `/support`, `/grievances`, and InsureMate AI.
- **Key Acceptance Rules:**
  - Customers only see their own policies, claims, vehicles, documents, and payments.
  - `fraud_review_flagged`, `internal_status`, `investigator_notes`, and `reserve_forecast` are never visible.
  - OCR extraction never auto-verifies documents; Razorpay success UI never marks a payment paid without server-side verification.
- **Human UAT Execution Status:** `READY_FOR_TEST` (awaiting Staging deployment & Customer Representative tester).
