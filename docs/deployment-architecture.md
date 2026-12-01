# AutoInsure AI — Deployment Architecture

---

## 1. Environments

| Concern | Development (`APP_ENV=local`/`test`) | Production (`APP_ENV=production`) |
|---|---|---|
| Frontend | Vite dev server (`npm run dev`, port `5173`) | Vercel static hosting (`frontend/dist`, immutable `/assets/*` cache) |
| Backend | Uvicorn (`uvicorn app.main:app --reload`) | `api/index.py` on Vercel / managed container (`uvicorn` workers) |
| Database | Local/Dev Supabase PostgreSQL + `aiosqlite` unit tests | Managed Supabase PostgreSQL + Alembic migrations + automated backups |
| AI Runtime | Local Ollama (`http://127.0.0.1:11434`, `gemma3:4b`) | Dedicated GPU/managed LLM runtime (local Ollama is NOT production-grade for multi-tenant concurrency) |
| Payments | Razorpay test mode (`payment_gateway_mode=razorpay_test`) | Razorpay live mode (`razorpay_live`) + webhook secret |

## 2. Build, Migration & Verification Commands
- **Backend Lint/Type/Test:**
  `cd backend && .venv\Scripts\ruff.exe check app tests && .venv\Scripts\mypy.exe app && .venv\Scripts\pytest.exe`
- **Database Migrations:**
  `cd backend && alembic upgrade head` (rollback via `alembic downgrade -1`)
- **Frontend Build & Test:**
  `cd frontend && npx tsc --noEmit && npx vitest run && npm run build`

## 3. Observability & Rollback
- Structured JSON logs via `structlog` with `X-Request-ID` propagation.
- Liveness (`/api/v1/health/live`) and readiness (`/api/v1/health/ready`) probes.
- Rollback via Vercel deployment promotion + backward-compatible Alembic migrations.
