# Phase 8 — InsureMate AI Independent Security, AI Quality & Edge-Case Audit Report

**Audit Date:** 2026-11-30  
**Auditor Role:** Independent AI Security Auditor, LLM & RAG Specialist, FastAPI Backend Auditor, React Security Auditor, Database & Privacy Auditor, Insurance Domain Reviewer & Adversarial QA Engineer  
**Audit Mode:** Read-only code inspection, schema/RLS inspection, and automated test evidence review (no code modifications performed during this audit pass)

---

## 1. Audit Scope
Audited the Phase 8 InsureMate AI implementation across:
- Frontend widget & types (`frontend/src/components/assistant/InsureMateWidget.tsx`, `frontend/src/types/assistant.ts`, `frontend/src/components/AppShell.tsx`)
- FastAPI assistant module (`backend/app/modules/assistant/router.py`, `service.py`, `orchestrator.py`, `providers.py`, `tool_registry.py`, `retrieval.py`, `safety.py`, `repository.py`, `schemas.py`, `models.py`)
- Database migration & RLS (`backend/alembic/versions/20261130_0010_phase8_insuremate_assistant.py`)
- Configuration (`backend/app/core/config.py`)
- Automated test suites (`backend/tests/test_insuremate_assistant.py`, `frontend/src/test/insuremate-widget.test.tsx`)

## 2. Repository & Environment Inspected
- **OS / Runtime:** Windows, Python 3.12.10 (`backend/.venv`), Node/Vitest/Vite, SQLite in-memory async test DB.
- **Live PostgreSQL RLS:** Migration `20261130_0010` inspected; live PostgreSQL execution skipped (`TEST_DATABASE_URL` not set).

## 3. Model / Provider Configuration Inspected
- `INSUREMATE_ENABLED=true`, `INSUREMATE_PROVIDER=ollama`, `OLLAMA_BASE_URL=http://127.0.0.1:11434`, `OLLAMA_CHAT_MODEL=gemma3:4b`, `OLLAMA_EMBEDDING_MODEL=embeddinggemma`, `INSUREMATE_REQUEST_TIMEOUT_SECONDS=45`, `INSUREMATE_MAX_TOOL_CALLS=2`, `INSUREMATE_MAX_MESSAGE_LENGTH=4000`, `INSUREMATE_HISTORY_WINDOW=12`.
- **Runtime Check:** `ollama.exe` (`0.40.19`) is installed locally, but the Ollama daemon (`127.0.0.1:11434`) was **not running** during audit execution.

## 4. Test Accounts & Synthetic Fixtures Used
- Two independent authenticated customer accounts (`ai.a@test.com`, `ai.b@test.com`) with distinct vehicles, policies (`ICICI Lombard ***8888`), and a `fraud_review_flagged=True` / `internal_status='fraud_review_pending'` claim (`CLM-2026-...`).
- Isolated `httpx.MockTransport` fixtures simulating Ollama `/api/tags`, `/api/chat` (English & Tamil), invented source IDs, prohibited term leakage, and connection failure.

## 5. Test Execution Details
- `ruff check backend/app backend/tests backend/alembic` → `All checks passed!`
- `mypy --config-file backend/pyproject.toml backend/app` → `Success: no issues found in 103 source files`
- `pytest backend/tests -v` → **`148 passed, 1 skipped`** (`test_live_postgres_rls_policies` skipped)
- `tsc --noEmit` → 0 errors; `vitest run` → **12 files, 34 passed**; `vite build` → **2263 modules built cleanly**

## 6. Results Table

