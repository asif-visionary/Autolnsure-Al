# Staging Deployment Runbook

1. Provision isolated Supabase Staging project (Auth, PostgreSQL, Storage) and Staging Vercel preview/environment.
2. Configure staging secrets (Razorpay Test Mode, Brevo Sandbox/Test sender, Turnstile staging widget, `APP_ENV=staging`). Never reuse production secrets.
3. Run `cd backend && alembic upgrade head` against the staging database.
4. Run `cd frontend && npm run build` and deploy to staging.
5. Run non-destructive smoke checks: `/api/v1/health/live`, `/api/v1/health/ready`, synthetic login, policy/claim read, Razorpay test order creation.
