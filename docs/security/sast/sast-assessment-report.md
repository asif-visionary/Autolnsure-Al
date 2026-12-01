# AutoInsure AI — SAST Security Assessment Report

**Assessment Date:** 2026-12-01  
**Project:** AutoInsure AI (React/Vite/TypeScript Frontend + FastAPI/Python/PostgreSQL Backend)  
**Tools Executed Locally:**
- **Semgrep** (`semgrep scan --config auto`, 452 rules, 262 tracked files)
- **Ruff Security (`--select S`)** (Bandit-equivalent Python AST security rules across `backend/app`)
- **Mypy Strict Type Checking** (`mypy app`, 141 source files)
- **Frontend XSS Sink Pattern Scan** (`dangerouslySetInnerHTML`, `innerHTML`, `eval(`, `document.write`)
- **Frontend SCA (`npm audit`)** (`frontend/package.json`)

**Tools Configured in CI Only (Not Installed Locally):**
- `bandit`, `gitleaks`, `pip-audit`, and GitHub `CodeQL` are configured in `.github/workflows/security-sast.yml` and were **not** executed locally because those binaries are not installed in this local environment.

## Executive Summary
- **Semgrep SAST:** `0` findings across 262 files (`142` Python, `119` TypeScript, `262` multilang).
- **Ruff `--select S` (Initial):** `3` Low-severity `S101` findings (runtime `assert` statements in production modules `assistant/tool_registry.py`, `identity/service.py`, `life/service.py`) → **All 3 Remediated** and verified `0` remaining.
- **Frontend XSS Sinks:** `0` matches.
- **Frontend `npm audit` (SCA):** `7` total advisories (`2` critical, `2` high, `3` moderate) — `6` are dev/build-time only (`vitest`, `vite`, `esbuild`, `tinypool`, `@vitest/mocker`, `vite-node`), and `1` is runtime (`zod` `3.x` high advisory requiring major `4.x` upgrade).
- **Assessment Outcome:** **CONDITIONAL PASS — DOCUMENTED REMEDIATION REMAINS** (zero Critical/High SAST findings; dev/major-bump SCA advisories & external CI-only scanners documented).
