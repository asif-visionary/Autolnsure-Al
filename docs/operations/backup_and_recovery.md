# Backup & Recovery — AutoInsure AI

- **Existing Reference:** Extends [docs/release/backup-recovery.md](file:///c:/Users/Mohamed%20Asif/OneDrive/Desktop/Basic_Projects/AutoInsure%20AI/docs/release/backup-recovery.md) and `GET /api/v1/super-admin/backups`.
- **Recovery Validation Checklist:** Verify `/api/v1/health/live`, `/api/v1/health/ready`, `/api/v1/health/deps`, Supabase Auth login, Storage signed-URL access, background worker queues, payment reconciliation, and `GET /api/v1/super-admin/monitoring/metrics`.
- **RPO / RTO & Restore Testing:** Live cloud backup restore drills have **not** been executed in this local sandbox (`NOT_VERIFIED`); formal RPO/RTO commitments depend on the selected Supabase/PostgreSQL hosting tier and Staging restore verification.
