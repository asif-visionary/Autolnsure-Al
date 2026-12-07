# Staff Portal UAT — AutoInsure AI

- **Scope:** `UAT-STF-01` through `UAT-STF-08` covering `/staff/login`, `/staff`, and role-specific workspaces for Claims Officer, Underwriter, Document Verification Officer, Fraud Analyst, Customer Support Officer, Operations Supervisor, and Authorised Reviewer.
- **Key Acceptance Rules:**
  - Each role is tested with its own account and permission matrix (no shared super-role testing).
  - Document Verifiers cannot approve claims or settlements; Fraud Analysts cannot convert risk scores directly into claim rejections; Claims Officers cannot execute financial payouts.
- **Human UAT Execution Status:** `READY_FOR_TEST` (awaiting Staging deployment & domain business testers).
