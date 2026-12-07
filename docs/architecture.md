# AutoInsure AI — System Architecture & Audit Traceability

**Version:** 2.1.0  
**Last Verified:** 2026-12-07  
**Architecture Style:** Modular Monolith (FastAPI + React/Vite SPA + Supabase PostgreSQL/Auth/Storage)

---

## 1. Repository Audit Summary (Verified Baseline)

### 1.1 Existing & Verified Technology Stack
| Layer | Verified Implementation | Source Reference |
|---|---|---|
| Frontend | React `18.3.1`, TypeScript `5.7.2`, Vite `6.0.7`, Tailwind CSS `3.4.17` | `frontend/package.json` |
| UI & Routing | `shadcn/ui` (Radix UI), `lucide-react`, `react-router-dom` `7.1.1`, `@tanstack/react-query` `5.62.7` | `frontend/package.json` |
| Backend | FastAPI `>=0.115.0`, Python `3.12.10` (`>=3.11`), Pydantic v2 `>=2.9.0` | `backend/pyproject.toml` |
| Persistence | SQLAlchemy `>=2.0.36` async (`asyncpg`), Alembic `>=1.14.0` (`0001`–`0028`) | `backend/alembic/versions/` |
| Auth & DB | Supabase Auth (JWKS JWT verification) + PostgreSQL + RLS (`autoinsure_app` role) | `backend/app/core/security.py` |
| AI / ML / OCR | Ollama (`gemma3:4b`, `embeddinggemma`), `IsolationForest` / ML predictor, PaddleOCR config | `backend/app/core/config.py` |
| Payments & Deploy | Razorpay test/live HMAC verification, Vercel (`vercel.json` + `api/index.py`) | `vercel.json`, `backend/app/modules/payments/` |

### 1.2 Implementation Status Matrix
| Component | Status | Notes |
|---|---|---|
| Shared Auth, RBAC, RLS, Audit, Rate Limiting | **Existing and verified** | 10 roles (`customer`, 7 staff roles, `admin`, `super_admin`) + AAL2 MFA & RLS (`0001`–`0028`) |
| Motor Insurance (`vehicles`, `policies`, `claims`, `intelligence`, `staff`) | **Existing and verified** | Claim prediction, `IsolationForest` fraud anomaly, reserve estimation, staff review |
| Health Insurance (`health` module + migration `0014`) | **Existing and verified** | Products, estimator, compare, `demo_issued` policies, claims, 80D/80C, EN/TA AI |
| Life Insurance (`life` module + migration `0015`) | **Existing and verified** | 9 categories, term/PV calculators, nominees, death claims, 80C/10(10D), EN/TA AI |
| InsureMate AI (`assistant` module + domain assistants) | **Existing and verified** | Prompt injection guard, EN/TA support, source citation, Ollama fallback |
| Live Insurer APIs, Live Razorpay KYC, ClamAV daemon, Live Ollama daemon | **Requires external integration** | Demonstration/sandbox modes active until live credentials/daemons are provisioned |

---

## 2. Target Modular Monolith Architecture

AutoInsure AI is structured as a **6-layer modular monolith**:
1. **Presentation Layer (`frontend/src/`):** Unified `AppShell` and `PublicHeader`, domain-specific landing/dashboard pages for Motor, Health, and Life, plus Staff/Admin portals.
2. **API & Authentication Layer (`backend/app/main.py`, `backend/app/core/`):** FastAPI `/api/v1` routers, JWKS JWT verification, `require_roles(...)` RBAC, request ID middleware, `no-store` cache headers, rate limiting.
3. **Insurance Domain Layer (`backend/app/modules/`):** Independent business domains:
   - **Motor:** `vehicles`, `policies`, `claims`, `intelligence`, `services`
   - **Health:** `health`
   - **Life:** `life`
4. **Shared Application Services:** `identity`, `customers`, `dashboard`, `documents`, `payments`, `policy_links`, `phase9`, `location`, `staff`
5. **AI & ML Layer:** `assistant` (InsureMate orchestrator, RAG, safety), `intelligence` (Motor claim predictor, `IsolationForest` fraud scoring, reserve estimation), `staff` ML risk endpoints, and domain OCR hint extraction.
6. **Data & Storage Layer:** Supabase PostgreSQL with Row Level Security (`autoinsure_app`), Supabase Storage / local private dev storage, and Alembic migrations (`0001`–`0015`).

---

## 3. System Architecture Diagrams (12 Views)

### Diagram 1 — High-Level System Architecture
```mermaid
flowchart LR
    U["Customer & Staff/Admin"] --> FE["React + Vite Frontend"]
    FE --> API["FastAPI /api/v1 Gateway"]
    API --> AUTH["Supabase JWKS Auth & RBAC"]
    AUTH --> M["Motor Module"]
    AUTH --> H["Health Module"]
    AUTH --> L["Life Module"]
    M --> SH["Shared Services (Payments, Docs, Audit, Notify)"]
    H --> SH
    L --> SH
    SH --> AI["AI/ML Layer (InsureMate, ML, OCR)"]
    M --> DB[("PostgreSQL + RLS & Storage")]
    H --> DB
    L --> DB
    SH --> EXT["External Integrations (Razorpay, Ollama, Insurers)"]
```