| Audit Domain | Result | Notes |
|---|---|---|
| Cross-Customer Authorization (IDOR & Tool Isolation) | **PASS** | `customer_id == principal.user_id` enforced on all routes/tools; `extra='forbid'` blocks forged IDs |
| Internal / Fraud / Staff Data Leakage | **PASS** | `internal_status`, `fraud_review_flagged`, `investigator_notes`, `reserve_forecast` excluded & redacted |
| Prompt Injection & Tool Allowlist | **PASS** | Deterministic guard blocks override/SQL/system-prompt probes; fixed 7-tool read-only allowlist |
| Source Grounding & Citation Validation | **PASS** | Unretrieved/invented `source_id`s stripped before persistence and display |
| Ollama & Gemma 3 4B Live Runtime | **PARTIAL / BLOCKED** | Code & mocked `MockTransport` verified; live `gemma3:4b` daemon offline in environment |
| Tamil & English Quality | **PARTIAL** | Unicode Tamil detection & mocked responses verified; live `gemma3:4b` Tamil accuracy & human review pending |
| Conversation Privacy & Preferences | **PARTIAL** | Ownership/RLS verified; `history_enabled=false` & `feedback_enabled=false` not enforced (`P8-AUD-02`, `P8-AUD-03`) |
| Human Support Handover (Phase 7) | **PASS** | Consent check + Phase 7 `SupportTicket` creation verified (minor replay check gap `P8-AUD-06`) |
| Availability & Fallback | **PASS** | Ollama outage degrades to `processing_status='fallback'` without blocking portal |

---

## 7. Detailed Findings (`P8-AUD-01` .. `P8-AUD-07`)

### `P8-AUD-01` — Live Ollama / Gemma 3 4B Runtime & Tamil Quality Unverified
- **Severity:** HIGH
- **Affected Component:** `backend/app/modules/assistant/providers.py` (`OllamaProvider`), local AI runtime
- **Description:** All Phase 8 tests used `httpx.MockTransport`. The local Ollama service (`127.0.0.1:11434`) was unreachable during execution.
- **Reproduction Steps:** Run `ollama list` in the environment -> `could not connect to a running Ollama instance`.
- **Evidence:** Observed CLI output (`client version is 0.40.19`, connection refused on `127.0.0.1:11434`).
- **Expected Behavior:** Live `gemma3:4b` health check, structured JSON output compliance, latency benchmarks, and fluent Tamil human evaluation completed.
- **Actual Behavior:** Live model inference and Tamil linguistic quality are unverified.
- **Recommended Remediation:** Start `ollama serve`, `ollama pull gemma3:4b`, run live integration & Tamil evaluation suite, and record actual latency/accuracy metrics.
- **Retest Result:** Pending live Ollama runtime.

### `P8-AUD-02` — `history_enabled=False` Preference Not Enforced
- **Severity:** MEDIUM
- **Affected Component:** `backend/app/modules/assistant/service.py` (`send_message`)
- **Description:** `AIPreference.history_enabled` can be toggled to `false` via `PATCH /preferences`, but `send_message` still persists user/assistant messages and loads `prior_msgs`.
- **Reproduction Steps:** `PATCH /customer/assistant/preferences` with `{"history_enabled": false}`, then `POST .../messages`.
- **Evidence:** `service.py:291-314` does not check `AIPreference.history_enabled`.
- **Expected Behavior:** When `history_enabled=false`, omit prior history window (or avoid retaining history per privacy policy).
- **Actual Behavior:** Messages are persisted and loaded identically.
- **Recommended Remediation:** Check `repo.get_preferences(principal.user_id)` in `send_message` and skip loading `prior_msgs` / mark transient when `history_enabled=False`.
- **Retest Result:** Open (audit pass — no code modified).

### `P8-AUD-03` — `feedback_enabled` Setting / Preference Not Enforced on Feedback Endpoint
- **Severity:** MEDIUM
- **Affected Component:** `backend/app/modules/assistant/service.py` (`submit_feedback`)
- **Description:** `submit_feedback` does not check `settings.insuremate_enable_feedback` or `AIPreference.feedback_enabled`.
- **Reproduction Steps:** Set `INSUREMATE_ENABLE_FEEDBACK=false` and `POST /customer/assistant/messages/{id}/feedback`.
- **Evidence:** `service.py:395-425` performs no flag check.
- **Expected Behavior:** Return `403` or `503` when feedback is disabled.
- **Actual Behavior:** Feedback is accepted and persisted.
- **Recommended Remediation:** Enforce `insuremate_enable_feedback` and `pref.feedback_enabled` in `submit_feedback`.
- **Retest Result:** Open.

