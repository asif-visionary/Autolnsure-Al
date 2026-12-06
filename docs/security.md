# Security Specification & Threat Model — AutoInsure AI

**Document Version:** 1.0.0  
**Compliance Baseline:** OWASP ASVS Level 2, OWASP Top 10 (API & LLM), India DPDP Act 2023, RBI Payment Security Guidelines  
**Last Updated:** 2026-11-30  

---

## 1. Security Architecture & Data Boundary Principles

AutoInsure AI enforces **strict separation** between customer-accessible records and internal operational/intelligence data:
- **Customer-Accessible Data:** Own `user_profiles`, `customers`, `vehicles`, `policies`, `quotes`, `claims` (projected fields only), `claim_events` (`is_customer_visible = true`), `documents`, `payment_orders`, `payments`, `receipts`, `refunds`, `notifications`, `support_tickets`, `grievances`, `assistance_requests`, `chat_conversations`, and `model_predictions` (`visibility = 'customer_advisory'` only).
- **Strictly Internal Staff-Only Data (Zero Customer Exposure):** `claims.fraud_review_flagged`, `claims.assigned_officer_id`, `claim_events.internal_payload_json`, `damage_assessments.internal_notes`, `model_predictions` (`fraud_anomaly`, `reserve_forecast`), `agent_runs` system prompts, and staff `audit_logs`.

---

## 2. Authentication Threat Model

| Threat | Attack Vector | Mitigation |
| :--- | :--- | :--- |
| **Credential Stuffing / Brute Force** | Automated login/password/OTP guessing | Supabase Auth rate limits + Redis sliding-window IP/account rate limiting + generic login error ("Invalid credentials") |
| **Account Pre-Hijacking via OAuth** | Attacker creates unverified email account, victim later signs in with Google using same email | Disable silent auto-merge; require `provider_email_verified = true` + explicit re-auth/linking confirmation before merging `account_providers` |
| **CSRF / OAuth State Fixation** | Forged OAuth callback redirect | PKCE (`S256`) + cryptographic `state` + strict redirect URI allowlist in Supabase & OAuth providers |
| **Privilege Escalation on Signup** | Attacker passes `role: "admin"` in registration JSON or JWT user_metadata | FastAPI ignores client `role`, forces `user_roles.role = 'customer'` on signup, and reads authorization solely from DB `user_roles` |
| **Stolen Refresh / Session Persistence** | Compromised device remains logged in after password reset or "Logout All" | `sessions_revoked_after` timestamp checked on every JWT (`iat < sessions_revoked_after` -> `401`) + short-lived access JWT (15–60 min) |
| **OTP Flooding / Cost Abuse** | Attacker spams `mobile-otp/send` to drain SMS credits or lock victim | Rate limit 3 OTPs / 10 min / user & IP + exponential cooldown + max 5 wrong guesses before OTP invalidation |

---

## 3. Authorization Model & RBAC Matrix

Authorization uses **RBAC (Role-Based Access Control) + ABAC Ownership (`customer_id`) + PostgreSQL RLS**.

| Resource / Action | `customer` (Own) | `customer` (Other) | `claims_officer` | `fraud_investigator` | `finance_manager` | `admin` |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| Profile / Vehicles / Policies (Read/Write Own) | R/W | DENY | R (assigned) | R (assigned) | R (billing) | R/Audit |
| Assign Staff Roles (`user_roles`) | DENY | DENY | DENY | DENY | DENY | R/W |
| Submit / Withdraw Own Claim | R/W | DENY | DENY | DENY | DENY | DENY |
| Approve / Reject Claim | DENY | DENY | R/W | Recommend | DENY | DENY |
| Fraud Scores & Investigator Notes | **DENY** | **DENY** | Limited Flag | **R/W** | DENY | Audit |
| Reserve Forecasts (Portfolio) | **DENY** | **DENY** | DENY | DENY | **R/W** | Audit |
| Initiate Payment / View Own Receipts | R/W | DENY | DENY | DENY | R/Reconcile | Audit |
| Issue Refunds / Settle Payouts | DENY | DENY | DENY | DENY | **R/W** | Audit |
| Customer Documents (Signed URL) | R/W (Own, Clean) | **DENY** | R (Claim docs) | R (Claim docs) | DENY | Audit |

---

## 4. JWT, Session, CSRF, XSS, Injection & IDOR Controls

