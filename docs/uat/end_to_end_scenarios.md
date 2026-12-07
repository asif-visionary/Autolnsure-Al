# End-to-End Cross-Portal UAT Scenarios — AutoInsure AI

| Scenario | Description | Automated QA Pre-Check | Human UAT Status |
| :--- | :--- | :--- | :--- |
| `E2E-A` | Motor Insurance Claim: Customer submit -> Docs/OCR -> Staff assessment -> Fraud/Decision -> Finance settlement & reconciliation -> Notification | Covered in `test_e2e_motor_health_life_validation.py` | `READY_FOR_TEST` |
| `E2E-B` | Health Insurance Claim: Customer submit -> Medical doc protection -> Staff review -> Decision -> Notification | Covered in `test_e2e_motor_health_life_validation.py` | `READY_FOR_TEST` |
| `E2E-C` | Life Insurance Claim: Customer submit -> Nominee & supporting docs -> Review -> Decision -> Settlement eligibility | Covered in `test_e2e_motor_health_life_validation.py` | `READY_FOR_TEST` |
| `E2E-D` | Additional Information Requested: Staff request -> Customer notification -> Reupload -> Verification -> Resume | `NOT_STARTED` in Staging | `READY_FOR_TEST` |
| `E2E-E` | Fraud Investigation: Synthetic trigger -> Fraud Analyst notes -> Escalation -> Authorised decision | `NOT_STARTED` in Staging | `READY_FOR_TEST` |
| `E2E-F` | Payment Failure & Replay: Sandbox failure -> Idempotency & accurate status | `NOT_STARTED` in Staging | `READY_FOR_TEST` |
| `E2E-G` | Service Outage Degradation: OCR/AI/Payment/Email unavailable without fabricating success | `NOT_STARTED` in Staging | `READY_FOR_TEST` |
| `E2E-H` | Access-Control Violation: Cross-customer IDOR, role escalation, finance/decision boundary | Covered in `test_security_hardening.py` | `READY_FOR_TEST` |
