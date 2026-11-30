# ADR-004: Backend Architecture

**Status:** Accepted (Phase 0)  
**Date:** 2026-11-30  
**Module Scope:** Backend API & Business Logic  

---

## Context
AutoInsure AI spans 14 customer modules plus downstream staff workflows, document OCR, ML inference, and payment webhooks. We must decide between a modular monolith and microservices for initial architecture.

## Options Considered
1. **FastAPI Modular Monolith + separate async Celery workers & isolated ML/Ollama runtimes**
2. **Microservices architecture (separate Auth, Policy, Claim, Payment, Notification services)**
3. **Node.js / Express backend + separate Python ML service**

## Decision
Build a **Python 3.11+ FastAPI Modular Monolith** organized into 12 strict domain modules (`backend/app/modules/*`), paired with separate Celery worker processes and an isolated Ollama/ML inference container.

## Reasons
- Python unifies backend API development with Pydantic validation, SQLAlchemy, Scikit-learn, XGBoost, SHAP, Isolation Forest, Statsmodels, and PaddleOCR.
- Avoids distributed-transaction complexity (2PC/Sagas), inter-service network latency, and DevOps overhead of 8+ microservices during early product delivery.
- Explicit internal module boundaries and DTO projections enable clean extraction into standalone services later if independent scaling demands it.

## Trade-Offs
- Requires strict code-review discipline (`docs/rules.md`) to prevent modules from reaching directly into other modules' private tables or internal functions.
- Heavy CPU/GPU tasks (OCR, ClamAV, XGBoost, Ollama) must NOT run inside the FastAPI web worker event loop—they must be offloaded to Celery or separate containers.

## Security Considerations
- Single hardened API perimeter with centralized JWT middleware, CORS, rate limiting, correlation IDs, and DTO projection filters (`CustomerClaimResponse` vs internal schemas).

## Consequences
- All customer APIs live under `/api/v1/` in a single FastAPI codebase with clear module boundaries.
- Long-running tasks (> 1s) are strictly asynchronous via Celery.
