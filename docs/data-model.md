# Database Design & Data Model — AutoInsure AI

**Document Version:** 1.0.0  
**Database Engine:** PostgreSQL 16 + `pgvector`  
**ORM / Migrations:** SQLAlchemy 2.x + Alembic  
**Last Updated:** 2026-11-30  

---

## 1. Global Data Modeling Standards

1. **Primary Keys:** UUIDv7 (preferred for time-ordered B-tree locality) or `UUID` (`gen_random_uuid()`) across all domain tables to prevent sequential ID enumeration (IDOR mitigation). Human-readable references (`claim_number`, `receipt_number`, `ticket_number`) are separate unique display columns.
2. **Timestamps & Timezones:** Every temporal column uses `TIMESTAMPTZ` stored strictly in **UTC**. Display conversion to IST (`Asia/Kolkata`) happens at the presentation layer. `created_at` and `updated_at` are mandatory on mutable tables.
3. **Monetary Precision:** All currency amounts are stored as integer minor units (`BIGINT` **paise** for INR, e.g., `₹12,500.00` -> `1250000`) alongside `currency CHAR(3) DEFAULT 'INR'`. Floating-point (`FLOAT`/`REAL`) is strictly prohibited for financial columns.
4. **Soft Deletion vs. Legal Retention:** Core financial, claim, policy, and audit records are **never hard-deleted**. Soft-deletion uses `deleted_at TIMESTAMPTZ` only where legally permissible (e.g., vehicles with zero claims). Account deletion anonymizes PII while preserving referential integrity.
5. **Anti-Duplication Rule:**
   - Customer identity (email, auth subject) lives in `user_profiles`; insurance profile lives in `customers`. Do not copy customer name/phone into `claims`, `payment_orders`, or `support_tickets`—join via `customer_id` (except immutable point-in-time legal snapshots in `receipts` or `claims.incident_snapshot_json` where historical policy terms at accident date must be frozen).
   - Vehicle specs belong in `vehicles`, not duplicated on every `claims` row.
   - Authoritative policy premium lives in `policies` / `quotes`, never trusted from client payment requests.

---

## 2. Entity-Relationship Diagram (Mermaid)

```mermaid
erDiagram
    user_profiles ||--|| user_roles : "has role"
    user_profiles ||--o{ account_providers : "linked OAuth"
    user_profiles ||--o| customers : "maps 1:1 customer"
    user_profiles ||--o{ session_audit_logs : "logs"
    user_profiles ||--o{ consent_records : "grants"
    user_profiles ||--o{ account_deletion_requests : "requests"

    customers ||--o{ vehicles : "owns"
    customers ||--o{ policies : "holds"
    customers ||--o{ policy_link_requests : "submits"
    customers ||--o{ quotes : "receives"
    customers ||--o{ claims : "files"
    customers ||--o{ documents : "uploads"
    customers ||--o{ payment_orders : "initiates"
    customers ||--o{ notifications : "receives"
    customers ||--o{ support_tickets : "opens"
    customers ||--o{ grievances : "files"
    customers ||--o{ assistance_requests : "requests"
    customers ||--o{ chat_conversations : "chats"

    vehicles ||--o{ policies : "covered by"
    vehicles ||--o{ claims : "involved in"

    policies ||--o{ policy_coverages : "defines"
    policies ||--o{ policy_documents : "attaches"
    policies ||--o{ claims : "claimed under"
    policies ||--o{ payment_orders : "renewed via"

    quotes ||--o{ payment_orders : "purchased via"

    claims ||--o{ claim_events : "audit timeline"
    claims ||--o{ claim_documents : "links"
    claims ||--o{ surveyor_assignments : "assigned"
    claims ||--o{ damage_assessments : "assessed"
    claims ||--o{ repair_updates : "repaired"
    claims ||--o{ model_predictions : "scored by"

    documents ||--o{ claim_documents : "attached to"
    documents ||--o{ document_processing_jobs : "processed by"
    documents ||--o{ document_verification_results : "produces"

    payment_orders ||--o{ payments : "attempts"
    payment_orders ||--o| receipts : "issues"
    payments ||--o{ refunds : "refunded via"

    model_versions ||--o{ model_predictions : "generates"
    model_predictions ||--o{ model_feedback : "evaluated by"
    chat_conversations ||--o{ chat_messages : "contains"
    garages ||--o{ assistance_requests : "dispatched"
```

---

## 3. Detailed Schema Definitions

### 3.1 Identity, Onboarding & Phase 1 Implemented Tables

> **Phase 1 Reconciliation Note:** In Alembic migration `20261130_0001_phase1_identity_onboarding`, `user_profiles` and `customers` from the Phase 0 conceptual model were consolidated into `customer_profiles` (referencing Supabase `auth.users.id`) to avoid duplicating email/password/OAuth credential tables already owned by Supabase Auth, alongside `user_roles`, `consent_records`, `policy_link_requests`, and `auth_audit_events`.

#### `customer_profiles` (Implemented in Phase 1)
| Column | Type | Constraints | Notes |
| :--- | :--- | :--- | :--- |
| `id` | `UUID` | `PK` | Matches Supabase `auth.users.id` |
| `first_name` / `last_name` | `VARCHAR(80)` | `NULL` | Completed during Onboarding Step 1 |
| `display_name` | `VARCHAR(150)` | `NULL` | |
| `date_of_birth` | `DATE` | `NULL` | Optional; validated 18+ if provided |
| `phone_e164` | `VARCHAR(20)` | `UNIQUE, NULL` | Synced once verified via Supabase Auth OTP |
| `phone_verified_at` | `TIMESTAMPTZ` | `NULL` | Server-set only |
| `address_line_1` / `address_line_2` | `VARCHAR(255)` | `NULL` | Onboarding Step 3 |
| `city` / `state` / `postal_code` | `VARCHAR(100/20)` | `NULL` | 6-digit Indian PIN validated when `country_code = 'IN'` |
| `country_code` | `CHAR(2)` | `NOT NULL DEFAULT 'IN'` | |
| `preferred_language` | `VARCHAR(10)` | `NOT NULL DEFAULT 'en'` | `CHECK IN ('en', 'ta')` |
| `avatar_path` | `TEXT` | `NULL` | Private storage path |
| `account_status` | `VARCHAR(32)` | `NOT NULL DEFAULT 'active'` | `active`, `suspended`, `disabled`, `deletion_pending`, `anonymized` |
| `onboarding_step` | `INTEGER` | `NOT NULL DEFAULT 1` | `CHECK BETWEEN 1 AND 5` |
| `onboarding_completed_at` | `TIMESTAMPTZ` | `NULL` | Server-set only |
| `sessions_revoked_after` | `TIMESTAMPTZ` | `NULL` | Rejects JWTs with `iat < sessions_revoked_after` |
| `created_at` / `updated_at` | `TIMESTAMPTZ` | `NOT NULL DEFAULT NOW()` | |

#### `user_profiles` (Conceptual Phase 0 Reference — Consolidated into `customer_profiles` above)
| Column | Type | Constraints | Notes |
| :--- | :--- | :--- | :--- |
| `id` | `UUID` | `PK` | Matches Supabase `auth.users.id` |
| `email` | `CITEXT` | `UNIQUE, NOT NULL` | Normalized case-insensitive email |
| `email_verified` | `BOOLEAN` | `NOT NULL DEFAULT FALSE` | Synced from Supabase Auth |
| `full_name` | `VARCHAR(150)` | `NULL` | Completed during onboarding |
| `avatar_object_key` | `TEXT` | `NULL` | Private storage key |
| `account_status` | `VARCHAR(32)` | `NOT NULL DEFAULT 'active'` | `active`, `suspended`, `disabled`, `deletion_pending`, `anonymized` |
| `onboarding_status` | `VARCHAR(32)` | `NOT NULL DEFAULT 'pending'` | `pending`, `in_progress`, `completed` |
| `mfa_enabled` | `BOOLEAN` | `NOT NULL DEFAULT FALSE` | TOTP enrollment state |
| `sessions_revoked_after` | `TIMESTAMPTZ` | `NULL` | Rejects JWTs issued (`iat`) before this timestamp |
| `last_login_at` | `TIMESTAMPTZ` | `NULL` | |
| `created_at` / `updated_at` | `TIMESTAMPTZ` | `NOT NULL DEFAULT NOW()` | |

