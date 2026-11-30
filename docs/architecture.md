# System Architecture — AutoInsure AI

**Document Version:** 1.0.0  
**Phase:** Phase 0 — Planning & Design  
**Status:** Draft for Phase 0 Review  
**Last Updated:** 2026-11-30  

---

## 1. Architecture Objectives

1. **Modular Monolith First:** Structure the backend as a cohesive FastAPI modular monolith with strict domain boundaries (`identity`, `customers`, `vehicles`, `policies`, `claims`, `documents`, `payments`, `services`, `assistant`, `notifications`, `support`, `intelligence`) rather than premature microservices, while decoupling heavy async/ML workloads into dedicated Celery workers and an isolated LLM/ML runtime.
2. **Zero-Trust Customer Isolation:** Never rely on frontend checks. Every API endpoint validates Supabase JWT signatures, resolves `user_profiles` + `customers`, enforces resource ownership (`customer_id`), and is backed by PostgreSQL Row Level Security (RLS).
3. **Strict AI Advisory Boundary:** Machine learning models (XGBoost/Scikit-learn, Isolation Forest, Statsmodels) and LLMs (Ollama / Gemma 3 4B) operate strictly in read-only/advisory capacities. No AI component can directly mutate claim approval states, reveal fraud investigation internals, or trigger payments.
4. **Payment & Webhook Determinism:** Financial state changes happen strictly via backend Razorpay order creation, server-side gateway verification, and HMAC-SHA256-verified idempotent webhooks.
5. **Graceful Degradation:** If Ollama, PaddleOCR, Sentry, or external insurer partner APIs fail or time out, the core Customer Portal (login, dashboard, policy view, claim intake, payment checkout) continues operating cleanly with explicit degraded-state messaging.

---

## 2. High-Level System Architecture

```mermaid
flowchart TB
    subgraph Client["Untrusted Client Tier (Browser / Mobile PWA)"]
        FE["React + TypeScript SPA<br/>(shadcn/ui, Kibo UI, TanStack Query)"]
    end

    subgraph Edge["Edge / Ingress Trust Boundary"]
        WAF["Reverse Proxy / TLS Termination / Rate Limiter<br/>(Nginx / Caddy / Cloud WAF)"]
    end

    subgraph AuthExt["Identity & External Gateways"]
        SUPA["Supabase Auth<br/>(Email/PW, Google, GitHub, Microsoft, TOTP MFA)"]
        RZP["Razorpay Gateway<br/>(UPI Intent, Dynamic QR, Cards, Webhooks)"]
        INS["Insurer Partner / Vahan / IIB Adapters<br/>(Disabled/Mocked until contracted)"]
        MAIL["Transactional Email / SMS / WhatsApp<br/>(SES/Resend + DLT SMS)"]
    end

    subgraph CoreBackend["Application Tier (Private VPC)"]
        API["FastAPI Modular Monolith<br/>(/api/v1/*, Pydantic, SQLAlchemy)"]
        CEL["Celery Workers<br/>(OCR, Malware Scan, ML Scoring, Notifications, Reconciliation)"]
        N8N["n8n Automation (Self-Hosted SUL)<br/>(Scheduled Renewal & SLA Reminders)"]
    end

    subgraph Intelligence["Isolated AI & ML Runtime (Private VPC)"]
        CLAM["ClamAV Antivirus Daemon"]
        OCR["PaddleOCR Worker Engine"]
        ML["ML Inference Service<br/>(XGBoost + SHAP + Isolation Forest + Statsmodels)"]
        OLL["Ollama Runtime<br/>(Gemma 3 4B / Qwen Fallback)"]
    end

    subgraph DataTier["Data & Storage Tier (Private Subnet)"]
        PG["PostgreSQL 16 + pgvector + RLS"]
        REDIS["Redis 7<br/>(Broker, Rate Limits, Idempotency Cache)"]
        OBJ["Private Object Storage<br/>(S3-compatible / Supabase Private Buckets)"]
    end

    subgraph Obs["Observability"]
        PROM["Prometheus + Grafana"]
        SEN["Sentry (PII-scrubbed)"]
    end

    FE -->|"HTTPS / TLS 1.3"| WAF
    FE <-->|"OAuth PKCE / Auth API"| SUPA
    FE <-->|"Razorpay Checkout SDK"| RZP
    WAF --> API
    RZP -->|"Signed Webhooks (HMAC-SHA256)"| WAF

    API <--> PG
    API <--> REDIS
    API -->|"Presigned URLs (Upload/Download)"| OBJ
    API -->|"Enqueue Async Jobs"| REDIS
    API <-->|"Verify Orders / Refunds"| RZP
    API <-->|"Adapter Interface"| INS
    API <-->|"Scoped RAG + Read Tools"| OLL

    CEL <--> REDIS
    CEL <--> PG
    CEL <--> OBJ
    CEL --> CLAM
    CEL --> OCR
    CEL --> ML
    CEL --> MAIL
    CEL <--> RZP

    N8N -->|"Authenticated Internal Hooks"| API
    API --> PROM
    API --> SEN
    FE --> SEN
```

---

## 3. Frontend Architecture

- **Framework & Language:** React 18+ with TypeScript (`strict: true`), bundled with Vite.
- **Styling & UI System:** Tailwind CSS + `shadcn/ui` (primary design system based on Radix UI primitives and CSS design tokens) + `Kibo UI` selectively for complex composite controls (e.g., advanced file dropzones, AI chat blocks, status pills) + `Lucide React` icons.
- **Restrained Motion:** `motion` (Motion.dev) + `Animate UI` used sparingly for wizard transitions, drawer slides, and skeleton/toast choreography, strictly honoring `prefers-reduced-motion`.
- **State & Data Fetching:**
  - **Server State:** `@tanstack/react-query` (centralized query keys, optimistic-free critical mutations for payments/claims, automatic 401 refresh handling, offline pause/resume).
  - **Client UI State:** Minimal React Context / Zustand only for theme, language (`en`/`ta`), text-scale preference, and InsureMate drawer open state.
  - **Forms & Validation:** `react-hook-form` + `@hookform/resolvers/zod` with shared declarative schemas mirroring backend Pydantic constraints.
  - **Tables & Charts:** `@tanstack/react-table` for policy, claim, document, and payment ledgers; `recharts` for claim cost breakdown & indicative renewal visualizations.
