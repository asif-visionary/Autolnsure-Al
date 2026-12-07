# Production Go/No-Go Checklist — AutoInsure AI

**Current Gate Decision:** **`NO_GO`**

| Area | Required Condition | Current Status |
| :--- | :--- | :--- |
| UAT | Authorised business-tester sign-off (`docs/uat/uat_signoff.md`) | `FAIL` (`UAT_BLOCKED`) |
| Pilot | Controlled pilot evaluation & expansion approval | `FAIL` (`PILOT_BLOCKED`) |
| Security | `git rm --cached acc_pass.txt docs/acc_pass.txt` & RLS `0028` applied | `FAIL` (`SECURITY_HARDENED_WITH_LIMITATIONS`) |
| Frontend Build | `tsc -b && vite build` | `PASS` (`1990` modules, `0` errors) |
| Backend Tests | Security, monitoring, pilot gate, & portal pytest suites | `PASS` |
| Monitoring & Backup | Live external alert routing & Staging restore drill | `FAIL` (`OPERATIONALLY_READY_WITH_LIMITATIONS`) |
| Deployment | Clean committed tree & Staging promotion | `FAIL` (`INFRASTRUCTURE_CONFIGURED_NOT_DEPLOYED`) |
