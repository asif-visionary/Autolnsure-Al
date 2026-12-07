# UAT Master Test Cases — AutoInsure AI

| ID | Portal | Line | Business Requirement | Role | Status |
| :--- | :--- | :--- | :--- | :--- | :--- |
| `UAT-CUST-01` | Customer | All | Registration, login, onboarding, profile update, session expiry | `customer` | `READY_FOR_TEST` |
| `UAT-CUST-02` | Customer | Motor/Health/Life | View own policies, coverages, premiums, and policy docs | `customer` | `READY_FOR_TEST` |
| `UAT-CUST-03` | Customer | Motor | Submit motor claim with incident details & evidence upload | `customer` | `READY_FOR_TEST` |
| `UAT-CUST-04` | Customer | Health | Submit health claim with hospitalization details & docs | `customer` | `READY_FOR_TEST` |
| `UAT-CUST-05` | Customer | Life | Submit life claim with nominee & supporting docs | `customer` | `READY_FOR_TEST` |
| `UAT-CUST-06` | Customer | All | Track claim status, respond to info requests; fraud/internal notes hidden | `customer` | `READY_FOR_TEST` |
| `UAT-CUST-07` | Customer | All | Sandbox premium payment, webhook verification, receipt download | `customer` | `READY_FOR_TEST` |
| `UAT-CUST-08` | Customer | All | InsureMate AI Q&A scoped to own records; human handoff | `customer` | `READY_FOR_TEST` |
| `UAT-STF-01` | Staff | All | Role-scoped login, MFA (AAL2 for privileged roles), route guards | All 8 staff roles | `READY_FOR_TEST` |
| `UAT-STF-02` | Staff | Motor/Health/Life | Claims Officer assessment, info request, escalation | `claims_officer` | `READY_FOR_TEST` |
| `UAT-STF-03` | Staff | All | Underwriter eligibility review & underwriting decision | `underwriter` | `READY_FOR_TEST` |
| `UAT-STF-04` | Staff | All | Document Verifier OCR review, approve/reject (cannot approve claims) | `document_verifier` | `READY_FOR_TEST` |
| `UAT-STF-05` | Staff | Motor | Fraud Analyst investigation, notes, findings (advisory ML distinction) | `fraud_investigator` | `READY_FOR_TEST` |
| `UAT-STF-06` | Staff | All | Customer Support scoped ticket & grievance handling | `customer_support` | `READY_FOR_TEST` |
| `UAT-STF-07` | Staff | All | Operations Supervisor workload & reassignment | `operations_supervisor` | `READY_FOR_TEST` |
| `UAT-STF-08` | Staff | Motor | Authorised Reviewer delegated claim decision approval | `claims_officer` (reviewer) | `READY_FOR_TEST` |
| `UAT-ADM-01` | Admin | All | Staff invitation, department/role assignment, deactivation | `admin` | `READY_FOR_TEST` |
| `UAT-ADM-02` | Admin | All | Operational exceptions assignment, escalation, resolution | `admin` | `READY_FOR_TEST` |
| `UAT-ADM-03` | Admin | All | SLA policies, turnaround analytics, bottleneck detection, exports | `admin` | `READY_FOR_TEST` |
| `UAT-FIN-01` | Finance | All | Settlement eligibility check & beneficiary verification | `finance_manager` | `READY_FOR_TEST` |
| `UAT-FIN-02` | Finance | All | Maker-checker settlement approval & idempotent sandbox payout | `finance_manager` | `READY_FOR_TEST` |
| `UAT-FIN-03` | Finance | All | Provider/bank record import, reconciliation, discrepancy resolution | `finance_manager` | `READY_FOR_TEST` |
| `UAT-SEC-01` | All | All | Cross-customer IDOR, role escalation, unauthorized export denial | All | `READY_FOR_TEST` |
