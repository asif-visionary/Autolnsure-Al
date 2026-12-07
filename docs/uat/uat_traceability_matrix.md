# UAT Traceability Matrix — AutoInsure AI

| Business Requirement | UAT Case(s) | Automated QA Reference | Human UAT Status |
| :--- | :--- | :--- | :--- |
| Customer Onboarding, Auth & Isolation | `UAT-CUST-01`, `UAT-SEC-01` | `test_auth_and_roles.py`, `test_security_hardening.py` | `READY_FOR_TEST` |
| Motor, Health, Life Policy & Claim Lifecycle | `UAT-CUST-02..05`, `E2E-A..C` | `test_e2e_motor_health_life_validation.py` | `READY_FOR_TEST` |
| Document Upload, Quarantine & Verification | `UAT-CUST-06`, `UAT-STF-04` | `test_documents_and_ocr.py`, `test_phase5_audit.py` | `READY_FOR_TEST` |
| Staff RBAC, Fraud & Authorised Decisions | `UAT-STF-01..08`, `E2E-E` | `test_staff_portal_comprehensive.py`, `test_fraud_investigation_system.py` | `READY_FOR_TEST` |
| Admin Exceptions, SLA & Reporting | `UAT-ADM-01..03` | `test_admin_and_super_admin.py`, `test_sla_performance_analytics.py` | `READY_FOR_TEST` |
| Finance Settlement, Maker-Checker & Reconciliation | `UAT-FIN-01..03`, `UAT-CUST-07` | `test_finance_settlement_reconciliation.py`, `test_payment_gateway.py` | `READY_FOR_TEST` |