- **Routing & Guards:** Feature-based routes with protected route wrappers verifying authenticated session + `onboarding_status` gate (without treating client route guards as security enforcement).

---

## 4. Backend Architecture (Modular Monolith)

The FastAPI service uses a clean **Domain-Module Architecture** inside `backend/app/modules/`. Modules communicate via well-defined internal Python service interfaces or domain events rather than cross-importing raw ORM internals arbitrarily:

| Backend Module | Responsibilities | Exposed to Customer Portal |
| :--- | :--- | :--- |
| `identity` | JWT verification, OAuth/session sync, `user_profiles`, `user_roles`, MFA status, login history, account deletion requests | Yes |
| `customers` | Customer profile, contact verification state, address, language, consent records | Yes |
| `vehicles` | Vehicle CRUD, registration normalization, RC linkage, policy association checks | Yes |
| `policies` | Policy read/link requests, provenance tagging, endorsement/cancellation requests, partner quote adapter | Yes |
| `claims` | Claim wizard draft/submit, state machine transitions, customer-safe projection vs. internal view | Yes (projected) |
| `documents` | Presigned upload URLs, MIME/magic validation, signed download URLs, OCR/scan status | Yes |
| `payments` | Order creation, Razorpay client, payment verification, webhook processor, refunds, receipts | Yes |
| `services` | Surveyor customer-safe view, repair updates, garage locator, roadside assistance requests | Yes |
| `assistant` | InsureMate prompt orchestration, customer-scoped read tools, RAG retriever, bilingual formatting, escalation | Yes |
| `notifications` | Preference filtering, deduplication, in-app notifications, email/SMS dispatch queueing | Yes |
| `support` | FAQ search, support tickets, callbacks, formal grievances, escalation SLAs | Yes |
| `intelligence` | Internal ML orchestration (Claim Amount XGBoost+SHAP, Isolation Forest fraud scoring, Statsmodels reserve forecasting) | **Partial / Advisory Only** (No fraud/reserve exposure to customer) |

---

## 5. Authentication Architecture

### 5.1 Identity Provider & Token Flow
- **Primary Auth Provider:** Supabase Auth manages credential hashing, OAuth 2.0 PKCE handshakes (Google, GitHub, optional Microsoft), email verification tokens, magic links, and TOTP MFA factors.
- **Backend Verification:** FastAPI validates every incoming `Authorization: Bearer <access_token>` JWT locally using Supabase JWKS (`RS256`/`ES256`, verifying `iss`, `aud`, `exp`, `sub`) or HS256 secret (depending on Supabase project asymmetric key configuration), checks session revocation timestamp (`sessions_revoked_after` in Redis/PostgreSQL), and loads `user_roles` from PostgreSQL.
- **Account Linking Safeguards:** Social OAuth login with an email matching an existing password account **never** automatically merges unless: (a) the OAuth provider asserts `email_verified = true`, AND (b) the user either initiated linking while authenticated or explicitly confirms linkage after re-authenticating.

### 5.2 Customer Login Flow

```mermaid
sequenceDiagram
    autonumber
    actor C as Customer
    participant FE as React SPA
    participant SUPA as Supabase Auth
    participant API as FastAPI (/api/v1/auth)
    participant PG as PostgreSQL

    C->>FE: Clicks Login (Email/PW or Google/GitHub OAuth)
    alt OAuth PKCE Flow
        FE->>SUPA: Redirect with PKCE code_challenge & state
        SUPA->>FE: Callback with auth code & state
        FE->>SUPA: Exchange code for JWT (access + refresh)
    else Email/Password Flow
        FE->>SUPA: Sign in with password (+ TOTP MFA if enrolled)
        SUPA-->>FE: Access JWT + Refresh Token
    end
    FE->>API: POST /api/v1/auth/session-sync (Bearer JWT)
    API->>API: Verify JWT signature, exp, iss, aud & revocation cache
    API->>PG: Upsert user_profiles (force role='customer' on new user)
    API->>PG: Insert auth_events / session_audit_logs (IP hash, UA)
    API-->>FE: Customer profile, role='customer', onboarding_status, mfa_enabled
    alt onboarding_status == 'pending'
        FE->>C: Route to /onboarding
    else onboarding_status == 'completed'
        FE->>C: Route to /dashboard
    end
```

---

## 6. Database & Storage Architecture

- **Primary Database:** PostgreSQL 16 (with `pgvector` extension for InsureMate insurance glossary/FAQ embeddings).
- **ORM & Migrations:** SQLAlchemy 2.x (async with `asyncpg`) + Alembic versioned migrations.
- **Row Level Security (RLS):** Even though FastAPI accesses PostgreSQL with a dedicated backend role, all customer-owned tables define RLS policies bound to session variables (`SET LOCAL app.current_customer_id = '...'`, `SET LOCAL app.current_role = '...'`) set per DB transaction as defense-in-depth against coding mistakes.
- **Object Storage:** Private S3-compatible bucket (or Supabase Private Storage bucket) organized into logical prefixes:
  - `quarantine/{customer_id}/{document_id}` (initial upload landing zone before ClamAV passes)
  - `verified/{customer_id}/{document_id}` (post-scan verified documents)
  - `receipts/{customer_id}/{receipt_id}.pdf` (immutable generated receipts)
