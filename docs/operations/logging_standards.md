# Logging Standards — AutoInsure AI

- **Format:** Structured JSON via `structlog` (`backend/app/core/logging.py`), UTC ISO-8601 timestamps, `service`, `environment`, `request_id`, `trace_id`, `status_code`, and `duration_ms`.
- **Severity:** `DEBUG` (local only), `INFO` (normal lifecycle), `WARNING` (`401`/`403`/`429` security responses, frontend telemetry warnings), `ERROR` (`5xx` failures, unhandled exceptions), `CRITICAL` (startup/dependency outage).
- **Sensitive Data Protection:** `scrub_sensitive_fields()` recursively redacts `password`, `token`, `secret`, `webhook_secret`, `api_key`, `private_key`, `signed_url`, `aadhaar`, `pan`, `account_number`, `ifsc`, and `service_role_key` across nested dicts and lists. Client IPs are SHA-256 salted (`hash_ip`).
- **Retention:** Application/audit log retention follows the configured cloud hosting/Supabase plan defaults; formal legal retention schedules await Compliance sign-off.
