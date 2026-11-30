# ADR-008: Local vs. Hosted LLM Strategy (InsureMate)

**Status:** Accepted (Phase 0)  
**Date:** 2026-11-30  
**Module Scope:** M10 (InsureMate AI Assistant)  

---

## Context
InsureMate answers bilingual (English & Tamil) customer queries about their policies, claims, missing documents, and insurance terminology. Sending customer policy/claim PII to external public LLM APIs creates DPDP Act privacy risks, data residency concerns, and unpredictable per-token billing.

## Options Considered
1. **Self-hosted Ollama running `gemma3:4b` (with `qwen2.5` / `qwen3` benchmarked fallback)** inside private VPC
2. **Hosted Cloud LLM APIs (OpenAI / Gemini API / Anthropic)**
3. **Rule-based FAQ bot without an LLM**

## Decision
Deploy **self-hosted Ollama inside the private VPC** running **Gemma 3 4B** (`Q4_K_M`, ~3.5 GB weights, 6–8 GB VRAM/RAM) as the primary local LLM candidate, with Qwen models evaluated during Phase 8 Tamil quality benchmarking, backed by deterministic fallback templates when Ollama is unavailable.

## Reasons
- **Zero PII Egress:** Sensitive customer claim summaries and policy numbers never leave the private infrastructure.
- **Cost Predictability:** No per-token API surprise bills under high traffic or spam attempts.
- **Multilingual & Compact:** Gemma 3 4B runs comfortably on a single 8 GB VRAM GPU (e.g., RTX 4060 / cloud L4/T4 slice) and supports long context windows.

## Trade-Offs
- **Tamil Quality Risk:** 4B quantized local models can produce unnatural Tamil phrasing or hallucinate subtle insurance nuances; Phase 8 requires explicit EN/TA evaluation benchmarks before enabling Tamil LLM responses in production (falling back to curated Tamil templates if quality falls short).
- **Hardware & Latency:** Requires GPU provisioning in staging/production; CPU-only execution can exceed 10s latency.

## Security Considerations
- Ollama runs in an isolated container with **no outbound internet access** and **no direct database credentials**.
- All prompts enforce strict system instructions, untrusted-text delimiters (for OCR/user input), and output guardrails checking for cross-customer IDs or unauthorized decision statements.

## Consequences
- `agent_runs` logs latency, model version, token count, and fallback trigger rate.
- If Ollama times out (> 12s) or crashes, InsureMate gracefully serves deterministic policy/claim status summaries and offers one-click human support escalation.
