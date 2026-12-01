# Demo Login & Test Account Setup — AutoInsure AI

## 1. Synthetic Demo Accounts
| Role | Email | Database Role (`user_roles.role`) |
| :--- | :--- | :--- |
| **Customer** | `demo.customer@autoinsure.demo` | `customer` |
| **Claims Officer** | `demo.claims@autoinsure.demo` | `claims_officer` |
| **Fraud Investigator** | `demo.fraud@autoinsure.demo` | `fraud_investigator` |
| **Finance Manager** | `demo.finance@autoinsure.demo` | `finance_manager` |
| **Administrator** | `demo.admin@autoinsure.demo` | `admin` |

## 2. Security & Password Generation Procedure
- No passwords are ever hardcoded or committed to source control.
- `python -m scripts.seed_demo_users --confirm-seed` generates unique random passwords via Python's `secrets.token_urlsafe(18)` and stores them **locally only** in gitignored `backend/.demo_credentials.local.json`.
- Users are created through the **Supabase Auth Admin API** (`/auth/v1/admin/users`), never via direct SQL inserts into `auth.users`.
- Staff/admin roles are assigned strictly server-side in PostgreSQL `user_roles` (never via `user_metadata` or public registration).
- FastAPI **never** seeds demo users automatically on startup (`DEMO_SEED_ENABLED` defaults to `false`), and `seed_demo_users.py` refuses to run when `APP_ENV` is `production` or `staging`.

## 3. Local Provisioning Steps
1. Add your project's `SUPABASE_SERVICE_ROLE_KEY` and `DEMO_SEED_ENABLED=true` temporarily to local `backend/.env` (never commit `.env`).
2. Run the manual seed command:
   ```powershell
   cd backend
   .venv\Scripts\python.exe -m scripts.seed_demo_users --confirm-seed
   ```
3. Read the generated passwords from `backend/.demo_credentials.local.json`.
4. Set `DEMO_SEED_ENABLED=false` in `backend/.env` after seeding.
5. Sign in at `http://127.0.0.1:5173/login` with any demo email and its generated password. Logged-in demo users automatically display the `Demo Account` badge in `CustomerHeader`.
