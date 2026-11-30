"""SQLAlchemy 2.x models for Phase 5 Unified Documents, Processing Jobs, PaddleOCR Results, Extracted Fields, Verifications & Claim Checklists."""

from datetime import datetime
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import (
    JSON,
    BigInteger,
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    Uuid,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


class Document(Base):
    __tablename__ = "documents"
    __table_args__ = (
        CheckConstraint(
            "upload_status IN ('upload_pending', 'uploaded', 'expired', 'failed', 'deleted')",
            name="ck_documents_upload_status",
        ),
        CheckConstraint(
            "processing_status IN ('uploaded', 'validation_pending', 'quarantined', 'queued', 'processing', 'extraction_completed', 'validation_completed', 'review_required', 'completed', 'failed', 'cancelled')",
            name="ck_documents_processing_status",
        ),
        CheckConstraint(
            "verification_status IN ('pending', 'automated_checks_passed', 'mismatch_detected', 'low_confidence', 'review_required', 'source_verification_pending', 'verified_by_authorized_reviewer', 'verified_by_authorized_provider', 'rejected', 'verification_unavailable')",
            name="ck_documents_verification_status",
        ),
        CheckConstraint(
            "malware_scan_status IN ('pending', 'clean', 'infected', 'scan_skipped_unconfigured', 'scan_error')",
            name="ck_documents_malware_status",
        ),
        Index("ix_documents_customer_created", "customer_id", "created_at"),
        Index("ix_documents_claim_active", "claim_id", "deleted_at"),
        Index("ix_documents_customer_hash", "customer_id", "file_hash"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    customer_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("customer_profiles.id", ondelete="CASCADE"),
        nullable=False,
    )
    claim_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("claims.id", ondelete="SET NULL"),
        nullable=True,
    )
    vehicle_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("vehicles.id", ondelete="SET NULL"),
        nullable=True,
    )
    policy_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("policies.id", ondelete="SET NULL"),
        nullable=True,
    )
    document_type: Mapped[str] = mapped_column(String(48), nullable=False)
    original_filename: Mapped[str] = mapped_column(String(255), nullable=False)
    storage_object_key: Mapped[str] = mapped_column(Text, unique=True, nullable=False)
    content_type: Mapped[str] = mapped_column(String(100), nullable=False)
    file_size: Mapped[int] = mapped_column(BigInteger, nullable=False)
    file_hash: Mapped[str | None] = mapped_column(String(64), nullable=True)
    page_count: Mapped[int | None] = mapped_column(Integer, nullable=True)
    upload_status: Mapped[str] = mapped_column(String(32), nullable=False, default="upload_pending")
    processing_status: Mapped[str] = mapped_column(String(32), nullable=False, default="uploaded")
    verification_status: Mapped[str] = mapped_column(String(40), nullable=False, default="pending")
    malware_scan_status: Mapped[str] = mapped_column(String(24), nullable=False, default="pending")
    predicted_document_type: Mapped[str | None] = mapped_column(String(48), nullable=True)
    classification_confidence: Mapped[float | None] = mapped_column(Numeric(5, 4), nullable=True)
    classification_mismatch: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    retention_locked: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    uploaded_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )


class DocumentProcessingJob(Base):
    __tablename__ = "document_processing_jobs"
    __table_args__ = (
        CheckConstraint(
            "processing_status IN ('uploaded', 'validation_pending', 'quarantined', 'queued', 'processing', 'extraction_completed', 'validation_completed', 'review_required', 'completed', 'failed', 'cancelled')",
            name="ck_doc_jobs_processing_status",
        ),
        Index("ix_doc_jobs_doc_queued", "document_id", "queued_at"),
        Index("ix_doc_jobs_customer_status", "customer_id", "processing_status"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    document_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("documents.id", ondelete="CASCADE"),
        nullable=False,
    )
    customer_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("customer_profiles.id", ondelete="CASCADE"),
        nullable=False,
    )
    job_type: Mapped[str] = mapped_column(String(48), nullable=False, default="ocr_and_verify")
    processing_status: Mapped[str] = mapped_column(String(32), nullable=False, default="queued")
    attempt_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    maximum_attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=3)
    idempotency_key: Mapped[str | None] = mapped_column(String(128), unique=True, nullable=True)
    queued_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    failure_category: Mapped[str | None] = mapped_column(String(64), nullable=True)
    safe_error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    worker_reference: Mapped[str | None] = mapped_column(String(128), nullable=True)


