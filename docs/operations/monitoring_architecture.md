# Monitoring Architecture — AutoInsure AI

- **Telemetry Collection:**
  - **Backend (`backend/app/main.py`, `backend/app/core/telemetry.py`):** Request middleware binds `request_id`, `trace_id`, `service`, `environment`, and `path`, records `duration_ms` and status codes into `TelemetryRegistry`, and tracks dependency health failures.
  - **Frontend (`frontend/src/lib/telemetry.ts`, `ErrorBoundary.tsx`):** Captures unhandled React rendering errors (`js_error`) and posts sanitized, PII-free telemetry to `POST /api/v1/telemetry/client-events`.
  - **Health Probes:** `/api/v1/health/live` (process liveness), `/api/v1/health/ready` (PostgreSQL connectivity), and `/api/v1/health/deps` (database, auth, storage, payment, AI, email status).
- **Governance & Alerting (`backend/app/modules/admin/super_admin_service.py`):**
  - `GET /api/v1/super-admin/monitoring/metrics` surfaces live sliding-window SLIs and latency percentiles (`P50`, `P95`, `P99`).
  - `POST /api/v1/super-admin/monitoring/evaluate-alerts` evaluates threshold rules and deduplicates into `super_admin_platform_alerts`.
  - `super_admin_security_incidents` and `super_admin_maintenance_windows` manage security incidents and maintenance state.