1. **JWT Validation (Implemented in `backend/app/core/security.py`):** Verifies asymmetric JWKS signatures (`RS256` / `ES256` only via `PyJWKClient` against `SUPABASE_JWKS_URL`, blocking `HS256`/`none` algorithm confusion), `exp`, `nbf`, `iss`, `aud = authenticated`, UUID `sub`, `account_status == 'active'`, and `iat > sessions_revoked_after`. Never trusts `user_metadata` for `email_verified` or `role`. Enforces `aal2` automatically via `require_roles` whenever `customer_profiles.mfa_enrolled == True` (and strictly on `POST /admin/users/{user_id}/role`), preventing AAL1 API bypass.
2. **PostgreSQL RLS & Column Least Privilege (Implemented in Alembic `20261130_0001`):** `REVOKE ALL` from `PUBLIC, anon` on all 5 Phase 1 tables; `user_roles` allows `SELECT` only (`0` customer write grants); `customer_profiles` restricts `authenticated` to `SELECT` + column-restricted `UPDATE` only (`0` direct `INSERT` grants so `phone_verified_at`, `onboarding_completed_at`, `mfa_enrolled`, `account_status`, and `sessions_revoked_after` cannot be forged via PostgREST); `auth_audit_events` filters out `internal.%` events.
3. **Policy Reference Protection (`backend/app/modules/policy_links/crypto.py`):** Submitted policy numbers are normalized, HMAC-SHA256 hashed (`secure_policy_reference_hash`) for conflict/anti-enumeration checks, encrypted at rest with Fernet (`encrypted_policy_reference`), and displayed only masked (`****001`). Challenge submissions enforce `expires_at` (`410`) and max 5 attempts (`429`).
2. **CSRF Prevention:** API relies on `Authorization: Bearer` headers (not auto-sent cookies) for SPA calls + strict `CORS` allowlist (explicit production origin, never `*` with credentials). If cookies are ever used for refresh tokens, enforce `HttpOnly; Secure; SameSite=Lax` + CSRF double-submit token.
3. **XSS & Injection Prevention:**
   - Strict Content-Security-Policy (`default-src 'self'`, disallow inline scripts, restrict `connect-src` to API, Supabase, Razorpay).
   - Zero `dangerouslySetInnerHTML`; Markdown in InsureMate sanitized.
   - 100% parameterized SQLAlchemy queries; zero string-concatenated SQL.
4. **IDOR Prevention:**
   - Non-guessable UUID primary keys across all resources.
   - Every repository query for customer routes requires `customer_id = current_customer.id` AND sets `app.current_customer_id` for PostgreSQL RLS.
   - Return `404 Not Found` (not `403`) on missing or cross-tenant resource IDs so attackers cannot enumerate valid UUIDs.

---

## 5. File Upload & Malware Scanning Security

1. **Allowlist & Bounds:** Only `.pdf`, `.jpg`, `.jpeg`, `.png`, `.webp` (≤ 10 MB; PDF ≤ 25 pages) and `.mp4` (≤ 50 MB, `damage_video` only).
2. **Magic-Byte Verification:** On upload completion, inspect actual file header magic bytes (`%PDF-`, `FF D8 FF`, `89 50 4E 47`, `RIFF....WEBP`, `ftyp`)—reject mismatched extensions (`shell.exe` renamed to `.pdf`).
3. **PDF Safety:** Reject password-encrypted PDFs, malformed structures, and PDFs containing embedded JavaScript (`/JS`, `/JavaScript`, `/Launch`, `/OpenAction` actions) or render sanitized flat images for preview.
4. **Malware Scanning Pipeline:** Files upload exclusively to `quarantine/{customer_id}/{document_id}`. ClamAV daemon scans via stream; infected files are marked `malware_quarantined`, blocked from download URLs, and purged/isolated. Clean files move to `verified/`.
5. **Private Storage & Download:** Object storage buckets block all public access. Downloads use `Content-Disposition: attachment` (or sandboxed viewer) via presigned URLs expiring in ≤ 180–300 seconds.

---

## 6. Payment & Webhook Security (Razorpay)

