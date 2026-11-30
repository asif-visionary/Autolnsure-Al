# Phase 8 — InsureMate AI Assistant Overview

## Purpose
InsureMate AI (`M10`) is an authenticated customer-facing insurance guidance assistant embedded as a floating widget across the AutoInsure AI customer portal (`InsureMateWidget.tsx`).

## Key Capabilities
- **Grounded Policy, Claim, Document, Renewal & Protection Q&A:** Answers strictly from verified customer records and approved knowledge articles.
- **Bilingual English & Tamil (`en` / `ta`):** Automatic Tamil script (`\u0B80-\u0BFF`) detection and manual language switcher.
- **Persistent Conversation History:** Create, rename, archive, and soft-delete conversations (`ai_conversations`, `ai_messages`, `ai_message_sources`).
- **Validated Source Citations:** Every cited `source_id` is checked against the current turn's retrieved source allowlist.
- **Feedback & Human Handover:** Per-message feedback (`ai_feedback`) and consent-confirmed handover (`handoff/preview` -> `handoff/confirm`) creating a real Phase 7 `SupportTicket`.
- **Honest Degradation:** When local Ollama (`gemma3:4b`) is offline or unavailable, InsureMate displays a clear fallback notice and keeps the entire customer portal operational.
