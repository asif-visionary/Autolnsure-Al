# Pilot Readiness Checklist — AutoInsure AI

| Gate | Requirement | Current Status |
| :--- | :--- | :--- |
| Infrastructure & Deployment | Hosted Staging/Production environment deployed | `BLOCKED` (`INFRASTRUCTURE_CONFIGURED_NOT_DEPLOYED`) |
| Security & Access Hardening | RLS migration `0028` applied; `acc_pass.txt` untracked | `BLOCKED` (code ready; live DB/git steps pending) |
| Monitoring & Incident Response | Alert routing & live backup restore verified | `BLOCKED` (`OPERATIONALLY_READY_WITH_LIMITATIONS`) |
| User Acceptance Testing | Authorised business tester sign-off for all portals | `BLOCKED` (`UAT_BLOCKED`) |
| Server-Side Feature Gate | `enforce_pilot_feature_gate` & `feature_flags` | `PASS` (verified by `test_pilot_feature_gate.py`) |
