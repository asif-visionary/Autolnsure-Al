# Database & Row Level Security (RLS) Audit — AutoInsure AI

- **Customer Tables (`0001`–`0015`):** RLS enabled with `customer_id = auth.uid()` policies, column-restricted `GRANT SELECT (...) ON claims/vehicles TO authenticated` excluding `fraud_review_flagged`, `internal_status`, and encrypted VIN/chassis/engine columns, plus `REVOKE ALL` on `payment_webhook_events` and `claim_model_versions`.
- **Operational & Governance Tables (`0016`–`0027`):** Audit identified 64 operational, staff, admin, finance, SLA, exception, and notification tables missing explicit `ENABLE ROW LEVEL SECURITY` and `REVOKE ALL`.
- **Hardening Migration (`20261207_0028_security_rls_and_grants_hardening.py`):** Idempotently enables RLS, revokes `PUBLIC`, `anon`, and `authenticated` privileges, and attaches `deny_direct_client_access_*` policies (`USING (false) WITH CHECK (false)`) across all 64 tables.
- **pgTAP Suite (`supabase/tests/01..04_*.sql`):** Existing SQL test suite covers roles/grants, customer isolation, append-only/internal tables, and transaction context isolation (execution requires live PostgreSQL/Supabase instance).
