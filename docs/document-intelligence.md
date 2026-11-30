# Document Intelligence & PaddleOCR Pipeline — AutoInsure AI (Phase 5)

**Module:** `backend/app/modules/documents/`  
**Version:** 1.0.0  
**Last Updated:** 2026-11-30

---

## 1. Architecture & Processing Flow

1. **Upload URL (`POST /api/v1/customer/documents/upload-url`)**:
   - Validates `document_type` against centralized `DOCUMENT_TYPE_REGISTRY` (14 motor insurance categories across policy, vehicle, and claim scopes).
   - Validates ownership of optional linked `claim_id`, `vehicle_id`, and `policy_id`.
   - Issues short-lived signed PUT URL (`<= 300s`) pointing to private `quarantine/` storage.
2. **Upload Completion (`POST /api/v1/customer/documents/{id}/upload-complete`)**:
   - Verifies file presence, magic-byte signatures (`PDF`, `JPEG`, `PNG`, `WebP`), rejects `/Encrypt` PDFs and decompression-bomb images (`> 25M px`), computes SHA-256 hash.
   - Runs ClamAV `INSTREAM` scan when `CLAMAV_ENABLED=true` (records `scan_skipped_unconfigured` honestly when disabled). Quarantines infected files (`422 MALWARE_DETECTED` + `403 DOCUMENT_QUARANTINED` on download).
   - Promotes clean bytes to `verified/` storage, creates an idempotent `DocumentProcessingJob` (`idempotency_key=ocr:{doc_id}:{hash}`), and returns `202 Accepted` while running the OCR pipeline asynchronously.
3. **OCR & Page Rendering (`ocr_provider.py`)**:
   - `DocumentOCRProvider` isolates `PaddleOCRProvider` (PaddleOCR `3.7.0`, `pypdfium2` PDF-to-image rendering up to `30` pages) from FastAPI routes.
   - Outputs page number, line text, bounding boxes, and line confidence.
   - Scrubs Aadhaar (`XXXX-XXXX-####`), PAN (`XXXXX####X`), and email PII via `redact_sensitive_ocr_text()` before persisting `extracted_text_redacted`.
   - Language support: `en` (verified); `ta` (experimental — requires Tamil model evaluation before production claim).
4. **Classification, Extraction & Consistency (`extractor.py`)**:
   - `classify_document()` assigns weighted category confidence with explicit `"unknown"` fallback (`< 0.35`). Never overwrites the customer's declared `document_type`; flags `classification_mismatch=true` when they disagree (`>= 0.55`).
   - `extract_structured_fields()` extracts policy, repair estimate / garage invoice, RC, and accident report fields with field-level confidence thresholds (`FIELD_CONFIDENCE_THRESHOLDS`).
   - `evaluate_document_consistency()` checks policy number, vehicle registration number, duplicate SHA-256, and field confidence. **OCR success never sets `verified_by_authorized_reviewer`**.
5. **Dynamic Claim Checklist (`GET /api/v1/customer/claims/{id}/document-checklist`)**:
   - Rule-traceable checklist (`build_claim_checklist_rules`): FIR is required only for theft, fire, or third-party involvement — never hardcoded mandatory for all claims.
