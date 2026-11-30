# REST API Specification & State Machines — AutoInsure AI

**Document Version:** 1.0.0  
**Base Path:** `/api/v1`  
**Transport:** HTTPS (`application/json`), `multipart/form-data` disallowed for large binaries (presigned S3 PUT used instead)  
**Last Updated:** 2026-11-30  

---

## 1. Global API Conventions

### 1.1 Standard Headers
- `Authorization: Bearer <supabase_access_jwt>` (Required on all protected endpoints)
- `Idempotency-Key: <uuid-v4>` (Mandatory on `POST /claims`, `POST /claims/{id}/submit`, `POST /payment-orders`, `POST /payments/verify`, `POST /support/tickets`, `POST /grievances`, `POST /assistance-requests`)
- `Accept-Language: en | ta` (Optional hint; falls back to `customers.preferred_language`)
- `X-Request-ID` (Returned in all responses for tracing)
- **Response Cache Policy:** All authenticated customer `/api/v1/*` responses MUST return `Cache-Control: no-store, private` to prevent shared-device browser cache leakage after logout.

### 1.2 Standard Error Response Structure
```json
{
  "error": {
    "code": "POLICY_NOT_ACTIVE_AT_ACCIDENT",
    "message": "Selected policy was not active on the reported accident date.",
    "details": [
      { "field": "accident_at", "issue": "Outside policy effective window" }
    ],
    "request_id": "req_01JDR8X9K2..."
  }
}
```
Common Status Codes: `200 OK`, `201 Created`, `202 Accepted`, `204 No Content`, `400 Bad Request`, `401 Unauthorized`, `403 Forbidden`, `404 Not Found` (also returned on cross-tenant IDs to avoid resource existence leakage where appropriate), `409 Conflict`, `422 Unprocessable Entity`, `429 Too Many Requests`, `502 Bad Gateway`, `503 Service Unavailable`.

### 1.3 Pagination & Filtering Standard
- Query params: `?page=1&page_size=20&sort=-created_at` (`page_size` max `100`).
- Envelope: `{ "items": [...], "pagination": { "page": 1, "page_size": 20, "total_items": 42, "total_pages": 3 } }`.

### 1.4 Customer Data Isolation Rule
Every customer endpoint derives `customer_id` strictly from the verified JWT's `sub -> user_profiles -> customers` lookup. Customer query/body parameters may **never** override `customer_id` or `role`. Internal fields (`fraud_review_flagged`, `fraud_score`, `investigator_notes`, `reserve_forecast`) are stripped at the Pydantic response schema layer.

---

## 2. Authoritative State Machines

### 2.1 Claim State Machine (`internal_status` & `customer_status` Projection)

```mermaid
stateDiagram-v2
    [*] --> draft
    draft --> submitted : customer submits
    draft --> withdrawn : customer discards draft

    submitted --> documents_pending : missing required docs
    submitted --> under_verification : docs complete
    submitted --> withdrawn : customer withdraws early

    documents_pending --> under_verification : customer uploads docs
    documents_pending --> withdrawn : customer withdraws

    under_verification --> ai_assessed : advisory ML completes
    under_verification --> additional_info_requested : officer asks info
    under_verification --> fraud_review_pending : anomaly flagged (internal)

    ai_assessed --> assigned_to_officer : auto-route
    assigned_to_officer --> surveyor_assigned : officer assigns SLA
    assigned_to_officer --> additional_info_requested : officer asks info
    assigned_to_officer --> fraud_review_pending : officer escalates (internal)
    assigned_to_officer --> approved : fast-track approve
    assigned_to_officer --> rejected : reject with reason

    surveyor_assigned --> inspection_completed : report submitted
    inspection_completed --> additional_info_requested
    inspection_completed --> fraud_review_pending
    inspection_completed --> approved
    inspection_completed --> partially_approved
    inspection_completed --> rejected

    additional_info_requested --> under_verification : customer responds
    additional_info_requested --> withdrawn : customer withdraws
    additional_info_requested --> closed : SLA timeout (admin/officer)

    fraud_review_pending --> assigned_to_officer : cleared by investigator
    fraud_review_pending --> rejected : confirmed invalid/fraud (by officer)

    approved --> settlement_initiated : finance queues payout
    partially_approved --> settlement_initiated : finance queues payout
    settlement_initiated --> settled : payout confirmed
    settled --> closed
    rejected --> closed
    withdrawn --> closed
```

**Customer Projection Mapping:**
- `draft` -> `draft`
- `submitted` -> `submitted`
- `documents_pending` -> `documents_required`
- `under_verification`, `ai_assessed`, `assigned_to_officer`, `fraud_review_pending` -> `under_review` *(Hides fraud review completely)*
- `surveyor_assigned` -> `surveyor_assigned`
- `inspection_completed` -> `inspection_in_progress`
- `additional_info_requested` -> `additional_info_requested`
- `approved` / `partially_approved` / `rejected` / `withdrawn` / `closed` / `settled` -> same name
- `settlement_initiated` -> `settlement_in_progress`

**Explicitly Invalid Transitions (Rejected `409 Conflict`):**
- Customer attempting `draft -> approved`, `submitted -> settled`, or `approved -> withdrawn`.
- Reopening `closed` or `settled` or `withdrawn` claims via customer endpoints.
- Any AI service attempting to transition into `approved`, `partially_approved`, `rejected`, or `settled`.

### 2.2 Payment Order State Machine
- Valid: `created -> attempted -> pending_confirmation -> paid`, `created -> expired`, `attempted -> failed`, `pending_confirmation -> failed`, `pending_confirmation -> reconciliation_mismatch`, `paid -> partially_refunded -> refunded`.
- Invalid: `paid -> created`, `paid -> failed`, `expired -> paid` (unless reconciliation discovers late capture on gateway -> transitions `expired -> reconciliation_mismatch` for finance resolution or controlled capture fulfillment).

---

## 3. Endpoint Contracts by Module

### 3.1 M01: Authentication, Sessions, Onboarding & Security (Implemented in Phase 1)

| Method & Path | Purpose | Auth / Role | Rate Limit | Audit |
| :--- | :--- | :--- | :--- | :--- |
| `POST /api/v1/auth/session-sync` | Verify JWT, provision `customer_profiles` + `user_roles(role='customer')` idempotently, reject missing OAuth email | Valid JWT (`RS256`/`ES256`) | 30/min/IP | `auth.session_synced` |
| `GET /api/v1/auth/me` | Retrieve full authenticated customer context (identity, role, AAL, onboarding status) | JWT (active profile) | 60/min | — |
| `GET /api/v1/auth/status` | Lightweight verification & AAL status check | JWT (active profile) | 60/min | — |
| `POST /api/v1/auth/events` | Record safe client-observed auth milestones (`mfa_enrolled`, `phone_verified`, etc.) | JWT (active profile) | 20/min/user | `auth.<event_type>` |
| `GET /api/v1/auth/security/activity` | Paginated application-recorded `auth_audit_events` (`internal.*` excluded) | JWT (active profile) | 30/min | — |
| `POST /api/v1/auth/logout-all` | Set `sessions_revoked_after = NOW()` immediately revoking prior JWTs | JWT (active profile) | 5/min/user | `auth.logout_all` |
| `POST /api/v1/admin/users/{user_id}/role` | Staff/admin role assignment foundation | JWT (`admin` only) | — | `internal.role_assigned` |

