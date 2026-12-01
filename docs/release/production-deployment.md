# Production Deployment Checklist & Sequence

> [!IMPORTANT]
> Production deployment requires external dashboard configuration and live credentials not present in the repository.

1. Confirm all CI gates pass (`ruff`, `mypy`, `pytest`, `tsc --noEmit`, `vitest`, `vite build`).
2. Verify automated Supabase PostgreSQL backups are enabled before schema changes.
3. Set production environment variables on backend & Vercel (`APP_ENV=production`, `VITE_TURNSTILE_SITE_KEY`, `TURNSTILE_SECRET_KEY`, `TURNSTILE_ALLOWED_HOSTNAMES`, `PAYMENT_GATEWAY_MODE=razorpay_live`, live Razorpay keys, Brevo verified sender, `REDIS_URL`).
4. Enable Cloudflare Turnstile in **Supabase Dashboard → Authentication → Bot and Abuse Protection**.
5. Deploy backend and run backward-compatible `alembic upgrade head`.
6. Deploy frontend (`frontend/dist`) on Vercel (`autolnsure-al.vercel.app`).
7. Verify `/api/v1/health/live`, `/api/v1/health/ready`, auth flows, and monitoring alerts.
