# Alerting Policy — AutoInsure AI

- **Severity Model:** `SEV-1` / `CRITICAL` (major outage or data exposure), `SEV-2` / `HIGH` (5xx spike, webhook failures, dependency outage), `SEV-3` / `MEDIUM` (repeated 401/403 anomalies, contained degradation), `SEV-4` / `LOW` (advisory warning).
- **Automated Detection Rules (`TelemetryRegistry.evaluate_alert_candidates()`):**
  - `rule:api_5xx_spike`: `error_5xx_count >= 5` and `error_5xx_rate_pct >= 5.0%` -> `HIGH`
  - `rule:auth_401_anomaly`: `auth_401_count >= 15` -> `MEDIUM`
  - `rule:authz_403_anomaly`: `authz_403_count >= 10` -> `MEDIUM`
  - `rule:webhook_signature_failures`: `webhook_failure_count >= 3` -> `HIGH`
  - `rule:dependency_failure:<dep>`: `count >= 2` -> `HIGH`
- **Deduplication:** `evaluate_and_create_alerts` keys `PlatformAlert` rows by `idempotency_key` so repeated triggers update existing alerts instead of flooding responders.
- **External Routing:** Live email/Slack/PagerDuty alert delivery requires external webhook/SMTP credentials (`BLOCKED` in local sandbox).