1. **Server-Computed Totals:** `payment_orders.amount_paise` is always derived from DB (`policies` / `quotes`), never from client requests.
2. **Dual Verification:** `POST /payments/verify` checks `HMAC-SHA256(order_id + "|" + payment_id, RAZORPAY_KEY_SECRET)` using constant-time `hmac.compare_digest` AND fetches payment state from Razorpay server API (`status == 'captured'`, `amount == expected`, `currency == 'INR'`).
3. **Webhook Verification:** `POST /webhooks/razorpay` computes `HMAC-SHA256(raw_request_bytes, RAZORPAY_WEBHOOK_SECRET)` against `X-Razorpay-Signature` header via `hmac.compare_digest`. Replay attacks blocked via unique `gateway_event_id` + optional timestamp tolerance checks.
4. **Environment Guard:** Startup health check verifies `RAZORPAY_KEY_ID` prefix (`rzp_test_` vs `rzp_live_`) matches `APP_ENV` so test credentials can never run in production.

---

## 7. AI Prompt Injection & Data Leakage Protections

1. **Input & Document Sanitization:** Customer messages and OCR-extracted document text are treated as **untrusted**. Never inject raw OCR text directly into LLM system instructions; wrap user/document context in explicit XML/fence delimiters (`<untrusted_user_query>...</untrusted_user_query>`).
2. **Injection Detection:** Heuristic/classifier screen blocks patterns attempting system prompt extraction, role override, cross-customer ID probing (`CLM-...` not owned by user), or tool abuse.
3. **Customer-Scoped Tool Binding:** Python tool router binds `customer_id` from verified JWT context; LLM cannot request arbitrary customer IDs or invoke mutating endpoints.
4. **Output Guardrail:** Before streaming/persisting final tokens, verify response does not contain unauthorized claim approval commitments or leaked PII patterns outside the customer's own session, and attach advisory disclaimers.

---

## 8. Encryption, Secrets, Privacy, Retention & Audit Logging

- **In Transit:** TLS 1.2/1.3 everywhere (HSTS enabled), TLS between API and managed Postgres/Redis.
- **At Rest:** AES-256 / cloud KMS encryption for PostgreSQL volumes, backups, and S3 buckets.
- **Secrets Management:** Environment secrets injected via cloud Secret Manager / KMS in staging & production (rotated quarterly or immediately upon suspected exposure); zero secrets in Git.
- **Data Minimization & DPDP Compliance:** Do not collect Aadhaar numbers unless legally mandated and specifically authorized; scrub Aadhaar/PAN patterns from OCR raw text (`raw_text_redacted`) and Sentry events. Maintain immutable `consent_records` per purpose.
- **Audit Logs:** Append-only `audit_logs` captures authentication events, role assignments, policy linkings, claim submissions/decisions, document download URL issuances, payment verifications, and deletion requests with `request_id` and `ip_hash`.

---

## 9. Rate Limiting, Incident Handling, Backup & Recovery

- **API Rate Limits (Redis Sliding Window):**
  - Auth/OTP endpoints: 3–10 req/10 min per IP & user
  - Standard authenticated reads: 120 req/min/user
  - Document upload-url: 20 req/10 min/user
  - InsureMate AI chat: 15 req/min & 100 req/day/user
  - Razorpay webhook: Allowlisted/high threshold with signature gate
- **Incident Handling:**
  1. Detection via Sentry/Grafana/security audit alert -> Triage severity (P1–P4).
  2. Containment: Rotate compromised secrets, set `sessions_revoked_after` for affected users, disable compromised OAuth/API adapter, or quarantine storage prefix.
  3. Notification: Comply with India CERT-In (6-hour reporting window for major cybersecurity incidents) and DPDP Board/user breach notifications as applicable.
- **Backup & Recovery:** Automated daily encrypted PostgreSQL snapshots + continuous WAL archiving (`PITR`), S3 versioning on `verified/` and `receipts/`, and quarterly backup restoration drills in an isolated staging environment (`RPO <= 15 min`, `RTO <= 4 hours` target).

---

## 10. Phase 2 Customer Dashboard, Profile Ownership & Avatar Storage Controls

