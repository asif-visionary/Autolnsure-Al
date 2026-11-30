# Database Setup — AutoInsure AI (Supabase PostgreSQL)

## 1. Architecture
- **FastAPI + SQLAlchemy 2.x + Psycopg 3** connects directly to Supabase PostgreSQL via the **Session Pooler** (`aws-0-ap-northeast-1.pooler.supabase.com:5432`) with `sslmode=require`.
- **Supabase Data API** stays disabled; all business queries go through FastAPI endpoints with server-side JWT verification and customer ownership enforcement.
- **Connection URL construction:** `backend/app/core/database.py` uses `sqlalchemy.engine.URL.create(...)` so special characters in passwords are safely handled without manual string interpolation.

## 2. Local Environment Configuration
1. Copy `backend/.env.example` to `backend/.env` (never commit `.env`; `.gitignore` excludes all `.env` files).
2. Set `DB_PASSWORD` in `backend/.env` locally:
   ```env
   DB_USER=postgres.nbrrvlrplwjzhbhgnaip
   DB_PASSWORD=YOUR_SUPABASE_DB_PASSWORD
   DB_HOST=aws-0-ap-northeast-1.pooler.supabase.com
   DB_PORT=5432
   DB_NAME=postgres
   DB_SSLMODE=require
   ```
3. Install backend dependencies:
   ```powershell
   cd backend
   .venv\Scripts\python.exe -m pip install -e ".[dev]"
   ```

## 3. Test Connection & Run Migrations
1. Test the PostgreSQL connection (`SELECT current_database(), now();`):
   ```powershell
   cd backend
   .venv\Scripts\python.exe test_db.py
   ```
2. Run Alembic migrations:
   ```powershell
   cd backend
   .venv\Scripts\python.exe -m alembic upgrade head
   ```
3. Start FastAPI and check readiness:
   ```powershell
   cd backend
   .venv\Scripts\python.exe -m uvicorn app.main:app --reload
   # GET http://127.0.0.1:8000/api/v1/health/ready -> {"status": "healthy", "database": "connected"}
   ```

## 4. Troubleshooting
- **Missing `DB_*` variables:** `build_database_url()` raises a clear `RuntimeError` listing missing variable names without printing passwords.
- **Connection refused / timeout:** Verify outbound TCP port `5432` to `aws-0-ap-northeast-1.pooler.supabase.com` and confirm `DB_SSLMODE=require`.
- **Authentication failed:** Re-check `DB_USER` (`postgres.nbrrvlrplwjzhbhgnaip`) and `DB_PASSWORD` in `backend/.env`.


## 5. Live Supabase Verification & Demo Seeding
- **Verified Revision:** `20261130_0011 (head)` applied to `postgres` (`PostgreSQL 17.12`) with `90` tables in `public`.
- **Windows Note:** `psycopg` 3 async mode requires `asyncio.WindowsSelectorEventLoopPolicy()` on Windows (`test_db.py` sets this automatically).
- **Synthetic Demo Seed (`backend/scripts/seed_demo_data.py`):** Requires `APP_ENV=demo` and `--confirm-seed`; refuses to run in `local`, `staging`, or `production`, and inserts idempotent fictional records only.
