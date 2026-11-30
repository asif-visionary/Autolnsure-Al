# ADR-007: Background Worker Architecture

**Status:** Accepted (Phase 0)  
**Date:** 2026-11-30  
**Module Scope:** M06 (Claims), M07 (Documents), M08 (Payments), M11 (Notifications)  

---

## Context
AutoInsure AI performs CPU/I/O-heavy operations—ClamAV malware scanning, PaddleOCR extraction, XGBoost/SHAP/Isolation Forest scoring, transactional emails/SMS, Razorpay reconciliation sweeps, and renewal reminders—that must not block FastAPI HTTP request threads.

## Options Considered
1. **Celery 5 + Redis 7 broker + dedicated priority queues + Celery Beat**
2. **FastAPI `BackgroundTasks` in-process**
3. **Temporal / Kafka + custom consumers**

## Decision
Use **Celery 5 with Redis 7** across four priority-separated queues (`critical`, `documents`, `ai`, `maintenance`), paired with **Celery Beat** for scheduled sweeps and **self-hosted n8n** only for lightweight operational/notification orchestration.

## Reasons
- FastAPI `BackgroundTasks` loses in-flight jobs on container restart/deploy and lacks retries, rate limits, or dead-letter handling.
- Celery provides durable task persistence (via Redis AOF + DB job status tables), exponential backoff retries, queue isolation (slow OCR never delays payment reconciliation), and native Python integration with PaddleOCR & scikit-learn.
- Temporal/Kafka adds disproportionate operational complexity for Phase 1–2 scale.

## Trade-Offs
- Requires running Redis with persistence (`appendonly yes`) and monitoring queue depth/worker heartbeats in Grafana.
- Tasks must be written idempotently since Celery uses at-least-once delivery semantics.

## Security Considerations
- Celery workers do not accept untrusted raw payloads directly; jobs pass `document_id` / `claim_id` / `order_id` UUIDs and re-read authoritative state from PostgreSQL.
- Redis must run on a private subnet with `AUTH` password and no public port exposure.

## Consequences
- `document_processing_jobs` and `agent_runs` tables mirror Celery job lifecycle so UI polling has deterministic status visibility.
- Failed jobs exhausting max retries enter a DLQ alert channel.
