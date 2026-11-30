# ADR-006: Object Storage for Customer Documents and Receipts

**Status:** Accepted (Phase 0)  
**Date:** 2026-11-30  
**Module Scope:** M04 (Vehicles), M05 (Policies), M06 (Claims), M07 (Documents), M08 (Receipts)  

---

## Context
Customers upload sensitive identity and claim documents (RC books, driving licences, repair estimates, FIRs, accident photos/videos) and download policy schedules and GST receipts. Files must remain strictly private, virus-scanned prior to access, and offloaded from FastAPI memory.

## Options Considered
1. **Private S3-Compatible Object Storage (AWS S3 `ap-south-1` / MinIO dev / Supabase Private Storage Pro)** using short-lived presigned URLs
2. **Storing file blobs in PostgreSQL `BYTEA` columns**
3. **Local container filesystem storage**

## Decision
Use **Private S3-compatible Object Storage** (Supabase Private Storage or AWS S3 `ap-south-1` Mumbai via `boto3` S3 adapter; MinIO for local Docker dev) with **zero public buckets**, **quarantine-then-verify prefix isolation**, and **short-lived presigned URLs**.

## Reasons
- Keeps multi-megabyte image/PDF/video streaming off FastAPI workers.
- Native server-side encryption (SSE-AES256 / KMS), lifecycle retention policies, and regional data residency in India (`ap-south-1`).
- Supabase Free Storage (1 GB total) suffices only for dev/demo; S3 adapter abstraction allows seamless production scale.

## Trade-Offs
- Requires strict CORS configuration on the bucket for direct browser PUTs and an async `POST /documents/{id}/complete` + ClamAV pipeline to prevent unverified uploads from lingering.
- Presigned URLs expire (≤ 300s download, ≤ 600s upload), requiring frontend retry/refresh logic on slow networks.

## Security Considerations
- Uploads land exclusively in `quarantine/{customer_id}/{document_id}`; files are **never** downloadable by users or staff until ClamAV passes and magic bytes match the declared MIME type, moving the object to `verified/`.
- Every download URL requires backend ownership verification (`document.customer_id == current_customer.id` or authorized staff role) and logs an audit entry.

## Consequences
- `documents` table stores `storage_bucket`, `object_key`, `sha256_checksum`, and `processing_status`.
- Scheduled Celery sweep deletes abandoned `upload_pending` / `quarantine/` objects older than 24 hours.
