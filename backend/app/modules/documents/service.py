"""Phase 5 Document Intelligence Service: Upload, Quarantine, Malware Scan, Async OCR Job, Extraction, Consistency & Checklist."""

import asyncio
import socket
import struct
from datetime import UTC, datetime
from uuid import UUID, uuid4

from fastapi import status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings, get_settings
from app.core.database import get_session_factory
from app.core.exceptions import AppError
from app.core.logging import get_logger
from app.core.security import CurrentPrincipal
from app.modules.claims.models import ClaimDocument
from app.modules.dashboard.models import Claim, Policy, Vehicle
from app.modules.documents.extractor import (
    classify_document,
    evaluate_document_consistency,
    extract_structured_fields,
)
from app.modules.documents.models import (
    ClaimDocumentRequirement,
    Document,
    DocumentCorrectionRequest,
    DocumentExtractedField,
    DocumentOCRResult,
    DocumentProcessingJob,
    DocumentVerificationResult,
)
from app.modules.documents.ocr_provider import DocumentOCRProvider, get_ocr_provider
from app.modules.documents.registry import (
    DOCUMENT_TYPE_REGISTRY,
    assert_valid_doc_processing_transition,
    build_claim_checklist_rules,
)
from app.modules.documents.repository import DocumentsRepository
from app.modules.documents.schemas import (
    ClaimDocumentChecklistResponse,
    ClaimDocumentRequirementItemResponse,
    DocumentCorrectionCreateRequest,
    DocumentCorrectionResponse,
    DocumentExtractedDataResponse,
    DocumentExtractedFieldResponse,
    DocumentListResponse,
    DocumentProcessingJobResponse,
    DocumentSignedUrlResponse,
    DocumentSummaryResponse,
    DocumentUploadCompleteRequest,
    DocumentUploadCompleteResponse,
    DocumentUploadUrlRequest,
    DocumentUploadUrlResponse,
    DocumentVerificationItemResponse,
    DocumentVerificationStatusResponse,
)
from app.modules.identity.repository import IdentityRepository
from app.modules.insurance.models import VehicleDocument
from app.modules.vehicles.document_storage import (
    LocalDevDocumentStorage,
    get_document_storage,
    sanitize_doc_filename,
    validate_document_bytes,
    verify_doc_hmac,
)

logger = get_logger(__name__)


def scan_bytes_clamav(raw_bytes: bytes, settings: Settings) -> tuple[str, str]:
    """Scan bytes via ClamAV INSTREAM TCP protocol when enabled; fail-honest otherwise."""
    if not settings.clamav_enabled:
        return "scan_skipped_unconfigured", "ClamAV malware scanner is not configured in this environment."
    try:
        with socket.create_connection((settings.clamav_host, settings.clamav_port), timeout=10) as sock:
            sock.sendall(b"zINSTREAM\0")
            chunk_size = 8192
            for offset in range(0, len(raw_bytes), chunk_size):
                chunk = raw_bytes[offset : offset + chunk_size]
                sock.sendall(struct.pack("!I", len(chunk)) + chunk)
            sock.sendall(struct.pack("!I", 0))
            reply = sock.recv(4096).decode("utf-8", errors="replace").strip("\x00\n ")
        if "OK" in reply:
            return "clean", "ClamAV malware scan passed."
        if "FOUND" in reply:
            return "infected", "Malware signature detected; file quarantined."
        return "scan_error", "Unexpected ClamAV scan response."
    except OSError:
        return "scan_error", "ClamAV daemon unreachable."


