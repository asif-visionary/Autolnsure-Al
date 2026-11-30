# ADR-009: Agent Orchestration Approach

**Status:** Accepted (Phase 0)  
**Date:** 2026-11-30  
**Module Scope:** M10 (InsureMate), Internal AI/ML Pipelines  

---

## Context
The preferred tech stack mentions CrewAI or LangGraph "only where genuine agent orchestration is needed." We must decide how to orchestrate (a) InsureMate customer Q&A and (b) backend Claim Amount / Fraud / Reserve ML pipelines without introducing unnecessary latency, instability, or unsafe autonomous tool calling.

## Options Considered
1. **Deterministic Backend Tool Router (Plain Python/FastAPI) for Customer Portal + ML Pipelines** (with optional **LangGraph** only if multi-step stateful dialog routing proves necessary in Phase 8)
2. **Autonomous Multi-Agent Crew (CrewAI) per customer request**
3. **Unconstrained LLM function-calling with direct SQL/API generation**

## Decision
Use **deterministic Python orchestration** (FastAPI service + Celery chains) for all ML scoring, OCR, and InsureMate RAG/read-only context assembly. Explicitly **reject autonomous multi-agent frameworks (CrewAI)** and **prohibit unconstrained LLM SQL/write-tool execution** in the Customer Portal. Re-evaluate **LangGraph** strictly as an internal state-machine wrapper in Phase 8 only if multi-turn guided claim/utility workflows demand persistent graph checkpoints.

## Reasons
- Customer Q&A (fetch customer's own claims/policies + FAQ RAG + generate grounded reply) is a bounded 2-step pipeline—multi-agent chatter adds 5–15s latency and unpredictable failure modes for zero benefit.
- Claim Amount Prediction, Isolation Forest Fraud Scoring, and Statsmodels Reserve Forecasting are tabular/time-series ML pipelines best served by deterministic Celery tasks with reproducible inputs/outputs.
- Hardcoding read-only Python tool wrappers (`get_my_policies(customer_id)`, `get_my_claims(customer_id)`) eliminates the risk of an LLM crafting unauthorized queries or calling mutating endpoints.

## Trade-Offs
- Less "magic" autonomous multi-hop reasoning in InsureMate, which is a deliberate safety and latency advantage for regulated insurance workflows.

## Security Considerations
- Customer ID is injected strictly from verified JWT context by Python code—never supplied as an LLM tool parameter.
- Every assistant invocation is logged to `agent_runs` (without storing sensitive unmasked PII in plaintext prompts where avoidable).

## Consequences
- Phase 5 ML pipelines use Celery + scikit-learn/XGBoost/SHAP/Statsmodels directly.
- Phase 8 InsureMate implements a strict allowlisted read-only tool registry in Python.