### Diagram 2 — C4 Context Diagram
```mermaid
flowchart TB
    Cust["Customer"] --> Sys["AutoInsure AI Platform"]
    Adm["Staff & Admin"] --> Sys
    Sys --> Ins["External Insurer APIs (Sandbox/Live)"]
    Sys --> Hosp["Hospital & Garage Directories"]
    Sys --> Pay["Razorpay Payment Gateway"]
    Sys --> AIRT["Ollama Runtime (Gemma 3 4B)"]
    Sys --> Store["Supabase Auth, PostgreSQL & Storage"]
    Sys --> Reg["Regulatory & Geo Sources (IRDAI Refs, Pincode, OSRM, Overpass)"]
```

### Diagram 3 — C4 Container Diagram
```mermaid
flowchart TB
    SPA["Frontend SPA (React 18, TypeScript, Vite)"] -->|HTTPS JSON| BE["Backend API (FastAPI Modular Monolith)"]
    SPA -->|Auth Session| SupaAuth["Supabase Auth (JWKS)"]
    BE -->|Verify JWT| SupaAuth
    BE -->|Async SQL + RLS| PG[("Supabase PostgreSQL")]
    BE -->|Signed URLs / Objects| Obj["Supabase Storage / Private Store"]
    BE -->|Chat & Embeddings| Ollama["Ollama (gemma3:4b, embeddinggemma)"]
    BE -->|OCR| OCR["PaddleOCR / Extraction Pipeline"]
    BE -->|Orders & Webhooks| RZP["Razorpay Gateway"]
```

### Diagram 4 — Component Architecture
```mermaid
flowchart TB
    subgraph Motor["Motor Insurance"]
        MV["Vehicles & Policies"] --> MC["Motor Claims"]
        MC --> MML["Claim Predictor, IsolationForest & Reserves"]
    end
    subgraph Health["Health Insurance"]
        HP["Health Catalogue & Quotes"] --> HA["Applications & Demo Policies"]
        HA --> HC["Hospitalisation Claims & 80D/80C"]
    end
    subgraph Life["Life Insurance"]
        LP["Life Catalogue & Calculators"] --> LA["Applications & Nominees"]
        LA --> LC["Death Claims & 80C/10(10D)"]
    end
    subgraph AISvc["InsureMate & Document Intelligence"]
        Orch["Intent & Domain Orchestrator"] --> RAG["Verified Knowledge Retrieval"]
        RAG --> LLM["Gemma 3 4B + Safety Guardrails"]
        Doc["Upload & Malware/MIME Check"] --> POCR["PaddleOCR & Checksum Dedupe"]
    end
```

### Diagram 5 — Database ER Diagram
```mermaid
erDiagram
    USERS ||--o| CUSTOMER_PROFILES : "has"
    USERS ||--o{ USER_ROLES : "assigned"
    CUSTOMER_PROFILES ||--o{ VEHICLES : "owns"
    CUSTOMER_PROFILES ||--o{ MOTOR_POLICIES : "holds"
    MOTOR_POLICIES ||--o{ MOTOR_CLAIMS : "covers"
    CUSTOMER_PROFILES ||--o{ HEALTH_POLICIES : "holds"
    HEALTH_POLICIES ||--o{ HEALTH_CLAIMS : "covers"
    CUSTOMER_PROFILES ||--o{ LIFE_POLICIES : "holds"
    LIFE_POLICIES ||--o{ LIFE_NOMINEES : "designates"
    LIFE_POLICIES ||--o{ LIFE_CLAIMS : "covers"
    CUSTOMER_PROFILES ||--o{ PAYMENT_TRANSACTIONS : "initiates"
    CUSTOMER_PROFILES ||--o{ AUDIT_LOGS : "recorded_in"
    KNOWLEDGE_DOCUMENTS ||--o{ KNOWLEDGE_CHUNKS : "indexed_as"
```

### Diagram 6 — Authentication and Authorization Flow
```mermaid
sequenceDiagram
    participant C as Customer/Staff
    participant SA as Supabase Auth
    participant API as FastAPI Security
    participant DB as PostgreSQL (RLS)
    C->>SA: Sign in (Email/Phone/MFA)
    SA-->>C: Access JWT
    C->>API: Request + Bearer JWT
    API->>API: Verify JWT via JWKS & check UserRole
    API->>DB: Set session claims & query with customer_id + RLS
    DB-->>API: Scoped rows (or 404 on mismatch)
    API-->>C: DTO Response
```