class DocumentsService:
    def __init__(
        self,
        db: AsyncSession,
        *,
        settings: Settings | None = None,
        api_origin: str = "",
        ocr_provider: DocumentOCRProvider | None = None,
    ) -> None:
        self.db = db
        self.settings = settings or get_settings()
        self.repo = DocumentsRepository(db)
        self.identity_repo = IdentityRepository(db)
        self.storage = get_document_storage(self.settings, api_origin=api_origin)
        self.ocr_provider = ocr_provider or get_ocr_provider(self.settings)

    async def create_upload_url(
        self,
        principal: CurrentPrincipal,
        payload: DocumentUploadUrlRequest,
        *,
        ip_hash: str | None = None,
    ) -> DocumentUploadUrlResponse:
        if payload.document_type not in DOCUMENT_TYPE_REGISTRY:
            raise AppError("INVALID_DOCUMENT_TYPE", "Unsupported document category.", status.HTTP_422_UNPROCESSABLE_ENTITY)

        claim, vehicle, policy = await self.repo.verify_linked_entities(
            principal.user_id,
            claim_id=payload.claim_id,
            vehicle_id=payload.vehicle_id,
            policy_id=payload.policy_id,
        )
        if payload.claim_id is not None and claim is None:
            raise AppError("CLAIM_NOT_FOUND", "Linked claim not found.", status.HTTP_404_NOT_FOUND)
        if payload.vehicle_id is not None and vehicle is None:
            raise AppError("VEHICLE_NOT_FOUND", "Linked vehicle not found.", status.HTTP_404_NOT_FOUND)
        if payload.policy_id is not None and policy is None:
            raise AppError("POLICY_NOT_FOUND", "Linked policy not found.", status.HTTP_404_NOT_FOUND)

        if payload.file_size_bytes > self.settings.document_max_bytes:
            raise AppError(
                "DOCUMENT_TOO_LARGE",
                f"Document exceeds {self.settings.document_max_bytes // (1024 * 1024)} MB maximum.",
                status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            )

        safe_name, canonical_ext = sanitize_doc_filename(payload.filename, payload.mime_type)
        doc_id = uuid4()
        object_key = f"{principal.user_id}/vault/{uuid4().hex}.{canonical_ext}"
        signed = await self.storage.create_signed_upload(
            doc_id=doc_id,
            customer_id=principal.user_id,
            object_key=object_key,
            mime_type=payload.mime_type,
            max_bytes=self.settings.document_max_bytes,
            ttl_seconds=300,
            resource_type="document",
        )
        if signed.expires_at is None:
            raise AppError(
                "STORAGE_MISCONFIGURATION",
                "Document storage did not return a valid upload URL expiry.",
                status.HTTP_500_INTERNAL_SERVER_ERROR,
            )

        doc = Document(
            id=doc_id,
            customer_id=principal.user_id,
            claim_id=payload.claim_id,
            vehicle_id=payload.vehicle_id,
            policy_id=payload.policy_id,
            document_type=payload.document_type,
            original_filename=safe_name,
            storage_object_key=object_key,
            content_type=payload.mime_type,
            file_size=payload.file_size_bytes,
            upload_status="upload_pending",
            processing_status="uploaded",
            verification_status="pending",
            malware_scan_status="pending",
            retention_locked=(claim is not None and claim.internal_status != "draft"),
            expires_at=signed.expires_at,
        )
        self.db.add(doc)
        await self.identity_repo.add_audit_event(
            user_id=principal.user_id,
            event_type="document.upload_initiated",
            outcome="success",
            ip_hash=ip_hash,
            safe_metadata={"document_type": payload.document_type},
        )
        await self.db.commit()
        return DocumentUploadUrlResponse(
            document_id=doc_id,
            upload_url=signed.upload_url,
            expires_at=signed.expires_at,
            max_size_bytes=self.settings.document_max_bytes,
            required_headers=signed.required_headers,
        )

    async def handle_local_doc_upload(
        self, *, doc_id: UUID, exp: int, sig: str, content_type: str, raw_bytes: bytes
    ) -> None:
        if not isinstance(self.storage, LocalDevDocumentStorage):
            raise AppError("UNSUPPORTED_STORAGE_MODE", "Direct upload proxy is disabled.", status.HTTP_404_NOT_FOUND)
        if int(datetime.now(UTC).timestamp()) > exp:
            raise AppError("UPLOAD_URL_EXPIRED", "Document upload URL expired.", status.HTTP_410_GONE)
        doc = await self.repo.get_document_by_id_internal(doc_id)
        if doc is None:
            raise AppError("DOCUMENT_NOT_FOUND", "Upload session not found.", status.HTTP_404_NOT_FOUND)
        expected_payload = (
            f"doc-up:{doc.id}:{doc.customer_id}:{doc.storage_object_key}:{self.settings.document_max_bytes}:{exp}"
        )
        if not verify_doc_hmac(self.settings.document_signing_secret, expected_payload, sig):
            raise AppError("INVALID_UPLOAD_SIGNATURE", "Invalid upload signature.", status.HTTP_403_FORBIDDEN)
        if doc.upload_status != "upload_pending":
            raise AppError("UPLOAD_SESSION_CONSUMED", "Upload session already used.", status.HTTP_409_CONFLICT)
        if len(raw_bytes) == 0 or len(raw_bytes) > self.settings.document_max_bytes:
            raise AppError("DOCUMENT_TOO_LARGE", "Document size out of bounds.", status.HTTP_413_REQUEST_ENTITY_TOO_LARGE)
        if not content_type or content_type.split(";")[0].strip().lower() != doc.content_type:
            raise AppError("MIME_MISMATCH", "Content-Type does not match upload session.", status.HTTP_415_UNSUPPORTED_MEDIA_TYPE)
        self.storage.write_quarantine_bytes(object_key=doc.storage_object_key, data=raw_bytes)

    async def complete_upload_and_enqueue(
        self,
        principal: CurrentPrincipal,
        doc_id: UUID,
        payload: DocumentUploadCompleteRequest,
        *,
        ip_hash: str | None = None,
    ) -> DocumentUploadCompleteResponse:
        doc = await self.repo.get_document(principal.user_id, doc_id)
        if doc is None:
            raise AppError("DOCUMENT_NOT_FOUND", "Document not found.", status.HTTP_404_NOT_FOUND)

        # Idempotent replay if already completed upload & queued
        if doc.upload_status == "uploaded":
            existing_job = await self.repo.get_latest_job_for_doc(principal.user_id, doc.id)
            if existing_job is not None:
                return DocumentUploadCompleteResponse(
                    document=self._to_summary(doc),
                    job=self._to_job_response(existing_job),
                )

        if doc.upload_status != "upload_pending":
            raise AppError("UPLOAD_SESSION_CONSUMED", "Upload session is no longer active.", status.HTTP_409_CONFLICT)

        now = datetime.now(UTC)
        if doc.expires_at is not None:
            exp = doc.expires_at.replace(tzinfo=UTC) if doc.expires_at.tzinfo is None else doc.expires_at
            if now > exp:
                doc.upload_status = "expired"
                doc.processing_status = "failed"
                await self.db.commit()
                raise AppError("UPLOAD_URL_EXPIRED", "Upload URL expired before completion.", status.HTTP_410_GONE)

        try:
            raw_bytes = await self.storage.read_object_bytes(object_key=doc.storage_object_key)
            checksum = validate_document_bytes(
                raw_bytes=raw_bytes,
                declared_mime=doc.content_type,
                max_bytes=self.settings.document_max_bytes,
            )
        except AppError:
            doc.upload_status = "failed"
            doc.processing_status = "failed"
            await self.storage.delete_object(object_key=doc.storage_object_key)
            await self.db.commit()
            raise

        # Malware scan gate before promoting out of quarantine
        scan_status, scan_msg = scan_bytes_clamav(raw_bytes, self.settings)
        doc.malware_scan_status = scan_status
        doc.file_hash = checksum
        doc.file_size = len(raw_bytes)
        doc.uploaded_at = now

        if scan_status == "infected":
            doc.upload_status = "uploaded"
            doc.processing_status = "quarantined"
            doc.verification_status = "rejected"
            self.db.add(
                DocumentVerificationResult(
                    document_id=doc.id,
                    customer_id=principal.user_id,
                    verification_type="malware_scan",
                    verification_status="rejected",
                    validation_rule="CLAMAV_SCAN",
                    result_summary=scan_msg,
                )
            )
            await self.db.commit()
            raise AppError("MALWARE_DETECTED", "Uploaded file failed malware screening and was quarantined.", status.HTTP_422_UNPROCESSABLE_ENTITY)

        # P5-AUD-02: Fail-closed when ClamAV is explicitly enabled and scan errors/unreachable
        if self.settings.clamav_enabled and scan_status != "clean":
            doc.processing_status = "quarantined"
            await self.db.commit()
            raise AppError(
                "MALWARE_SCANNER_UNAVAILABLE",
                "Malware screening service is unavailable; file remains quarantined.",
                status.HTTP_503_SERVICE_UNAVAILABLE,
            )

        await self.storage.promote_to_verified(
            object_key=doc.storage_object_key, data=raw_bytes, mime_type=doc.content_type
        )
        doc.upload_status = "uploaded"
        assert_valid_doc_processing_transition(doc.processing_status, "queued")
        doc.processing_status = "queued"

        idem_key = f"ocr:{doc.id}:{checksum[:24]}"
        job = DocumentProcessingJob(
            document_id=doc.id,
            customer_id=principal.user_id,
            job_type="ocr_and_verify",
            processing_status="queued",
            attempt_count=0,
            maximum_attempts=3,
            idempotency_key=idem_key,
            queued_at=now,
        )
        self.db.add(job)
        await self.identity_repo.add_audit_event(
            user_id=principal.user_id,
            event_type="document.upload_completed",
            outcome="success",
            ip_hash=ip_hash,
            safe_metadata={"document_type": doc.document_type, "language": payload.language},
        )
        try:
            await self.db.commit()
        except IntegrityError:
            # P5-AUD-01: Concurrent upload-complete replay returns existing job cleanly
            await self.db.rollback()
            existing_doc = await self.repo.get_document(principal.user_id, doc_id)
            existing_job = await self.repo.get_latest_job_for_doc(principal.user_id, doc_id)
            if existing_doc is not None and existing_job is not None:
                return DocumentUploadCompleteResponse(
                    document=self._to_summary(existing_doc),
                    job=self._to_job_response(existing_job),
                )
            raise AppError(
                "UPLOAD_COMPLETION_CONFLICT",
                "Concurrent upload completion conflict.",
                status.HTTP_409_CONFLICT,
            ) from None
        await self.db.refresh(doc)
        await self.db.refresh(job)
        return DocumentUploadCompleteResponse(
            document=self._to_summary(doc),
            job=self._to_job_response(job),
        )

    async def process_document_job(self, job_id: UUID, *, language: str = "en") -> DocumentProcessingJobResponse:
        """Execute OCR, classification, extraction & consistency checks for a queued job."""
        job = (
            await self.db.execute(select(DocumentProcessingJob).where(DocumentProcessingJob.id == job_id))
        ).scalar_one_or_none()
        if job is None:
            raise AppError("JOB_NOT_FOUND", "Processing job not found.", status.HTTP_404_NOT_FOUND)

        if job.processing_status == "completed":
            return self._to_job_response(job)

        # P5-AUD-07: Enforce maximum retry attempts
        if job.attempt_count >= job.maximum_attempts:
            job.processing_status = "failed"
            job.failure_category = "retry_exhausted"
            job.safe_error_message = "Maximum OCR processing attempts reached."
            job.completed_at = datetime.now(UTC)
            await self.db.commit()
            return self._to_job_response(job)

        doc = await self.repo.get_document_by_id_internal(job.document_id)
        if doc is None:
            job.processing_status = "failed"
            job.failure_category = "document_deleted"
            job.safe_error_message = "Document was deleted before processing."
            job.completed_at = datetime.now(UTC)
            await self.db.commit()
            return self._to_job_response(job)

        now = datetime.now(UTC)
        job.attempt_count += 1
        job.started_at = now
        job.processing_status = "processing"
        job.worker_reference = "async-worker-v1"
        if doc.processing_status in ("queued", "failed", "review_required"):
            doc.processing_status = "processing"
        await self.db.commit()

        try:
            raw_bytes = await self.storage.read_object_bytes(object_key=doc.storage_object_key)
        except Exception as exc:  # noqa: BLE001
            logger.warning("doc_worker_read_failed", doc_id=str(doc.id), err=type(exc).__name__)
            job.processing_status = "failed"
            job.failure_category = "storage_read_error"
            job.safe_error_message = "Unable to read document from private storage."
            job.completed_at = datetime.now(UTC)
            doc.processing_status = "failed"
            await self.db.commit()
            return self._to_job_response(job)

        # Run CPU-bound OCR in worker thread with timeout
        try:
            ocr_out = await asyncio.wait_for(
                asyncio.to_thread(
                    self.ocr_provider.process_document,
                    raw_bytes=raw_bytes,
                    mime_type=doc.content_type,
                    language=language,
                    max_pdf_pages=self.settings.ocr_max_pdf_pages,
                ),
                timeout=float(self.settings.ocr_timeout_seconds),
            )
        except TimeoutError:
            job.processing_status = "failed"
            job.failure_category = "ocr_timeout"
            job.safe_error_message = "OCR processing exceeded the configured timeout."
            job.completed_at = datetime.now(UTC)
            doc.processing_status = "failed"
            await self.db.commit()
            return self._to_job_response(job)

        doc.page_count = ocr_out.page_count or doc.page_count
        pages_meta = [
            {
                "page_number": p.page_number,
                "line_count": len(p.lines),
                "mean_confidence": p.mean_confidence,
                "is_blank": p.is_blank,
                "is_low_resolution": p.is_low_resolution,
                "width": p.width,
                "height": p.height,
            }
            for p in ocr_out.pages
        ]
        ocr_row = DocumentOCRResult(
            document_id=doc.id,
            customer_id=doc.customer_id,
            ocr_provider=ocr_out.provider,
            model_version=ocr_out.model_version,
            language=ocr_out.language,
            processing_status="completed" if ocr_out.success else "failed",
            extracted_text_redacted=ocr_out.full_text_redacted,
            page_count=ocr_out.page_count,
            processing_duration_ms=ocr_out.processing_duration_ms,
            mean_confidence=ocr_out.mean_confidence,
            pages_metadata_json=pages_meta,
        )
        self.db.add(ocr_row)

        if not ocr_out.success:
            doc.processing_status = "review_required" if ocr_out.failure_category == "ocr_provider_unavailable" else "failed"
            doc.verification_status = "verification_unavailable"
            job.processing_status = "failed" if doc.processing_status == "failed" else "completed"
            job.failure_category = ocr_out.failure_category
            job.safe_error_message = ocr_out.safe_error_message
            job.completed_at = datetime.now(UTC)
            self.db.add(
                DocumentVerificationResult(
                    document_id=doc.id,
                    customer_id=doc.customer_id,
                    verification_type="ocr_execution",
                    verification_status="verification_unavailable",
                    validation_rule="OCR_ENGINE_STATUS",
                    result_summary=ocr_out.safe_error_message or "OCR unavailable.",
                )
            )
            await self.db.commit()
            return self._to_job_response(job)

        # Classification (Stage F)
        predicted_type, cls_conf = classify_document(ocr_out.full_text_redacted)
        doc.predicted_document_type = predicted_type
        doc.classification_confidence = cls_conf
        doc.classification_mismatch = (
            predicted_type != "unknown" and predicted_type != doc.document_type and cls_conf >= 0.55
        )

        # Structured field extraction
        ext_candidates = extract_structured_fields(document_type=doc.document_type, ocr_output=ocr_out)
        field_rows = [
            DocumentExtractedField(
                document_id=doc.id,
                customer_id=doc.customer_id,
                field_name=cand.field_name,
                extracted_value=cand.extracted_value,
                data_type=cand.data_type,
                confidence=cand.confidence,
                page_number=cand.page_number,
                bounding_coordinates_json=cand.bounding_coordinates,
                extraction_method=cand.extraction_method,
                validation_status=cand.validation_status,
                review_status="pending",
            )
            for cand in ext_candidates
        ]
        await self.repo.replace_extracted_fields(doc.customer_id, doc.id, field_rows)

        # Cross-document consistency (Stage G)
        exp_policy_num: str | None = None
        exp_reg_num: str | None = None
        if doc.policy_id is not None:
            pol = await self.db.get(Policy, doc.policy_id)
            if pol is not None:
                exp_policy_num = pol.policy_number
                if doc.vehicle_id is None and pol.vehicle_id is not None:
                    veh = await self.db.get(Vehicle, pol.vehicle_id)
                    if veh is not None:
                        exp_reg_num = veh.registration_number
        if doc.vehicle_id is not None:
            veh = await self.db.get(Vehicle, doc.vehicle_id)
            if veh is not None:
                exp_reg_num = veh.registration_number
        if doc.claim_id is not None and (exp_policy_num is None or exp_reg_num is None):
            clm = await self.db.get(Claim, doc.claim_id)
            if clm is not None:
                pol = await self.db.get(Policy, clm.policy_id)
                veh = await self.db.get(Vehicle, clm.vehicle_id)
                if pol is not None and exp_policy_num is None:
                    exp_policy_num = pol.policy_number
                if veh is not None and exp_reg_num is None:
                    exp_reg_num = veh.registration_number

        dup = (
            await self.repo.find_duplicate_hash(doc.customer_id, doc.file_hash, doc.id)
            if doc.file_hash
            else None
        )
        verif_status, checks = evaluate_document_consistency(
            declared_type=doc.document_type,
            predicted_type=predicted_type,
            classification_confidence=cls_conf,
            ocr_output=ocr_out,
            extracted_fields=ext_candidates,
            expected_policy_number=exp_policy_num,
            expected_registration_number=exp_reg_num,
            is_duplicate_hash=(dup is not None),
        )
        doc.verification_status = verif_status
        for chk in checks:
            self.db.add(
                DocumentVerificationResult(
                    document_id=doc.id,
                    customer_id=doc.customer_id,
                    verification_type=chk.verification_type,
                    verification_status=chk.verification_status,
                    validation_rule=chk.validation_rule,
                    result_summary=chk.result_summary,
                    source_reference=chk.source_reference,
                )
            )

        needs_review = verif_status in ("mismatch_detected", "low_confidence", "review_required")
        doc.processing_status = "review_required" if needs_review else "completed"
        job.processing_status = "completed"
        job.completed_at = datetime.now(UTC)
        await self.db.commit()
        return self._to_job_response(job)

    async def list_documents(
        self,
        principal: CurrentPrincipal,
        *,
        claim_id: UUID | None = None,
        vehicle_id: UUID | None = None,
        policy_id: UUID | None = None,
        document_type: str | None = None,
        page: int = 1,
        page_size: int = 20,
    ) -> DocumentListResponse:
        rows, total = await self.repo.list_documents(
            principal.user_id,
            claim_id=claim_id,
            vehicle_id=vehicle_id,
            policy_id=policy_id,
            document_type=document_type,
            page=page,
            page_size=page_size,
        )
        return DocumentListResponse(
            items=[self._to_summary(d) for d in rows],
            total_items=total,
            page=page,
            page_size=page_size,
        )

    async def get_document(self, principal: CurrentPrincipal, doc_id: UUID) -> DocumentSummaryResponse:
        doc = await self.repo.get_document(principal.user_id, doc_id)
        if doc is None:
            raise AppError("DOCUMENT_NOT_FOUND", "Document not found.", status.HTTP_404_NOT_FOUND)
        return self._to_summary(doc)

    async def get_processing_status(
        self, principal: CurrentPrincipal, doc_id: UUID
    ) -> DocumentProcessingJobResponse:
        doc = await self.repo.get_document(principal.user_id, doc_id)
        if doc is None:
            raise AppError("DOCUMENT_NOT_FOUND", "Document not found.", status.HTTP_404_NOT_FOUND)
        job = await self.repo.get_latest_job_for_doc(principal.user_id, doc_id)
        if job is None:
            raise AppError("JOB_NOT_FOUND", "No processing job found for this document.", status.HTTP_404_NOT_FOUND)
        return self._to_job_response(job)

    async def get_job_status(self, principal: CurrentPrincipal, job_id: UUID) -> DocumentProcessingJobResponse:
        job = await self.repo.get_job(principal.user_id, job_id)
        if job is None:
            raise AppError("JOB_NOT_FOUND", "Processing job not found.", status.HTTP_404_NOT_FOUND)
        return self._to_job_response(job)

    async def get_extracted_data(
        self, principal: CurrentPrincipal, doc_id: UUID
    ) -> DocumentExtractedDataResponse:
        doc = await self.repo.get_document(principal.user_id, doc_id)
        if doc is None:
            raise AppError("DOCUMENT_NOT_FOUND", "Document not found.", status.HTTP_404_NOT_FOUND)
        ocr = await self.repo.get_latest_ocr_result(principal.user_id, doc_id)
        fields = await self.repo.list_extracted_fields(principal.user_id, doc_id)
        return DocumentExtractedDataResponse(
            document_id=doc.id,
            ocr_provider=ocr.ocr_provider if ocr else None,
            model_version=ocr.model_version if ocr else None,
            language=ocr.language if ocr else None,
            page_count=ocr.page_count if ocr else doc.page_count,
            mean_confidence=float(ocr.mean_confidence) if ocr and ocr.mean_confidence is not None else None,
            processing_duration_ms=ocr.processing_duration_ms if ocr else None,
            extracted_text_redacted=ocr.extracted_text_redacted if ocr else None,
            pages_metadata=list(ocr.pages_metadata_json) if ocr else [],
            fields=[
                DocumentExtractedFieldResponse(
                    id=f.id,
                    field_name=f.field_name,
                    extracted_value=f.extracted_value,
                    data_type=f.data_type,
                    confidence=float(f.confidence),
                    page_number=f.page_number,
                    bounding_coordinates=f.bounding_coordinates_json,
                    extraction_method=f.extraction_method,
                    validation_status=f.validation_status,
                    review_status=f.review_status,
                )
                for f in fields
            ],
        )

    async def get_verification_status(
        self, principal: CurrentPrincipal, doc_id: UUID
    ) -> DocumentVerificationStatusResponse:
        doc = await self.repo.get_document(principal.user_id, doc_id)
        if doc is None:
            raise AppError("DOCUMENT_NOT_FOUND", "Document not found.", status.HTTP_404_NOT_FOUND)
        checks = await self.repo.list_verification_results(principal.user_id, doc_id)
        return DocumentVerificationStatusResponse(
            document_id=doc.id,
            overall_verification_status=doc.verification_status,
            classification_mismatch=doc.classification_mismatch,
            predicted_document_type=doc.predicted_document_type,
            checks=[
                DocumentVerificationItemResponse(
                    id=c.id,
                    verification_type=c.verification_type,
                    verification_status=c.verification_status,
                    validation_rule=c.validation_rule,
                    result_summary=c.result_summary,
                    source_reference=c.source_reference,
                    created_at=c.created_at,
                )
                for c in checks
            ],
        )

    async def get_signed_url(
        self, principal: CurrentPrincipal, doc_id: UUID, *, purpose: str = "download", ip_hash: str | None = None
    ) -> DocumentSignedUrlResponse:
        doc = await self.repo.get_document(principal.user_id, doc_id)
        if doc is None or doc.upload_status != "uploaded":
            raise AppError("DOCUMENT_NOT_FOUND", "Available document not found.", status.HTTP_404_NOT_FOUND)
        if doc.malware_scan_status == "infected" or doc.processing_status == "quarantined":
            raise AppError(
                "DOCUMENT_QUARANTINED",
                "This document was quarantined due to security screening and cannot be accessed.",
                status.HTTP_403_FORBIDDEN,
            )
        signed = await self.storage.create_signed_download_url(
            customer_id=principal.user_id,
            doc_id=doc.id,
            object_key=doc.storage_object_key,
            ttl_seconds=self.settings.document_signed_url_ttl_seconds,
            resource_type="document",
        )
        await self.identity_repo.add_audit_event(
            user_id=principal.user_id,
            event_type=f"document.{purpose}_url_issued",
            outcome="success",
            ip_hash=ip_hash,
            safe_metadata={"document_type": doc.document_type},
        )
        await self.db.commit()
        return DocumentSignedUrlResponse(
            document_id=doc.id,
            url=signed.download_url,
            expires_at=signed.expires_at,
            original_filename=doc.original_filename,
            content_type=doc.content_type,
        )

    async def create_correction_request(
        self,
        principal: CurrentPrincipal,
        doc_id: UUID,
        payload: DocumentCorrectionCreateRequest,
    ) -> DocumentCorrectionResponse:
        doc = await self.repo.get_document(principal.user_id, doc_id)
        if doc is None:
            raise AppError("DOCUMENT_NOT_FOUND", "Document not found.", status.HTTP_404_NOT_FOUND)
        req = DocumentCorrectionRequest(
            document_id=doc.id,
            customer_id=principal.user_id,
            requested_document_type=payload.requested_document_type,
            notes=payload.notes.strip(),
            status="submitted",
        )
        self.db.add(req)
        await self.db.commit()
        await self.db.refresh(req)
        return DocumentCorrectionResponse(
            id=req.id,
            document_id=req.document_id,
            requested_document_type=req.requested_document_type,
            notes=req.notes,
            status=req.status,
            created_at=req.created_at,
        )

    async def delete_document(self, principal: CurrentPrincipal, doc_id: UUID) -> None:
        doc = await self.repo.get_document(principal.user_id, doc_id)
        if doc is None:
            raise AppError("DOCUMENT_NOT_FOUND", "Document not found.", status.HTTP_404_NOT_FOUND)
        if doc.retention_locked:
            raise AppError(
                "DOCUMENT_RETENTION_LOCKED",
                "Documents linked to submitted claims cannot be deleted. Submit a correction request instead.",
                status.HTTP_409_CONFLICT,
            )
        old_key = doc.storage_object_key
        doc.upload_status = "deleted"
        doc.deleted_at = datetime.now(UTC)
        await self.db.commit()
        try:
            await self.storage.delete_object(object_key=old_key)
        except Exception:  # noqa: BLE001
            logger.warning("doc_delete_cleanup_failed", doc_id=str(doc.id))

    async def get_claim_document_checklist(
        self, principal: CurrentPrincipal, claim_id: UUID
    ) -> ClaimDocumentChecklistResponse:
        claim = (
            await self.db.execute(
                select(Claim).where(Claim.id == claim_id, Claim.customer_id == principal.user_id)
            )
        ).scalar_one_or_none()
        if claim is None:
            raise AppError("CLAIM_NOT_FOUND", "Claim not found.", status.HTTP_404_NOT_FOUND)
        policy = await self.db.get(Policy, claim.policy_id)
        third_party = bool((claim.third_party_details_json or {}).get("third_party_involved"))
        policy_verified = bool(policy is not None and policy.verification_status in ("verified", "manually_reviewed"))

        rules = build_claim_checklist_rules(
            claim_type=claim.claim_type,
            accident_type=claim.accident_type,
            third_party_involved=third_party,
            policy_verified=policy_verified,
        )

        # Gather all active uploaded docs from Phase 5 vault, Phase 4 claim_documents & Phase 3 vehicle_documents
        v5_docs, _ = await self.repo.list_documents(principal.user_id, claim_id=claim.id, page=1, page_size=50)
        v4_docs = list(
            (
                await self.db.execute(
                    select(ClaimDocument).where(
                        ClaimDocument.claim_id == claim.id,
                        ClaimDocument.customer_id == principal.user_id,
                        ClaimDocument.deleted_at.is_(None),
                        ClaimDocument.processing_status != "upload_pending",
                    )
                )
            )
            .scalars()
            .all()
        )
        v3_docs = list(
            (
                await self.db.execute(
                    select(VehicleDocument).where(
                        VehicleDocument.vehicle_id == claim.vehicle_id,
                        VehicleDocument.customer_id == principal.user_id,
                        VehicleDocument.deleted_at.is_(None),
                        VehicleDocument.processing_status != "upload_pending",
                    )
                )
            )
            .scalars()
            .all()
        )

        existing_reqs = {
            r.requirement_type: r for r in await self.repo.list_claim_requirements(principal.user_id, claim.id)
        }
        now = datetime.now(UTC)
        items: list[ClaimDocumentRequirementItemResponse] = []
        missing_req = 0
        satisfied_req = 0
        total_req = 0

        for rule in rules:
            matched_v5 = next((d for d in v5_docs if d.document_type == rule.requirement_type and d.upload_status == "uploaded"), None)
            matched_v4 = next((d for d in v4_docs if d.evidence_category == rule.requirement_type), None)
            matched_v3 = next((d for d in v3_docs if d.document_type == rule.requirement_type), None)

            linked_id: UUID | None = None
            satisfied_at: datetime | None = None
            if matched_v5 is not None:
                linked_id = matched_v5.id
                satisfied_at = matched_v5.uploaded_at
                if matched_v5.processing_status in ("queued", "processing"):
                    req_status = "processing"
                elif matched_v5.processing_status == "review_required" or matched_v5.verification_status in ("mismatch_detected", "low_confidence", "review_required"):
                    req_status = "review_required"
                elif matched_v5.verification_status == "rejected":
                    req_status = "rejected"
                elif matched_v5.verification_status in ("verified_by_authorized_reviewer", "verified_by_authorized_provider"):
                    req_status = "accepted"
                else:
                    req_status = "uploaded"
            elif matched_v4 is not None or matched_v3 is not None:
                req_status = "uploaded"
                satisfied_at = now
            else:
                req_status = "missing" if rule.required else "not_required"

            row = existing_reqs.get(rule.requirement_type)
            if row is None:
                row = ClaimDocumentRequirement(
                    claim_id=claim.id,
                    customer_id=principal.user_id,
                    requirement_type=rule.requirement_type,
                    title=rule.title,
                    description=rule.description,
                    reason=rule.reason,
                    required=rule.required,
                    status=req_status,
                    source_rule=rule.source_rule,
                    linked_document_id=linked_id,
                    satisfied_at=satisfied_at,
                )
                self.db.add(row)
                await self.db.flush()
            else:
                row.title = rule.title
                row.description = rule.description
                row.reason = rule.reason
                row.required = rule.required
                row.status = req_status
                row.source_rule = rule.source_rule
                row.linked_document_id = linked_id
                row.satisfied_at = satisfied_at

            if rule.required:
                total_req += 1
                if req_status in ("missing", "rejected", "additional_information_required"):
                    missing_req += 1
                else:
                    satisfied_req += 1

            items.append(
                ClaimDocumentRequirementItemResponse(
                    id=row.id,
                    requirement_type=row.requirement_type,
                    title=row.title,
                    description=row.description,
                    reason=row.reason,
                    required=row.required,
                    status=row.status,
                    source_rule=row.source_rule,
                    linked_document_id=row.linked_document_id,
                    satisfied_at=row.satisfied_at,
                )
            )

        await self.db.commit()
        return ClaimDocumentChecklistResponse(
            claim_id=claim.id,
            missing_required_count=missing_req,
            satisfied_required_count=satisfied_req,
            total_required_count=total_req,
            items=items,
        )

    @staticmethod
    def _to_summary(d: Document) -> DocumentSummaryResponse:
        return DocumentSummaryResponse(
            id=d.id,
            claim_id=d.claim_id,
            vehicle_id=d.vehicle_id,
            policy_id=d.policy_id,
            document_type=d.document_type,
            original_filename=d.original_filename,
            content_type=d.content_type,
            file_size=d.file_size,
            page_count=d.page_count,
            upload_status=d.upload_status,
            processing_status=d.processing_status,
            verification_status=d.verification_status,
            malware_scan_status=d.malware_scan_status,
            predicted_document_type=d.predicted_document_type,
            classification_confidence=float(d.classification_confidence) if d.classification_confidence is not None else None,
            classification_mismatch=d.classification_mismatch,
            retention_locked=d.retention_locked,
            uploaded_at=d.uploaded_at,
            created_at=d.created_at,
            updated_at=d.updated_at,
        )

    @staticmethod
    def _to_job_response(j: DocumentProcessingJob) -> DocumentProcessingJobResponse:
        return DocumentProcessingJobResponse(
            id=j.id,
            document_id=j.document_id,
            job_type=j.job_type,
            processing_status=j.processing_status,
            attempt_count=j.attempt_count,
            maximum_attempts=j.maximum_attempts,
            queued_at=j.queued_at,
            started_at=j.started_at,
            completed_at=j.completed_at,
            failure_category=j.failure_category,
            safe_error_message=j.safe_error_message,
        )


async def run_document_job_in_background(job_id: UUID, language: str = "en") -> None:
    """Async background runner executed after HTTP 202 response."""
    session_factory = get_session_factory()
    async with session_factory() as db:
        svc = DocumentsService(db)
        try:
            await svc.process_document_job(job_id, language=language)
        except Exception as exc:  # noqa: BLE001
            logger.warning("background_doc_job_error", job_id=str(job_id), err=type(exc).__name__)
