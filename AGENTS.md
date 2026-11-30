# AGENTS.md — AI Coding Agent Instructions for AutoInsure AI

**STOP AND READ THIS FILE BEFORE WRITING ANY CODE OR MODIFYING ANY MODULE.**

AutoInsure AI is a regulated, financial-grade automobile insurance intelligence platform. Every AI coding agent working in this repository MUST follow this mandatory workflow and safety contract.

---

## 1. Mandatory Pre-Implementation Reading Order
Before implementing or modifying any feature, you MUST read:
1. **`docs/prd.md`** — Understand the feature scope, user stories, acceptance criteria, and provenance rules for the target module (`M01`–`M14`).
2. **`docs/architecture.md`** & relevant **`docs/decisions/ADR-*.md`** — Respect modular monolith boundaries, trust boundaries, and technology choices.
3. **`docs/data-model.md`** & **`docs/api-contracts.md`** — Use exact table/column names, integer `paise` money representation, UTC timestamps, state machines, and `/api/v1/` contracts.
4. **`docs/security.md`** & **`docs/rules.md`** — Enforce authentication, ownership (`customer_id`), RLS, DTO projections, file quarantine, webhook HMAC verification, and LLM scoping.
5. **`docs/design.md`** — Reuse `shadcn/ui` + `Kibo UI` primitives, design tokens, responsive rules, and all 10 UI states (only for frontend work).
6. **`docs/edge-cases.md`** — Review every `EC-*` entry mapped to the module you are implementing and write tests for them.
7. **`docs/tasks.md`** & **`docs/memory.md`** — Verify task dependencies and exact acceptance criteria before marking anything complete.

---

## 2. Hard Invariants (Never Violate)
- **No Unapproved Scope Jumps:** Do not implement application code during Phase 0. In Phase 1+, work strictly on the assigned task without refactoring unrelated modules.
- **Zero Cross-Customer Leakage:** Every customer query/endpoint must enforce `customer_id == current_customer.id` AND PostgreSQL RLS. Return `404` on unauthorized/missing resource IDs.
- **Zero Staff/Fraud/Reserve Leakage:** Customer APIs and InsureMate MUST NEVER expose `fraud_review_flagged`, `fraud_anomaly` scores, `investigator_notes`, `internal_payload_json`, or `reserve_forecast` data.
- **Zero Role Escalation:** Public registration and profile endpoints MUST ignore/reject any client-supplied `role` and force `user_roles.role = 'customer'`.
- **Zero Unverified Payment Success:** Never trust frontend payment callbacks or client-supplied amounts. Always compute `amount_paise` server-side and verify via Razorpay API + HMAC-SHA256 over raw webhook bytes.
- **Zero Insecure File Handling:** Uploads go to `quarantine/` via presigned PUT, pass magic-byte checks + ClamAV scan before moving to `verified/`, and download only via short-lived signed URLs (`≤ 300s`).
- **Zero Autonomous AI Decisions:** LLMs and ML models are strictly advisory. An LLM must never invent coverage, approve/reject claims, trigger payments, or hold direct DB credentials.
- **Zero Fabricated Data or Test Claims:** Never hardcode fake production policies/dashboard stats, never invent API credentials, and never claim a test or external integration passed without actually running and observing it.

---

## 3. Completion & Documentation Discipline
Before declaring any task in `docs/tasks.md` complete:
1. Run unit, integration, and (where applicable) E2E/accessibility checks covering the relevant `docs/edge-cases.md` scenarios.
2. Confirm no secrets, PII logs, or `any` / unvalidated schemas were introduced.
3. Update `docs/tasks.md` status only when all acceptance criteria demonstrably pass.
4. Update `docs/memory.md` (and `docs/api-contracts.md` / `docs/data-model.md` / `docs/edge-cases.md` if any contract changed).