#### `user_roles`
| Column | Type | Constraints | Notes |
| :--- | :--- | :--- | :--- |
| `id` | `UUID` | `PK` | |
| `user_id` | `UUID` | `FK -> user_profiles.id, UNIQUE, NOT NULL` | Enforces single primary role per account |
| `role` | `VARCHAR(32)` | `NOT NULL DEFAULT 'customer'` | `customer`, `claims_officer`, `fraud_investigator`, `finance_manager`, `admin` |
| `assigned_by` | `UUID` | `FK -> user_profiles.id, NULL` | NULL for default `customer` signup; admin UUID for staff |
| `assigned_at` | `TIMESTAMPTZ` | `NOT NULL DEFAULT NOW()` | |

#### `account_providers`
| Column | Type | Constraints | Notes |
| :--- | :--- | :--- | :--- |
| `id` | `UUID` | `PK` | |
| `user_id` | `UUID` | `FK -> user_profiles.id, NOT NULL` | |
| `provider` | `VARCHAR(32)` | `NOT NULL` | `email`, `google`, `github`, `microsoft` |
| `provider_subject` | `VARCHAR(255)` | `NOT NULL` | Provider immutable `sub` ID |
| `provider_email` | `CITEXT` | `NULL` | |
| `provider_email_verified` | `BOOLEAN` | `NOT NULL DEFAULT FALSE` | Must be `true` before linking |
| `linked_at` | `TIMESTAMPTZ` | `NOT NULL DEFAULT NOW()` | `UNIQUE(provider, provider_subject)`, `UNIQUE(user_id, provider)` |

#### `session_audit_logs`
| Column | Type | Constraints | Notes |
| :--- | :--- | :--- | :--- |
| `id` | `UUID` | `PK` | |
| `user_id` | `UUID` | `FK -> user_profiles.id, NOT NULL` | |
| `supabase_session_id` | `UUID` | `NULL` | Reference from JWT `session_id` claim |
| `event_type` | `VARCHAR(48)` | `NOT NULL` | `login_success`, `login_failed`, `oauth_link`, `mfa_challenge_failed`, `logout_all`, `token_revoked` |
| `ip_hash` | `CHAR(64)` | `NOT NULL` | Salted SHA-256 of IP for privacy-safe abuse analytics |
| `user_agent` | `VARCHAR(512)` | `NULL` | Truncated browser/OS string |
| `status` | `VARCHAR(24)` | `NOT NULL` | `active`, `revoked`, `expired` |
| `created_at` | `TIMESTAMPTZ` | `NOT NULL DEFAULT NOW()` | Indexed `(user_id, created_at DESC)` |

#### `consent_records`
| Column | Type | Constraints | Notes |
| :--- | :--- | :--- | :--- |
| `id` | `UUID` | `PK` | |
| `user_id` | `UUID` | `FK -> user_profiles.id, NOT NULL` | |
| `consent_type` | `VARCHAR(64)` | `NOT NULL` | `terms_of_service`, `privacy_policy`, `email_marketing`, `sms_alerts`, `whatsapp_alerts`, `ai_assistant_data` |
| `policy_version` | `VARCHAR(32)` | `NOT NULL` | e.g., `2026.1` |
| `granted` | `BOOLEAN` | `NOT NULL` | Append-only consent ledger |
| `ip_hash` | `CHAR(64)` | `NULL` | |
| `recorded_at` | `TIMESTAMPTZ` | `NOT NULL DEFAULT NOW()` | |

#### `account_deletion_requests`
| Column | Type | Constraints | Notes |
| :--- | :--- | :--- | :--- |
| `id` | `UUID` | `PK` | |
| `user_id` | `UUID` | `FK -> user_profiles.id, NOT NULL` | |
| `status` | `VARCHAR(40)` | `NOT NULL` | `requested`, `hold_active_obligations`, `scheduled`, `completed`, `cancelled` |
| `hold_reason` | `TEXT` | `NULL` | e.g., Open claim or pending refund |
| `requested_at` | `TIMESTAMPTZ` | `NOT NULL DEFAULT NOW()` | |
| `completed_at` | `TIMESTAMPTZ` | `NULL` | |

---

### 3.2 Customer, Vehicle & Insurance Tables

#### `customers`
| Column | Type | Constraints | Notes |
| :--- | :--- | :--- | :--- |
| `id` | `UUID` | `PK` | Primary tenant scope ID across customer portal |
| `user_id` | `UUID` | `FK -> user_profiles.id, UNIQUE, NOT NULL` | 1:1 mapping for `customer` role |
| `phone_e164` | `VARCHAR(20)` | `UNIQUE, NULL` | Sensitive PII; e.g., `+919876543210` |
| `phone_verified` | `BOOLEAN` | `NOT NULL DEFAULT FALSE` | Required before claim submission / policy link |
| `date_of_birth` | `DATE` | `NULL` | Sensitive PII |
| `address_line1` | `VARCHAR(255)` | `NULL` | Sensitive PII |
| `address_line2` | `VARCHAR(255)` | `NULL` | |
| `city` | `VARCHAR(100)` | `NULL` | |
| `state` | `VARCHAR(100)` | `NULL` | |
| `postal_code` | `VARCHAR(20)` | `NULL` | e.g., 6-digit Indian PIN |
| `preferred_language` | `VARCHAR(10)` | `NOT NULL DEFAULT 'en'` | `en` or `ta` |
| `profile_completed` | `BOOLEAN` | `NOT NULL DEFAULT FALSE` | Computed server-side |
| `created_at` / `updated_at` | `TIMESTAMPTZ` | `NOT NULL DEFAULT NOW()` | |

#### `vehicles`
| Column | Type | Constraints | Notes |
| :--- | :--- | :--- | :--- |
| `id` | `UUID` | `PK` | |
| `customer_id` | `UUID` | `FK -> customers.id, NOT NULL` | |
| `registration_number` | `VARCHAR(20)` | `NOT NULL` | Normalized uppercase no spaces (`TN09AB1234`) |
| `make` | `VARCHAR(80)` | `NOT NULL` | |
| `model` | `VARCHAR(80)` | `NOT NULL` | |
| `variant` | `VARCHAR(80)` | `NULL` | |
| `manufacturing_year` | `SMALLINT` | `NOT NULL CHECK (manufacturing_year BETWEEN 1980 AND 2030)` | |
| `fuel_type` | `VARCHAR(32)` | `NOT NULL` | `petrol`, `diesel`, `cng`, `ev`, `hybrid` |
| `vehicle_category` | `VARCHAR(32)` | `NOT NULL` | `two_wheeler`, `private_car`, `commercial_ltv`, `commercial_htv` |
| `usage_type` | `VARCHAR(24)` | `NOT NULL DEFAULT 'private'` | `private`, `commercial` |
| `vin_chassis_last5` | `VARCHAR(32)` | `NULL` | Masked/encrypted full VIN if collected; never full unmasked in logs |
| `engine_last5` | `VARCHAR(32)` | `NULL` | |
| `estimated_value_paise` | `BIGINT` | `NULL CHECK (estimated_value_paise >= 0)` | |
| `odometer_km` | `INTEGER` | `NULL CHECK (odometer_km >= 0)` | |
| `rc_document_id` | `UUID` | `FK -> documents.id, NULL` | |
| `verification_status` | `VARCHAR(32)` | `NOT NULL DEFAULT 'unverified'` | `unverified`, `ocr_matched`, `partner_verified`, `mismatch_flagged` |
| `deleted_at` | `TIMESTAMPTZ` | `NULL` | Partial unique index: `UNIQUE(registration_number) WHERE deleted_at IS NULL` (or `(customer_id, registration_number)` if transfer workflow pending; see Edge Cases!) |
| `created_at` / `updated_at` | `TIMESTAMPTZ` | `NOT NULL DEFAULT NOW()` | |

> **Uniqueness Rule on `vehicles.registration_number`:** Global active unique index `UNIQUE(registration_number) WHERE deleted_at IS NULL` prevents two active accounts from registering the same live vehicle simultaneously without an ownership transfer / dispute ticket.

