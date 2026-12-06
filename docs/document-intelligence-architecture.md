# Document Intelligence & PaddleOCR Architecture — AutoInsure AI

**Date:** 2026-12-06  
**PaddleOCR Version:** `3.7.0` (`paddlepaddle 3.3.1`, `pypdfium2`)

---

## 1. Existing Reuse vs Enhancements

- **Reused:** `PaddleOCRProvider` (`ocr_provider.py`), `DocumentsService` (`service.py`), `Document`, `DocumentProcessingJob`, `DocumentOCRResult`, `DocumentExtractedField`, `DocumentVerificationResult`, `DocumentCorrectionRequest`, private `customer-documents` storage + ClamAV quarantine.
- **Added / Extended:**
  1. **Driving Licence (`driving_licence`)** classification and structured field extraction (masked DL number, holder name, DOB, issue/validity dates, vehicle class, issuing authority).
  2. **Enhanced RC & FIR Extraction:** Owner name, registration date, vehicle class, masked engine number (`rc_book`); police station & complainant name (`fir_police_report`).
  3. **Document Processing & Field-Level Staff Review APIs:**
     - `POST /api/v1/documents/{id}/process`, `GET /api/v1/documents/{id}/processing-status`, `GET /api/v1/documents/{id}/ocr-results`, `GET /api/v1/documents/{id}/extracted-fields`
     - `GET /api/v1/staff/documents/verification-queue`, `GET /api/v1/staff/documents/{id}/review`, `PATCH /api/v1/staff/documents/{id}/fields/{field_id}`
  4. **Two-Panel Staff Document Verification UI:** Original document preview & redacted OCR text (left) + field-by-field confidence, validation, and human verification/correction controls (right).
