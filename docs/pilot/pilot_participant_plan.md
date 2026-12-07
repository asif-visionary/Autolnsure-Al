# Pilot Participant Plan — AutoInsure AI

- **Participant Categories:** Invited Customers, Claims Officers, Underwriters, Document Verification Officers, Fraud Analysts, Customer Support Officers, Operations Supervisors, Authorised Reviewers, Finance Officers, Administrators.
- **Onboarding & Lifecycle:** Participants are invited via backend administrative provisioning (`INVITED` -> `PENDING_ACCEPTANCE` -> `APPROVED` -> `ACTIVE` -> `SUSPENDED` / `REVOKED` / `COMPLETED`).
- **Access Enforcement:** `enforce_pilot_feature_gate` (`backend/app/core/pilot.py`) enforces feature-flag state, environment match, role eligibility, and explicit cohort `user_id` allowlisting on the backend. Demo credentials are strictly prohibited.