1. **Mass-Assignment & Verification Lock:** `PATCH /api/v1/customer/profile` uses Pydantic `ConfigDict(extra="forbid")` to reject `role`, `account_status`, `email`, `phone_verified`, `phone_verified_at`, and `avatar_path` with `422`, and supports optimistic concurrency locking (`expected_updated_at` -> `409 PROFILE_CONFLICT`). Email/phone modifications are strictly confined to verified Supabase Auth/OTP workflows.
2. **Database & Column Isolation:** Migration `20261130_0002` enables RLS (`customer_id = auth.uid()`) across `vehicles`, `policies`, `claims`, `customer_activity_events`, `notifications`, and `avatar_upload_sessions`. PostgreSQL `GRANT SELECT (...) ON claims TO authenticated` explicitly omits `fraud_review_flagged` and `internal_status`. Security logs (`auth_audit_events`) remain isolated from `customer_activity_events`.
3. **Private Avatar Verification & Storage Isolation:**
   - Upload keys are server-generated as `{user_id}/{uuid}.{ext}` inside private bucket `customer-avatars` (Supabase `storage.objects` RLS enforces `(storage.foldername(name))[1] = auth.uid()::text`).
   - Browser uploads are validated server-side in `AvatarService.complete_upload` for byte bounds (`<= 2 MB`), magic bytes (`JPEG`/`PNG`/`WebP` only — SVG/HTML/executables rejected `415`), fixed module-level Pillow decompression pixel cap + dimension bounds (`64–4096px`), EXIF/metadata stripping, and atomic single-use `UPDATE ... WHERE status='upload_pending'` claim (`409` on replay/concurrent calls). Expired pending sessions trigger orphaned storage object cleanup.
   - Internal bucket/object paths are omitted from customer DTOs; avatar retrieval uses short-lived signed URLs (`≤ 300s`, `Cache-Control: private, no-store`). Replacing or removing an avatar commits DB state first and cleans old storage objects without breaking user recovery if cleanup fails.
4. **Session Timeout & Expiry Enforcement:** `apiRequest` enforces a default `15_000ms` `AbortController` timeout (`408 TIMEOUT_ERROR`) and clears local Supabase/React Query caches via registered `401` unauthorized handler upon mid-session token expiry or revocation.
5. **Notification & Activity Ownership:** `PATCH /api/v1/customer/notifications/{id}/read` filters `customer_id == principal.user_id` and `channel == 'in_app'` (returning `404` for unauthorized IDs). Cursor pagination rejects tampered cursors (`400`) and restricts events to `CUSTOMER_VISIBLE_ACTIVITY_TYPES`.

---

## 11. Phase 3 Vehicle Vault, Policy Provenance & Provider Adapter Controls

1. **Encrypted Sensitive Vehicle Identifiers:** Full VIN, chassis, and engine numbers are AES-encrypted (`encrypt_policy_reference`) and lookup-hashed (`compute_policy_ref_hmac`), omitted from customer API responses (`vin_masked`, `has_chassis_ref`, `has_engine_ref`), and omitted from PostgreSQL `GRANT SELECT (...) ON vehicles TO authenticated` in migration `20261130_0003`.
2. **Quarantine Document Vault (`customer-documents`):** Uploaded RC/ID files enter private `quarantine/` prefixes via short-lived upload URLs (`≤ 300s`), require exact non-empty `Content-Type` headers on upload, pass magic-byte signature validation (`JPEG`/`PNG`/`WebP`/`PDF`, rejecting SVG, executables, spoofed MIME types, decompression-bomb images `> 25M px`, and full-buffer `/Encrypt` PDFs `422`/`415`), store SHA-256 checksums, sanitize `Content-Disposition` filenames, and remain inaccessible via public URLs (served solely through short-lived `≤ 300s` HMAC/signed downloads). Compliance-locked documents return `409 DOCUMENT_RETENTION_LOCKED` on deletion attempts.
3. **Immutable Verified Vehicle Identity & Archival Protection:** Active duplicate chassis hashes reject cross-customer collision (`409 VEHICLE_CHASSIS_CONFLICT` anti-enumeration), commercial vehicles cannot wipe VIN/chassis on `PATCH` (`422 COMMERCIAL_IDENTIFIER_REQUIRED`), verified vehicle attributes (`registration_number`, `make`, `model`, `manufacturing_year`) reject customer `PATCH` edits (`409 VERIFIED_FIELD_LOCKED`) and reject verification-request downgrades (`409 VEHICLE_ALREADY_VERIFIED`), and `DELETE /customer/vehicles/{id}` blocks archival (`409 VEHICLE_RETENTION_LOCKED`) across both direct and `PolicyVehicleAssociation`-linked active policies or claims.
4. **Honest Provenance & Non-Fabrication Guardrails:** Uploaded RC PDFs never auto-promote a vehicle or policy to `verified`. Financial/contract-override endorsement types and expired-policy endorsements are rejected (`422`/`409`), workflow mutations are rate-limited, cancellations never set `policies.status = 'cancelled'` or invent refund estimates, `demonstration_sandbox` quotes are blocked from binding proposals (`409 SANDBOX_QUOTE_NOT_PURCHASABLE`), and unconfigured insurer adapters return `503 QUOTE_PROVIDER_UNAVAILABLE` / `503 PURCHASE_PARTNER_UNAVAILABLE`. Startup configuration (`core/config.py`) forbids `sandbox_fixture` and `local_dev` storage in `production`/`staging`.