class DocumentOCRResult(Base):
    __tablename__ = "document_ocr_results"
    __table_args__ = (
        Index("ix_doc_ocr_results_doc_created", "document_id", "created_at"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    document_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("documents.id", ondelete="CASCADE"),
        nullable=False,
    )
    customer_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("customer_profiles.id", ondelete="CASCADE"),
        nullable=False,
    )
    ocr_provider: Mapped[str] = mapped_column(String(64), nullable=False)
    model_version: Mapped[str] = mapped_column(String(64), nullable=False)
    language: Mapped[str] = mapped_column(String(16), nullable=False, default="en")
    processing_status: Mapped[str] = mapped_column(String(32), nullable=False)
    extracted_text_redacted: Mapped[str | None] = mapped_column(Text, nullable=True)
    page_count: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    processing_duration_ms: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    mean_confidence: Mapped[float | None] = mapped_column(Numeric(5, 4), nullable=True)
    pages_metadata_json: Mapped[list[dict[str, Any]]] = mapped_column(JSON, nullable=False, default=list)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class DocumentExtractedField(Base):
    __tablename__ = "document_extracted_fields"
    __table_args__ = (
        CheckConstraint(
            "validation_status IN ('valid', 'invalid', 'missing', 'unverified')",
            name="ck_doc_ext_fields_val_status",
        ),
        CheckConstraint(
            "review_status IN ('pending', 'accepted', 'corrected', 'rejected')",
            name="ck_doc_ext_fields_rev_status",
        ),
        Index("ix_doc_ext_fields_doc", "document_id", "field_name"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    document_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("documents.id", ondelete="CASCADE"),
        nullable=False,
    )
    customer_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("customer_profiles.id", ondelete="CASCADE"),
        nullable=False,
    )
    field_name: Mapped[str] = mapped_column(String(64), nullable=False)
    extracted_value: Mapped[str | None] = mapped_column(Text, nullable=True)
    data_type: Mapped[str] = mapped_column(String(32), nullable=False, default="string")
    confidence: Mapped[float] = mapped_column(Numeric(5, 4), nullable=False, default=0.0)
    page_number: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    bounding_coordinates_json: Mapped[list[list[float]] | None] = mapped_column(JSON, nullable=True)
    extraction_method: Mapped[str] = mapped_column(String(48), nullable=False, default="paddleocr_rule")
    validation_status: Mapped[str] = mapped_column(String(24), nullable=False, default="unverified")
    review_status: Mapped[str] = mapped_column(String(24), nullable=False, default="pending")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class DocumentVerificationResult(Base):
    __tablename__ = "document_verification_results"
    __table_args__ = (
        CheckConstraint(
            "verification_status IN ('automated_checks_passed', 'mismatch_detected', 'low_confidence', 'review_required', 'source_verification_pending', 'verified_by_authorized_reviewer', 'verified_by_authorized_provider', 'rejected', 'verification_unavailable')",
            name="ck_doc_verif_status",
        ),
        Index("ix_doc_verif_doc_created", "document_id", "created_at"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    document_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("documents.id", ondelete="CASCADE"),
        nullable=False,
    )
    customer_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("customer_profiles.id", ondelete="CASCADE"),
        nullable=False,
    )
    verification_type: Mapped[str] = mapped_column(String(48), nullable=False)
    verification_status: Mapped[str] = mapped_column(String(40), nullable=False)
    validation_rule: Mapped[str] = mapped_column(String(100), nullable=False)
    result_summary: Mapped[str] = mapped_column(Text, nullable=False)
    source_reference: Mapped[str | None] = mapped_column(String(128), nullable=True)
    reviewed_by: Mapped[str | None] = mapped_column(String(128), nullable=True)
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class DocumentCorrectionRequest(Base):
    __tablename__ = "document_correction_requests"
    __table_args__ = (
        Index("ix_doc_corr_req_doc", "document_id", "created_at"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    document_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("documents.id", ondelete="CASCADE"),
        nullable=False,
    )
    customer_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("customer_profiles.id", ondelete="CASCADE"),
        nullable=False,
    )
    requested_document_type: Mapped[str | None] = mapped_column(String(48), nullable=True)
    notes: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="submitted")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class ClaimDocumentRequirement(Base):
    __tablename__ = "claim_document_requirements"
    __table_args__ = (
        CheckConstraint(
            "status IN ('required', 'not_required', 'missing', 'uploaded', 'processing', 'review_required', 'accepted', 'rejected', 'additional_information_required')",
            name="ck_claim_doc_req_status",
        ),
        Index("ix_claim_doc_req_claim", "claim_id", "requirement_type"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    claim_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("claims.id", ondelete="CASCADE"),
        nullable=False,
    )
    customer_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("customer_profiles.id", ondelete="CASCADE"),
        nullable=False,
    )
    requirement_type: Mapped[str] = mapped_column(String(48), nullable=False)
    title: Mapped[str] = mapped_column(String(120), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    required: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    status: Mapped[str] = mapped_column(String(40), nullable=False, default="missing")
    source_rule: Mapped[str] = mapped_column(String(100), nullable=False)
    linked_document_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("documents.id", ondelete="SET NULL"),
        nullable=True,
    )
    satisfied_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )
