# SAST & SCA Scan Coverage

| Scope | Files / Targets | Scanner | Local Execution Status |
|---|---|---|---|
| Python Backend & TypeScript Frontend | 262 tracked files (`142` `.py`, `119` `.ts`/`.tsx`) | Semgrep (`--config auto`, 452 rules) | **Executed** (`0` findings) |
| Python Backend (`backend/app`) | 141 Python files | Ruff `--select S` & `mypy app` | **Executed** (`0` remaining after fix) |
| Frontend Dependencies | `frontend/package.json` (349 packages) | `npm audit` | **Executed** (`7` advisories) |
| Python Backend Dependencies | `backend/requirements.txt` | `pip-audit` | **Configured in CI only** (not installed locally) |
| Git History & Secrets | Repository & commits | `gitleaks` | **Configured in CI only** (not installed locally) |
| Deep Dataflow Analysis | JS/TS & Python | GitHub `CodeQL` | **Configured in CI only** |
