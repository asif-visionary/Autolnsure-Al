# User Acceptance Testing (UAT) Strategy — AutoInsure AI

- **Objective:** Validate that Customer, Staff, Admin, and Finance workflows across Motor, Health, and Life insurance meet approved business requirements in an isolated Staging environment before production release.
- **Portals Covered:** Customer Portal, Staff Portal (8 roles), Admin Portal (incl. Super Admin oversight), Finance Portal.
- **Environment Policy:** UAT MUST run in an isolated Staging environment using synthetic identities, synthetic policies, synthetic documents, and sandbox payment/notification providers. Production data and real payments are strictly prohibited.
- **Distinction Between Automated QA & Human UAT:** Passing automated `pytest`/`vitest` suites establishes technical readiness only; formal UAT acceptance requires execution and sign-off by authorised human business testers.
