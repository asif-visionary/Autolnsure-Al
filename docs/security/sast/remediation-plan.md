# Security Remediation Plan

1. **Completed (`SAST-01`..`SAST-03`):** Eliminated all runtime `assert` statements from `backend/app/` so `python -O` cannot strip validation checks.
2. **Next Dependency Upgrade Window (`SCA-01`):** Upgrade `@hookform/resolvers` and `zod` together to `zod@4.x` in a dedicated PR with full Zod schema regression testing.
3. **CI Pipeline Execution:** Enable GitHub Actions workflow `.github/workflows/security-sast.yml` on `main` to execute `Bandit`, `Gitleaks`, `CodeQL`, `pip-audit`, and `Semgrep` on every PR.
