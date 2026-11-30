"""SQLAlchemy 2.x models for Phase 4 Claims Damages, Evidence Documents, Events, Info Requests, Assessments, Decisions & Settlements."""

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
    String,
    Text,
    UniqueConstraint,
    Uuid,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


class ClaimDamageDetail(Base):
    __tablename__ = "claim_damage_details"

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
    damage_category: Mapped[str] = mapped_column(String(48), nullable=False)
    damage_location: Mapped[str] = mapped_column(String(120), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    customer_estimated_repair_paise: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class ClaimDocument(Base):
    __tablename__ = "claim_documents"
    __table_args__ = (
        CheckConstraint(
            "processing_status IN ('upload_pending', 'uploaded', 'verified', 'rejected', 'deleted')",
            name="ck_claim_documents_processing_status",
        ),
        Index("ix_claim_documents_claim_active", "claim_id", "deleted_at", "created_at"),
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
    evidence_category: Mapped[str] = mapped_column(String(48), nullable=False)
    storage_object_key: Mapped[str] = mapped_column(Text, unique=True, nullable=False)
    original_filename: Mapped[str] = mapped_column(String(255), nullable=False)
    content_type: Mapped[str] = mapped_column(String(100), nullable=False)
    file_size: Mapped[int] = mapped_column(Integer, nullable=False)
    sha256_checksum: Mapped[str | None] = mapped_column(String(64), nullable=True)
    submission_version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    processing_status: Mapped[str] = mapped_column(String(32), nullable=False, default="upload_pending")
    verification_status: Mapped[str] = mapped_column(String(32), nullable=False, default="pending_review")
    retention_locked: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    uploaded_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class ClaimEvent(Base):
    """Append-only claim lifecycle audit & customer timeline table."""

    __tablename__ = "claim_events"
    __table_args__ = (
        UniqueConstraint("claim_id", "dedup_key", name="uq_claim_events_dedup"),
        Index("ix_claim_events_claim_visible_time", "claim_id", "is_customer_visible", "created_at"),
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
    event_type: Mapped[str] = mapped_column(String(64), nullable=False)
    previous_status: Mapped[str | None] = mapped_column(String(40), nullable=True)
    new_status: Mapped[str | None] = mapped_column(String(40), nullable=True)
    actor_type: Mapped[str] = mapped_column(String(32), nullable=False, default="customer")
    actor_id: Mapped[UUID | None] = mapped_column(Uuid(as_uuid=True), nullable=True)
    is_customer_visible: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    source: Mapped[str] = mapped_column(String(48), nullable=False, default="platform")
    provider_event_reference: Mapped[str | None] = mapped_column(String(128), nullable=True)
    dedup_key: Mapped[str | None] = mapped_column(String(128), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class ClaimInformationRequest(Base):
    __tablename__ = "claim_information_requests"
    __table_args__ = (
        CheckConstraint(
            "status IN ('open', 'in_progress', 'response_submitted', 'under_review', 'additional_information_requested', 'satisfied', 'closed', 'expired')",
            name="ck_claim_info_req_status",
        ),
        Index("ix_claim_info_req_claim_status", "claim_id", "status"),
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
    request_reference: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    requested_by: Mapped[str] = mapped_column(String(64), nullable=False, default="claims_review")
    request_description: Mapped[str] = mapped_column(Text, nullable=False)
    requested_items_json: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    due_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    status: Mapped[str] = mapped_column(String(40), nullable=False, default="open")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    closed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class ClaimInformationResponse(Base):
    __tablename__ = "claim_information_responses"

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    request_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("claim_information_requests.id", ondelete="CASCADE"),
        nullable=False,
    )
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
    response_text: Mapped[str] = mapped_column(Text, nullable=False)
    attached_document_ids: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    submission_version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    review_status: Mapped[str] = mapped_column(String(32), nullable=False, default="submitted")
    submitted_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class ClaimAssessment(Base):
    __tablename__ = "claim_assessments"
    __table_args__ = (
        CheckConstraint(
            "assessment_type IN ('surveyor_assessment', 'insurer_assessment', 'ai_indicative')",
            name="ck_claim_assessments_type",
        ),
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
    assessment_type: Mapped[str] = mapped_column(String(48), nullable=False)
    assessment_source: Mapped[str] = mapped_column(String(64), nullable=False)
    assessment_status: Mapped[str] = mapped_column(String(32), nullable=False, default="in_progress")
    assessed_amount_paise: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    currency: Mapped[str] = mapped_column(String(3), nullable=False, default="INR")
    summary_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    assessment_document_id: Mapped[UUID | None] = mapped_column(Uuid(as_uuid=True), nullable=True)
    is_customer_visible: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class ClaimDecision(Base):
    __tablename__ = "claim_decisions"
    __table_args__ = (
        CheckConstraint(
            "decision_type IN ('pending_decision', 'approved', 'partially_approved', 'rejected')",
            name="ck_claim_decisions_type",
        ),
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
    decision_type: Mapped[str] = mapped_column(String(32), nullable=False)
    decided_by_type: Mapped[str] = mapped_column(String(32), nullable=False)
    authorized_source: Mapped[str] = mapped_column(String(64), nullable=False)
    customer_visible_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    conditions_or_deductions: Mapped[str | None] = mapped_column(Text, nullable=True)
    approved_amount_paise: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    currency: Mapped[str] = mapped_column(String(3), nullable=False, default="INR")
    decision_reference: Mapped[str | None] = mapped_column(String(128), nullable=True)
    decision_date: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class ClaimSettlement(Base):
    __tablename__ = "claim_settlements"
    __table_args__ = (
        CheckConstraint(
            "settlement_status IN ('settlement_pending', 'settlement_initiated', 'partially_settled', 'settled', 'payment_failed', 'payment_reversed')",
            name="ck_claim_settlements_status",
        ),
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
    settlement_reference: Mapped[str] = mapped_column(String(128), unique=True, nullable=False)
    gross_amount_paise: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    deductible_paise: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    other_deductions_paise: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    net_payable_paise: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    currency: Mapped[str] = mapped_column(String(3), nullable=False, default="INR")
    settlement_method: Mapped[str | None] = mapped_column(String(48), nullable=True)
    settlement_status: Mapped[str] = mapped_column(
        String(32), nullable=False, default="settlement_pending"
    )
    payment_reference: Mapped[str | None] = mapped_column(String(128), nullable=True)
    paid_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class ClaimCorrectionRequest(Base):
    __tablename__ = "claim_correction_requests"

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
    requested_changes_json: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    explanation: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="submitted")
    requested_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class ClaimProviderEvent(Base):
    __tablename__ = "claim_provider_events"
    __table_args__ = (
        UniqueConstraint("provider_code", "provider_event_id", name="uq_claim_provider_event_id"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    claim_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("claims.id", ondelete="SET NULL"),
        nullable=True,
    )
    provider_code: Mapped[str] = mapped_column(String(64), nullable=False)
    provider_event_id: Mapped[str] = mapped_column(String(128), nullable=False)
    event_type: Mapped[str] = mapped_column(String(64), nullable=False)
    processing_status: Mapped[str] = mapped_column(String(32), nullable=False, default="processed")
    received_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