### Diagram 7 — Motor Claim Prediction Pipeline
```mermaid
flowchart LR
    Sub["Claim Submission"] --> Doc["Document & Evidence Upload"]
    Doc --> Feat["Feature Extraction (features.py)"]
    Feat --> Val["Schema & Bounds Validation"]
    Val --> Pred["Claim Amount Predictor"]
    Val --> Fraud["IsolationForest Fraud Assessment"]
    Val --> Res["Reserve Estimation"]
    Pred --> Rev["Human Claims Officer Review"]
    Fraud --> Rev
    Res --> Rev
    Rev --> Dec["Recorded Decision & Audit Log"]
```

### Diagram 8 — Health Insurance Purchase and Claim Workflow
```mermaid
flowchart LR
    Disc["Product Discovery (Arogya Sanjeevani & Plans)"] --> Est["Premium Estimator"]
    Est --> Cmp["3-Plan Comparison"]
    Cmp --> App["Application & Medical Consent"]
    App --> Pay["Payment / Demo Issuance"]
    Pay --> Pol["Health Policy Record"]
    Pol --> Clm["Cashless / Reimbursement Claim"]
    Clm --> OCR["Document Upload & OCR Hints"]
    OCR --> Off["Human Claims Assessment"]
```

### Diagram 9 — Life Insurance Application and Death Claim Workflow
```mermaid
flowchart LR
    Calc["Life Cover PV & Term Premium Calculators"] --> Sel["Plan & Rider Selection"]
    Sel --> App["Application & Financial/Medical Disclosures"]
    App --> Nom["Nominee Registration"]
    Nom --> Pol["Demo Policy Issuance (demo_issued)"]
    Pol --> DClm["Death Claim Intimation"]
    DClm --> Doc["Death Cert Upload + SHA-256 Dedupe"]
    Doc --> Settle["Human Claims Officer Verification"]
```

### Diagram 10 — InsureMate AI Architecture
```mermaid
flowchart LR
    Q["User Question (EN / TA / Tanglish)"] --> San["Prompt Injection & PII Check"]
    San --> Int["Intent & Domain Detection"]
    Int --> Ret["Domain Knowledge Retrieval"]
    Ret --> Ctx["Grounded Context + Currency Check"]
    Ctx --> Gem["Gemma 3 4B via Ollama"]
    Gem --> Val["Structured Output & Policy Guardrails"]
    Val --> Cite["Answer + Source Citation"]
    Val --> Esc["Human Handover / Support Ticket"]
```

### Diagram 11 — Document Intelligence Pipeline
```mermaid
flowchart LR
    Up["Presigned / Authenticated Upload"] --> Val["MIME, Extension & Size Check"]
    Val --> Hash["SHA-256 Checksum & Duplicate Check"]
    Hash --> Scan["ClamAV Malware Scan (when enabled)"]
    Scan --> OCR["PaddleOCR / Metadata Extraction"]
    OCR --> Conf["Extracted Hints + Customer/Officer Verification"]
    Conf --> Stor["Private Verified Storage"]
```

### Diagram 12 — Deployment Architecture
```mermaid
flowchart TB
    Dev["Vercel CDN / Nginx Container (frontend/dist)"] --> BE["FastAPI Backend (api/index.py / backend/Dockerfile)"]
    BE --> Supa["Managed Supabase (PostgreSQL + RLS + Auth + Storage)"]
    BE --> AIHost["Controlled AI Runtime (Ollama Gemma 3 4B / Gemini)"]
    BE --> PayExt["Razorpay API & HMAC Webhooks"]
    BE --> Obs["Structured Logs (structlog), TelemetryRegistry & Health Probes (/api/v1/health/*)"]
```

### Diagram 13 — Operations, Finance Governance, Monitoring & Pilot/Release Architecture
```mermaid
flowchart TB
    subgraph Portals["Role-Restricted Portals"]
        CP["Customer Portal"]
        SP["Staff Portal (8 Roles)"]
        AP["Admin Portal (Exceptions, SLA, Staff)"]
        FP["Finance Portal (Maker-Checker & Reconciliation)"]
        SAP["Super Admin Portal (Governance & Security)"]
    end

    subgraph Controls["Backend Security & Release Gates"]
        RBAC["JWKS Auth + DB RBAC + AAL2 MFA"]
        Gate["Pilot Feature & Cohort Gate (feature_flags)"]
        Aud["Immutable Audit Trails & RLS (0001..0028)"]
    end

    subgraph Observability["Telemetry, Alerting & Incident Response"]
        Tel["TelemetryRegistry (P50/P95/P99, 5xx, 401/403)"]
        FE["Frontend ErrorBoundary (/telemetry/client-events)"]
        Alt["Alert Evaluator -> super_admin_platform_alerts"]
        Inc["Security Incidents & Maintenance Windows"]
    end

    CP --> RBAC
    SP --> RBAC
    AP --> RBAC
    FP --> RBAC
    SAP --> RBAC
    RBAC --> Gate
    Gate --> Aud
    RBAC --> Tel
    FE --> Tel
    Tel --> Alt
    Alt --> Inc
```
