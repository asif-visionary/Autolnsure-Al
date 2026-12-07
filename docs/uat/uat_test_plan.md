# UAT Test Plan — AutoInsure AI

- **Phases:** (1) Scope & Gap Review -> (2) Staging Readiness -> (3) Synthetic Test Data Preparation -> (4) Portal UAT Execution (Customer, Staff, Admin, Finance) -> (5) Cross-Portal E2E Scenarios -> (6) Defect Remediation & Regression -> (7) Business Owner Sign-Off.
- **Test Case Statuses:** `NOT_STARTED`, `READY_FOR_TEST`, `IN_PROGRESS`, `PASS`, `FAIL`, `BLOCKED`, `NOT_APPLICABLE`, `RETEST_REQUIRED`, `RETEST_PASSED`, `RETEST_FAILED`.
- **Exit Criteria:**
  1. All implemented workflows across Customer, Staff, Admin, Finance, Motor, Health, and Life have executed UAT cases with captured evidence.
  2. Zero open `P0` (Critical) or `P1` (High) defects.
  3. Customer-to-customer isolation, RBAC/separation-of-duties, document privacy, and sandbox payment reconciliation pass.
  4. Each portal receives independent authorised business-owner sign-off.
- **Current Environment Readiness:** Staging deployment and human tester assignment are external prerequisites (`BLOCKED` in local sandbox).
