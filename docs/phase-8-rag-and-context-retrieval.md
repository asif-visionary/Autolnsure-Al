# Phase 8 — RAG & Customer Context Retrieval

## Structured Facts vs Semantic/Knowledge Retrieval
- **Structured Customer Context (`tool_registry.py`):** Live policy status, expiry dates, IDV, deductibles, claim `customer_status`, document checklist, vehicles, renewals, and repairs are fetched deterministically from PostgreSQL via `principal.user_id`.
- **Approved Knowledge Retrieval (`retrieval.py`):** `knowledge_articles` and `knowledge_chunks` (plus approved bilingual baseline glossary) provide coverage explanations, claim procedures, and protection add-on descriptions.

## Strict Authorization & Isolation
- `customer_id` is **never** accepted from chat messages, request bodies, or model arguments (`extra="forbid"`).
- Prohibited fields (`fraud_review_flagged`, `fraud_anomaly`, `investigator_notes`, `reserve_forecast`, `internal_payload_json`, `internal_status`) are never retrieved into model context and are actively redacted by `safety.py`.
