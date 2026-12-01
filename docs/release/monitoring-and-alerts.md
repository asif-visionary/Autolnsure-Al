# Monitoring, Health Checks & Alerts

- **Health Probes:**
  - Liveness: `GET /api/v1/health/live`
  - Readiness (PostgreSQL connectivity): `GET /api/v1/health/ready`
- **Structured Logging:** `structlog` JSON logs with `X-Request-ID` correlation and PII/secret scrubbing (`app/core/logging.py`, verified by `test_logging_scrubber_redacts_secrets_and_pii`).
- **Actionable Alerts to Configure in Production:**
  - `/api/v1/health/ready` non-200 > 1 minute
  - `5xx` rate > 1% or `RATE_LIMIT_EXCEEDED` spikes
  - Razorpay webhook signature failures (`401`) or Brevo `retries_exhausted`
  - Turnstile `TURNSTILE_UNAVAILABLE` (`503`) spikes
- **Recommended Error Tracking:** Sentry (free tier) or Vercel/managed log drain (not yet wired with a live DSN).