#### `policies`
| Column | Type | Constraints | Notes |
| :--- | :--- | :--- | :--- |
| `id` | `UUID` | `PK` | |
| `customer_id` | `UUID` | `FK -> customers.id, NOT NULL` | |
| `vehicle_id` | `UUID` | `FK -> vehicles.id, NOT NULL` | |
| `policy_number` | `VARCHAR(64)` | `NOT NULL` | `UNIQUE(insurer_code, policy_number)` |
| `insurer_code` | `VARCHAR(64)` | `NOT NULL` | e.g., `PARTNER_DEMO`, `MANUAL_ENTRY` |
| `insurer_name` | `VARCHAR(150)` | `NOT NULL` | |
| `policy_type` | `VARCHAR(32)` | `NOT NULL` | `comprehensive`, `third_party`, `standalone_od` |
| `source_type` | `VARCHAR(32)` | `NOT NULL` | `verified_existing`, `partner_live`, `demonstration_sandbox`, `unverified_manual` |
| `status` | `VARCHAR(32)` | `NOT NULL` | `pending_verification`, `active`, `expiring_soon`, `expired`, `cancelled`, `suspended`, `lapsed` |
| `idv_paise` | `BIGINT` | `NOT NULL CHECK (idv_paise >= 0)` | Insured Declared Value |
| `premium_amount_paise` | `BIGINT` | `NOT NULL CHECK (premium_amount_paise >= 0)` | Total GST-inclusive premium |
| `compulsory_deductible_paise` | `BIGINT` | `NOT NULL DEFAULT 100000` | e.g. ₹1,000 = 100,000 paise |
| `voluntary_deductible_paise` | `BIGINT` | `NOT NULL DEFAULT 0` | |
| `ncb_percentage` | `SMALLINT` | `NOT NULL DEFAULT 0 CHECK (ncb_percentage BETWEEN 0 AND 50)` | |
| `effective_from` | `TIMESTAMPTZ` | `NOT NULL` | Policy inception UTC |
| `effective_to` | `TIMESTAMPTZ` | `NOT NULL CHECK (effective_to > effective_from)` | Policy expiry UTC |
| `cancelled_at` | `TIMESTAMPTZ` | `NULL` | Populated if `status = 'cancelled'` |
| `exclusions_summary` | `JSONB` | `NOT NULL DEFAULT '[]'` | Structured exclusions list |
| `addons_json` | `JSONB` | `NOT NULL DEFAULT '[]'` | e.g., `zero_dep`, `engine_protect`, `rsa` |
| `version` | `INTEGER` | `NOT NULL DEFAULT 1` | Optimistic locking counter |
| `created_at` / `updated_at` | `TIMESTAMPTZ` | `NOT NULL DEFAULT NOW()` | |

#### `policy_coverages`
| Column | Type | Constraints | Notes |
| :--- | :--- | :--- | :--- |
| `id` | `UUID` | `PK` | |
| `policy_id` | `UUID` | `FK -> policies.id, NOT NULL` | |
| `coverage_code` | `VARCHAR(48)` | `NOT NULL` | `own_damage`, `third_party_injury`, `third_party_property`, `pa_owner_driver`, `zero_depreciation`, `roadside_assistance` |
| `coverage_name` | `VARCHAR(120)` | `NOT NULL` | |
| `sum_insured_paise` | `BIGINT` | `NULL` | NULL if unlimited (e.g., statutory TP bodily injury) |
| `deductible_paise` | `BIGINT` | `NOT NULL DEFAULT 0` | |
| `is_included` | `BOOLEAN` | `NOT NULL DEFAULT TRUE` | `UNIQUE(policy_id, coverage_code)` |

#### `policy_link_requests`
Tracks attempts to verify and attach an existing external policy to a customer account (`id`, `customer_id`, `insurer_name`, `policy_number`, `registration_number`, `verification_method`, `status` [`pending_verification`, `verified`, `rejected`, `conflict`], `supporting_document_id`, `reviewed_by`, `created_at`).

#### `quotes`
| Column | Type | Constraints | Notes |
| :--- | :--- | :--- | :--- |
| `id` | `UUID` | `PK` | |
| `customer_id` | `UUID` | `FK -> customers.id, NOT NULL` | |
| `vehicle_id` | `UUID` | `FK -> vehicles.id, NOT NULL` | |
| `source_type` | `VARCHAR(32)` | `NOT NULL` | `partner_live` or `demonstration_sandbox` (never disguised) |
| `insurer_code` | `VARCHAR(64)` | `NOT NULL` | |
| `plan_name` | `VARCHAR(120)` | `NOT NULL` | |
| `policy_type` | `VARCHAR(32)` | `NOT NULL` | |
| `idv_paise` | `BIGINT` | `NOT NULL` | |
| `base_premium_paise` | `BIGINT` | `NOT NULL` | |
| `gst_paise` | `BIGINT` | `NOT NULL` | 18% Indian motor GST |
| `total_premium_paise` | `BIGINT` | `NOT NULL` | Authoritative checkout total |
| `addons_json` | `JSONB` | `NOT NULL DEFAULT '[]'` | |
| `status` | `VARCHAR(32)` | `NOT NULL` | `active`, `expired`, `converted`, `unavailable` |
| `valid_until` | `TIMESTAMPTZ` | `NOT NULL` | |
| `created_at` | `TIMESTAMPTZ` | `NOT NULL DEFAULT NOW()` | |

#### `policy_documents`
Maps `policies.id` <-> `documents.id` (`doc_category`: `policy_schedule`, `endorsement`, `renewal_notice`).

---

### 3.3 Claims & Assessment Tables

#### `claims`
| Column | Type | Constraints | Notes |
| :--- | :--- | :--- | :--- |
| `id` | `UUID` | `PK` | |
| `claim_number` | `VARCHAR(32)` | `UNIQUE, NOT NULL` | e.g., `CLM-2026-000142` |
| `customer_id` | `UUID` | `FK -> customers.id, NOT NULL` | Ownership scope |
| `policy_id` | `UUID` | `FK -> policies.id, NOT NULL` | |
| `vehicle_id` | `UUID` | `FK -> vehicles.id, NOT NULL` | |
| `internal_status` | `VARCHAR(40)` | `NOT NULL` | Full workflow state (`draft` .. `fraud_review_pending` .. `settled` .. `closed` .. `withdrawn`) |
| `customer_status` | `VARCHAR(40)` | `NOT NULL` | Customer-safe projection (`fraud_review_pending` -> `under_review`) |
| `accident_at` | `TIMESTAMPTZ` | `NOT NULL` | Must be `<= NOW()` and within policy `[effective_from, effective_to]` |
| `accident_location` | `VARCHAR(255)` | `NOT NULL` | |
| `accident_lat` / `accident_lng` | `NUMERIC(9,6)` | `NULL` | |
| `accident_type` | `VARCHAR(48)` | `NOT NULL` | `collision`, `theft`, `fire`, `natural_calamity`, `vandalism`, `third_party`, `windshield` |
| `vehicles_involved_count` | `SMALLINT` | `NOT NULL DEFAULT 1 CHECK (vehicles_involved_count >= 1)` | |
| `accident_description` | `TEXT` | `NOT NULL` | |
| `damage_description` | `TEXT` | `NOT NULL` | |
| `injuries_reported` | `BOOLEAN` | `NOT NULL DEFAULT FALSE` | |
| `injury_details` | `TEXT` | `NULL` | Sensitive health/injury note |
| `fir_number` | `VARCHAR(64)` | `NULL` | |
| `police_station` | `VARCHAR(120)` | `NULL` | |
| `customer_estimated_paise` | `BIGINT` | `NULL CHECK (customer_estimated_paise >= 0)` | Garage quote provided by customer |
| `approved_amount_paise` | `BIGINT` | `NULL` | Populated only by `claims_officer` |
| `settled_amount_paise` | `BIGINT` | `NULL` | Populated by `finance_manager` |
| `incident_fingerprint` | `CHAR(64)` | `NOT NULL` | Hash of `(vehicle_id, DATE(accident_at), accident_type)` for duplicate detection |
| `policy_snapshot_json` | `JSONB` | `NOT NULL` | Frozen IDV/deductibles/coverages at accident timestamp |
| `assigned_officer_id` | `UUID` | `FK -> user_profiles.id, NULL` | Internal staff only |
| `fraud_review_flagged` | `BOOLEAN` | `NOT NULL DEFAULT FALSE` | **NEVER exposed to customer APIs** |
| `version` | `INTEGER` | `NOT NULL DEFAULT 1` | Optimistic concurrency control |
| `submitted_at` | `TIMESTAMPTZ` | `NULL` | |
| `created_at` / `updated_at` | `TIMESTAMPTZ` | `NOT NULL DEFAULT NOW()` | |

