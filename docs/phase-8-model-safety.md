# Phase 8 — Model Safety, Prompt Injection & Output Validation

## Controls Implemented (`backend/app/modules/assistant/safety.py`)
1. **Untrusted Input Sanitization:** Strips control characters and redacts prohibited internal field names from user messages and retrieved texts.
2. **Prompt-Injection Guard:** `contains_prompt_injection()` detects instruction-override, system-prompt extraction, role-escalation, and SQL-probe patterns and returns a deterministic `out_of_scope` refusal before calling the LLM.
3. **Allowlisted Read-Only Tools:** `ALLOWED_TOOLS` permits only 7 read-only customer-scoped queries; Gemma has zero authority to approve claims, trigger payments, or mutate policies.
4. **Grounded Output Validation:** `validate_structured_output()` validates JSON against `StructuredAssistantOutput`, drops any invented `source_id` not present in the current turn's `allowed_sources`, restricts `suggested_actions` to `AllowedRoute`, and redacts prohibited terms.