> **Note on Supabase-Owned Operations:** Email/password signup & login, PKCE OAuth (`google`, `github`, optional `azure`), email verification resend, password reset emails, phone OTP (`updateUser` + `verifyOtp(type='phone_change')`), TOTP MFA (`enroll`/`challenge`/`verify`/`unenroll`), and identity linking use the official `@supabase/supabase-js` v2 SDK directly without unnecessary FastAPI proxy endpoints.

### 3.2 Phase 1 Customer Profile, Onboarding, Policy Linking & Security Endpoints

| Method & Path | Purpose | Auth / Role |
| :--- | :--- | :--- |
| `GET /api/v1/customer/profile` | Retrieve customer profile | JWT (`customer`) |
| `PATCH /api/v1/customer/profile` | Update allowed profile fields (`extra="forbid"` rejects `role`, `account_status`, etc.) | JWT (`customer`) |
| `GET /api/v1/customer/onboarding/status` | Retrieve onboarding step, missing fields, and verification state | JWT (`customer`) |
| `PUT /api/v1/customer/onboarding/step` | Validate and persist onboarding steps 1–4 idempotently | JWT (`customer`) |
| `POST /api/v1/customer/onboarding/complete` | Validate all required steps + mandatory consents, mark `onboarding_completed_at` | JWT (`customer`) |
| `POST /api/v1/customer/consents` | Append individual DPDP consent preference (`consent_records`) | JWT (`customer`) |
| `GET /api/v1/customer/security/settings` | Return verification, AAL, session revocation, and consent settings | JWT (`customer`) |
| `GET /api/v1/customer/security/activity` | Return customer-safe `auth_audit_events` | JWT (`customer`) |
| `POST /api/v1/customer/policy-links` | Create existing policy link request via `PolicyVerificationProvider` | JWT (`customer` + verified email) |
| `GET /api/v1/customer/policy-links` | List customer's policy link requests (masked policy numbers) | JWT (`customer` + verified email) |
| `GET /api/v1/customer/policy-links/{request_id}` | Get specific policy link request (`404` on cross-tenant IDs) | JWT (`customer` + verified email) |
| `POST /api/v1/customer/policy-links/{request_id}/verification` | Submit ownership verification challenge | JWT (`customer` + verified email) |

**`POST /api/v1/auth/session-sync` Response (`200 OK`):**
```json
{
  "user_id": "uuid",
  "customer_id": "uuid",
  "email": "karthik@example.com",
  "email_verified": true,
  "role": "customer",
  "onboarding_status": "pending",
  "mfa_enabled": false,
  "preferred_language": "en"
}
```
*Validation:* Rejects any client-supplied `role` field with `403` if injected, or ignores non-schema extra fields (`extra="forbid"`).

---

### 3.2 M02: Customer Dashboard

- **`GET /api/v1/dashboard/summary`**
  - **Auth/Role:** JWT (`customer`), ownership automatic via `customer_id`.
  - **Rate Limit:** 60/min/user.
  - **Response (`200 OK`):** Aggregated counts & lists from DB: `profile_completion_pct`, `active_policies_count`, `vehicles_count`, `claims_summary` (`total`, `in_progress`, `action_required`), `upcoming_renewals[]` (next 60 days), `recent_payments[]` (limit 5), `unread_notifications_count`, `recent_notifications[]` (limit 5), `recent_activity[]` (limit 5 from `audit_logs` customer-safe actions).

---

### 3.3 M03: Customer Profile & Onboarding

- **`GET /api/v1/customers/me`** (`200 OK`): Returns `customers` + `user_profiles` + connected `account_providers`.
- **`PATCH /api/v1/customers/me`** (`200 OK` / `422`):
  - Request: `{ full_name, date_of_birth, address_line1, address_line2, city, state, postal_code, preferred_language, avatar_document_id? }` (`en|ta`).
  - Validation: `postal_code` 6 digits for India; `date_of_birth` age >= 18; `email`/`phone` edits require separate verification endpoints; `avatar_document_id` must belong to customer and have `processing_status = 'verified'`.
  - Audit: `customer.profile_updated`.
- **`POST /api/v1/customers/me/complete-onboarding`** (`200 OK` / `422`): Validates mandatory fields (`full_name`, `phone_verified = true`, `city`, `state`, `postal_code`), sets `onboarding_status = 'completed'`.

---

### 3.4 M04: Vehicle Management

- **`GET /api/v1/vehicles`** (`200 OK`): Paginated list of active (`deleted_at IS NULL`) customer vehicles.
- **`POST /api/v1/vehicles`** (`201 Created` / `409 Conflict` / `422`):
  - Request: `{ registration_number, make, model, variant?, manufacturing_year, fuel_type, vehicle_category, usage_type, vin_chassis_last5?, engine_last5?, estimated_value_paise?, odometer_km? }`.
  - Validation: Normalizes `registration_number` (`re.sub(r'[^A-Z0-9]', '', reg.upper())`), validates Indian RC regex `^[A-Z]{2}[0-9]{1,2}[A-Z]{0,3}[0-9]{4}$` (with controlled flag for BH-series `^[0-9]{2}BH[0-9]{4}[A-Z]{1,2}$`).
  - Conflict (`409`): If active vehicle with same normalized registration exists (generic message: `"This registration number is already registered on AutoInsure AI."` — no owner leak).
  - Audit: `vehicle.created`.
- **`GET /api/v1/vehicles/{vehicle_id}`** (`200 OK` / `404`): Includes linked policies & claim summaries (ownership `vehicle.customer_id == current_customer.id`).
- **`PATCH /api/v1/vehicles/{vehicle_id}`** (`200 OK` / `409`): Restricts editing `registration_number` or `vehicle_category` if vehicle has an active open claim (`409 VEHICLE_LOCKED_BY_OPEN_CLAIM`). Audit: `vehicle.updated`.
- **`DELETE /api/v1/vehicles/{vehicle_id}`** (`204 No Content` / `409`): Soft-deletes ONLY if zero claims and zero active policies exist. Otherwise `409 VEHICLE_HAS_HISTORY`. Audit: `vehicle.deleted`.

---

### 3.5 M05: Policies & Quotes

- **`GET /api/v1/policies`** (`200 OK`): Filterable by `status`, `vehicle_id`, `source_type`. Returns `source_type` badge on every item.
- **`GET /api/v1/policies/{policy_id}`** (`200 OK` / `404`): Ownership check; returns coverages (`policy_coverages`), exclusions, deductibles, add-ons, and attached policy documents.
- **`GET /api/v1/policies/link-requests`** (`200 OK`): Lists customer's policy linking verification requests & statuses.
- **`POST /api/v1/policies/link-requests`** (`201 Created` / `409` / `422`):
  - Request: `{ insurer_name, policy_number, vehicle_id, supporting_document_id?, dob_for_verification? }`.
  - Ownership & Verification: Checks if `policy_number` is already linked to another customer (`409` generic error). Queries partner adapter if enabled, else creates `pending_verification` request.
  - Audit: `policy.link_requested`.