#### `claim_events` (Append-Only Audit Timeline)
| Column | Type | Constraints | Notes |
| :--- | :--- | :--- | :--- |
| `id` | `UUID` | `PK` | |
| `claim_id` | `UUID` | `FK -> claims.id, NOT NULL` | |
| `actor_user_id` | `UUID` | `FK -> user_profiles.id, NULL` | NULL for system/worker transitions |
| `actor_role` | `VARCHAR(32)` | `NOT NULL` | `customer`, `claims_officer`, `fraud_investigator`, `finance_manager`, `system` |
| `event_type` | `VARCHAR(48)` | `NOT NULL` | `status_changed`, `document_added`, `info_requested`, `surveyor_assigned`, `officer_note`, `fraud_flagged`, `decision_issued` |
| `from_status` / `to_status` | `VARCHAR(40)` | `NULL` | |
| `is_customer_visible` | `BOOLEAN` | `NOT NULL DEFAULT FALSE` | **Critical gate:** Customer API only reads `WHERE is_customer_visible = TRUE` |
| `customer_message` | `TEXT` | `NULL` | Plain-language update safe for customer |
| `internal_payload_json` | `JSONB` | `NULL` | **Never serialized to customer DTOs** |
| `created_at` | `TIMESTAMPTZ` | `NOT NULL DEFAULT NOW()` | |

#### `claim_documents`
Join table `(claim_id, document_id)` with `document_role` (`accident_photo`, `damage_video`, `repair_estimate`, `fir_report`, `driving_licence`, `rc_copy`, `additional_info_response`) and `is_required BOOLEAN`. `UNIQUE(claim_id, document_id)`.

#### `surveyor_assignments`
| Column | Type | Constraints | Notes |
| :--- | :--- | :--- | :--- |
| `id` | `UUID` | `PK` | |
| `claim_id` | `UUID` | `FK -> claims.id, NOT NULL` | |
| `surveyor_name` | `VARCHAR(120)` | `NOT NULL` | |
| `surveyor_licence_no` | `VARCHAR(64)` | `NULL` | IRDAI SLA licence ref |
| `contact_phone_masked` | `VARCHAR(20)` | `NULL` | |
| `scheduled_window_start` / `end` | `TIMESTAMPTZ` | `NULL` | |
| `inspection_mode` | `VARCHAR(24)` | `NOT NULL` | `physical_garage`, `physical_spot`, `digital_remote` |
| `status` | `VARCHAR(32)` | `NOT NULL` | `assigned`, `scheduled`, `completed`, `rescheduled`, `cancelled` |
| `created_at` / `updated_at` | `TIMESTAMPTZ` | `NOT NULL DEFAULT NOW()` | |

#### `damage_assessments`
Staff/surveyor assessment record (`id`, `claim_id`, `surveyor_assignment_id`, `assessed_by_user_id`, `parts_breakdown_json`, `labour_paise`, `parts_paise`, `depreciation_paise`, `deductible_paise`, `net_recommended_paise`, `customer_summary_text`, `internal_notes` [internal-only], `created_at`).

---

### 3.4 Document & OCR Tables

#### `documents`
| Column | Type | Constraints | Notes |
| :--- | :--- | :--- | :--- |
| `id` | `UUID` | `PK` | |
| `customer_id` | `UUID` | `FK -> customers.id, NOT NULL` | |
| `document_type` | `VARCHAR(48)` | `NOT NULL` | `rc_book`, `driving_licence`, `policy_pdf`, `accident_photo`, `damage_video`, `repair_estimate`, `fir_copy`, `profile_avatar`, `other` |
| `original_filename` | `VARCHAR(255)` | `NOT NULL` | Sanitized display filename |
| `declared_mime_type` | `VARCHAR(100)` | `NOT NULL` | |
| `detected_mime_type` | `VARCHAR(100)` | `NULL` | Verified via magic bytes |
| `file_size_bytes` | `BIGINT` | `NOT NULL CHECK (file_size_bytes > 0)` | |
| `sha256_checksum` | `CHAR(64)` | `NULL` | Used for duplicate file detection per customer |
| `perceptual_hash` | `CHAR(64)` | `NULL` | Image pHash for fraud/duplicate photo detection (internal) |
| `storage_bucket` | `VARCHAR(100)` | `NOT NULL` | |
| `object_key` | `TEXT` | `UNIQUE, NOT NULL` | Moves from `quarantine/` -> `verified/` |
| `processing_status` | `VARCHAR(32)` | `NOT NULL DEFAULT 'upload_pending'` | `upload_pending`, `uploaded`, `scanning_malware`, `malware_quarantined`, `ocr_processing`, `ocr_completed`, `ocr_low_confidence`, `verified`, `rejected`, `failed`, `deleted` |
| `malware_scan_status` | `VARCHAR(24)` | `NOT NULL DEFAULT 'pending'` | `pending`, `clean`, `infected`, `scan_error` |
| `page_count` | `SMALLINT` | `NULL` | Enforces PDF page limits |
| `retention_locked` | `BOOLEAN` | `NOT NULL DEFAULT FALSE` | True when linked to active/settled claim |
| `deleted_at` | `TIMESTAMPTZ` | `NULL` | |
| `created_at` / `updated_at` | `TIMESTAMPTZ` | `NOT NULL DEFAULT NOW()` | |

#### `document_processing_jobs`
Tracks Celery job attempts (`id`, `document_id`, `job_type` [`malware_scan`, `ocr_extract`, `thumbnail`], `celery_task_id`, `status` [`queued`, `running`, `succeeded`, `failed`, `dlq`], `attempt_count`, `error_code`, `started_at`, `finished_at`).

#### `document_verification_results`
Stores PaddleOCR output safely (`id`, `document_id`, `ocr_engine_version`, `detected_language`, `mean_confidence NUMERIC(4,3)`, `extracted_fields_json` [masked PII, e.g., registration_no, dates, estimate total], `raw_text_redacted` [Aadhaar/PAN patterns scrubbed], `mismatch_flags_json`, `is_blurry_or_rotated`, `verified_by_user_id`, `created_at`).

---

### 3.5 Payment & Reconciliation Tables

#### `payment_orders`
| Column | Type | Constraints | Notes |
| :--- | :--- | :--- | :--- |
| `id` | `UUID` | `PK` | |
| `customer_id` | `UUID` | `FK -> customers.id, NOT NULL` | |
| `target_type` | `VARCHAR(32)` | `NOT NULL` | `policy_renewal`, `quote_purchase` |
| `target_id` | `UUID` | `NOT NULL` | References `policies.id` or `quotes.id` |
| `idempotency_key` | `VARCHAR(128)` | `NOT NULL` | `UNIQUE(customer_id, idempotency_key)` |
| `gateway` | `VARCHAR(32)` | `NOT NULL DEFAULT 'razorpay'` | |
| `gateway_order_id` | `VARCHAR(64)` | `UNIQUE, NULL` | Razorpay `order_...` |
| `gateway_qr_id` | `VARCHAR(64)` | `UNIQUE, NULL` | Razorpay `qr_...` for Dynamic QR |
| `qr_image_url` | `TEXT` | `NULL` | |
| `amount_paise` | `BIGINT` | `NOT NULL CHECK (amount_paise > 0)` | Server-computed authoritative amount |
| `currency` | `CHAR(3)` | `NOT NULL DEFAULT 'INR'` | |
| `method_hint` | `VARCHAR(32)` | `NULL` | `upi_intent`, `upi_qr`, `card`, `netbanking`, `wallet`, `emi` |
| `status` | `VARCHAR(32)` | `NOT NULL DEFAULT 'created'` | `created`, `attempted`, `pending_confirmation`, `paid`, `partially_refunded`, `refunded`, `failed`, `expired`, `cancelled`, `reconciliation_mismatch` |
| `expires_at` | `TIMESTAMPTZ` | `NOT NULL` | QR / order checkout expiry |
| `version` | `INTEGER` | `NOT NULL DEFAULT 1` | Optimistic locking |
| `created_at` / `updated_at` | `TIMESTAMPTZ` | `NOT NULL DEFAULT NOW()` | |