- **Caching & Ephemeral State (Redis 7):**
  - Celery task broker & result backend.
  - Sliding-window API & OTP rate limit counters.
  - Idempotency key lock/response cache (`24h` TTL backed by durable `idempotency_keys` PostgreSQL table).
  - Session revocation timestamps (`revoked_before:{user_id}`).

---

## 7. API Communication & Contracts

- RESTful JSON APIs versioned under `/api/v1/`.
- Consistent error envelope: `{ "error": { "code": "...", "message": "...", "details": [...], "request_id": "..." } }`.
- Server-generated `X-Request-ID` / `X-Correlation-ID` propagated through FastAPI logs, Celery tasks, and Sentry breadcrumbs.
- Mandatory `Idempotency-Key` header on state-creating non-idempotent mutations (`POST /claims`, `POST /payment-orders`, `POST /support/tickets`, `POST /assistance-requests`).

---

## 8. Background Processing Architecture

- **Engine:** Celery 5.x with Redis broker and separate worker queues so slow tasks never starve critical ones:
  - `queue:critical` — Payment reconciliation polling, webhook retries, transactional notification dispatch.
  - `queue:documents` — ClamAV malware scan, PDF sanitization/rendering, PaddleOCR extraction.
  - `queue:ai` — XGBoost claim amount prediction, SHAP explanation, Isolation Forest anomaly scoring.
  - `queue:maintenance` — Orphaned upload cleanup, expired QR order sweeps, scheduled renewal checks.
- **Reliability:** Every Celery task is idempotent, records execution state in DB (`document_processing_jobs`, `agent_runs`), uses exponential backoff with jitter, and routes exhausted retries to a Dead Letter Queue (DLQ) monitored by alerts.

---

## 9. Notification Architecture

```mermaid
flowchart LR
    EVT["Domain Event<br/>(ClaimSubmitted, DocRejected, PaymentPaid, PolicyExpiring)"] --> ENQ["Notification Service<br/>(Check notification_preferences + dedup_key)"]
    ENQ --> DB["Insert notifications (in-app)"]
    ENQ -->|"Email opted-in"| Q1["Celery queue:critical<br/>Email Worker (SES/Resend)"]
    ENQ -->|"SMS/WhatsApp opted-in & configured"| Q2["Celery queue:critical<br/>SMS/WhatsApp Worker (DLT)"]
    Q1 -->|"Delivery Receipt / Failure"| LOG["Update delivery_status & audit_logs"]
    Q2 -->|"Delivery Receipt / Failure"| LOG
    FE["Customer Portal Header / SSE Polling"] -->|"GET /api/v1/notifications"| DB
```

---

## 10. Payment Integration Architecture (Razorpay)

- **Design Principle:** Never trust client-side checkout success callbacks.
- **Supported Methods:** UPI Intent (mobile deep-link via Razorpay Checkout), Dynamic UPI QR (desktop scan), Credit/Debit Cards, Net Banking, Wallets, Eligible EMI.
- **Webhook Verification:** Raw HTTP request bytes are hashed with `HMAC-SHA256(RAZORPAY_WEBHOOK_SECRET, raw_body)` and compared via `hmac.compare_digest` against `X-Razorpay-Signature`.

```mermaid
sequenceDiagram
    autonumber
    actor C as Customer
    participant FE as Checkout UI
    participant API as FastAPI Payments
    participant PG as PostgreSQL
    participant RZP as Razorpay API & Webhooks

    C->>FE: Clicks "Pay Renewal" (Idempotency-Key)
    FE->>API: POST /api/v1/payment-orders {target_type, target_id, method_hint}
    API->>PG: Fetch authoritative INR amount (policy/quote)
    API->>PG: Check active non-expired order for target + Idempotency-Key
    API->>RZP: Create Razorpay Order (+ Dynamic QR if method=upi_qr)
    RZP-->>API: razorpay_order_id (+ qr_id, qr_image, close_by)
    API->>PG: Save payment_orders (status='created', amount_paise)
    API-->>FE: Return order_id, key_id, qr_payload / checkout options

    alt UPI Intent / Card / NetBanking
        FE->>RZP: Launch Razorpay Checkout / UPI Intent
        RZP-->>FE: Client callback (razorpay_payment_id, signature)
        FE->>API: POST /api/v1/payments/verify {order_id, payment_id, signature}
        API->>API: Verify HMAC signature & fetch payment status from RZP API
    else Dynamic UPI QR
        C->>RZP: Scans QR with GPay/PhonePe & pays
        FE->>API: Polls GET /api/v1/payment-orders/{id}/status
    end

    RZP->>API: POST /api/v1/webhooks/razorpay (payment.captured / qr_code.paid)
    API->>API: Verify X-Razorpay-Signature on raw body
    API->>PG: Idempotent insert payment_webhook_events (event_id unique)
    API->>PG: Atomic tx: update payments='captured', payment_orders='paid', generate receipt, update policy/renewal
    API-->>RZP: 200 OK
    FE-->>C: Show Verified Payment Success + Download Receipt
```

---

## 11. Document Processing & Claim Submission Architecture

### 11.1 Claim Submission Flow

```mermaid
sequenceDiagram
    autonumber
    actor C as Customer
    participant FE as 5-Step Claim Wizard
    participant API as FastAPI Claims
    participant PG as PostgreSQL
    participant CEL as Celery + AI/ML

    C->>FE: Completes steps 1-5 & clicks Submit (Idempotency-Key)
    FE->>API: POST /api/v1/claims
    API->>PG: Verify policy & vehicle belong to customer_id
    API->>PG: Validate accident_at within policy effective dates & not future
    API->>PG: Check duplicate incident guard (vehicle + date + type)
    API->>PG: Insert claims (internal='submitted', customer='submitted') + claim_events
    API->>CEL: Enqueue advisory ML scoring + document completeness check + notification
    API-->>FE: 201 Created {claim_id, claim_number: CLM-2026-XXXXXX}
    CEL->>PG: Store advisory model_predictions (claim_amount + SHAP, fraud_anomaly internal-only)
```

