# Operational Dashboard Guide — AutoInsure AI

- **Super Admin Platform Overview (`GET /api/v1/super-admin/platform/overview`):** Service health, open alerts, security incidents, maintenance windows.
- **Super Admin Monitoring Metrics (`GET /api/v1/super-admin/monitoring/metrics`):** Request volume, 5xx rate, P50/P95/P99 latency, security 401/403 counts, frontend error counts.
- **Integrations Dashboard (`GET /api/v1/super-admin/integrations`):** Real configuration/health state (`HEALTHY`, `DEGRADED`, `UNAVAILABLE`, `NOT_CONFIGURED`) across DB, Auth, Storage, Payments, OCR, AI, and Notifications.
- **Background Jobs (`GET /api/v1/super-admin/system/jobs`):** Pending/failed OCR and ML jobs.
- **Access Control:** Protected by `require_staff_permissions("super_admin.*")` + AAL2 MFA in `staging`/`production`. Customers and ordinary staff cannot access these endpoints.
