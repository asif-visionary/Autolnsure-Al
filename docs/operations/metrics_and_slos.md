# Metrics & Service-Level Indicators (SLIs) — AutoInsure AI

- **Implemented SLIs (`TelemetryRegistry.snapshot()`):**
  - `total_requests`, `error_5xx_count`, `error_5xx_rate_pct`
  - `latency_ms.p50`, `latency_ms.p95`, `latency_ms.p99` (sliding window up to 2,000 samples)
  - `auth_401_count`, `authz_403_count`, `rate_limit_429_count`, `webhook_failure_count`, `frontend_error_count`
  - `dependency_failures` per dependency (`database`, etc.)
- **Background & Integration SLIs (`SuperAdminGovernanceService`):**
  - `DocumentProcessingJob` and `MotorMLProcessingJob` pending/running/failed counts (`GET /api/v1/super-admin/system/jobs`)
  - Integration readiness (`GET /api/v1/super-admin/integrations`)
- **SLOs:** No fabricated uptime or latency SLA commitments are asserted here; production baselines must be measured over 30 days post-launch before formal SLO/error-budget sign-off.
