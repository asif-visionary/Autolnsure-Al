# AI, OCR & Background Worker Security — AutoInsure AI

- **Customer-Scoped Tool Binding:** InsureMate AI tools bind `customer_id` strictly from `principal.user_id` (`extra="forbid"` rejects model-supplied `customer_id`).
- **Prompt Injection & Output Guardrails (`backend/app/modules/assistant/safety.py`):** Untrusted user queries and OCR snippets are sanitized, screened by `contains_prompt_injection()`, validated against retrieved `allowed_sources`, and scrubbed by `redact_prohibited_output()` so internal fraud/reserve fields and secrets are never surfaced.
- **Advisory Boundary:** ML predictions and AI copilots are strictly advisory and cannot approve/reject claims or execute financial settlements.
- **OCR & Internal Workers:** `/internal/document-jobs/{job_id}/execute` and `/internal/claim-models/*` require `X-Internal-Service-Token` verified via `hmac.compare_digest`.
