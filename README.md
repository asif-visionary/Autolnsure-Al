# AutoInsure AI

AutoInsure AI is a full-stack, financial-grade automobile, health, and life insurance intelligence platform built with **React 18 + TypeScript + Vite**, **FastAPI (Python 3.12)**, **PostgreSQL + Supabase Auth / RLS / Storage**, **Razorpay**, **PaddleOCR / XGBoost / SHAP**, **Ollama / Google Gemini (InsureMate AI)**, and **MapLibre GL JS**.

## Technology Stack

- **Frontend:** React `18.3.1`, TypeScript `5.7.2`, Vite `6.0.7`, Tailwind CSS, Radix UI (`shadcn/ui` primitives), React Router `7.1.1`, TanStack Query `5.62.7`, React Hook Form + Zod `4.6.7`, MapLibre GL JS `6.20.0`, Cloudflare Turnstile (`@marsidev/react-turnstile`), Vitest `4.1.12`.
- **Backend:** FastAPI (`>=0.115.0`), SQLAlchemy 2 (`>=2.0.36`, asyncpg / psycopg / aiosqlite), Alembic (`>=1.14.0`), Pydantic v2, PyJWT (`RS256`/`ES256` JWKS), `structlog`, `google-genai`, PaddleOCR / XGBoost / scikit-learn / SHAP (worker/local ML runtime).
- **Database & Auth:** Supabase PostgreSQL with Row-Level Security (`FORCE ROW LEVEL SECURITY`), pgTAP RLS tests (`supabase/tests/`), private storage buckets (`customer-avatars`, `customer-documents`).
- **Deployment:** Vercel (`vercel.json` + `api/index.py` Python 3.12 serverless entrypoint + `frontend/dist` static output) & GitHub Actions SAST/SCA (`.github/workflows/security-sast.yml`).

## Repository Structure

```text
AutoInsure AI/
├── .github/workflows/    # SAST, CodeQL v4, Gitleaks, npm/pip-audit CI gates
├── api/index.py          # Vercel Python 3.12 FastAPI serverless entrypoint
├── backend/
│   ├── alembic/          # 15 PostgreSQL schema & RLS migrations (0001..0015)
│   ├── app/              # Modular monolith (core + 17 domain modules + services)
│   ├── tests/            # Pytest unit, integration, RBAC, IDOR, and audit suites
│   └── pyproject.toml    # Backend package, Ruff, Mypy, Pytest config
├── docs/                 # Architecture, PRD, security, DB, API, bug-report, changelog
├── frontend/
│   ├── src/              # React pages, components, contexts, services, tests
│   ├── package.json      # Frontend dependencies & scripts
│   └── vite.config.ts    # Vite build & manualChunks config
├── infra/                # Local PostgreSQL + Redis docker-compose
├── supabase/tests/       # pgTAP RLS & least-privilege verification SQL tests
├── requirements.txt      # Root Python dependencies for Vercel serverless runtime
└── vercel.json           # Vercel build, outputDirectory, headers, and rewrites
```

## Prerequisites

- **Node.js** `22+` and `npm`
- **Python** `3.12`
- **PostgreSQL 16** (or Supabase project; SQLite `aiosqlite` is used for local unit/integration tests)

## Installation & Environment Setup

1. **Backend:**
   ```bash
   cd backend
   python -m venv .venv
   # Windows: .venv\Scripts\activate  |  Linux/macOS: source .venv/bin/activate
   pip install -e ".[dev]"
   cp .env.example .env
   ```
2. **Frontend:**
   ```bash
   cd frontend
   npm ci
   cp .env.example .env
   ```
3. **Database Migrations (PostgreSQL):**
   ```bash
   cd backend
   alembic upgrade head
   ```

## Local Development

- **Start Backend (FastAPI):**
  ```bash
  cd backend
  uvicorn app.main:app --host 127.0.0.1 --port 8001 --reload
  ```
- **Start Frontend (Vite):**
  ```bash
  cd frontend
  npm run dev -- --port 5173
  ```

## Testing & Quality Commands

- **Frontend:**
  ```bash
  cd frontend
  npx tsc --noEmit
  npx vitest run
  npm run build
  npm audit --omit=dev --audit-level=high
  ```
- **Backend:**
  ```bash
  cd backend
  ruff check .
  ruff check --select S app
  mypy app
  pytest -q
  ```

## Vercel Deployment

- **Root Directory:** `.` (repository root)
- **Framework Preset:** `Other` (`"framework": null` in `vercel.json`)
- **Build Command:** `cd frontend && npm ci && npm run build`
- **Output Directory:** `frontend/dist`
- **Python Serverless Entry:** `api/index.py` (restores `/api/*` paths rewritten by Vercel)
- **Required Production Env Vars (`APP_ENV=production`):** `DATABASE_URL` (or `DB_*`), `SUPABASE_URL`, `SUPABASE_PUBLISHABLE_KEY`, `SUPABASE_SERVICE_ROLE_KEY`, `ALLOWED_ORIGINS`, `POLICY_REF_HMAC_KEY`, `POLICY_REF_ENCRYPTION_KEY`, `AVATAR_STORAGE_BACKEND=supabase_storage`, `AVATAR_SIGNING_SECRET`, `DOCUMENT_STORAGE_BACKEND=supabase_storage`, `DOCUMENT_SIGNING_SECRET`, `INTERNAL_SERVICE_TOKEN`.

## Development Role-Based Demo Accounts

- **Seeder Script:** `scripts/seed_demo_accounts.py` (dev/local/test only; strictly blocked in `production` / `staging`).
- **Role Coverage (14 accounts):** 4 Customers (`customer`), 8 Staff (`claims_officer`, `underwriter`, `document_verifier`, `fraud_investigator`, `customer_support`, `finance_manager`, `operations_supervisor`, and Authorised Reviewer mapped to `claims_officer` with elevated `claims_authority_limit_paise`), 1 Admin (`admin`), and 1 Super Admin (`super_admin`).
- **Usage:** Set `ENABLE_DEMO_ACCOUNTS=true` and configure `SUPABASE_URL`, `SUPABASE_PUBLISHABLE_KEY`, `SUPABASE_SERVICE_ROLE_KEY`, and `DATABASE_URL` in `backend/.env`, then run:
  ```powershell
  $env:ENABLE_DEMO_ACCOUNTS="true"
  backend\.venv\Scripts\python.exe scripts/seed_demo_accounts.py --confirm-seed
  ```
- **Security:** Generated credentials are written only to git-ignored `default_credentials.txt` (template in `default_credentials.example.txt`). Never commit `default_credentials.txt` or provision demo accounts in production. Use `--repair-passwords` (or `DEMO_*_PASSWORD` env overrides) for rotation.
