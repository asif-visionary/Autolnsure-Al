# Security Test Report — AutoInsure AI

**Date:** 2026-12-07

## Executed Checks

| Tool / Suite | Scope | Result |
| :--- | :--- | :--- |
| `ruff check` (modified security files) | Config, logging, main, RBAC, finance, SLA, migration `0028`, tests | `PASS` (All checks passed) |
| `ruff check --select S backend/app` | Bandit/security rules across all `backend/app` modules | `PASS` (All checks passed) |
| `mypy` (`backend/pyproject.toml`) | 7 modified backend source files | `PASS` (0 issues) |
| `pytest backend/tests/test_security_hardening.py backend/tests/test_environment_isolation.py -v` | Production secret guards, fail-closed payout webhook, recursive log scrubbing, `PRIVILEGED_MFA_ROLES` AAL2 enforcement, API security headers, `.gitignore` | `PASS` (`9 passed in 0.71s`) |
| `npx tsc --noEmit` (`frontend/`) | Frontend TypeScript type safety | `PASS` (exit code 0) |
| `semgrep` / `gitleaks` / live `pgTAP` | Full SAST / git history / live DB RLS execution | `BLOCKED` (Semgrep log dir & network blocked in sandbox; Gitleaks CLI not installed; no live PostgreSQL instance in sandbox) |