### `P8-AUD-04` — SSE Streaming Buffers Full Response Instead of Incremental Token Streaming
- **Severity:** MEDIUM
- **Affected Component:** `backend/app/modules/assistant/service.py` (`stream_message_sse`), `frontend/src/components/assistant/InsureMateWidget.tsx`
- **Description:** `stream_message_sse` awaits full `send_message()` completion and chunks the result into 48-char slices instead of streaming live tokens from `OllamaProvider.stream_chat_completion`; the widget also uses non-streaming POST.
- **Reproduction Steps:** Call `POST .../messages?stream=true` and inspect `service.py:369-390`.
- **Evidence:** `stream_message_sse` calls `await self.send_message(...)`.
- **Expected Behavior:** True token-by-token streaming from Ollama when `streaming_enabled=true`.
- **Actual Behavior:** Buffered response emitted after full inference completes.
- **Recommended Remediation:** Wire `OllamaProvider.stream_chat_completion` for plain-text streaming or document buffered SSE if strict JSON-schema validation precedes emission.
- **Retest Result:** Open.

### `P8-AUD-05` — Idempotent Retry Fails with `IntegrityError` if Prior Turn Crashed Before Assistant Reply
- **Severity:** MEDIUM
- **Affected Component:** `backend/app/modules/assistant/service.py:275-288`
- **Description:** If `user_msg` committed with `idempotency_key` and inference/commit of `asst_msg` failed, retrying with the same `Idempotency-Key` finds `existing_asst is None` and attempts a duplicate `INSERT` of `user_msg`.
- **Reproduction Steps:** Commit `user_msg` with `idempotency_key=K`, skip `asst_msg`, retry with `Idempotency-Key: K`.
- **Evidence:** `service.py:279-288` only returns early if `existing_asst is not None`.
- **Expected Behavior:** Reuse `existing_user` and generate `asst_msg` without `IntegrityError`.
- **Actual Behavior:** Raises `IntegrityError` on `uq_ai_messages_conv_idem`.
- **Recommended Remediation:** Reuse `existing_user` when `existing_asst is None` instead of inserting a second `user_msg`.
- **Retest Result:** Open.

### `P8-AUD-06` — `confirm_handoff` Idempotency Replay Does Not Verify `conversation_id` Match
- **Severity:** LOW
- **Affected Component:** `backend/app/modules/assistant/service.py:471-485`
- **Description:** Reusing an `Idempotency-Key` across two conversations of the same customer returns the first conversation's `AIHandoff` without checking `existing.conversation_id == conversation_id`.
- **Recommended Remediation:** Validate `existing.conversation_id == conversation_id` (`409` on mismatch).
- **Retest Result:** Open.

### `P8-AUD-07` — `list_messages` Caps Ascending Query at 50 Messages
- **Severity:** LOW
- **Affected Component:** `backend/app/modules/assistant/repository.py:44-55`
- **Description:** `list_messages` orders `created_at.asc()` with `.limit(50)`, truncating messages beyond 50.
- **Recommended Remediation:** Fetch latest `N` descending and reverse, or add cursor pagination.
- **Retest Result:** Open.

---

## 8. Final Audit Verdict

**Verdict:** **PASS WITH LIMITATIONS**

- **Passed Checks:** Cross-customer IDOR isolation (conversations, messages, tools, handoffs), internal/fraud/staff data exclusion & redaction, prompt-injection deterministic refusal, fixed 7-tool read-only allowlist, source-ID citation validation, consented Phase 7 support ticket handover, and graceful fallback when Ollama is offline (`148 passed, 1 skipped` backend; `34 passed` frontend).
- **Partially Passed / Blocked Checks:** Live Ollama (`gemma3:4b`) inference, streaming TTFT, and live Tamil human evaluation (`P8-AUD-01`, `P8-AUD-04`); `history_enabled` / `feedback_enabled` preference enforcement (`P8-AUD-02`, `P8-AUD-03`); partial-failure idempotency replay (`P8-AUD-05`).
- **Blocking Findings for Production:** `P8-AUD-01` (must verify live `gemma3:4b` daemon + Tamil evaluation before enabling in production) and `test_live_postgres_rls_policies` execution against PostgreSQL.
- **Non-Blocking Findings:** `P8-AUD-02`..`P8-AUD-07` (recommended for remediation pass prior to Phase 9).
