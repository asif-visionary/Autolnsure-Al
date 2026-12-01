# AutoInsure AI — Database Architecture

**Engine:** PostgreSQL (Supabase) with `aiosqlite` test parity  
**Migrations:** Alembic (`backend/alembic/versions/20261130_0001` through `20261201_0015`)  
**Runtime Role:** `autoinsure_app` (least-privilege grants enforced via `0012` and `0013`)

---

## 1. Domain-Separated Entity Groups

### Shared Platform Entities
- `user_roles`, `customer_profiles`, `customer_consents`, `audit_logs`
- `payment_transactions` (server-computed `amount_paise`, idempotency keys, Razorpay references)
- `notifications`, `grievances`, `ai_conversations`, `knowledge_documents`, `knowledge_chunks`

### Motor Insurance Entities
- `vehicles`, `policies` (motor), `policy_links`, `claims`, `claim_documents`, `claim_events`
- `claim_predictions`, `fraud_assessments`, `reserve_estimates` (internal-only staff/ML tables)

### Health Insurance Entities (`20261201_0014`)
- `health_insurance_products`, `health_insurance_quotes`, `health_insurance_applications`
- `health_insurance_policies`, `health_insured_members`, `health_insurance_claims`, `health_claim_documents`, `health_audit_logs`

### Life Insurance Entities (`20261201_0015`)
- `life_insurance_products`, `life_insurance_applications`, `life_insurance_policies`
- `life_insurance_nominees`, `life_insurance_claims`, `life_claim_documents`, `life_audit_logs`

---

## 2. Database ER Diagram

```mermaid
erDiagram
    CUSTOMER_PROFILES ||--o{ VEHICLES : "owns"
    CUSTOMER_PROFILES ||--o{ POLICIES : "holds_motor"
    POLICIES ||--o{ CLAIMS : "motor_claims"
    CUSTOMER_PROFILES ||--o{ HEALTH_INSURANCE_POLICIES : "holds_health"
    HEALTH_INSURANCE_POLICIES ||--o{ HEALTH_INSURED_MEMBERS : "covers"
    HEALTH_INSURANCE_POLICIES ||--o{ HEALTH_INSURANCE_CLAIMS : "health_claims"
    CUSTOMER_PROFILES ||--o{ LIFE_INSURANCE_POLICIES : "holds_life"
    LIFE_INSURANCE_POLICIES ||--o{ LIFE_INSURANCE_NOMINEES : "designates"
    LIFE_INSURANCE_POLICIES ||--o{ LIFE_INSURANCE_CLAIMS : "life_claims"
    CUSTOMER_PROFILES ||--o{ PAYMENT_TRANSACTIONS : "pays"
```

---

## 3. Ownership, Constraints & Retention
- **Primary Keys:** UUID (`gen_random_uuid()` / Python `uuid4`).
- **Money Representation:** Integer `*_paise` columns across all domains (zero floating-point currency).
- **Timestamps:** Timezone-aware UTC `TIMESTAMP WITH TIME ZONE`.
- **RLS Enforcement:** Customer tables enforce `customer_id = current_setting('app.current_customer_id', true)::uuid` or `auth.uid()` parity, alongside service-layer `customer_id == principal.customer_id` filtering returning `404` on mismatch.
- **Data Minimization & Retention:** Passwords and raw card numbers are never stored. Statutory financial/audit records follow retention schedules documented in `docs/data-model.md`.
