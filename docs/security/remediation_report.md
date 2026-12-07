# Security Remediation Report — AutoInsure AI

**Final Security Status:** `SECURITY_HARDENED_WITH_LIMITATIONS`

## Remediated Findings
1. **`SEC-02` (`HIGH`) — Payout Webhook Fail-Closed & Rate Limit (`PASS`):** Removed silent fallback to `"sandbox_payout_webhook_secret"` in `staging`/`production` (`503` if unset), added `300/60s` IP rate limiting on `/webhooks/payouts`, and enforced non-default `notification_webhook_secret` in production.
2. **`SEC-03` (`HIGH`) — Operational & Governance Table RLS (`PASS` in code; DB apply pending):** Added migration `20261207_0028_security_rls_and_grants_hardening.py` enabling RLS, revoking `PUBLIC, anon, authenticated`, and adding deny-all client policies across 64 tables from migrations `0016`–`0027`.
3. **`SEC-04` (`MEDIUM`) — Privileged Staff MFA (`PASS`):** `get_current_staff_principal` now enforces `aal2` for all `PRIVILEGED_MFA_ROLES` in `staging`/`production` regardless of `staff_profile` row state.
4. **`SEC-05` (`MEDIUM`) — API Security Headers (`PASS`):** Added `X-Frame-Options: DENY`, `Referrer-Policy`, `Permissions-Policy`, and production `Strict-Transport-Security` on `/api/v1/` responses.
5. **`SEC-06` (`MEDIUM`) — Recursive Log Scrubbing (`PASS`):** Updated `scrub_sensitive_fields` to redact nested dicts/lists and expanded `SENSITIVE_KEYS`.
6. **`SEC-07` (`LOW`) — Production `assert` Removal (`PASS`):** Replaced `assert` statements in `sla_service.py` and `finance_service.py` with explicit runtime checks (`ruff --select S` clean).

## Remaining Limitations / External Actions Required
1. **`SEC-01` (`HIGH`, `PARTIAL`):** `.gitignore` now excludes `acc_pass.txt` and `docs/acc_pass.txt`, but `git rm --cached acc_pass.txt docs/acc_pass.txt` could not run inside the sandbox (`.git/index.lock` permission denied) and must be executed outside the sandbox, along with credential rotation if those demo accounts were ever provisioned beyond local dev.
2. **Live Database & CI Scanners (`BLOCKED`):** Apply Alembic migration `20261207_0028` and run `supabase/tests/01..04_*.sql`, Semgrep, Gitleaks, and `pip-audit` in CI or a live environment.