---

## 12. Phase 4 Claim Lifecycle, Evidence Vault & Investigation Isolation Controls

1. **DTO & Column Projection Wall:** Customer claim endpoints serialize strictly `CustomerClaimSummaryResponse` / `CustomerClaimDetailResponse` (omitting `internal_status` and `fraud_review_flagged`), `claim_events` queries enforce `is_customer_visible=true`, and PostgreSQL migration `20261130_0005` re-affirms `GRANT SELECT (...) ON claims TO authenticated` excluding `internal_status` and `fraud_review_flagged` alongside RLS across all 9 new claim sub-tables.
2. **Vehicle-Policy Ownership & Draft Integrity:** Draft creation and updates verify `customer_id == principal.user_id` across vehicle and policy, enforce active association (`Policy.vehicle_id` or `PolicyVehicleAssociation`), check `expected_version` optimistic concurrency (`409 CLAIM_DRAFT_CONFLICT`), enforce `Idempotency-Key` uniqueness (`uq_claims_customer_idempotency`), and lock uploaded evidence (`retention_locked=true`) upon submission.
3. **Consent-Gated Location & Immutable Submissions:** Device GPS coordinates (`latitude`/`longitude`) are persisted only when `location_consent_granted=true`. Submitted claims cannot be edited or deleted directly; post-submission changes require auditable `ClaimCorrectionRequest` records blocking protected workflow fields (`422`), and withdrawals are blocked post-approval (`409 CLAIM_WITHDRAWAL_BLOCKED`).
4. **Partner Webhook Isolation:** `/api/v1/webhooks/insurance/claims/{provider}` rejects unconfigured deployments (`404 PROVIDER_WEBHOOK_UNAVAILABLE`), verifies HMAC-SHA256 over raw bytes, and deduplicates via `ClaimProviderEvent(provider_code, provider_event_id)`.
5. **Local Dev Evidence Upload Proxy (Presigned URL Pattern — `local_dev` mode only):** `PUT /api/v1/customer/claims/documents/storage-upload/{doc_id}` has no JWT `require_roles()` dependency by design — it mirrors the production Supabase storage presigned URL pattern where the authorization is embedded in the URL itself via HMAC-SHA256 (`sig` query param over `doc_id:customer_id:object_key:max_bytes:exp`). This endpoint: (a) only exists when `document_storage_backend=local_dev` (startup guard rejects this in `production` and `staging`), (b) validates the HMAC signature and timestamp before accepting bytes, (c) validates MIME type, file size, and writes only to quarantine, and (d) magic-byte validation and promotion to verified storage occurs separately in the authenticated `POST /complete` step. The residual risk (intercepted presigned URL within the 300s TTL window) is accepted as equivalent to production Supabase object storage security posture.

---

## 13. Phase 5 Document Intelligence & ML Prediction Security Controls