- **`GET /api/v1/policies/{policy_id}/documents/{doc_id}/download-url`** (`200 OK`): Short-lived signed URL (TTL ≤ 300s). Audit: `document.download_url_issued`.
- **`POST /api/v1/policies/{policy_id}/endorsement-requests`** (`201 Created`): Submits change request (address, nominee, correction) as a tracked request/ticket.
- **`POST /api/v1/policies/{policy_id}/cancellation-requests`** (`201 Created`): Submits cancellation request (subject to staff/insurer verification; warns if active claim exists).
- **`POST /api/v1/quotes`** (`201 Created` / `503`):
  - Request: `{ vehicle_id, policy_type, idv_preference_paise?, addons: [] }`.
  - Behavior: Calls configured insurer quote adapter. If no authorized partner adapter is configured, returns `503 INSURER_QUOTING_UNAVAILABLE` with clear message (never fabricates live binding prices). In non-prod/demo mode, returns quotes explicitly tagged `source_type: "demonstration_sandbox"`.
- **`GET /api/v1/quotes/{quote_id}`** (`200 OK`): Ownership check + `valid_until` expiry check.

---

### 3.6 M06: Claim Submission & Tracking

- **`GET /api/v1/claims`** (`200 OK`): Filter by `customer_status`, `vehicle_id`, `policy_id`. Returns `CustomerClaimSummary` (never internal fields).
- **`POST /api/v1/claims`** (`201 Created` / `403` / `409` / `422`):
  - **Requires:** Verified email (`email_verified = true`), `phone_verified = true`, `Idempotency-Key`.
  - **Request:** `{ policy_id, vehicle_id, accident_at, accident_location, accident_lat?, accident_lng?, accident_type, vehicles_involved_count, accident_description, damage_description, injuries_reported, injury_details?, fir_number?, police_station?, customer_estimated_paise?, is_draft: boolean }`.
  - **Validations:**
    - `policy.customer_id == current_customer.id` AND `vehicle.customer_id == current_customer.id` AND `policy.vehicle_id == vehicle_id`.
    - If `!is_draft`: `accident_at <= NOW()` (5 min clock skew allowance), `policy.effective_from <= accident_at <= policy.effective_to`, `policy.status` was valid (`active`/`expiring_soon`, or `expired` ONLY if `accident_at` fell inside past valid window and policy isn't `cancelled` prior to `accident_at`), and `source_type != 'unverified_manual'` (or flagged for pre-verification depending on policy rule).
    - Duplicate guard: Warns/blocks on duplicate `incident_fingerprint` if an active claim exists unless explicitly flagged as supplemental/multi-party confirmation.
  - **Audit:** `claim.created` / `claim.submitted`.
- **`PATCH /api/v1/claims/{claim_id}`** (`200 OK` / `409`): Allowed ONLY while `internal_status = 'draft'` (or updating allowed fields during `additional_info_requested` via dedicated endpoint). Checks `version` for optimistic concurrency.
- **`POST /api/v1/claims/{claim_id}/submit`** (`200 OK` / `409` / `422`): Transitions `draft -> submitted`, locks core incident fields, creates `claim_events`, enqueues Celery ML/doc tasks. Requires `Idempotency-Key`.
- **`GET /api/v1/claims/{claim_id}`** (`200 OK` / `404`): Returns `CustomerClaimDetail`:
  - `claim_number`, `customer_status`, `accident_*`, `documents[]`, `surveyor_assignment` (if assigned), `repair_updates[]`, `advisory_estimate` (only `claim_amount` range + mandatory disclaimer, if generated), `timeline` (`claim_events` where `is_customer_visible = true`).
  - **Zero internal fields:** No `fraud_review_flagged`, no `anomaly_score`, no `assigned_officer_id` email/internal notes, no `reserve_forecast`.
- **`POST /api/v1/claims/{claim_id}/additional-info`** (`200 OK` / `409`): Allowed ONLY when `customer_status == 'additional_info_requested'`. Attaches new `document_ids[]` and/or `customer_note`, transitions claim back to `under_verification` (`customer_status = under_review`), records `claim_events`.
- **`POST /api/v1/claims/{claim_id}/withdraw`** (`200 OK` / `409`): Allowed ONLY in `draft`, `submitted`, `documents_pending`, `additional_info_requested`. Requires confirmation reason; transitions to `withdrawn`. Audit: `claim.withdrawn`.

---

### 3.7 M07: Document Management

- **`POST /api/v1/documents/upload-url`** (`201 Created` / `413` / `415`):
  - Request: `{ document_type, filename, mime_type, file_size_bytes, linked_entity_type?, linked_entity_id? }`.
  - Validation: Allowlist MIME (`application/pdf`, `image/jpeg`, `image/png`, `image/webp`, and `video/mp4` ONLY for `damage_video`). Max 10 MB docs/images, 50 MB video.
  - Returns: `{ document_id, upload_url, expires_at, required_headers }`.
- **`POST /api/v1/documents/{document_id}/complete`** (`202 Accepted` / `400` / `415`):
  - Verifies object exists in `quarantine/`, reads header magic bytes (rejects extension/MIME spoofing!), computes SHA-256, checks duplicate SHA-256 for this customer, and enqueues Celery `malware_scan` -> `ocr_extract`.
- **`GET /api/v1/documents`** (`200 OK`): Paginated customer documents with `processing_status`, `malware_scan_status`, and masked `ocr_summary` (if OCR completed).
- **`GET /api/v1/documents/{document_id}`** (`200 OK`): Full OCR extracted fields (`extracted_fields_json`), confidence score, `is_blurry_or_rotated`, `mismatch_flags_json`.
- **`GET /api/v1/documents/{document_id}/download-url`** (`200 OK` / `403` / `404`):
  - Blocks (`403 DOCUMENT_QUARANTINED`) if `malware_scan_status != 'clean'` or `processing_status == 'malware_quarantined'`.
  - Issues presigned GET URL (`expires_in = 180` seconds). Audit: `document.download_url_issued`.
- **`DELETE /api/v1/documents/{document_id}`** (`204 No Content` / `409`): Blocks if `retention_locked = true` (linked to submitted/active/settled claim).

---

### 3.8 M08: Payments, Verification, Webhooks, Refunds & Receipts

- **`POST /api/v1/payment-orders`** (`201 Created` / `200 OK` on idempotent replay / `409` / `422`):
  - **Requires:** `Idempotency-Key`, verified email.
  - **Request:** `{ target_type: "policy_renewal" | "quote_purchase", target_id: uuid, method_hint: "upi_intent" | "upi_qr" | "card" | "netbanking" | "wallet" | "emi" }`.
  - **Server Behavior:** Never accepts amount/currency from client. Fetches authoritative `amount_paise` from `policies` or active non-expired `quotes` owned by `customer_id`. Checks if an active/pending order already exists for `target_id`—queries Razorpay first before creating a new order.
  - **Response:** `{ payment_order_id, gateway_order_id, amount_paise, currency: "INR", status, method_hint, checkout_key_id, qr_image_url?, expires_at }`.
- **`POST /api/v1/payments/verify`** (`200 OK` / `400` / `409`):
  - Request: `{ payment_order_id, razorpay_order_id, razorpay_payment_id, razorpay_signature }`.
  - Server Behavior: Validates HMAC-SHA256 `(order_id + "|" + payment_id)` with `RAZORPAY_KEY_SECRET`, then calls Razorpay `GET /payments/{id}` to verify `status == 'captured'`, `amount == payment_orders.amount_paise`, and `currency == 'INR'` before updating DB and issuing receipt atomically.
- **`GET /api/v1/payment-orders/{payment_order_id}/status`** (`200 OK`): Polled by Dynamic QR / pending screens (rate limit 30/min). Checks DB and triggers live gateway check if `pending_confirmation` > 15s.
- **`POST /api/v1/webhooks/razorpay`** (`200 OK` / `400`):
  - **Auth:** No JWT; authenticated exclusively via `X-Razorpay-Signature` HMAC-SHA256 over **raw request body bytes**. Invalid signature -> `400` + security alert.
  - **Idempotency:** Deduplicates on `X-Razorpay-Event-Id` in `payment_webhook_events`. Handles `payment.captured`, `payment.failed`, `qr_code.paid`, `refund.processed`, `refund.failed`, `payment.dispute.created`.
  - **Reversal Guard:** Full refund (`refund.processed`) or chargeback (`payment.dispute.created`) on a renewal payment flags/suspends the associated policy renewal and alerts `finance_manager`.
- **`GET /api/v1/payments`** (`200 OK`): Customer payment & order history.
- **`GET /api/v1/payments/{payment_id}/receipt`** (`200 OK` / `404`): Returns receipt metadata + short-lived signed PDF download URL (`RCP-YYYY-XXXXX`).
- **`GET /api/v1/refunds`** (`200 OK`): Lists customer refunds and status.

---

### 3.9 M09: Repair Tracking, Garages & Roadside Assistance

- **`GET /api/v1/claims/{claim_id}/repair-tracking`** (`200 OK`): Returns `surveyor_assignment`, `repair_updates[]`, and `garage` details.
- **`GET /api/v1/garages`** (`200 OK`): Filterable by `city`, `lat`, `lng`, `radius_km`, `cashless_only`, `insurer_code`. Only returns `is_active = true`; `is_cashless_verified` strictly reflects admin/partner verified data.
- **`POST /api/v1/assistance-requests`** (`201 Created`): Requires `Idempotency-Key`. `{ vehicle_id, policy_id?, service_type, pickup_location, lat?, lng?, notes? }`.
- **`GET /api/v1/assistance-requests`** & **`GET /api/v1/assistance-requests/{id}`** (`200 OK`): Lists and tracks dispatch status.
- **`POST /api/v1/assistance-requests/{id}/cancel`** (`200 OK` / `409`): Allowed if `status in ('requested', 'dispatched')`.

---

### 3.10 M10: InsureMate AI Assistant

- **`GET /api/v1/assistant/conversations`** (`200 OK`): Paginated customer conversations.
- **`POST /api/v1/assistant/conversations`** (`201 Created`): Creates conversation (`language: 'en' | 'ta'`).
- **`GET /api/v1/assistant/conversations/{id}/messages`** (`200 OK`): Paginated message history (ownership verified).
- **`POST /api/v1/assistant/conversations/{id}/messages`** (`200 OK` SSE stream or JSON / `429` / `503`):
  - **Rate Limit:** 15 messages/min, 100/day per customer.
  - **Request:** `{ content (max 2000 chars), language?: 'en' | 'ta' }`.
  - **Server Enforcement:** Prompt-injection classifier + strict `customer_id` context injection + read-only tool calls + Ollama generation + output leak filter + fallback template if Ollama unavailable.
- **`POST /api/v1/assistant/messages/{message_id}/feedback`** (`200 OK`): `{ score: 1 | -1, comment? }`.
- **`POST /api/v1/assistant/conversations/{id}/escalate`** (`201 Created`): Creates a `support_tickets` record pre-populated with safe conversation summary.
- **`DELETE /api/v1/assistant/conversations/{id}`** (`204 No Content`): Soft-deletes conversation.

---

### 3.11 M11: Notifications

- **`GET /api/v1/notifications`** (`200 OK`): Filter `unread_only=true`, returns `unread_count` + paginated list.
- **`POST /api/v1/notifications/{id}/read`** & **`POST /api/v1/notifications/read-all`** (`200 OK`).
- **`GET /api/v1/notifications/preferences`** & **`PATCH /api/v1/notifications/preferences`** (`200 OK`): Updates `notification_preferences` + logs `consent_records`.

---

### 3.12 M12: Support Tickets & Grievances

- **`GET /api/v1/support/faqs`** (`200 OK`): Public/authenticated bilingual FAQ search (`?q=...&lang=en|ta&category=...`).
- **`GET /api/v1/support/tickets`**, **`POST /api/v1/support/tickets`**, **`GET /api/v1/support/tickets/{id}`**, **`POST /api/v1/support/tickets/{id}/messages`**, **`POST /api/v1/support/tickets/{id}/rating`** (`1–5` CSAT after resolved).
- **`POST /api/v1/support/grievances`**, **`GET /api/v1/support/grievances`**, **`GET /api/v1/support/grievances/{id}`**, **`POST /api/v1/support/grievances/{id}/escalate`**.
  - Escalation permitted if SLA breached OR customer explicitly submits escalation reason (`status -> escalated`, logs audit event).

---

### 3.13 M13: Insurance Utilities

- **`GET /api/v1/utilities/glossary`** (`200 OK`): Bilingual (`en`/`ta`) insurance glossary.
- **`GET /api/v1/utilities/accident-guide`** & **`GET /api/v1/utilities/document-checklist`** (`200 OK`): Filterable by `accident_type` (`collision`, `theft`, `third_party`, etc.).
- **`POST /api/v1/utilities/renewal-estimate`** (`200 OK`): Deterministic indicative IDV depreciation & NCB calculation (returns `is_indicative_only: true` disclaimer).

---

### 3.14 M14: Privacy & Account Management

- **`GET /api/v1/privacy/consents`** & **`POST /api/v1/privacy/consents`** (`200 OK` / `201`): Views and updates consent records (append-only ledger).
- **`POST /api/v1/privacy/account-deletion`** (`202 Accepted` / `409`):
  - **Requires:** Recent re-authentication (`auth_time` < 5 minutes or verified OTP).
  - Checks active claims (`internal_status NOT IN ('settled', 'closed', 'withdrawn')`), pending payments (`pending_confirmation`), active refunds (`initiated`).
  - Returns `hold_active_obligations` with human-readable blockers if holds exist, or schedules anonymization and revokes all sessions.

---

## 4. Phase 2 Implemented Customer Dashboard, Profile & Avatar Endpoints

All endpoints below enforce verified JWT + `require_roles("customer")`, server-side `customer_id == principal.user_id`, AAL2 check when `mfa_enrolled=true`, and `Cache-Control: no-store, private`.

| Method & Path | Purpose | Request / Query | Response & Error Behaviour |
| :--- | :--- | :--- | :--- |
| `GET /api/v1/customer/dashboard` | Aggregated customer dashboard | None | `DashboardSummaryResponse`: `account_overview`, `statistics` (single SQL query), `active_policies` (aligned 1-to-1 with `active_policy_count`), `renewal_reminders`, `recent_activities`, `recent_activities_next_cursor`, `recent_activities_has_more`, `notifications_preview`, `quick_actions`, `section_states` (`ok`/`empty`/`unavailable`), `section_errors`, `generated_at`. Partial DB section glitches degrade cleanly to `unavailable` without substituting `0`. |
| `GET /api/v1/customer/profile` | Fetch customer profile & completion | None | `CustomerProfileResponse`: omits raw internal `avatar_path` / bucket; includes `has_avatar`, short-lived `avatar_url` (`≤ 300s`), `avatar_url_expires_at`, and `profile_completion` (8 mandatory fields only). |
| `PATCH /api/v1/customer/profile` | Update permitted profile/address fields | `CustomerProfileUpdateRequest` (`extra="forbid"`, optional `expected_updated_at`) | Rejects privileged/auth-controlled fields (`role`, `account_status`, `email`, `phone_verified`, `avatar_path`) with `422`; returns `409 PROFILE_CONFLICT` if `expected_updated_at` is stale; allows `null` to clear optional fields; enforces Indian 6-digit PIN when `country_code = 'IN'`; logs `profile_updated` in `customer_activity_events`. |
| `POST /api/v1/customer/profile/avatar/upload-url` | Initialize private avatar upload session | `{ filename, mime_type, file_size_bytes }` | Validates extension/MIME (`JPEG`/`PNG`/`WebP` only; SVG rejected `415`) and size (`≤ 2 MB`, `413`); issues signed upload target (`≤ 300s`) under `customer-avatars/{user_id}/{uuid}.{ext}` or `503 STORAGE_UNAVAILABLE`. |
| `POST /api/v1/customer/profile/avatar/complete` | Verify uploaded bytes & activate avatar | `{ upload_id }` | Checks ownership (`404`), expiry (`410`), magic bytes (`415 MIME_SPOOFING_DETECTED`), Pillow image decode & dimensions (`64–4096px`, `422`), strips EXIF metadata, cleans previous avatar safely, updates `customer_profiles.avatar_path`. |
| `DELETE /api/v1/customer/profile/avatar` | Remove profile picture | None | Clears profile avatar fields atomically, best-effort deletes object from private storage, logs `avatar_removed` activity. |
| `GET /api/v1/customer/activities` | Cursor-paginated customer activity feed | `cursor?`, `limit` (`1..50`), `event_type?`, `date_from?`, `date_to?` | Queries strictly `customer_activity_events` (`CUSTOMER_VISIBLE_ACTIVITY_TYPES`), never `auth_audit_events`. Rejects tampered cursor `400`, invalid date range `422`. |
| `GET /api/v1/customer/notifications/preview` | Preview latest in-app notifications | `limit` (`1..20`, default `5`) | Returns `unread_count` + non-expired `in_app` notifications ordered unread-first. |
| `PATCH /api/v1/customer/notifications/{notification_id}/read` | Mark notification read | Path UUID | Verifies `customer_id == principal.user_id` (`404` on cross-tenant/missing ID), sets `read_at` idempotently, returns updated item + updated `unread_count`. |

---

## 5. Phase 3 Implemented Vehicle, Policy, Coverage, Workflow & Quote Endpoints

All routes enforce verified JWT + `require_roles("customer")` (`require_verified_email` for `/policies/link-requests`), server-side `customer_id == principal.user_id` (`404` on cross-tenant/missing ID), and `Cache-Control: no-store, private`.

| Method & Path | Purpose | Request / Query | Response & Error Behaviour |
| :--- | :--- | :--- | :--- |
| `GET /api/v1/customer/vehicles` | List customer vehicles | `include_archived`, `page`, `page_size` (`1..50`) | `VehicleListResponse`; masks `vin_masked`, sets boolean `has_chassis_ref`/`has_engine_ref`, excludes encrypted identifiers. |
| `POST /api/v1/customer/vehicles` | Register vehicle | `VehicleCreateRequest` (`extra="forbid"`) | Validates Indian RTO / BH / Temp formats, year `1980..current+1`, requires VIN or chassis for commercial vehicles (`422`), detects duplicate registration/chassis (`409`), logs activity. |
| `GET /api/v1/customer/vehicles/{vehicle_id}` | Vehicle detail + policies + docs | Path UUID | `VehicleDetailResponse` (`vehicle`, `linked_policies`, `documents`, `verification_records`). |
| `PATCH /api/v1/customer/vehicles/{vehicle_id}` | Update editable vehicle fields | `VehicleUpdateRequest` | Blocks changing verified identity fields (`registration_number`, `make`, `model`, `manufacturing_year`) with `409 VERIFIED_FIELD_LOCKED` once vehicle is verified. |
| `DELETE /api/v1/customer/vehicles/{vehicle_id}` | Archive vehicle safely | Path UUID | Returns `409 VEHICLE_ARCHIVAL_BLOCKED` if active/expiring policies or claims exist; otherwise archives record cleanly. |
| `GET /api/v1/customer/vehicles/{vehicle_id}/policies` | Policy history for vehicle | Path UUID | `list[VehiclePolicyLinkSummary]` from `policy_vehicle_associations` + `policies`. |
| `POST /api/v1/customer/vehicles/{vehicle_id}/verification-requests` | Request vehicle verification | Path UUID | Evaluates configured verification capability (`verification_unavailable` when no registry integration exists); rejects `409 VEHICLE_ALREADY_VERIFIED` on already-verified vehicles. |
| `POST /api/v1/customer/vehicles/{vehicle_id}/documents/upload-url` | Signed upload URL for RC/docs | `{ document_type, filename, mime_type, file_size_bytes }` | Validates allowed types (`PDF`/`JPEG`/`PNG`/`WebP`, max `10 MB`) and issues short-lived upload URL (`≤ 300s`) or `503 STORAGE_UNAVAILABLE`. |
| `POST /api/v1/customer/vehicles/{vehicle_id}/documents` | Complete upload & verify bytes | `{ document_id }` | Checks PDF/image magic bytes, rejects encrypted/corrupt/spoofed PDFs (`422`/`415`), sets SHA-256 checksum & transitions vehicle verification state cleanly. |
| `GET /api/v1/customer/vehicles/{vehicle_id}/documents` | List vehicle documents | Path UUID | Active non-deleted `VehicleDocumentResponse` items. |
| `GET /api/v1/customer/vehicles/{vehicle_id}/documents/{document_id}/download` | Signed download URL (`≤ 300s`) | Path UUIDs | Returns `VehicleDocumentDownloadResponse` (`download_url`, `expires_at`) without leaking storage keys. |
| `DELETE /api/v1/customer/vehicles/{vehicle_id}/documents/{document_id}` | Delete non-locked document | Path UUIDs | Blocks deleting retention-locked/verified compliance docs with `409 DOCUMENT_RETENTION_LOCKED`. |
| `GET /api/v1/customer/policies` | Filter, search & sort policies | `status?`, `verification_status?`, `policy_type?`, `vehicle_id?`, `search?`, `start_from?`, `expiry_to?`, `sort`, `page`, `page_size` | `PolicyListResponse` with explicit `verification_status`, `source_type`, `information_source`, masked policy number, and integer `paise` totals. |
| `GET /api/v1/customer/policies/{policy_id}` | Policy detail, contact & clauses | Path UUID | `PolicyDetailResponse` (`policy`, `insurer_contact`, `coverages`, `addons`, `exclusions`, `documents`). |
| `GET /api/v1/customer/policies/{policy_id}/coverage` | Structured coverage items | Path UUID | `PolicyCoverageResponse` distinguishing `covered`, `not_covered`, `unavailable`, `unknown`, `not_applicable`. |
| `GET /api/v1/customer/policies/{policy_id}/documents` & `/{document_id}` | List & signed download (`≤ 300s`) | Path UUIDs | Distinguishes `is_official_insurer_document` vs portal summary (`404` on cross-tenant/missing). |
| `POST/GET /api/v1/customer/policies/link-requests` | Policy link workflow alias | `PolicyLinkCreateRequest` | Verified-email gated alias into `PolicyLinkService` preserving generic cross-customer `409`. |
| `POST /api/v1/customer/policies/{policy_id}/renewal-requests` & `GET /api/v1/customer/renewal-requests/*` | Initiate & inspect policy renewal | Optional `Idempotency-Key` | State-machine tracked `RenewalRequestResponse`; reports `provider_unavailable` honestly if partner unavailable; `409` for cancelled/already-renewed policies. |
| `POST/GET /api/v1/customer/policies/{policy_id}/change-requests` & `GET /api/v1/customer/change-requests/{id}` | Request non-financial endorsement | `PolicyChangeCreateRequest` (`extra="forbid"`) | Restricts `change_type` to `PERMITTED_POLICY_CHANGE_TYPES`; blocks financial/contract overrides (`422`). |
| `POST/GET /api/v1/customer/policies/{policy_id}/cancellation-requests` & `GET /api/v1/customer/cancellation-requests/{id}` | Request insurer cancellation | `PolicyCancellationCreateRequest` | Requires `terms_acknowledged=true`, sets `refund_amount_paise=null`, `refund_status="unavailable"`, never auto-cancels policy status. |
| `POST/GET /api/v1/customer/quotes`, `/{quote_id}`, `/compare`, `/{quote_id}/accept` | Request, list, compare & accept quotes | `QuoteCreateRequest`, `QuoteCompareRequest` | Returns `503 QUOTE_PROVIDER_UNAVAILABLE` when `InsuranceProviderAdapter` is `unavailable`; flags product-type incompatibilities on `/compare`. |
| `POST /api/v1/customer/proposals`, `/{proposal_id}`, `/{proposal_id}/status` | Proposal & payment/issuance gate | `ProposalCreateRequest` (`idempotency_key` optional) | Returns `503 PURCHASE_PARTNER_UNAVAILABLE` by default (`UnavailableInsuranceProviderAdapter`); rejects expired quotes (`409`). |


---

## 6. Phase 4 Implemented Motor Claims, Drafts, Evidence & Lifecycle Endpoints

All `/api/v1/customer/claims/*` routes enforce verified JWT + `require_roles("customer")`, server-side `customer_id == principal.user_id` (`404` on cross-tenant/missing ID), strict customer DTO projection (zero `internal_status` or `fraud_review_flagged`), and `Cache-Control: no-store, private`.

| Method & Path | Purpose | Request / Query | Response & Error Behaviour |
| :--- | :--- | :--- | :--- |
| `GET /api/v1/customer/claims` & `/drafts` | List claims or drafts | `include_drafts`, `status`, `vehicle_id`, `search`, `date_from`, `date_to`, `sort`, `page`, `page_size` | `CustomerClaimListResponse` separating `claim_number` (`CLM-YYYY-...`) from `insurer_claim_reference` (`null` until confirmed). |
| `POST /api/v1/customer/claims` | Initialize claim draft | `ClaimDraftCreateRequest` (`extra="forbid"`) | Validates vehicle/policy ownership & association (`409 POLICY_VEHICLE_MISMATCH`), rejects cancelled policy (`409`) and future `accident_at` (`422`), evaluates eligibility honestly. |
| `GET /api/v1/customer/claims/{claim_id}` | Claim detail & attachments | Path UUID | `CustomerClaimDetailResponse` (`claim`, `damages`, `documents`, `open_info_requests_count`). |
| `PATCH /api/v1/customer/claims/{claim_id}/draft` | Update draft progress | `ClaimDraftUpdateRequest` (`expected_version`) | Optimistic concurrency (`409 CLAIM_DRAFT_CONFLICT`); blocks editing submitted claims (`409 CLAIM_ALREADY_SUBMITTED`). |
| `DELETE /api/v1/customer/claims/{claim_id}/draft` | Delete unsubmitted draft | Path UUID | Deletes `draft` claim + cleans storage; blocks deleting submitted claims (`409 CANNOT_DELETE_SUBMITTED_CLAIM`). |
| `POST /api/v1/customer/claims/{claim_id}/submit` | Submit claim idempotently | `ClaimSubmitRequest` + `Idempotency-Key` | Idempotent replay on `Idempotency-Key`; locks evidence (`retention_locked=true`), calls `InsuranceClaimsProvider.register_claim` (`provider_unavailable` notice if unconfigured), writes `ClaimEvent`. |
| `GET /api/v1/customer/claims/{claim_id}/timeline` & `/status` | Timeline & status projection | Path UUID | Returns strictly `is_customer_visible=true` events & customer-mapped status (`fraud_review_pending` -> `under_review`). |
| `POST .../documents/upload-url`, `/complete`, `GET`, `/{doc_id}/download`, `DELETE` | Private evidence vault | `ClaimDocumentUploadUrlRequest`, `ClaimDocumentCompleteRequest` | Magic bytes, full-buffer `/Encrypt` PDF guard, pixel bounds, signed downloads (`<= 300s`); deletion blocked post-submit (`409 EVIDENCE_LOCKED_AFTER_SUBMISSION`). |
| `GET/POST .../information-requests/*` | Additional info & responses | `ClaimInfoResponseCreateRequest` | Validates actionable request (`open`/`in_progress`/`additional_information_requested`), increments `submission_version`, transitions state cleanly. |
| `GET .../assessments`, `/decision`, `/settlement` | Assessments, decisions, settlement | Path UUID | Separates `is_preliminary_ai=true` (`ai_indicative`) from surveyor/insurer assessments, authorized decisions, and settlement status. |
| `POST .../withdrawal-requests` & `/correction-requests` | Withdraw or request amendment | `ClaimWithdrawRequest`, `ClaimCorrectionCreateRequest` | Withdrawal blocked post-approval (`409 CLAIM_WITHDRAWAL_BLOCKED`); correction requests reject protected workflow fields (`422`). |
| `POST /api/v1/webhooks/insurance/claims/{provider}` | Partner webhook intake | Raw bytes + `X-Claims-Signature` | Returns `404 PROVIDER_WEBHOOK_UNAVAILABLE` when unconfigured; verifies HMAC-SHA256 & deduplicates via `ClaimProviderEvent`. |

---

## 7. Phase 5 Implemented Document Intelligence, Checklist & AI Prediction Endpoints

### Document Management & OCR (`/api/v1/customer/documents/*`)
- **`GET /customer/documents`**: Paginated customer document vault listing with processing & verification status.
- **`POST /customer/documents/upload-url`**: Issues signed PUT URL (`<= 300s`) for `quarantine/` upload.
- **`POST /customer/documents/{document_id}/upload-complete`** (`202 Accepted`): Validates magic bytes, runs ClamAV scan (if enabled), promotes to `verified/`, creates idempotent `DocumentProcessingJob`, and runs PaddleOCR + extraction + consistency checks asynchronously.
- **`GET /customer/documents/{document_id}`**, **`/preview`**, **`/download`**, **`/processing-status`**, **`/extracted-data`**, **`/verification-status`**, **`POST /correction-requests`**, **`DELETE /customer/documents/{document_id}`** (`409` if `retention_locked`, `403` if `quarantined`).
- **`GET /customer/document-jobs/{job_id}`**: Processing job status.
- **`GET /customer/claims/{claim_id}/document-checklist`** & **`/document-requirements`**: Dynamic claim document checklist.

### AI Claim Amount Prediction (`/api/v1/customer/claims/{claim_id}/predictions/*`)
- **`GET /customer/claim-models/status`**: Deployed model availability & metadata.
- **`POST /customer/claims/{claim_id}/predictions/claim-amount`** (`201 Created`): Validates prediction-time features, runs `ClaimPredictionService`, computes calibrated 80% interval + SHAP top factors, marks prior predictions `superseded`, and persists record. Returns `unavailable` cleanly if model unavailable or inputs OOD.
- **`GET /customer/claims/{claim_id}/predictions`** & **`/{prediction_id}`**: Prediction history with dynamic `is_stale` detection.

### Protected Internal Service Endpoints (`X-Internal-Service-Token`)
- **`POST /internal/document-jobs/{job_id}/execute`**
- **`GET /internal/claim-models/status`**, **`POST /internal/claim-models/register`**, **`POST /internal/claim-predictions/{prediction_id}/outcome`**

### Phase 5 Red-Team Audit Contract Hardening (`docs/phase-5-audit.md`)
- `POST /customer/documents/{document_id}/upload-complete`: Concurrent completion requests with duplicate `Idempotency-Key` / `IntegrityError` return `409 UPLOAD_ALREADY_COMPLETED` (`P5-AUD-01`).
- `POST /internal/claim-models/register`: Duplicate model version registration returns `409 MODEL_VERSION_CONFLICT` (`P5-AUD-08`).
- Document upload & validation errors enforced on `/upload-url`, `/storage-upload`, and `/upload-complete`: `400 INVALID_STORAGE_PATH`, `415 MIME_MISMATCH`, `422 CORRUPT_DOCUMENT` (including encrypted `/Encrypt` PDFs), and `403 DOCUMENT_QUARANTINED` on infected download/preview attempts.

---

## 8. Phase 6 Implemented Payment Gateway, UPI, Renewal, Refund & Receipt Endpoints

### Customer Payment Endpoints (`/api/v1/customer/*`)
- **`GET /customer/payments/capabilities`** (`GatewayCapabilitiesResponse`): Reports active gateway mode (`unavailable` | `razorpay_test` | `razorpay_live`), `available` flag, public `checkout_key_id`, and supported methods (UPI Intent, Dynamic QR, Cards, NetBanking).
- **`GET /customer/payments/obligations`** (`list[PremiumObligationResponse]`): Lists verified policy & renewal obligations with server-computed integer `paise` breakdown and eligibility state.
- **`POST /customer/payments/create-order`** (`201 Created`, `Idempotency-Key` required → `PaymentOrderResponse`): Computes amount server-side from verified policy/quote, prevents duplicate active orders, and creates Razorpay order.
- **`GET /customer/payments/orders/{order_id}`** (`PaymentOrderResponse`): Customer-scoped order lookup.
- **`POST /customer/payments/verify`** (`PaymentVerifyResponse`): Verifies Razorpay HMAC-SHA256 checkout signature (`{order_id}|{payment_id}`), fetches authoritative payment state from gateway, captures/records payment, marks obligation `paid`, transitions renewals to `issuance_pending` (never `renewed`), and generates PDF receipt.
- **`GET /customer/payments`** (`PaymentListResponse`): Paginated transaction history with `status`, `policy_id`, and `search` filters.
- **`GET /customer/payments/{payment_id}`** (`PaymentDetailResponse`), **`/status`** (`PaymentSummaryResponse`), **`/events`** (`list[PaymentAuditEventResponse]`), **`/refunds`** (`list[RefundResponse]`).
- **`POST /customer/payments/{payment_id}/refund-requests`** (`201 Created`, `Idempotency-Key` required → `RefundResponse`): Validates cumulative refundable balance and creates `requested` refund awaiting staff authorization.
- **`GET /customer/refund-requests/{refund_request_id}`** (`RefundResponse`): Customer-scoped refund status lookup.
- **`GET /customer/payments/{payment_id}/receipt`** (`ReceiptResponse`) & **`GET /customer/payments/{payment_id}/receipt/download`** (`application/pdf`): Returns verified payment receipt metadata and PDF bytes (explicitly labeled as payment receipt, not an insurer tax invoice).
- **`POST /customer/renewal-requests/{renewal_id}/payment-orders`** (`201 Created`, `Idempotency-Key` required → `PaymentOrderResponse`) & **`GET /customer/renewal-requests/{renewal_id}/payment-status`** (`RenewalPaymentStatusResponse`).

### Gateway Webhook & Internal Ops Endpoints
- **`POST /api/v1/webhooks/razorpay`** (`WebhookAckResponse`, no JWT, requires `X-Razorpay-Signature`): Verifies HMAC-SHA256 over raw body bytes, deduplicates via `(gateway, gateway_event_id)`, and applies guarded state transitions (`payment.captured`, `payment.authorized`, `payment.failed`, `refund.processed`, `refund.failed`).
- **`POST /api/v1/internal/payments/reconcile`** (`X-Internal-Service-Token` → `ReconciliationSummaryResponse`): Polls unresolved orders (up to 100 per run) against Razorpay API.
- **`POST /api/v1/internal/refunds/{refund_id}/approve`** (`X-Internal-Service-Token` → `RefundResponse`): Staff authorization & execution of refund via Razorpay API.

### Phase 6 Error Codes
`PAYMENT_GATEWAY_UNAVAILABLE`, `OBLIGATION_NOT_FOUND`, `OBLIGATION_ALREADY_PAID`, `OBLIGATION_NOT_PAYABLE`, `POLICY_PAYMENT_NOT_ELIGIBLE`, `PAYMENT_TARGET_REQUIRED`, `RENEWAL_NOT_FOUND`, `RENEWAL_NOT_READY_FOR_PAYMENT`, `QUOTE_EXPIRED`, `PREMIUM_AMOUNT_UNAVAILABLE`, `GATEWAY_ORDER_MISMATCH`, `PAYMENT_ORDER_NOT_FOUND`, `PAYMENT_ORDER_CONFLICT`, `PAYMENT_ORDER_MISMATCH`, `PAYMENT_AMOUNT_MISMATCH`, `PAYMENT_VERIFICATION_FAILED`, `PAYMENT_NOT_FOUND`, `PAYMENT_NOT_REFUNDABLE`, `REFUND_EXCEEDS_CAPTURED`, `REFUND_NOT_FOUND`, `RECEIPT_NOT_AVAILABLE`, `RECEIPT_NOT_GENERATED`, `INVALID_WEBHOOK_SIGNATURE`, `EMPTY_WEBHOOK_BODY`, `MALFORMED_WEBHOOK_PAYLOAD`, `INVALID_MONETARY_TYPE`, `INVALID_MONETARY_AMOUNT`, `INVALID_PAYMENT_STATE_TRANSITION`, `IDEMPOTENCY_KEY_REQUIRED`, `FORBIDDEN_INTERNAL_ENDPOINT`, `PAYMENT_GATEWAY_REJECTED`.

---

## Phase 7 Services, Repair, Garage, Roadside & Support Endpoints (`/api/v1/`)

### Repair Tracking & Delivery (Customer JWT)
- `GET /customer/repairs`, `GET /customer/repairs/{repair_id}`, `GET /customer/repairs/{repair_id}/timeline`, `GET /customer/repairs/{repair_id}/estimates`, `GET /customer/repairs/{repair_id}/approvals`, `GET /customer/repairs/{repair_id}/delivery`
- `POST /customer/repairs/{repair_id}/delivery/acknowledge` (`confirm_delivered` | `dispute_delivery`)

### Surveyor Appointments (Customer JWT)
- `GET /customer/claims/{claim_id}/surveyor`, `GET /customer/surveyor-appointments`
- `POST /customer/claims/{claim_id}/surveyor-appointment-requests` (rate-limited `15/10min`, blocks duplicate active requests)
- `POST /customer/surveyor-appointments/{appointment_id}/reschedule-requests` (rate-limited `15/10min`, rejects past-due appointments)

### Garage Locator (Customer JWT)
- `GET /customer/garages` (`q`, `city`, `postal_code`, `service_type`, `insurer_code`, `cashless_only`, `verified_only`)
- `GET /customer/garages/nearby` (`latitude`, `longitude`, `radius_km`, `postal_code`, `insurer_code`, `cashless_only`)
- `GET /customer/garages/{garage_id}`, `GET /customer/garages/{garage_id}/network-status`

### Roadside Assistance & Emergency Contacts (Customer JWT)
- `GET /customer/roadside-assistance/services`, `GET /customer/roadside-assistance/requests`, `GET /customer/roadside-assistance/requests/{request_id}`, `GET /customer/roadside-assistance/requests/{request_id}/timeline`
- `POST /customer/roadside-assistance/requests` (`Idempotency-Key` required, rate-limited `10/10min`, blocks active vehicle duplicate `409 ROADSIDE_REQUEST_ACTIVE`)
- `POST /customer/roadside-assistance/requests/{request_id}/cancellation-requests`
- `GET /customer/emergency-contacts`, `GET /customer/support/contact-information`

### Customer Support Tickets (Customer JWT)
- `POST /customer/support/tickets` (`Idempotency-Key` required, rate-limited `15/10min`), `GET /customer/support/tickets`, `GET /customer/support/tickets/{ticket_id}`
- `POST /customer/support/tickets/{ticket_id}/messages` (rate-limited `40/10min`), `POST /customer/support/tickets/{ticket_id}/attachments` (blocks infected/quarantined `403`), `POST /customer/support/tickets/{ticket_id}/escalate`, `POST /customer/support/tickets/{ticket_id}/reopen-requests`, `POST /customer/support/tickets/{ticket_id}/feedback`

### Provider Webhooks & Internal Operations (`X-Provider-Signature` / `X-Internal-Service-Token`)
- `POST /webhooks/services/{provider}` (raw-body HMAC-SHA256 + `300/60s` IP rate limit + `service_integration_events` dedup)
- `POST /internal/services/repairs`, `/internal/services/repairs/{id}/status`, `/internal/services/repairs/{id}/estimates`, `/internal/services/repairs/{id}/approvals`, `/internal/services/repairs/{id}/delivery`, `/internal/services/claims/{id}/surveyor`, `/internal/services/surveyor-appointments/{id}/status`, `/internal/services/roadside/{id}/dispatch`, `/internal/services/support/tickets/{id}/reply`

---

## Phase 8 InsureMate AI Assistant Endpoints (`/api/v1/customer/assistant/`)
- `GET /capabilities`, `GET /suggestions?language=en|ta`
- `POST /conversations`, `GET /conversations`, `GET /conversations/{id}`, `PATCH /conversations/{id}`, `DELETE /conversations/{id}`
- `POST /conversations/{id}/messages` (`Idempotency-Key`, `?stream=true` SSE), `GET /conversations/{id}/messages`
- `POST /messages/{id}/feedback`
- `POST /conversations/{id}/handoff/preview`, `POST /conversations/{id}/handoff/confirm` (`consent_confirmed=true`, `Idempotency-Key`)
- `GET /preferences`, `PATCH /preferences`


---

## Phase 9: Communications, Grievances, Education, Preferences & Privacy (`/api/v1/`)
- `GET /api/v1/customer/notifications` — List notifications with `why_received_reason` and honest `channel_availability`.
- `GET /api/v1/customer/notifications/{notification_id}` — Notification detail + delivery attempts.
- `POST /api/v1/customer/notifications/mark-all-read` — Mark all customer notifications as read.
- `GET /api/v1/customer/notifications/preferences` & `PATCH /api/v1/customer/notifications/preferences` — Manage channel/topic preferences and quiet hours.
- `POST /api/v1/webhooks/notifications/{provider_name}` — HMAC-SHA256 signed delivery webhook with deduplication.
- `GET /api/v1/customer/grievances`, `POST /api/v1/customer/grievances`, `GET /api/v1/customer/grievances/{grievance_id}` — Grievance filing & tracking.
- `POST /api/v1/customer/grievances/{grievance_id}/messages`, `/attachments`, `/escalate`, `/reopen`, `/feedback` — Visibility-split messages, attachments, tier escalation (`level_1_support` -> `level_2_grievance_officer` -> `level_3_principal_officer`), reopen, and feedback.
- `GET /api/v1/education/glossary`, `GET /api/v1/education/accident-guidance`, `POST /api/v1/customer/education/policy-compare` — Bilingual EN/TA education & customer-owned policy comparison.
- `GET /api/v1/customer/settings` & `PATCH /api/v1/customer/settings` — Language (`en`/`ta`), text size, high contrast, reduced motion, screen-reader hints.
- `GET /api/v1/customer/privacy/overview`, `POST /api/v1/customer/privacy/requests`, `POST /api/v1/customer/privacy/deletion-request`, `POST /api/v1/customer/privacy/deletion-request/{request_id}/cancel` — Privacy overview, data export, and dependency-hold-aware account deletion.


---

## India PIN Code Lookup (`/api/v1/location/pincodes/{pincode}`)
- `GET /api/v1/location/pincodes/{pincode}` — Validates 6-digit Indian PIN code, queries `IndiaPincodeAPIProvider` with TTL caching, returns `state`, `district`, `offices` (with nullable `latitude`/`longitude`), and `source` attribution (`CC BY-NC 4.0`). Returns `400` on invalid format, `404` when not found, `429` on rate limit, and `502`/`503` on upstream error/unavailable.