### 11.2 Document Processing Flow

```mermaid
flowchart LR
    FE["Frontend Upload"] -->|"1. Request presigned URL"| API["FastAPI /documents/upload-url"]
    API -->|"2. Check quota & mime allowlist"| PG["Insert documents (upload_pending)"]
    API -->|"3. Return presigned PUT URL"| FE
    FE -->|"4. Direct PUT to Quarantine Prefix"| OBJ["Object Storage (quarantine/)"]
    FE -->|"5. Confirm upload complete"| API2["POST /documents/{id}/complete"]
    API2 -->|"6. Verify magic bytes & size"| CEL["Celery queue:documents"]
    CEL -->|"7. ClamAV Scan"| CLAM{"Clean?"}
    CLAM -->|"Infected"| QUAR["Mark malware_quarantined<br/>Delete/Isolate & Notify"]
    CLAM -->|"Clean"| MOVE["Move to verified/ prefix"]
    MOVE -->|"8. PDF page/encryption check"| OCR["PaddleOCR Extraction"]
    OCR -->|"9. Confidence & PII masking"| RES["Save document_verification_results<br/>(Never overwrite user fields silently)"]
```

---

## 12. AI / ML Integration Architecture

1. **Claim Amount Prediction (Advisory):**
   - **Models:** Scikit-learn preprocessing pipeline + XGBoost regressor predicting expected INR repair/settlement band `[p10, p50, p90]`, paired with **SHAP** (`TreeExplainer`) top contributing features.
   - **Customer Exposure:** Customers only see plain-language preliminary estimate ranges labeled *"Preliminary AI Estimate — Not a Settlement Offer"* when enabled, never raw internal model weights.
2. **Fraud & Anomaly Detection (Strictly Internal):**
   - **Models:** Isolation Forest + deterministic rule checks (e.g., accident within 48h of policy inception, overlapping claims on same vehicle, duplicate image perceptual hash, OCR metadata mismatch).
   - **Isolation:** Stored in `model_predictions` (`visibility = 'internal_only'`) and routed to `fraud_investigator` queue (`internal_status = fraud_review_pending` -> `customer_status = under_review`). Never exposed via customer APIs or InsureMate.
3. **Reserve Forecasting (Finance Only):**
   - **Models:** Statsmodels (chain-ladder / time-series severity & frequency forecasting + IBNR uncertainty intervals). Accessible solely to `finance_manager` and `admin`.
4. **Orchestration Evaluation:**
   - Standard scoring pipelines use deterministic Python functions + Celery chains. `LangGraph` is evaluated *only* if multi-step stateful tool routing in InsureMate requires deterministic graph state transitions; heavy multi-agent frameworks (`CrewAI`) are intentionally excluded from Customer Portal runtime to minimize latency, token cost, and non-determinism.

---

## 13. Customer Assistant Architecture (InsureMate)

```mermaid
sequenceDiagram
    autonumber
    actor C as Customer
    participant UI as InsureMate Drawer
    participant API as FastAPI /assistant/chat
    participant AUTH as Customer Scope Guard
    participant TOOLS as Read-Only Tool Layer
    participant VEC as pgvector (FAQ/Glossary)
    participant OLL as Ollama (Gemma 3 4B)
    participant PG as PostgreSQL

    C->>UI: Sends prompt (EN or TA)
    UI->>API: POST /api/v1/assistant/messages
    API->>AUTH: Extract verified customer_id from JWT; rate-limit check
    API->>API: Input guardrail (prompt injection & PII checks)
    API->>TOOLS: Execute ONLY allowlisted read tools scoped by customer_id
    TOOLS->>PG: Query customer policies, claims (customer-safe columns), docs
    API->>VEC: Retrieve public glossary/FAQ chunks
    API->>OLL: Prompt (System Policy + Sanitized Context + History + User Msg)
    OLL-->>API: Streamed response
    API->>API: Output guardrail (strip leaks, verify disclaimers, forbid approval claims)
    API->>PG: Persist chat_messages & agent_runs audit
    API-->>UI: Stream safe response + citations + Escalate button
```

---

## 14. Integration with Staff Systems

- **Shared Database, Projected APIs:** Customer Portal and future Staff Portals share the PostgreSQL domain tables (`claims`, `documents`, `policies`, `support_tickets`, `grievances`), separated strictly at the API router and DTO/Pydantic schema layer.
- **Projection Rule:** Customer endpoints map `claims` through `CustomerClaimResponse` (excluding `fraud_risk_score`, `fraud_indicators`, `investigator_notes`, `reserve_estimate`).
- **Handoff Triggers:**
  - Customer submits claim -> appears in `claims_officer` triage queue.
  - Officer requests additional info -> creates customer-visible `claim_events` item + notification.
  - Anomaly model flags claim -> creates `fraud_investigator` work item without changing `customer_status` to anything accusatory.
  - Finance manager settles claim -> updates settlement payout reference -> customer sees `settled`.

---

## 15. Deployment Architecture

- **Environments:** `local` (Docker Compose), `staging` (cloud replica + Razorpay Test + Sandbox), `production` (locked secrets, Razorpay Live post-KYC).
- **Containers:**
  1. `web` — Nginx serving static React build (or CDN like Cloudflare Pages/Vercel + origin reverse proxy).
  2. `api` — FastAPI + Uvicorn/Gunicorn workers.
  3. `worker-critical` & `worker-documents` & `worker-ai` — Celery workers.
  4. `beat` — Celery Beat scheduler (reconciliation, renewal reminders).
  5. `clamav` — Antivirus daemon.
  6. `ollama` — Isolated GPU container with no outbound internet access.
  7. `n8n` — Self-hosted automation container on internal Docker network.
  8. Managed PostgreSQL + Managed Redis + Private S3 Storage (`ap-south-1`).