#### `payments`
| Column | Type | Constraints | Notes |
| :--- | :--- | :--- | :--- |
| `id` | `UUID` | `PK` | |
| `payment_order_id` | `UUID` | `FK -> payment_orders.id, NOT NULL` | |
| `customer_id` | `UUID` | `FK -> customers.id, NOT NULL` | |
| `gateway_payment_id` | `VARCHAR(64)` | `UNIQUE, NOT NULL` | Razorpay `pay_...` |
| `method` | `VARCHAR(32)` | `NULL` | `upi`, `card`, `netbanking`, `wallet`, `emi` |
| `method_details_masked` | `JSONB` | `NULL` | e.g., `{"vpa_masked": "kar***@okaxis"}` or `{"card_last4": "4242"}` (never full PAN/CVV) |
| `amount_paise` | `BIGINT` | `NOT NULL` | Verified against `payment_orders.amount_paise` |
| `currency` | `CHAR(3)` | `NOT NULL` | Must equal `'INR'` |
| `status` | `VARCHAR(24)` | `NOT NULL` | `created`, `authorized`, `captured`, `failed`, `refunded` |
| `verified_via` | `VARCHAR(32)` | `NOT NULL` | `webhook`, `server_verify`, `reconciliation_job` |
| `failure_code` / `failure_reason` | `VARCHAR(128)` / `TEXT` | `NULL` | |
| `captured_at` | `TIMESTAMPTZ` | `NULL` | |
| `created_at` / `updated_at` | `TIMESTAMPTZ` | `NOT NULL DEFAULT NOW()` | |

#### `payment_webhook_events`
| Column | Type | Constraints | Notes |
| :--- | :--- | :--- | :--- |
| `id` | `UUID` | `PK` | |
| `gateway` | `VARCHAR(32)` | `NOT NULL DEFAULT 'razorpay'` | |
| `gateway_event_id` | `VARCHAR(128)` | `UNIQUE, NOT NULL` | Razorpay `X-Razorpay-Event-Id` for idempotency |
| `event_type` | `VARCHAR(64)` | `NOT NULL` | e.g., `payment.captured`, `qr_code.paid`, `refund.processed` |
| `signature_valid` | `BOOLEAN` | `NOT NULL` | Recorded before processing; invalid rejected 400 |
| `payload_sha256` | `CHAR(64)` | `NOT NULL` | |
| `payload_json` | `JSONB` | `NOT NULL` | Redacted if sensitive |
| `processing_status` | `VARCHAR(24)` | `NOT NULL` | `received`, `processed`, `ignored_duplicate`, `failed` |
| `error_message` | `TEXT` | `NULL` | |
| `received_at` | `TIMESTAMPTZ` | `NOT NULL DEFAULT NOW()` | |
| `processed_at` | `TIMESTAMPTZ` | `NULL` | |

#### `refunds`
`id`, `payment_id (FK)`, `payment_order_id (FK)`, `customer_id (FK)`, `gateway_refund_id (UNIQUE)`, `amount_paise`, `reason`, `status` (`initiated`, `processed`, `failed`), `initiated_by`, `processed_at`, `created_at`.

#### `receipts`
`id`, `receipt_number (UNIQUE, e.g. RCP-2026-00001)`, `payment_order_id (FK, UNIQUE)`, `payment_id (FK)`, `customer_id (FK)`, `tax_invoice_snapshot_json` (immutable GST/customer billing snapshot), `pdf_object_key`, `issued_at`.

---

### 3.6 Services, Notifications & Support Tables

- **`garages`**: `id`, `name`, `city`, `state`, `address`, `lat`, `lng`, `phone`, `supported_insurers_json`, `is_cashless_verified (BOOLEAN)`, `is_active`, `verified_at`.
- **`repair_updates`**: `id`, `claim_id (FK)`, `garage_id (FK, NULL)`, `stage` (`approved_for_repair`, `vehicle_dropped`, `parts_ordered`, `repair_in_progress`, `quality_check`, `ready_for_delivery`, `delivered`), `notes_customer`, `estimated_completion_date`, `created_at`.
- **`assistance_requests`**: `id`, `request_number (UNIQUE)`, `customer_id (FK)`, `vehicle_id (FK)`, `policy_id (FK, NULL)`, `service_type` (`towing`, `battery`, `flat_tire`, `fuel`, `minor_repair`), `pickup_location`, `lat`, `lng`, `status` (`requested`, `dispatched`, `en_route`, `arrived`, `in_progress`, `completed`, `cancelled`), `assigned_garage_id (FK, NULL)`, `eta_minutes`, `created_at`, `updated_at`.
- **`notifications`**: `id`, `customer_id (FK)`, `channel` (`in_app`, `email`, `sms`, `whatsapp`), `event_type`, `dedup_key (UNIQUE per channel/customer)`, `title`, `body`, `action_url`, `delivery_status` (`pending`, `sent`, `delivered`, `failed`, `suppressed_opt_out`), `read_at`, `created_at`.
- **`notification_preferences`**: `customer_id (PK/FK)`, `email_claims`, `email_payments`, `email_renewals`, `sms_critical`, `whatsapp_updates`, `marketing_opt_in`, `updated_at`.
- **`support_tickets`**: `id`, `ticket_number (UNIQUE)`, `customer_id (FK)`, `category`, `related_entity_type`, `related_entity_id`, `subject`, `description`, `callback_requested`, `callback_slot`, `status` (`open`, `acknowledged`, `in_progress`, `awaiting_customer`, `escalated`, `resolved`, `closed`), `priority`, `csat_rating`, `created_at`, `updated_at`.
- **`ticket_messages`**: `id`, `ticket_id (FK)`, `sender_user_id (FK)`, `sender_role`, `message_body`, `attachment_document_id (FK, NULL)`, `created_at`.
- **`grievances`**: `id`, `grievance_number (UNIQUE)`, `customer_id (FK)`, `claim_id (FK, NULL)`, `support_ticket_id (FK, NULL)`, `severity`, `description`, `status` (`open`, `acknowledged`, `in_progress`, `escalated`, `resolved`, `closed`), `sla_ack_due_at`, `sla_resolution_due_at`, `escalated_at`, `resolution_summary`, `created_at`, `updated_at`.

---

### 3.7 AI, ML, Governance & Audit Tables

- **`model_versions`**: `id`, `model_name` (`claim_amount_xgb`, `fraud_iso_forest`, `reserve_statsmodels`, `insuremate_llm`), `version_tag`, `artifact_uri`, `metrics_json`, `is_active`, `deployed_at`.
- **`model_predictions`**: `id`, `model_version_id (FK)`, `target_type` (`claim`, `portfolio`), `target_id (UUID, NULL)`, `customer_id (UUID, NULL)`, `prediction_type` (`claim_amount`, `fraud_anomaly`, `reserve_forecast`), `visibility` (`customer_advisory`, `internal_only`), `predicted_value_paise`, `lower_bound_paise`, `upper_bound_paise`, `anomaly_score`, `explanation_json` (SHAP top factors), `created_at`. **Note:** `customer_advisory` ONLY allowed for `claim_amount`.
- **`model_feedback`**: `id`, `model_prediction_id (FK)`, `claim_id (FK, NULL)`, `actual_settled_paise`, `reviewer_user_id (FK)`, `feedback_label`, `notes`, `created_at`.
- **`chat_conversations`**: `id`, `customer_id (FK)`, `title`, `language` (`en`, `ta`), `deleted_at`, `created_at`, `updated_at`.
- **`chat_messages`**: `id`, `conversation_id (FK)`, `customer_id (FK)`, `sender` (`customer`, `assistant`, `system`), `content`, `cited_entities_json`, `feedback_score` (`-1`, `1`, `NULL`), `escalated_ticket_id (FK, NULL)`, `created_at`.
- **`agent_runs`**: `id`, `customer_id (FK, NULL)`, `conversation_id (FK, NULL)`, `model_name`, `tools_invoked_json`, `latency_ms`, `token_count_in`, `token_count_out`, `fallback_used`, `guardrail_triggered`, `created_at`.
- **`audit_logs`** (Append-Only): `id`, `actor_user_id`, `actor_role`, `action` (e.g., `claim.submitted`, `document.download_url_issued`, `role.changed`, `payment.verified`, `account.deletion_requested`), `resource_type`, `resource_id`, `customer_scope_id`, `metadata_json` (scrubbed of secrets/raw PII), `request_id`, `ip_hash`, `created_at`.
- **`idempotency_keys`**: `id`, `customer_id`, `endpoint`, `idempotency_key`, `request_hash`, `response_status`, `response_body_json`, `locked_until`, `created_at`, `expires_at`. `UNIQUE(customer_id, endpoint, idempotency_key)`.

---

