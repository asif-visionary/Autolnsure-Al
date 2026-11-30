# Database Testing Runbook

## 1. Required Environment Variables (Names Only)
- `MIGRATION_DATABASE_URL`: Administrative PostgreSQL connection used only by Alembic.
- `DATABASE_URL` (or `DB_USER`, `DB_PASSWORD`, `DB_HOST`, `DB_PORT`, `DB_NAME`, `DB_SSLMODE`): Application runtime connection.
- `TEST_DATABASE_URL`: Isolated local/CI PostgreSQL URL for live RLS tests (never point to main Supabase).

## 2. Local Execution Commands (Requires Docker + Supabase CLI)
```powershell
# 1. Start isolated local Supabase stack
supabase start

# 2. Apply Alembic migrations to local PostgreSQL
cd backend
$env:MIGRATION_DATABASE_URL="postgresql+psycopg://postgres:postgres@127.0.0.1:54322/postgres"
.venv\Scripts\python.exe -m alembic upgrade head
cd ..

# 3. Run pgTAP database security tests
supabase test db --local

# 4. Run Python static checks & live PostgreSQL RLS integration tests
backend\.venv\Scripts\python.exe -m ruff check backend/app backend/tests backend/alembic
backend\.venv\Scripts\python.exe -m mypy --config-file backend/pyproject.toml backend/app
$env:TEST_DATABASE_URL="postgresql+psycopg://postgres:postgres@127.0.0.1:54322/postgres"
backend\.venv\Scripts\python.exe -m pytest backend/tests -v

# 5. Stop local Supabase stack
supabase stop
```

## 3. Current Local Limitation
- Docker Desktop daemon is not running on this workstation (`//./pipe/docker_engine` unavailable), so `supabase test db --local`, `test_live_postgres_rls_policies`, `test_connection_pool_rls_context_isolation`, and live mutation testing are **NOT RUN** locally and are executed automatically in `.github/workflows/db-tests.yml` on `ubuntu-latest`.