---

## 16. Observability

- **Structured Logging:** JSON logs (`structlog`) with `request_id`, `user_id` (UUID, never email/phone/PAN), `module`, `latency_ms`, `status_code`.
- **Error Tracking:** Sentry SDK (React + FastAPI + Celery) with strict `before_send` scrubbing of authorization headers, cookies, tokens, phone numbers, and OCR text. Free tier cap (5,000 errors/month) mitigated via sampling and alert filters.
- **Metrics & Dashboards:** `prometheus-fastapi-instrumentator` + Celery exporter -> Prometheus -> Grafana dashboards for API latency, webhook failure rate, OCR queue depth, Ollama latency/timeouts, and payment reconciliation lag.

---

## 17. Technology Selection & Evaluation Summary

| Layer | Selected Candidate | Evaluation & Justification | Conditions / Risks |
| :--- | :--- | :--- | :--- |
| **Frontend Core** | React + TypeScript + Vite | Industry standard, strong type safety, rich ecosystem | Enforce strict TypeScript & Zod runtime validation at API boundaries |
| **UI System** | Tailwind + `shadcn/ui` + selective `Kibo UI` | Accessible Radix primitives, full code ownership, zero runtime lock-in; Kibo UI adds complex dropzones/chat blocks | Avoid mixing MUI/AntD/Chakra; verify Kibo UI CSS var alignment |
| **Motion** | `motion` (Motion.dev) + selective `Animate UI` | Polished micro-interactions; Animate UI uses MIT + Commons Clause (fine for apps, cannot resell pack) | Enforce `prefers-reduced-motion` and zero animation on critical error/payment states |
| **Forms/State** | React Hook Form + Zod + TanStack Query + TanStack Table + Recharts | Cohesive, minimal-boilerplate server & form state; Zod schemas match backend constraints | Avoid Redux/MobX bloat |
| **Backend** | Python 3.11+ + FastAPI + Pydantic v2 + SQLAlchemy 2 + Alembic | Native alignment with Python ML/OCR stack, async I/O, strict schema validation | Modular boundaries must be enforced via code review & linting |
| **Auth** | Supabase Auth | Fast OAuth PKCE + Email/PW + TOTP MFA (50k MAU free tier) | Free tier pauses after 7 days inactivity & lacks SMS MFA -> upgrade to Pro + external DLT SMS for production |
| **DB & Vector** | PostgreSQL 16 + `pgvector` | ACID transactions, RLS defense-in-depth, JSONB flexibility, native RAG vector search | Requires disciplined Alembic migrations & connection pooling (`pgbouncer`) |
| **Storage** | Private S3-compatible / Supabase Storage | Presigned uploads/downloads keep large binaries off FastAPI | Never enable public bucket access |
| **Queue/Cache** | Redis 7 + Celery | Reliable async OCR, ClamAV, ML, and payment reconciliation | Requires DLQ & worker health probes |
| **AI/OCR** | PaddleOCR (Apache 2.0) + XGBoost/Scikit-learn/SHAP + Isolation Forest + Statsmodels + Ollama (`gemma3:4b`) | Keeps sensitive PII/RC/claims data completely on-premise/private VPC; strong multilingual OCR & explainable tabular ML | `gemma3:4b` needs 6–8 GB VRAM; Tamil quality must be benchmarked against `qwen2.5`/`qwen3` alternatives |
| **Payments** | Razorpay | Best-in-class Indian UPI Intent, Dynamic UPI QR, NetBanking, Cards, and HMAC webhooks | Mandatory RBI merchant KYC before Live mode; strict server-side reconciliation required |
| **Automation** | Self-hosted `n8n` (SUL) | Free unlimited internal workflow automation for scheduled reminders & ops alerts | Only for internal ops automation (SUL prohibits multi-tenant customer SaaS embedding) |

---

## 18. Recommended Repository Folder Structure (For Phase 1+)

```text
autoinsure-ai/
├── AGENTS.md
├── docs/
│   ├── prd.md
│   ├── architecture.md
│   ├── data-model.md
│   ├── api-contracts.md
│   ├── design.md
│   ├── rules.md
│   ├── security.md
│   ├── edge-cases.md
│   ├── tasks.md
│   ├── memory.md
│   ├── phase0-review-report.md
│   └── decisions/
│       └── ADR-001..009.md
├── frontend/                     # (Phase 1+ — not created in Phase 0)
│   ├── src/
│   │   ├── app/                  # Router, providers, layouts
│   │   ├── components/ui/        # shadcn/ui + Kibo UI primitives
│   │   ├── features/             # auth, dashboard, vehicles, policies, claims, documents, payments, assistant, support, settings
│   │   ├── lib/                  # api client, auth, formatters, i18n (en/ta)
│   │   └── types/
├── backend/                      # (Phase 1+ — not created in Phase 0)
│   ├── app/
│   │   ├── core/                 # config, security, db, logging, idempotency, exceptions
│   │   ├── modules/              # 12 modular monolith domains
│   │   ├── workers/              # Celery tasks & queues
│   │   └── migrations/           # Alembic versions
│   └── tests/
├── ml/                           # (Phase 5+ — training/eval pipelines & model artifacts)
├── infra/                        # Docker Compose, Nginx, Prometheus, Grafana, ClamAV
└── .github/workflows/            # CI lint, typecheck, test, security scan
```

---

## 19. Trust Boundaries Summary