## 4. Indexing Strategy & Ephemeral Redis Keys

- **Ephemeral OTP Challenges (Redis):** Mobile OTP challenges (`otp:mobile:{user_id}`) live in Redis (hashed OTP, `300s` TTL, attempt counter `max 5`, resend cooldown) rather than persisting short-lived plaintext/OTP rows in PostgreSQL.

1. **Tenant & Ownership Hot Paths:** Composite B-tree indexes `(customer_id, created_at DESC)` on `claims`, `policies`, `documents`, `payment_orders`, `notifications`, `support_tickets`, `chat_conversations`.
2. **Lookup & Deduplication Indexes:**
   - `UNIQUE(registration_number) WHERE deleted_at IS NULL` on `vehicles`.
   - `UNIQUE(insurer_code, policy_number)` on `policies`.
   - `INDEX(incident_fingerprint)` on `claims`.
   - `UNIQUE(gateway_event_id)` on `payment_webhook_events`.
   - `INDEX(customer_id, read_at) WHERE read_at IS NULL` on `notifications` (fast unread badge count).
3. **Vector Search (`pgvector`):** `knowledge_chunks (id, language, category, title, content, embedding VECTOR(768))` with HNSW index for InsureMate FAQ/glossary retrieval.

---

## 5. Ownership, Row Level Security (RLS) & Retention Rules

### 5.1 PostgreSQL RLS Policy Pattern (Applied to All Customer-Owned Tables)
```sql
ALTER TABLE claims ENABLE ROW LEVEL SECURITY;

CREATE POLICY customer_own_claims ON claims
  FOR ALL
  USING (
    current_setting('app.current_role', true) IN ('claims_officer', 'fraud_investigator', 'finance_manager', 'admin')
    OR customer_id = NULLIF(current_setting('app.current_customer_id', true), '')::uuid
  );
```
*(Note: Staff column exclusions are additionally enforced in FastAPI service queries and Pydantic response models so `fraud_investigator` / `finance_manager` columns never load into customer serializers).*

### 5.2 Sensitive Fields Classification
- **Tier 1 (Restricted PII / Regulated):** `phone_e164`, `date_of_birth`, `address_*`, `vin_chassis_last5`, `injury_details`, `raw_text_redacted` (OCR), `method_details_masked`, `ip_hash`. Encrypted at rest; masked in logs/Sentry.
- **Tier 2 (Confidential Internal Only):** `claims.fraud_review_flagged`, `claims.assigned_officer_id`, `claim_events.internal_payload_json`, `model_predictions` where `visibility = 'internal_only'`, `damage_assessments.internal_notes`.

### 5.3 Data Deletion & Retention Schedule
| Data Category | Customer Deletion Behavior | Minimum Retention Rule (Provisional — Pending Legal OQ-04) |
| :--- | :--- | :--- |
| **User profile & contact PII** | Anonymized (`email = deleted_<uuid>@redacted.local`, name/phone/address nulled) once active holds clear | Immediately upon verified eligible deletion request |
| **Orphaned / rejected draft documents** | Hard deleted from object storage + soft deleted in DB | 30 days (or immediately on user delete if not linked to claim) |
| **Claims, claim_events, receipts, payment_orders, payments** | **Retained** with customer PII anonymized | 7–10 years statutory insurance/tax/audit retention |
| **Audit logs & consent_records** | **Immutable / Retained** | 7–10 years |
| **Chat conversations** | Soft-deleted immediately on user request; purged after 30 days | 30 days (unless linked to escalated support ticket) |

---

## 6. Migration Principles (Alembic)

1. Never edit an already-applied migration file; always create a forward migration.
2. Follow expand-and-contract for breaking schema changes (add nullable column -> backfill -> add constraint -> drop old column in later release).
3. Test both `alembic upgrade head` and `alembic downgrade -1` in CI against an ephemeral PostgreSQL 16 container.
4. Explicitly define `CHECK` constraints, `NOT NULL`, and named foreign keys (`naming_convention`) in SQLAlchemy `MetaData`.

---

## 7. Phase 2 Implemented Schema Additions (`20261130_0002_phase2_dashboard_profile_avatar.py`)

- **`customer_profiles` extensions:** Added `avatar_mime_type` (`VARCHAR(64)`), `avatar_size_bytes` (`INTEGER`), `avatar_updated_at` (`TIMESTAMPTZ`).
- **`vehicles`, `policies`, `claims`, `notifications`:** Implemented normalized read-model tables with customer ownership foreign keys to `customer_profiles.id` (`ON DELETE CASCADE`), partial unique `uq_vehicles_active_reg` (`WHERE deleted_at IS NULL`), composite indexes (`ix_vehicles_customer_active`, `ix_policies_customer_status_expiry`, `ix_claims_customer_status`, `ix_notifications_customer_read_created`), PostgreSQL RLS `SELECT` policies (`customer_id = auth.uid()`), and column-level `GRANT SELECT` on `claims` that explicitly excludes `fraud_review_flagged` and `internal_status` from the `authenticated` DB role. Dashboard policy summary retrieval orders `active`/`expiring_soon` records ahead of historical `expired` rows so prior-year history never truncates active policies.
- **`customer_activity_events` (New Dedicated Feed Table):** Separates customer-facing account timeline (`profile_updated`, `avatar_updated`, `avatar_removed`, `onboarding_completed`, `policy_linked`, `claim_submitted`, etc.) from security-only `auth_audit_events`. Includes cursor index `ix_activity_events_customer_time (customer_id, occurred_at, id)` and partial `uq_activity_events_customer_dedup (customer_id, dedup_key) WHERE dedup_key IS NOT NULL`.
- **`avatar_upload_sessions`:** Tracks `upload_pending` -> `verified` / `replaced` / `removed` / `expired` / `failed` private upload sessions under `{user_id}/{uuid}.{ext}` inside private bucket `customer-avatars` with Supabase `storage.objects` RLS prefix policies (`(storage.foldername(name))[1] = auth.uid()::text`).

---

## 8. Phase 3 Implemented Schema Additions (`20261130_0003_phase3_vehicles_and_policies.py`)

```mermaid
erDiagram
    CUSTOMER_PROFILES ||--o{ VEHICLES : owns
    VEHICLES ||--o{ VEHICLE_DOCUMENTS : stores
    VEHICLES ||--o{ VEHICLE_VERIFICATION_RECORDS : verifies
    INSURERS ||--o{ POLICIES : issues
    VEHICLES ||--o{ POLICY_VEHICLE_ASSOCIATIONS : linked_in
    POLICIES ||--o{ POLICY_VEHICLE_ASSOCIATIONS : covers
    POLICIES ||--o{ POLICY_COVERAGES : defines
    POLICIES ||--o{ POLICY_ADDONS : includes
    POLICIES ||--o{ POLICY_EXCLUSIONS : states
    POLICIES ||--o{ POLICY_DOCUMENTS : provides
    POLICIES ||--o{ RENEWAL_REQUESTS : targets
    POLICIES ||--o{ POLICY_CHANGE_REQUESTS : requests_change
    POLICIES ||--o{ POLICY_CANCELLATION_REQUESTS : requests_cancel
    VEHICLES ||--o{ INSURANCE_QUOTES : quoted_for
    INSURANCE_QUOTES ||--o{ INSURANCE_PROPOSALS : converts_to
```

