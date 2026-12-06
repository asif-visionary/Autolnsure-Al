# AutoInsure AI — Testing & Verification Guide

## Test Suites & Commands

### Frontend (`frontend/`)
- **Type Check:** `npx tsc --noEmit`
- **Unit & Component Tests:** `npx vitest run` (23 test files, 86 tests using Testing Library + JSDOM)
- **Production Build:** `npm run build` (`tsc -b && vite build`)
- **Production SCA:** `npm audit --omit=dev --audit-level=high`
- **Full SCA:** `npm audit --audit-level=high`
- **E2E (requires Playwright Chromium):** `npx playwright test`

### Backend (`backend/`)
- **Lint & Security Rules:** `ruff check .` and `ruff check --select S app`
- **Strict Type Checking:** `mypy app` (143 source files)
- **Unit & Integration Tests:** `pytest -q` (SQLite `aiosqlite` test DB; live PostgreSQL RLS tests run when `TEST_DATABASE_URL` is set)
- **SAST:** `bandit -r backend/app api` and `semgrep scan --config p/python --config p/typescript --config p/react --config p/security-audit --metrics=off --error backend/app frontend/src api`
- **Python Dependency Audit:** `pip-audit -r requirements.txt` and `pip-audit ./backend`

## Known Testing Gaps & External Dependencies
- **Live PostgreSQL RLS (`test_live_postgres_rls_policies`):** Skipped in local SQLite runs when `TEST_DATABASE_URL` is unset; pgTAP tests exist in `supabase/tests/`.
- **Playwright Browser E2E:** Requires `npx playwright install chromium` and running local/staging servers.
- **External Integrations:** Live Razorpay checkout/webhooks, Supabase OAuth/Storage, ClamAV daemon, and Gemini API calls are mocked or gated behind environment configuration in automated unit tests.