1. **TB-1 (Browser <-> Edge Proxy):** Untrusted input; all payloads validated with Pydantic; rate-limited; CSRF/CORS enforced.
2. **TB-2 (Edge Proxy <-> FastAPI):** Authenticated via verified JWT; role & ownership verified per request.
3. **TB-3 (Razorpay Webhooks <-> FastAPI):** External untrusted HTTP caller until HMAC-SHA256 signature over raw bytes matches `RAZORPAY_WEBHOOK_SECRET`.
4. **TB-4 (Customer Files <-> Object Storage <-> ClamAV/PaddleOCR):** Uploaded files enter `quarantine/` untrusted; OCR extracted text treated as **untrusted data** (prompt-injection risk) before touching any LLM prompt.
5. **TB-5 (FastAPI <-> Ollama LLM):** LLM operates without DB credentials; receives only pre-sanitized, customer-scoped JSON summaries from deterministic backend tools.
6. **TB-6 (Customer API <-> Internal Staff/ML Data):** Hard DTO projection wall preventing fraud scores, investigator notes, and reserve forecasts from ever serializing into customer responses.

---

## 20. Phase 2 Dashboard Aggregation & Private Avatar Architecture

1. **Single-Roundtrip Dashboard Aggregation (`backend/app/modules/dashboard/`):** `DashboardRepository.get_aggregated_statistics` computes `active_policy_count` (authorized sources `verified_existing`/`partner_live` within effective date window, excluding `demonstration_sandbox`, `cancelled`, `expired`, and replaced records), `vehicle_count` (`DISTINCT vehicles.id` where `deleted_at IS NULL`), `total_claim_count`, and `pending_claim_count` (projected via authoritative `status_mappings.py`) in one SQL query without N+1 loops.
2. **Section-Level Partial Failure Isolation:** `DashboardService.get_dashboard` executes statistics, policy/renewal, activity, and notification subsections independently and surfaces `section_states` (`ok` / `empty` / `unavailable`) plus `section_errors` so a localized failure never silently substitutes `0`.
3. **Private Avatar Verification Pipeline (`backend/app/modules/customers/storage.py` & `avatar_service.py`):** Browser PUTs bytes to a short-lived signed upload URL (`<= 300s`); `/profile/avatar/complete` enforces ownership, magic-byte validation, Pillow verification + dimension limits (`64–4096px`), strips EXIF metadata via re-encoding, commits DB atomically before cleaning old objects, and serves images solely via short-lived signed URLs (`<= 300s`). Supports `supabase_storage`, `local_dev` (local/test HMAC-signed private quarantine->verified storage), and `unavailable` (`503`).

---

## 21. Phase 3 Vehicle Vault & Provider-Independent Insurance Adapter

1. **Provider-Independent Adapter Boundary (`backend/app/modules/insurance/adapter.py`):** `InsuranceProviderAdapter` abstracts verification, renewal eligibility, endorsement, cancellation, quote generation, and proposal submission behind a `Protocol`. `UnavailableInsuranceProviderAdapter` is the safe production default (`insurance_provider_mode="unavailable"`), rejecting live quote/proposal calls with explicit `503` capability errors instead of fabricating quotes or policies. `SandboxFixtureInsuranceProviderAdapter` is startup-guarded to `local`/`test` environments only (`core/config.py`).
2. **Vehicle Identity & Private Document Vault (`backend/app/modules/vehicles/`):** Indian RTO/BH/temporary registration formats are normalized deterministically, VIN/chassis/engine numbers are encrypted (`encrypt_policy_reference`) and HMAC-hashed (`compute_policy_ref_hmac`) before persistence, active chassis collisions are blocked (`409 VEHICLE_CHASSIS_CONFLICT`), commercial VIN/chassis retention is enforced on both create and update, and verified vehicle identity fields become immutable via API (`409 VERIFIED_FIELD_LOCKED`). Supporting RC/ID documents follow the quarantine-to-verified signed upload flow into private `customer-documents` (`≤ 300s` URLs), enforce magic-byte + full-buffer unencrypted-PDF + pixel-bounded image checks, and block archival across both direct `Policy.vehicle_id` and `PolicyVehicleAssociation` active policies or claims.
3. **Structured Policy Detail & Honest State Machines (`backend/app/modules/insurance/state_machines.py` & `backend/app/modules/policies/`):** Policy coverage maps explicit availability states (`covered`, `not_covered`, `unavailable`, `unknown`, `not_applicable`), policy workflows enforce deterministic transition graphs (`RENEWAL_TRANSITIONS`, `CHANGE_REQUEST_TRANSITIONS`, `CANCELLATION_TRANSITIONS`, `PURCHASE_TRANSITIONS`), renewals/proposals honor idempotency replay keys, `demonstration_sandbox` quotes are blocked from binding proposals (`409 SANDBOX_QUOTE_NOT_PURCHASABLE`), and customer-initiated cancellations never auto-mutate `policies.status` or invent refund amounts.

---

## 22. Phase 4 Motor Claims Architecture & Provider Boundary

1. **Separated Platform vs. Insurer Identifiers (`backend/app/modules/claims/`):** Platform submissions generate cryptographic `CLM-YYYY-XXXXXXXX` references (`generate_platform_claim_number`) independently of `insurer_claim_reference`. `UnavailableInsuranceClaimsProvider` is the default (`provider_unavailable`), ensuring claims succeed cleanly on AutoInsure AI while displaying `"Your claim has been received by AutoInsure AI. Insurer registration has not yet been confirmed."`
2. **Authoritative State Machine & Projection Wall (`state_machine.py` & `status_mappings.py`):** All claim transitions pass `CLAIM_TRANSITIONS` + `assert_valid_claim_transition`. Customer APIs project internal states via `INTERNAL_TO_CUSTOMER_CLAIM_STATUS` (`fraud_review_pending` & `investigation_review` -> `under_review`) and exclude `internal_status` and `fraud_review_flagged` from DTOs and PostgreSQL `authenticated` column grants.
3. **Immutable Evidence, Timeline & Advisory Separation:** Submitted claim evidence is retention-locked (`retention_locked=true`), timeline queries filter `is_customer_visible=true`, post-submission edits require `ClaimCorrectionRequest`, `ClaimAssessment` separates `is_preliminary_ai` from authorized surveyor/insurer assessments, and `ClaimSettlement` tracks payment status separately from `ClaimDecision`.

