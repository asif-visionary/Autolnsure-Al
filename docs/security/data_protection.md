# Data Protection & Privacy — AutoInsure AI

- **Data Classification:** Public (product catalog, PIN lookup), Internal (SLA rules, AI configs, audit logs), Confidential (claims, policies, staff profiles), Highly Sensitive (medical records, identity docs, encrypted VIN/chassis/engine refs, bank/beneficiary details).
- **Field & DTO Isolation:** Customer DTOs omit `fraud_review_flagged`, `internal_status`, `investigator_notes`, `internal_payload_json`, and `reserve_forecast`. Sensitive vehicle identifiers are encrypted at rest and masked in responses (`vin_masked`).
- **OCR & Log Scrubbing:** `redact_sensitive_ocr_text()` scrubs Aadhaar, PAN, and email patterns before persistence. `scrub_sensitive_fields()` in `backend/app/core/logging.py` recursively redacts PII and secret keys (`password`, `token`, `secret`, `webhook_secret`, `api_key`, `signed_url`, `aadhaar`, `pan`, `account_number`, `ifsc`) from structured JSON logs.
