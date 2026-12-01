# AutoInsure AI — Architecture Decision Records Summary

See `docs/decisions/ADR-001` through `ADR-009` for full individual records. Key architectural decisions governing the multi-domain platform:

| ADR | Decision | Rationale | Trade-off / Consequence |
|---|---|---|---|
| **ADR-001** | `shadcn/ui` + Tailwind CSS + Radix UI | Accessible, customizable primitives without runtime bloat | Requires consistent token discipline across Motor, Health, Life |
| **ADR-002** | Supabase Auth + Server-Side JWKS JWT Verification | Central identity with MFA and zero local password storage | Requires `user_roles` sync and server-side RBAC enforcement |
| **ADR-003** | PostgreSQL + Row Level Security (`autoinsure_app`) | Defense-in-depth multi-tenant isolation | Migrations must explicitly grant privileges and define RLS policies |
| **ADR-004** | FastAPI Modular Monolith (`backend/app/modules/*`) | Clear domain isolation without microservice network/ops overhead | Domains must avoid cross-table shortcuts and communicate via service contracts |
| **ADR-005** | Razorpay + Server-Computed `amount_paise` + HMAC Webhooks | Prevents client-side amount tampering and supports UPI/QR | Live KYC and webhook secrets required before production payments |
| **ADR-006** | Private Object Storage + Short-Lived Signed URLs | Protects sensitive KYC, medical, and death claim documents | Local dev fallback must be disabled in production |
| **ADR-008/009** | Ollama (`gemma3:4b`) + Grounded RAG + Strict Advisory Guardrails | Data privacy and zero fabricated policy/claim decisions | Dedicated GPU/model-serving host needed for production concurrency |
| **ADR-010 (New)** | Domain-Separated Health & Life Modules (`health/`, `life/`) with `demo_issued` Flag | Allows complete digital journeys without fabricating live insurer issuance | Live insurer quotation/issuance adapters must replace `demo_issued` per partner |
