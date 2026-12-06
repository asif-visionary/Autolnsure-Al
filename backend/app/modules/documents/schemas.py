"""Pydantic v2 DTOs for Phase 5 Unified Document Management, OCR Extraction, Verification & Checklists."""

from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

DocumentCategoryLiteral = Literal[
    "policy_pdf",
    "policy_schedule",
    "policy_endorsement",
    "renewal_document",
    "rc_book",
    "driving_licence",
    "purchase_invoice",
    "fir_police_report",
    "accident_report",
    "repair_estimate",
    "garage_invoice",
    "surveyor_report",
    "accident_photo",
    "damage_photo",
    "supporting_document",
]


class DocumentUploadUrlRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    document_type: DocumentCategoryLiteral
    filename: str = Field(min_length=1, max_length=200)
    mime_type: Literal["application/pdf", "image/jpeg", "image/png", "image/webp"]
    file_size_bytes: int = Field(gt=0, le=10_485_760)
    claim_id: UUID | None = None
    vehicle_id: UUID | None = None
    policy_id: UUID | None = None


class DocumentUploadUrlResponse(BaseModel):
    document_id: UUID
    upload_url: str
    expires_at: datetime
    max_size_bytes: int
    required_headers: dict[str, str]


class DocumentUploadCompleteRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    language: Literal["en", "ta"] = "en"


class DocumentCorrectionCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    requested_document_type: DocumentCategoryLiteral | None = None
    notes: str = Field(min_length=5, max_length=1000)


class DocumentSummaryResponse(BaseModel):
    id: UUID
    claim_id: UUID | None
    vehicle_id: UUID | None
    policy_id: UUID | None
    document_type: str
    original_filename: str
    content_type: str
    file_size: int
    page_count: int | None
    upload_status: str
    processing_status: str
    verification_status: str
    malware_scan_status: str
    predicted_document_type: str | None
    classification_confidence: float | None
    classification_mismatch: bool
    retention_locked: bool
    uploaded_at: datetime | None
    created_at: datetime
    updated_at: datetime


class DocumentListResponse(BaseModel):
    items: list[DocumentSummaryResponse]
    total_items: int
    page: int
    page_size: int


class DocumentProcessingJobResponse(BaseModel):
    id: UUID
    document_id: UUID
    job_type: str
    processing_status: str
    attempt_count: int
    maximum_attempts: int
    queued_at: datetime
    started_at: datetime | None
    completed_at: datetime | None
    failure_category: str | None
    safe_error_message: str | None


class DocumentUploadCompleteResponse(BaseModel):
    document: DocumentSummaryResponse
    job: DocumentProcessingJobResponse


class DocumentExtractedFieldResponse(BaseModel):
    id: UUID
    field_name: str
    extracted_value: str | None
    data_type: str
    confidence: float
    page_number: int
    bounding_coordinates: list[list[float]] | None
    extraction_method: str
    validation_status: str
    review_status: str


class DocumentExtractedDataResponse(BaseModel):
    document_id: UUID
    ocr_provider: str | None
    model_version: str | None
    language: str | None
    page_count: int | None
    mean_confidence: float | None
    processing_duration_ms: int | None
    extracted_text_redacted: str | None
    pages_metadata: list[dict[str, Any]]
    fields: list[DocumentExtractedFieldResponse]


class DocumentVerificationItemResponse(BaseModel):
    id: UUID
    verification_type: str
    verification_status: str
    validation_rule: str
    result_summary: str
    source_reference: str | None
    created_at: datetime


class DocumentVerificationStatusResponse(BaseModel):
    document_id: UUID
    overall_verification_status: str
    classification_mismatch: bool
    predicted_document_type: str | None
    checks: list[DocumentVerificationItemResponse]


class DocumentSignedUrlResponse(BaseModel):
    document_id: UUID
    url: str
    expires_at: datetime
    original_filename: str
    content_type: str


class DocumentCorrectionResponse(BaseModel):
    id: UUID
    document_id: UUID
    requested_document_type: str | None
    notes: str
    status: str
    created_at: datetime


class ClaimDocumentRequirementItemResponse(BaseModel):
    id: UUID
    requirement_type: str
    title: str
    description: str
    reason: str
    required: bool
    status: str
    source_rule: str
    linked_document_id: UUID | None
    satisfied_at: datetime | None


class ClaimDocumentChecklistResponse(BaseModel):
    claim_id: UUID
    missing_required_count: int
    satisfied_required_count: int
    total_required_count: int
    items: list[ClaimDocumentRequirementItemResponse]