---

## Phase 5 Implemented Architecture Notes (Document Intelligence & ML Prediction)

- **`documents` Module (`backend/app/modules/documents/`)**:
  - Isolates `PaddleOCRProvider` (`DocumentOCRProvider`) and `pypdfium2` PDF rendering from FastAPI HTTP handlers.
  - Executes OCR, classification, structured extraction, and cross-document consistency asynchronously via `DocumentProcessingJob` + background runner (`POST /upload-complete` -> `202 Accepted`), with `maximum_attempts` retry-exhaustion protection (`P5-AUD-03`/`P5-AUD-07`).
  - Integrates ClamAV `INSTREAM` scanning when `CLAMAV_ENABLED=true` using fail-closed enforcement (`P5-AUD-02`: `scan_error` halts promotion to `verified/`).
- **`intelligence` Module (`backend/app/modules/intelligence/`)**:
  - `train_pipeline.py` trains and compares Ridge, RandomForest, GradientBoosting, and XGBoost on a temporal split, calibrates conformal 80% prediction intervals on validation residuals, and saves versioned artifacts (`ml_artifacts/`).
  - `ClaimPredictionService` (`predictor.py`) loads approved model bundles with path-containment validation (`P5-AUD-04` in `find_latest_bundle_path()`), validates inputs/outputs (rejecting NaN/Inf/negative/OOD), and computes `shap.TreeExplainer` attributions with safe fallback.

```mermaid
flowchart LR
    UP["Presigned PUT -> quarantine/"] --> VAL["Magic Bytes + PDF/Image Bounds"]
    VAL --> SCAN{"ClamAV Enabled?"}
    SCAN -->|Clean| VER["Promote to verified/"]
    SCAN -->|Infected / Scan Error| FAIL["Quarantine / Fail Closed (No Promotion)"]
    VER --> OCR["DocumentProcessingJob (Bounded Retries)"]
    OCR --> EXT["PaddleOCR + PII Redaction + Extraction + Checklist"]
```

---

## 23. Phase 6 Payment Gateway Architecture (`payments` Module)

- **Provider-Independent Adapter (`backend/app/modules/payments/provider.py`):** Defines `PaymentGatewayProvider` protocol with `UnavailablePaymentProvider` (safe default when unconfigured) and `RazorpayPaymentProvider` (REST adapter for `/orders`, `/payments`, `/payments/{id}/capture`, `/payments/{id}/refund`, `/refunds/{id}`, plus HMAC-SHA256 checkout & webhook verification).
- **Server-Side Financial Authority (`service.py`, `state_machine.py`):**
  - Monetary values use `BigInteger` paise and exact `Decimal` conversion (`inr_to_paise_exact`); floating-point inputs raise `INVALID_MONETARY_TYPE`.
  - Payment orders bind to server-verified `PremiumObligation` rows derived from `Policy` or unexpired `InsuranceQuote` records — client-supplied amounts are never accepted.
  - Active non-expired orders for the same obligation are reused alongside `Idempotency-Key` uniqueness to prevent duplicate charges.
  - Guarded state transitions (`ORDER_TRANSITIONS`, `PAYMENT_TRANSITIONS`, `OBLIGATION_TRANSITIONS`, `REFUND_TRANSITIONS`) prevent late `payment.failed` events from downgrading a `payment_captured` record.
- **Durable Webhook Inbox & Reconciliation:**
  - `POST /api/v1/webhooks/razorpay` verifies `X-Razorpay-Signature` over raw request bytes before JSON parsing and deduplicates via `uq_payment_webhook_gateway_event`.
  - `POST /api/v1/internal/payments/reconcile` sweeps unresolved orders (up to 100 per run) via `X-Internal-Service-Token`.
- **Renewal & Receipt Separation:**
  - Capturing a renewal payment moves `RenewalRequest.request_status` to `issuance_pending` — never `renewed` until insurer issuance is confirmed.
  - `build_payment_receipt_pdf()` generates a verified payment receipt PDF (distinct from an insurer GST tax invoice).

```mermaid
flowchart LR
    OB["Server PremiumObligation (paise)"] --> ORD["POST /create-order (Idempotency-Key + Active Lock)"]
    ORD --> RZP["Razorpay Standard Checkout (UPI / QR / Card / NB)"]
    RZP --> VER["POST /verify (HMAC-SHA256 + Gateway Fetch)"]
    RZP --> WH["POST /webhooks/razorpay (Raw HMAC + Dedup Inbox)"]
    VER --> CAP["payment_captured + Obligation paid"]
    WH --> CAP
    CAP --> RCP["Generate Payment Receipt PDF (verified/)"]
    CAP --> REN{"Renewal Payment?"}
    REN -->|Yes| ISS["Renewal -> issuance_pending (Await Insurer)"]
```

---

## 24. Phase 7 Services, Repair, Roadside & Support Architecture (`services` Module)