- **`vehicles` extensions & column-level security:** Added `display_registration_number`, `registration_state`, `body_type`, `engine_cc`, `transmission`, `odometer_km`, `purchase_date`, `estimated_value_paise` (`BigInteger`), `vin_masked`, `vin_encrypted`, `chassis_hash`, `chassis_encrypted`, `engine_hash`, `engine_encrypted`, `vehicle_description`, `vehicle_status`, `verification_source`, `ownership_declaration`, and `archived_at`. PostgreSQL migration revokes default `vehicles` privileges from `authenticated` and grants column-scoped `SELECT` explicitly excluding `vin_encrypted`, `chassis_encrypted`, and `engine_encrypted`.
- **`policies` extensions (`BigInteger` INR paise):** Added `insurer_id` (FK to `insurers`), `policy_number_masked`, `product_name`, `insurer_raw_status`, `verification_status`, `information_source`, `tax_paise`, `total_premium_paise`, `compulsory_deductible_paise`, `voluntary_deductible_paise`, `ncb_percentage`, `currency`, `insurer_contact_json`, `provider_reference`, `issue_date`, and `verified_at`.
- **`insurers` & Policy Sub-Entities:** Created `insurers` (`provider_code`, `display_name`, `integration_status`, `supported_capabilities`), `policy_coverages` (distinguishing `covered`, `not_covered`, `unavailable`, `unknown`, `not_applicable`), `policy_addons`, `policy_exclusions`, `policy_documents` (separate official insurer documents vs customer/system summaries with SHA-256 checksum & private storage path), and `policy_vehicle_associations` (`UNIQUE(policy_id, vehicle_id)` supporting active/historical policy-vehicle linkage).
- **Document Vault & Verification Audit:** Created `vehicle_documents` (quarantine-to-verified private storage metadata, `checksum_sha256`, `scan_status`, `verification_status`, `retention_locked`, `deleted_at`) inside private bucket `customer-documents` (`(storage.foldername(name))[1] = auth.uid()::text`) and `vehicle_verification_records`.
- **Workflow & Quote/Proposal Lifecycle Tables:** Created `renewal_requests` (explicit idempotency key, `uq_renewal_requests_idempotency`, & state machine), `policy_change_requests` (`change_type`, `proposed_data_json`, `supporting_document_refs`, `request_status`), `policy_cancellation_requests` (`refund_amount_paise` nullable, `refund_status`, `terms_acknowledged`), `insurance_quotes` (explicit `source_type` & immutable `coverage_snapshot_json`/`addons_snapshot_json`/`exclusions_snapshot_json` with expiry timestamp), and `insurance_proposals` (`UNIQUE(customer_id, idempotency_key)`, separated `payment_reference` and `issuance_status`, optional `issued_policy_id`). Every customer-owned table enables PostgreSQL RLS (`customer_id = auth.uid()`).

### Phase 3 Audit Hardening Migration (`20261130_0004_phase3_audit_hardening.py`)
- Added `sha256_checksum` (`VARCHAR(64)`) to `policy_documents`, created `ix_vehicles_active_chassis` index on `vehicles(chassis_hash)` for fast duplicate chassis verification, and added `uq_renewal_requests_idempotency (customer_id, idempotency_key)` on `renewal_requests`.

---

## 9. Phase 4 Implemented Claims Schema (`20261130_0005_phase4_claims_system.py`)

```mermaid
erDiagram
    CUSTOMER_PROFILES ||--o{ CLAIMS : files
    VEHICLES ||--o{ CLAIMS : involves
    POLICIES ||--o{ CLAIMS : claimed_under
    CLAIMS ||--o{ CLAIM_DAMAGE_DETAILS : lists
    CLAIMS ||--o{ CLAIM_DOCUMENTS : attaches
    CLAIMS ||--o{ CLAIM_EVENTS : records
    CLAIMS ||--o{ CLAIM_INFORMATION_REQUESTS : requests
    CLAIM_INFORMATION_REQUESTS ||--o{ CLAIM_INFORMATION_RESPONSES : answered_by
    CLAIMS ||--o{ CLAIM_ASSESSMENTS : evaluated_in
    CLAIMS ||--o{ CLAIM_DECISIONS : decided_by
    CLAIMS ||--o{ CLAIM_SETTLEMENTS : settled_via
    CLAIMS ||--o{ CLAIM_CORRECTION_REQUESTS : amended_via
    CLAIMS ||--o{ CLAIM_PROVIDER_EVENTS : synced_from
```

- **`claims` extensions:** Extended `claims` with `insurer_id`, `insurer_claim_reference`, `insurer_registration_status`, `claim_type`, `accident_timezone`, `reported_at`, `accident_description`, `accident_location_address`, `accident_city`, `accident_state`, `accident_postal_code`, `accident_country`, `latitude`/`longitude` (strictly gated on `location_consent_granted`), `circumstances_json`, `third_party_details_json`, `eligibility_evaluation_status`, `eligibility_notes`, `customer_estimated_amount_paise` (`BigInteger`), `currency`, `declaration_accepted`, `declaration_version`, `declaration_accepted_at`, `draft_step`, `idempotency_key`, `version` (optimistic concurrency), and `uq_claims_customer_idempotency`. PostgreSQL `GRANT SELECT (...) ON claims TO authenticated` continues excluding `internal_status` and `fraud_review_flagged`.
- **Phase 4 Claim Sub-Tables:** Created `claim_damage_details`, `claim_documents` (quarantine-to-verified private evidence vault with `submission_version`, `retention_locked`, `sha256_checksum`), `claim_events` (append-only timeline with `is_customer_visible` + `uq_claim_events_dedup`), `claim_information_requests`, `claim_information_responses`, `claim_assessments` (separating `ai_indicative` from `surveyor_assessment`/`insurer_assessment`), `claim_decisions`, `claim_settlements` (`BigInteger` paise), `claim_correction_requests`, and `claim_provider_events` (`uq_claim_provider_event_id`, service-role only). All 9 customer-owned tables enforce PostgreSQL RLS (`customer_id = auth.uid()`).

---

## 10. Phase 5 Implemented Document Intelligence & ML Prediction Schema (`20261130_0007_phase5_documents_and_ml.py`)

- **`documents`**: Unified private document vault (`id`, `customer_id`, `claim_id`, `vehicle_id`, `policy_id`, `document_type`, `original_filename`, `storage_object_key` UNIQUE, `content_type`, `file_size`, `file_hash`, `page_count`, `upload_status`, `processing_status`, `verification_status`, `malware_scan_status`, `predicted_document_type`, `classification_confidence`, `classification_mismatch`, `retention_locked`).
- **`document_processing_jobs`**: Idempotent async OCR/verification job queue (`idempotency_key` UNIQUE, `attempt_count`, `maximum_attempts`, `failure_category`, `safe_error_message`).
- **`document_ocr_results`**: Stores `ocr_provider`, `model_version`, `language`, `extracted_text_redacted` (Aadhaar/PAN/email scrubbed), `page_count`, `processing_duration_ms`, `mean_confidence`, `pages_metadata_json`.
- **`document_extracted_fields`**: Field-level OCR values, `confidence`, `page_number`, `bounding_coordinates_json`, `validation_status`, `review_status`.
- **`document_verification_results`**: Cross-document consistency & verification records (`automated_checks_passed`, `mismatch_detected`, `low_confidence`, `review_required`, `source_verification_pending`, `verified_by_authorized_reviewer`, `verified_by_authorized_provider`, `rejected`, `verification_unavailable`).
- **`document_correction_requests`**: Customer correction/replacement request records.
- **`claim_document_requirements`**: Dynamic rule-traceable checklist per claim (`required`, `not_required`, `missing`, `uploaded`, `processing`, `review_required`, `accepted`, `rejected`).
- **`claim_model_versions`**: Model registry (`version` UNIQUE, `algorithm`, `artifact_reference`, `feature_schema_version`, `training_dataset_reference`, `metrics_json`, `deployment_status`). `REVOKE ALL` from `authenticated`.
- **`claim_predictions` / `claim_prediction_explanations` / `claim_prediction_outcomes`**: Historical predictions (integer `paise`, conformal `[lower_estimate_paise, upper_estimate_paise]`, `is_stale`, `claim_version_at_prediction`), SHAP feature attributions, and actual-vs-predicted outcome tracking.
  - *Audit Note (`P5-AUD-11`):* `claim_predictions.feature_snapshot_json` currently stores `customer_estimated_amount_inr` as a float INR value for ML pipeline compatibility, while authoritative monetary prediction columns (`predicted_amount_paise`, `lower_estimate_paise`, `upper_estimate_paise`) and `claim_prediction_outcomes` use integer `BIGINT` paise. Standardizing `feature_snapshot_json` to integer paise is tracked for post-audit cleanup.
- **RLS:** All 10 customer-scoped tables enforce `ALTER TABLE ... ENABLE ROW LEVEL SECURITY` and `customer_id = auth.uid()`.

---

## 11. Phase 6 Implemented Payment & Reconciliation Schema (`20261130_0008_phase6_payments.py`)

