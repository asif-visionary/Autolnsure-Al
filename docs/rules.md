# Engineering & Development Rules — AutoInsure AI

**Document Version:** 1.0.0  
**Scope:** All Frontend, Backend, AI/ML, Infrastructure, and QA work on AutoInsure AI  
**Last Updated:** 2026-11-30  

---

## 1. Mandatory Non-Negotiable Principles

1. **No hardcoded production customer data:** Never commit real or realistic fake customer PII, sample policies disguised as live records, or static dashboard metrics. All Customer Portal metrics must come from authenticated `/api/v1/` APIs.
2. **No secrets in frontend source code:** Only public keys (`VITE_SUPABASE_URL`, `VITE_SUPABASE_PUBLISHABLE_KEY`, `VITE_RAZORPAY_KEY_ID`) may exist in client bundles. `SUPABASE_SERVICE_ROLE_KEY`, `RAZORPAY_KEY_SECRET`, `RAZORPAY_WEBHOOK_SECRET`, DB credentials, and S3 keys belong strictly on the backend.
3. **No frontend-only access-control checks:** UI route guards are purely UX conveniences. Every FastAPI route must enforce JWT authentication, role check, and `customer_id` ownership verification.
4. **No unverified payment success:** Never update `payment_orders` or `policies` based solely on a client callback or redirect. Verify server-side via Razorpay API + HMAC-SHA256 webhook signature.
5. **No silent failures:** Every caught error must either recover cleanly, surface an explicit user-safe error response, or log a structured error with `request_id` and increment failure metrics. Never swallow exceptions with bare `except: pass`.
6. **No insecure file storage:** Never store customer documents in public S3 buckets, serve un-scanned files from `quarantine/`, or accept files without magic-byte verification.
7. **No unrestricted LLM database access:** Ollama/InsureMate has zero DB credentials and zero write/SQL generation capabilities. It consumes only pre-scoped, read-only tool outputs for the authenticated `customer_id`.
8. **No automatic AI claim rejection or approval:** ML models and LLMs are strictly advisory. Only authorized human staff actions (`claims_officer`, `fraud_investigator`, `finance_manager`) issue binding claim decisions.
9. **No cross-customer data access:** Every customer query filters by `customer_id = current_customer.id`, backed by PostgreSQL RLS.
10. **No direct frontend DB mutations:** Browser clients must **never** query or mutate PostgreSQL directly via Supabase PostgREST/RPC for domain tables (`claims`, `policies`, `payment_orders`, `vehicles`, `user_roles`); all mutations go through FastAPI `/api/v1/`.
11. **No unreviewed dependency additions:** New npm or pip packages require license, maintenance, and security review plus ADR/documentation update if architectural.
12. **No duplicated UI components:** Reuse `frontend/src/components/ui/` (`shadcn/ui` + `Kibo UI`) and shared feature components instead of creating one-off buttons, tables, or modals.

---

## 2. Project Architecture & Naming Conventions

- **Backend Module Isolation:** Modules under `backend/app/modules/<domain>/` (`router.py`, `schemas.py`, `service.py`, `repository.py`, `models.py`) may call other modules only via their `service.py` public interface—never importing another module's `repository.py` directly.
- **Naming Conventions:**
  - Python files/functions/variables/DB tables/columns: `snake_case`
  - Python & TypeScript classes/components/types: `PascalCase`
  - TypeScript hooks/utils/variables: `camelCase` (`useClaimWizard.ts`, `ClaimStatusBadge.tsx`)
  - API JSON fields: `snake_case` consistently across Pydantic and Zod schemas (eliminates error-prone casing transforms)
  - Constants & Env vars: `UPPER_SNAKE_CASE`

---

## 3. Language-Specific Standards

### 3.1 TypeScript & React Rules
- `strict: true`, `noUncheckedIndexedAccess: true`, `noImplicitAny: true` in `tsconfig.json`. Ban `any` (use `unknown` + Zod narrowing).
- Separate server state (`@tanstack/react-query`) from local UI state; never mirror query cache into redundant Zustand stores.
- Every form uses `react-hook-form` + `zodResolver`. Disable submit buttons during `isPending` and attach `Idempotency-Key` headers on critical mutations.
- Never pass raw OCR text, error stacks, or LLM HTML via `dangerouslySetInnerHTML`. Render LLM markdown safely with sanitized AST markdown components.