1. **Quarantine & Malware Gate:** Uploaded documents pass magic-byte verification, `/Encrypt` PDF rejection, pixel-dimension bounds, and optional ClamAV `INSTREAM` scanning before promotion to `verified/`. Infected files are quarantined (`403 DOCUMENT_QUARANTINED` on download/preview).
2. **OCR PII Redaction & Log Protection:** `redact_sensitive_ocr_text()` scrubs Aadhaar, PAN, and email patterns before persistence; raw OCR text is never emitted in application logs.
3. **Strict Advisory ML Boundary:** `claim_model_versions` has `REVOKE ALL` from `authenticated`. Customer prediction endpoints enforce `customer_id == principal.user_id` (`404` on IDOR), exclude PII from model features, and never auto-approve, auto-reject, or fabricate fallback estimates.
4. **Internal Worker & ML Admin Protection:** `/internal/document-jobs/*` and `/internal/claim-models/*` require `X-Internal-Service-Token` verified via `hmac.compare_digest` (startup fails in `production` if default token is unchanged).
5. **Phase 5 Red-Team Audit Hardening (`docs/phase-5-audit.md`):**
   - **Fail-Closed ClamAV Gate (`P5-AUD-02`):** When `CLAMAV_ENABLED=true`, unreachable/errored ClamAV scans mark `malware_scan_status='scan_error'` and `processing_status='failed'` without promoting unscanned files to `verified/`.
   - **Idempotent Upload Completion (`P5-AUD-01`):** `complete_upload()` catches `IntegrityError` on concurrent completion requests and returns `409 UPLOAD_ALREADY_COMPLETED`.
   - **Bounded Job Retries (`P5-AUD-03`, `P5-AUD-07`):** `process_document_job()` enforces `maximum_attempts` so transient failures transition cleanly to terminal `failed` state rather than looping indefinitely.
   - **ML Artifact Path Containment (`P5-AUD-04`):** `find_latest_bundle_path()` validates resolved artifact paths against the configured artifact directory to block path-traversal `joblib.load()` execution.
   - **Model Registry Conflict Handling (`P5-AUD-08`):** Duplicate `(model_name, version)` registrations return `409 MODEL_VERSION_CONFLICT`.

---

## 14. Phase 6 Payment Gateway & Financial Integrity Security Controls

1. **Zero Client-Supplied Amounts:** `CreatePaymentOrderRequest` accepts only resource identifiers (`policy_id`, `premium_obligation_id`, `renewal_request_id`). `amount_paise` is computed strictly server-side from verified `Policy` or unexpired `InsuranceQuote` records using `BigInteger` paise.
2. **Server-Side Secret Isolation & Production Guards:** `razorpay_test_key_secret`, `razorpay_live_key_secret`, and `razorpay_webhook_secret` never leave the backend (only public `checkout_key_id` is exposed). `config.py` blocks `razorpay_test` in `production` and rejects `rzp_test_` keys in `razorpay_live` mode.
3. **Checkout & Webhook HMAC-SHA256 Verification:**
   - Checkout verification computes `HMAC_SHA256(key_secret, f"{order_id}|{payment_id}")` using `hmac.compare_digest` and cross-checks `fetch_payment` from Razorpay API.
   - Webhook verification computes `HMAC_SHA256(webhook_secret, raw_body)` over raw HTTP bytes before JSON parsing and deduplicates via `uq_payment_webhook_gateway_event`.
4. **Guarded State Machines & Idempotency:** Terminal and captured states (`payment_captured`, `paid`, `completed`) cannot be downgraded by late/out-of-order `payment.failed` webhooks. Order creation and refund requests enforce `Idempotency-Key` uniqueness.
5. **Staff-Authorized Refunds & Internal Token Protection:** Customer refund requests enter `requested` state and enforce `requested_amount_paise <= refundable_balance_paise`. Actual gateway refund execution (`/internal/refunds/{id}/approve`) and reconciliation (`/internal/payments/reconcile`) require `X-Internal-Service-Token` verified via `hmac.compare_digest`.
6. **PostgreSQL RLS & Webhook Table Isolation:** Migration `20261130_0008_phase6_payments.py` enables RLS with `customer_id = auth.uid()` `SELECT` policies on all 7 customer payment tables (`premium_obligations`, `payment_orders`, `payment_attempts`, `payments`, `refunds`, `payment_receipts`, `payment_audit_events`) and executes `REVOKE ALL ON payment_webhook_events FROM PUBLIC, anon, authenticated;`.
7. **Phase 6 Red-Team Audit Hardening (`P6-AUD-01`..`P6-AUD-13`):**
   - **Row-Level Locking for Refunds (`P6-AUD-01`, `P6-AUD-06`):** `create_refund_request` and `approve_and_execute_refund` acquire `SELECT ... FOR UPDATE` on `Payment` (and `Refund`) rows before checking cumulative refund limits and invoking Razorpay's refund API.
   - **Order TTL Enforcement (`P6-AUD-03`):** `POST /customer/payments/verify` rejects expired orders (`expires_at < now_utc`) with `409 PAYMENT_ORDER_EXPIRED`.
   - **Webhook Recovery, Rate Limiting & Tamper Audit (`P6-AUD-02`, `P6-AUD-05`, `P6-AUD-13`):** `/webhooks/razorpay` enforces IP rate limiting (`300 req / 60s`), retries previously `failed` inbox events on Razorpay redelivery, and writes `webhook_amount_mismatch` audit events if gateway amount/currency diverges from the local order.

