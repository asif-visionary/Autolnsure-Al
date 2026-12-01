# Rollback Procedure

1. **Frontend Rollback (Vercel):** Promote the previous verified Vercel deployment in the Vercel Dashboard.
2. **Backend Rollback:** Redeploy the previous backend container/serverless artifact.
3. **Database Migrations:** All Phase 1–10 Alembic migrations are additive/backward-compatible (`20261130_0001` through `20261201_0015`). Avoid destructive `alembic downgrade` in production unless fixing an isolated failed migration; prefer forward-fix migrations.
4. **Webhooks & Config:** Keep `RAZORPAY_WEBHOOK_SECRET` and `NOTIFICATION_WEBHOOK_SECRET` backward-compatible during secret rotation.
