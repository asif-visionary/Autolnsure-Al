# ADR-003: Database Architecture

**Status:** Accepted (Phase 0)  
**Date:** 2026-11-30  
**Module Scope:** Platform Data Persistence & Vector Search  

---

## Context
AutoInsure AI manages strongly relational insurance entities (customers, vehicles, policies, claims, payments, receipts, audit logs) requiring ACID transactions, strict uniqueness constraints, foreign-key integrity, and financial precision, plus vector similarity search for InsureMate's FAQ/glossary RAG.

## Options Considered
1. **PostgreSQL 16 + `pgvector` + SQLAlchemy 2.x + Alembic + Row Level Security (RLS)**
2. **PostgreSQL + separate vector database (Pinecone / Qdrant / Milvus)**
3. **NoSQL Document DB (MongoDB / Firestore)**

## Decision
Standardize on **PostgreSQL 16** with the **`pgvector`** extension, accessed via **SQLAlchemy 2.x (async)** and **Alembic** migrations, reinforced with **PostgreSQL Row Level Security (RLS)** policies on customer-owned tables.

## Reasons
- Insurance claims, payment orders, webhook idempotency, and policy ledgers require strict ACID semantics and relational constraints (`UNIQUE`, `CHECK`, `FOREIGN KEY`).
- Monetary amounts stored in integer minor units (`BIGINT` paise) avoid floating-point rounding drift.
- `pgvector` handles glossary/FAQ embeddings cleanly inside the same transactional backup boundary without operating a second database cluster.
- RLS provides defense-in-depth tenant isolation alongside FastAPI ownership checks.

## Trade-Offs
- Requires connection pooling (`PgBouncer`) under high concurrency and careful Alembic migration discipline (zero-downtime backward-compatible migrations).
- Free-tier managed Postgres (e.g., Supabase 500 MB) is insufficient beyond early dev; production requires dedicated managed PostgreSQL.

## Security Considerations
- Application DB role cannot bypass RLS when executing customer-scoped queries (`SET LOCAL app.current_customer_id`).
- Sensitive fields (email, phone, address, OCR extracts) encrypted at rest and excluded from non-essential indexes/logs.
- Append-only protection on `audit_logs`, `claim_events`, and `payment_webhook_events`.

## Consequences
- Complete schema modeled in `docs/data-model.md`.
- Every schema change requires a reviewed Alembic migration with explicit downgrade path where safe.