---

## Phase 7 Services, Location Privacy & Support Security Controls

1. **Location Privacy & Optional GPS:** Browser geolocation is strictly optional; manual city/PIN/address entry is always supported. Roadside request coordinates are rounded to 3 decimal places (`~110m` precision) and contact phone numbers are masked (`contact_phone_masked`).
2. **Garage & Cashless Network Integrity:** `garages`, `garage_services`, and `insurer_garage_networks` are read-only to `authenticated`. Cashless status is surfaced only when `network_status == 'cashless_verified'` within `[effective_from, effective_to]`.
3. **Internal Notes & Attachment Isolation:** `repair_events.customer_visible = true` and `support_ticket_messages.visibility = 'customer_visible'` are enforced in repository queries and PostgreSQL RLS. Infected/quarantined `documents` are rejected (`403 DOCUMENT_QUARANTINED`) when linking attachments to support tickets.
4. **Provider & Staff Boundary:** Customers cannot mutate repair statuses, approvals, surveyor assignments, or roadside dispatch states. Provider webhooks require `HMAC-SHA256` (`X-Provider-Signature`) + IP rate limiting (`300/60s`).
5. **Phase 7 Audit Hardening (`P7-AUD-01`..`P7-AUD-08`):** Enforced cross-repair estimate ownership on approvals, `upload_status == 'uploaded'` + `deleted_at IS NULL` + `message_id` ownership on support attachments, `deleted_at IS NULL` on roadside vehicles, `ZoneInfo` timezone validation, `60/min` per-customer rate limiting on `/customer/garages/nearby`, and `503 PROVIDER_WEBHOOK_UNAVAILABLE` on unconfigured provider webhooks.

---

## Phase 8 InsureMate AI Security Controls
1. **Strict Customer Identity Binding:** `execute_allowed_tool` uses `principal.user_id` exclusively; `extra="forbid"` rejects any model-supplied `customer_id`.
2. **Prohibited Data Isolation:** Fraud flags, `internal_status`, `investigator_notes`, and `reserve_forecast` are excluded from tool DTOs and stripped by `redact_prohibited_output`.
3. **Prompt Injection & Citation Integrity:** `contains_prompt_injection()` blocks override/SQL/system-prompt probes deterministically; `validate_structured_output()` removes any `source_id` not present in the current turn's retrieved set.


---

## Phase 9 Security Controls
- All Phase 9 customer endpoints enforce `require_roles("customer")` and `customer_id == principal.user_id` ownership checks (`404` on mismatch), backed by PostgreSQL RLS in migration `20261130_0011`.
- `grievance_messages` enforces `visibility = 'customer_visible'` in both ORM queries and PostgreSQL RLS.
- `POST /api/v1/webhooks/notifications/{provider_name}` enforces HMAC-SHA256 signature verification over raw request bytes.
- Account deletion preserves statutory financial and claim audit history and blocks immediate deletion when active dependencies exist.


---

## India PIN Code Lookup Security
- Upstream base URL is server-configured (`PINCODE_API_BASE_URL`), preventing SSRF / arbitrary user-supplied hosts.
- Strict `^\d{6}$` validation + IP sliding-window rate limiting (`60 req / 60s`).
- Upstream exceptions and raw URLs are never leaked to clients.

---

## Development Demo Account Controls
- `scripts/seed_demo_accounts.py` requires `ENABLE_DEMO_ACCOUNTS=true` AND `APP_ENV` in `{"development", "local", "test"}`; `production` and `staging` are unconditionally blocked.
- Existing accounts are preserved without silent password resets unless `--repair-passwords` is explicitly passed.
- `default_credentials.txt` is excluded in `.gitignore`, never exposed in `frontend/public/` or production images, and never printed to stdout/logs.
- `Authorised Reviewer` uses the existing `claims_officer` role with elevated `claims_authority_limit_paise` (`50,000,000` paise) rather than inventing duplicate RBAC roles; `admin` and `super_admin` remain strictly separated.