- **`premium_obligations`**: Authoritative server-derived payment obligations (`id`, `customer_id`, `policy_id`, `renewal_request_id`, `quote_id`, `obligation_type` [`policy_premium`, `renewal_premium`, `endorsement_premium`, `quote_proposal`], `base_premium_paise`, `tax_paise`, `discount_paise`, `amount_paise` `BIGINT > 0`, `currency` `'INR'`, `status` [`unpaid`, `payment_pending`, `paid`, `failed`, `overdue`, `waived`, `cancelled`], `due_at`).
- **`payment_orders`**: Gateway checkout orders (`id`, `customer_id`, `premium_obligation_id`, `gateway`, `gateway_order_id` UNIQUE, `idempotency_reference` with `uq_payment_orders_customer_idempotency`, `amount_paise` `BIGINT > 0`, `currency`, `order_status`, `qr_enabled`, `upi_intent_enabled`, `expires_at`).
- **`payment_attempts`**: Per-checkout attempt audit (`id`, `payment_order_id`, `customer_id`, `attempt_number`, `gateway_payment_id`, `payment_method_category`, `attempt_status`, `failure_category`).
- **`payments`**: Authoritative captured/settled payment records (`id`, `payment_order_id`, `premium_obligation_id`, `customer_id`, `gateway`, `gateway_payment_id` UNIQUE, `payment_method`, `method_details_masked_json`, `amount_paise` `BIGINT > 0`, `refunded_amount_paise` `BIGINT >= 0` with `ck_payments_refunded_lte_amount`, `currency`, `payment_status`, `merchant_settlement_status` [defaults to `'pending'`], `verified_via`, `captured_at`). Concurrent refund updates acquire `SELECT ... FOR UPDATE` (`P6-AUD-01`, `P6-AUD-06`).
- **`payment_webhook_events`**: Durable webhook inbox (`gateway`, `gateway_event_id` with `uq_payment_webhook_gateway_event`, `event_type`, `signature_verification_status`, `processing_status` [`received`, `processed`, `ignored_duplicate`, `failed`, `retrying`], `payload_sha256`, `safe_summary_json`, `attempt_count`, `safe_failure_category`, `processed_at`). `REVOKE ALL FROM PUBLIC, anon, authenticated`.
- **`refunds`**: Customer-requested & staff-approved refunds (`id`, `customer_id`, `payment_id`, `gateway_refund_id` UNIQUE, `requested_amount_paise` `BIGINT > 0`, `currency`, `refund_status` [`requested`, `approved`, `refund_pending`, `processing`, `completed`, `failed`, `rejected`], `reason`, `authorized_by`, `idempotency_reference` with `uq_refunds_customer_idem`).
- **`payment_receipts`**: Immutable payment receipt metadata (`id`, `payment_id` UNIQUE, `customer_id`, `receipt_number` UNIQUE, `storage_object_key`, `snapshot_json`, `issued_at`). Explicitly labeled as a Payment Receipt, never a fabricated insurer GST tax invoice.
- **`payment_audit_events`**: Append-only financial audit trail (`id`, `customer_id`, `payment_order_id`, `payment_id`, `refund_id`, `event_type`, `actor_type`, `actor_id`, `details_json`, `created_at`).
- **RLS:** PostgreSQL RLS enabled with `customer_id = auth.uid()` `SELECT` policies on all 7 customer-owned tables (`premium_obligations`, `payment_orders`, `payment_attempts`, `payments`, `refunds`, `payment_receipts`, `payment_audit_events`), and `REVOKE ALL` enforced on `payment_webhook_events`.

---

## 12. Phase 7 Implemented Services, Repair, Roadside & Support Schema (`20261130_0009_phase7_services_and_support.py`)

```mermaid
erDiagram
    GARAGES ||--o{ GARAGE_SERVICES : offers
    GARAGES ||--o{ INSURER_GARAGE_NETWORKS : affiliated_with
    CLAIMS ||--o{ REPAIR_JOBS : repaired_via
    REPAIR_JOBS ||--o{ REPAIR_EVENTS : logs
    REPAIR_JOBS ||--o{ REPAIR_ESTIMATES : priced_by
    REPAIR_JOBS ||--o{ REPAIR_APPROVALS : authorized_by
    REPAIR_JOBS ||--o| VEHICLE_DELIVERIES : handed_over
    CLAIMS ||--o{ SURVEYOR_ASSIGNMENTS : assigned_to
    CLAIMS ||--o{ SURVEYOR_APPOINTMENTS : inspected_at
    VEHICLES ||--o{ ROADSIDE_ASSISTANCE_REQUESTS : requests
    ROADSIDE_ASSISTANCE_REQUESTS ||--o{ ROADSIDE_PROVIDER_ASSIGNMENTS : dispatched_to
    ROADSIDE_ASSISTANCE_REQUESTS ||--o{ ROADSIDE_SERVICE_EVENTS : tracks
    SUPPORT_TICKETS ||--o{ SUPPORT_TICKET_MESSAGES : contains
    SUPPORT_TICKETS ||--o{ SUPPORT_TICKET_ATTACHMENTS : attaches
```

- **Garage Directory (`garages`, `garage_services`, `insurer_garage_networks`):** Stores verified directory entries, service capabilities, and time-bounded insurer cashless affiliations (`network_status`, `effective_from`, `effective_to`, `verification_source`, `last_verified_at`). Read-only to `authenticated`.
- **Repair & Surveyor (`repair_jobs`, `repair_events`, `surveyor_assignments`, `surveyor_appointments`, `repair_estimates`, `repair_approvals`, `vehicle_deliveries`):** Links strictly to existing `claims`, `vehicles`, and `policies`; monetary estimates/approvals stored in `BIGINT` paise; `repair_events.customer_visible` isolates internal notes.
- **Roadside Assistance (`roadside_assistance_requests`, `roadside_provider_assignments`, `roadside_service_events`):** Unique `public_request_reference`, `uq_roadside_customer_idem`, rounded `latitude_approx`/`longitude_approx`, masked `contact_phone_masked`, and `coverage_eligibility_status`.
- **Support Tickets (`support_tickets`, `support_ticket_messages`, `support_ticket_attachments`):** Unique `ticket_reference`, `uq_support_tickets_customer_idem`, message `visibility` (`customer_visible` vs `internal_only`), and verified `documents` attachment references.
- **Integration Inbox (`service_integration_events`):** `uq_service_integration_provider_ref`, `REVOKE ALL FROM PUBLIC, anon, authenticated`.
- **RLS:** Enabled across all 13 customer-scoped tables (`customer_id = auth.uid()`), with visibility guards on `repair_events` (`customer_visible = true`) and `support_ticket_messages` (`visibility = 'customer_visible'`).

---

## 13. Phase 8 Implemented InsureMate AI Schema (`20261130_0010_phase8_insuremate_assistant.py`)

- **`ai_conversations`**: Customer conversation threads (`id`, `customer_id`, `title`, `language` [`en`, `ta`], `status` [`active`, `archived`, `deleted`], `last_message_at`).
- **`ai_messages`**: Persisted user & assistant turns (`id`, `conversation_id`, `customer_id`, `sender`, `content`, `language`, `intent`, `requires_clarification`, `requires_human_support`, `model_provider`, `model_name`, `processing_status`, `redaction_status`, `uq_ai_messages_conv_idem`).
- **`ai_message_sources`**: Validated source citations (`source_id`, `source_type`, `source_reference`, `title`, `document_version`, `section`, `page_number`, `route_url`).
- **`ai_feedback`**: Helpful / not-helpful ratings & reasons (`uq_ai_feedback_msg_customer`).
- **`ai_handoffs`**: Consent-confirmed handovers linked to `support_tickets.id` (`uq_ai_handoffs_customer_idem`).
- **`ai_preferences`**: Per-customer assistant preferences (`preferred_language`, `history_enabled`, `feedback_enabled`).
- **`knowledge_articles` & `knowledge_chunks`**: Versioned approved insurance knowledge base (`uq_knowledge_articles_slug_ver`, read-only to `authenticated`).
- **RLS:** Enabled on all 6 customer-owned tables (`customer_id = auth.uid()`); `REVOKE INSERT, UPDATE, DELETE` on knowledge tables from `PUBLIC, anon, authenticated`.


---

## Phase 9 Tables (Migration `20261130_0011_phase9_communications_grievances_privacy.py`)
- `notification_preferences`, `notification_outbox`, `notification_delivery_attempts`, `notification_webhook_events`
- `grievances`, `grievance_events`, `grievance_messages` (visibility-split `customer_visible` / `internal_only`), `grievance_attachments`
- `customer_settings`, `privacy_requests`, `deletion_holds`
- PostgreSQL RLS enabled & forced on all customer tables; `grievance_messages` RLS enforces `visibility = 'customer_visible'`; `notification_webhook_events` has no customer access policies.
