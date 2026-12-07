# Secrets Management Policy — AutoInsure AI

- **Backend-Only Privileges:** `SUPABASE_SERVICE_ROLE_KEY`, `RAZORPAY_LIVE_KEY_SECRET`, `RAZORPAY_WEBHOOK_SECRET`, `NOTIFICATION_WEBHOOK_SECRET`, `POLICY_REF_HMAC_KEY`, `POLICY_REF_ENCRYPTION_KEY`, `INTERNAL_SERVICE_TOKEN`, and `GEMINI_API_KEY` are confined strictly to backend environment configuration (`backend/app/core/config.py`).
- **Startup Fail-Closed Guards:** Production startup fails if `localhost` origins, `local_dev` storage, `sandbox_fixture` providers, `razorpay_test`, `enable_demo_accounts=true`, `test_jwt_public_key_pem`, or default placeholder tokens (`change-in-production`, `dev-only`) are present.
- **Git & Docker Exclusion:** `.gitignore` excludes `.env`, `.env.*` (except `*.example`), `default_credentials.txt`, `acc_pass.txt`, `docs/acc_pass.txt`, and `.demo_credentials.local.json`. `backend/.dockerignore` and `frontend/.dockerignore` exclude `.env*` and local storage artifacts.
- **Rotation & Incident Action:** Any credential previously committed in `acc_pass.txt` or `docs/acc_pass.txt` must be untracked via `git rm --cached acc_pass.txt docs/acc_pass.txt` and rotated if ever provisioned outside local dev.