- **Modular Service Layer (`backend/app/modules/services/`):** Unifies Repair Tracking, Surveyor Appointments, Garage Directory, Roadside Assistance, Emergency Contacts, and Customer Support behind strict `customer_id` ownership and backend-controlled state machines (`REPAIR_JOB_TRANSITIONS`, `SURVEYOR_APPOINTMENT_TRANSITIONS`, `ESTIMATE_TRANSITIONS`, `APPROVAL_TRANSITIONS`, `DELIVERY_TRANSITIONS`, `ROADSIDE_TRANSITIONS`, `SUPPORT_TICKET_TRANSITIONS`).
- **Provider Abstractions (`providers.py`):** `GeocodingProvider` (`UnavailableGeocodingProvider` default, `NominatimGeocodingProvider` 1 req/sec bounded), `get_map_configuration` (`openstreetmap` or `unavailable`), and `RoadsideAssistanceProvider` (`UnavailableRoadsideProvider` default — queues genuine requests in `pending_dispatch` without fabricating drivers or ETAs).
- **Visibility & Authorization Boundaries:** `repair_events.customer_visible` and `support_ticket_messages.visibility` isolate internal staff/garage notes from customer responses and PostgreSQL RLS policies. Internal staff/provider mutations require `X-Internal-Service-Token` or signed provider webhooks (`X-Provider-Signature`).

---

## 25. Phase 8 InsureMate AI Assistant Architecture (`assistant` Module)

- **Isolated LLM Provider (`backend/app/modules/assistant/providers.py`):** `OllamaProvider` connects to local Ollama (`gemma3:4b` configurable) for `/api/tags` and `/api/chat` (streaming & structured JSON), never exposing Ollama URLs to the browser.
- **Grounded Orchestrator (`orchestrator.py`, `tool_registry.py`, `retrieval.py`, `safety.py`):** Persists user message before inference (no DB lock held during LLM calls), runs deterministic intent routing + `<= 2` allowlisted read-only tools bound to `principal.user_id`, retrieves approved `knowledge_articles`/`knowledge_chunks`, blocks prompt injections, strips unretrieved `source_id`s, and redacts prohibited internal/fraud fields.
- **Human Handover (`service.py`):** `handoff/preview` -> `handoff/confirm` creates a real Phase 7 `SupportTicket` only after explicit customer consent.

---

## 26. Phase 4–7 End-to-End Architecture Flowcharts

### Phase 4: Claim Management
```mermaid
flowchart TD
 A["Customer selects vehicle and policy"] --> B["Validate ownership and policy relationship"]
 B --> C["Create claim draft"]
 C --> D["Enter accident details"]
 D --> E["Upload evidence securely"]
 E --> F["Review and submit"]
 F --> G["Generate platform claim ID"]
 G --> H["Save claim and initial event"]
 H --> I{"Insurer integration configured?"}
 I -->|Yes| J["Request insurer registration"]
 I -->|No| K["Show platform submission received"]
 J --> L["Record provider confirmation"]
 K --> M["Claims Officer Workflow"]
 L --> M
 M --> N["Assessment and Information Requests"]
 N --> O["Authorized Decision"]
 O --> P["Settlement Processing"]
 P --> Q["Verified Settlement Status"]
 Q --> R["Customer Claim Timeline"]
```

### Phase 5: Documents & AI Intelligence
```mermaid
flowchart TD
 A["Customer Uploads Document"] --> B["Secure File Validation"]
 B --> C["Private Object Storage"]
 C --> D["Document Processing Queue"]
 D --> E["PDF and Image Processing"]
 E --> F["PaddleOCR"]
 F --> G["Structured Field Extraction"]
 G --> H["Field Validation"]
 H --> I["Cross-Document Checks"]
 I --> J["Document Verification Status"]
 I --> K["Missing Document Checklist"]
 J --> L["Customer Document Dashboard"]
 K --> L
 L --> M["Claim Data Readiness"]
 M --> N["Feature Engineering"]
 N --> O["Claim Prediction API"]
 O --> P["Versioned ML Model"]
 P --> Q["Prediction Persistence"]
 Q --> R["SHAP Explanation"]
 R --> S["Customer Claim Assessment"]
```

### Phase 6: Payments & Premium Renewal
```mermaid
flowchart TD
 A["Customer selects verified policy"] --> B["Retrieve premium obligation"]
 B --> C["Validate customer and amount"]
 C --> D["Create internal payment operation"]
 D --> E["Create Razorpay order"]
 E --> F["Open Razorpay Checkout"]
 F --> G{"Payment method"}
 G -->|UPI mobile| H["UPI Intent"]
 G -->|UPI desktop| I["Dynamic QR"]
 G -->|Card / Net Banking| J["Gateway Checkout"]
 H --> K["Gateway payment"]
 I --> K
 J --> K
 K --> L["Checkout callback"]
 K --> M["Gateway webhook"]
 L --> N["Backend signature verification"]
 M --> O["Verify raw webhook signature"]
 O --> P["Durable webhook inbox"]
 P --> Q["Event processing"]
 N --> R["Retrieve authoritative payment state"]
 Q --> R
 R --> S{"Captured successfully?"}
 S -->|No| T["Pending / Failed / Reconcile"]
 S -->|Yes| U["Persist captured payment"]
 U --> V["Mark premium obligation paid"]
 V --> W["Generate receipt"]
 W --> X["Notify customer"]
 V --> Y["Renewal workflow"]
 Y --> Z["Wait for insurer issuance confirmation"]
 Z --> AA["Update policy after verified issuance"]
```

### Phase 7: Repair, Garages, Roadside & Customer Support
```mermaid
flowchart TD
 A["Customer Portal"] --> B["FastAPI Service Layer"]
 B --> C["Repair Management"]
 B --> D["Garage Directory"]
 B --> E["Roadside Assistance"]
 B --> F["Customer Support"]
 C --> G[("PostgreSQL")]
 D --> G
 E --> G
 F --> G
 C --> H["Claims and Insurer Integration"]
 D --> I["Maps and Geocoding Provider"]
 E --> J["Roadside Service Provider"]
 F --> K["Support Staff Workflow"]
 H --> L["Verified Events"]
 J --> L
 K --> L
 L --> G
 G --> M["Customer Timeline and Notifications"]
 M --> A
```