### 3.2 Python & FastAPI Rules
- Python 3.11+ with full type annotations (`mypy --strict` / `pyright` clean) and `ruff` formatting/linting.
- Pydantic v2 schemas for all request/response DTOs. Request schemas for user-editable inputs set `model_config = ConfigDict(extra="forbid")` so injected fields like `role` or `fraud_review_flagged` fail fast (`422`).
- Use **separate** Response DTOs for customer vs. staff (`CustomerClaimResponse` vs `StaffClaimResponse`)—never reuse an ORM model directly as a response schema.
- All monetary values in `int` paise (`BIGINT`); never `float`.

---

## 4. Database & Migration Rules

- All schema changes happen via reviewed Alembic migrations (`alembic revision --autogenerate` followed by manual inspection).
- Every migration must include explicit `CHECK` constraints, `NOT NULL`, foreign-key `ON DELETE RESTRICT` (for financial/claim integrity), and indexes matching query filters.
- Never alter an already-merged migration file; create a new forward migration.
- Test migrations in CI (`upgrade head` -> `downgrade -1` -> `upgrade head`) before merge.

---

## 5. Error Handling, Logging & Observability

- Use typed domain exceptions (`DomainConflictError`, `OwnershipViolationError`, `InvalidStateTransitionError`) mapped in a central FastAPI exception handler to the standard `{ "error": { "code", "message", "details", "request_id" } }` envelope.
- Log structured JSON with `request_id`, `user_id` (UUID), `customer_id` (UUID), `action`, and `duration_ms`.
- **Log Scrubbing Mandate:** Never log JWTs, passwords, OTPs, Razorpay secrets, phone numbers, DOBs, PAN/Aadhaar, full registration/VIN strings where avoidable, or raw OCR extracted text.

---

## 6. Authentication, Authorization & File/Payment Security

- JWT validation must verify signature, `exp`, `iss`, `aud`, and `sessions_revoked_after` on every protected endpoint.
- File uploads must: (1) use presigned PUT to `quarantine/`, (2) verify magic bytes via `python-magic` / header inspection, (3) pass ClamAV scan before moving to `verified/`, (4) enforce size & PDF page caps.
- Payment webhook handlers must read raw request bytes (`await request.body()`) prior to JSON decoding for HMAC verification and persist `payment_webhook_events.gateway_event_id` idempotently.

---

## 7. AI Tool Permissions & Safety

- AI services cannot call HTTP/DB write endpoints, cannot query across `customer_id`, and cannot override deterministic eligibility or claim rules.
- Prompt inputs incorporating user messages or document summaries must be wrapped in explicit data delimiters and checked against injection filters.
- Every AI prediction stored in `model_predictions` must record `model_version_id` and `visibility`.

---

## 8. Testing, Documentation, Git & Code Review

- **Testing Pyramid:**
  - Unit tests (`pytest`, `vitest`): State machine transitions, money/paise math, RC normalization, HMAC verification, RBAC/DTO projection stripping, Zod schemas.
  - Integration tests (FastAPI + real PostgreSQL test DB + Redis): Ownership/IDOR attempts (`403`/`404`), idempotent claim/payment creation, webhook replay & out-of-order delivery, RLS verification.
  - E2E tests (`Playwright`): Onboarding, claim wizard draft/submit, Dynamic QR/UPI flow with mocked gateway webhook, accessibility (`axe-core`).
- **Git Commits:** Conventional Commits (`feat(claims): ...`, `fix(payments): ...`, `docs(security): ...`).
- **PR / Code Review Checklist:** Must verify (1) ownership & RLS checks, (2) no staff/fraud fields leaked in customer DTOs, (3) edge cases in `docs/edge-cases.md` covered by tests, (4) `docs/tasks.md` acceptance criteria met, (5) `docs/memory.md` and API/DB docs updated if contracts changed.
- **Environment Config:** Provide `.env.example` with placeholder variable names only; `.env` is gitignored and never committed.
