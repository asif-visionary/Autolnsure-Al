"""SQLAlchemy 2.x models for Phase 3 Vehicle Documents, Verifications, Insurers, Coverages, Policies & Quotes."""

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
    UniqueConstraint,
    Uuid,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


class Insurer(Base):
    __tablename__ = "insurers"
    __table_args__ = (
        CheckConstraint(
            "integration_status IN ('unavailable', 'sandbox_fixture', 'partner_live')",
            name="ck_insurers_integration_status",
        ),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    provider_code: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    display_name: Mapped[str] = mapped_column(String(150), nullable=False)
    integration_status: Mapped[str] = mapped_column(String(32), nullable=False, default="unavailable")
    supported_capabilities: Mapped[dict[str, bool]] = mapped_column(JSON, nullable=False, default=dict)
    contact_info_json: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )


class VehicleDocument(Base):
    __tablename__ = "vehicle_documents"
    __table_args__ = (
        CheckConstraint(
            "document_type IN ('rc_book', 'purchase_invoice', 'inspection_report', 'previous_policy', 'vehicle_photo', 'supporting_document')",
            name="ck_vehicle_documents_type",
        ),
        CheckConstraint(
            "processing_status IN ('upload_pending', 'uploaded', 'verified', 'rejected', 'ocr_completed', 'ocr_mismatch', 'deleted')",
            name="ck_vehicle_documents_processing_status",
        ),
        Index("ix_vehicle_documents_vehicle_active", "vehicle_id", "deleted_at", "created_at"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    vehicle_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("vehicles.id", ondelete="CASCADE"),
        nullable=False,
    )
    customer_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("customer_profiles.id", ondelete="CASCADE"),
        nullable=False,
    )
    document_type: Mapped[str] = mapped_column(String(48), nullable=False)
    storage_object_key: Mapped[str] = mapped_column(Text, unique=True, nullable=False)
    original_filename: Mapped[str] = mapped_column(String(255), nullable=False)
    content_type: Mapped[str] = mapped_column(String(100), nullable=False)
    file_size: Mapped[int] = mapped_column(Integer, nullable=False)
    sha256_checksum: Mapped[str | None] = mapped_column(String(64), nullable=True)
    processing_status: Mapped[str] = mapped_column(String(32), nullable=False, default="upload_pending")
    verification_status: Mapped[str] = mapped_column(String(32), nullable=False, default="pending_review")
    ocr_observed_fields_json: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    ocr_confidence: Mapped[float | None] = mapped_column(Numeric(4, 3), nullable=True)
    retention_locked: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    uploaded_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class VehicleVerificationRecord(Base):
    __tablename__ = "vehicle_verification_records"
    __table_args__ = (
        Index("ix_vehicle_verifications_vehicle_time", "vehicle_id", "requested_at"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    vehicle_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("vehicles.id", ondelete="CASCADE"),
        nullable=False,
    )
    customer_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("customer_profiles.id", ondelete="CASCADE"),
        nullable=False,
    )
    verification_source: Mapped[str] = mapped_column(String(64), nullable=False)
    provider_reference: Mapped[str | None] = mapped_column(String(128), nullable=True)
    verification_status: Mapped[str] = mapped_column(String(32), nullable=False)
    verification_result_reference: Mapped[str | None] = mapped_column(String(128), nullable=True)
    failure_category: Mapped[str | None] = mapped_column(String(64), nullable=True)
    message: Mapped[str | None] = mapped_column(Text, nullable=True)
    requested_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class PolicyCoverage(Base):
    __tablename__ = "policy_coverages"
    __table_args__ = (
        UniqueConstraint("policy_id", "coverage_code", name="uq_policy_coverages_code"),
        CheckConstraint(
            "availability_state IN ('covered', 'not_covered', 'unavailable', 'unknown', 'not_applicable')",
            name="ck_policy_coverages_state",
        ),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    policy_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("policies.id", ondelete="CASCADE"),
        nullable=False,
    )
    customer_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("customer_profiles.id", ondelete="CASCADE"),
        nullable=False,
    )
    coverage_code: Mapped[str] = mapped_column(String(64), nullable=False)
    coverage_name: Mapped[str] = mapped_column(String(150), nullable=False)
    availability_state: Mapped[str] = mapped_column(String(24), nullable=False, default="unknown")
    sum_insured_paise: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    deductible_paise: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    clause_reference: Mapped[str | None] = mapped_column(String(128), nullable=True)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    source: Mapped[str] = mapped_column(String(48), nullable=False, default="customer_provided")


class PolicyAddon(Base):
    __tablename__ = "policy_addons"

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    policy_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("policies.id", ondelete="CASCADE"),
        nullable=False,
    )
    customer_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("customer_profiles.id", ondelete="CASCADE"),
        nullable=False,
    )
    addon_type: Mapped[str] = mapped_column(String(64), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    limit_paise: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    terms_reference: Mapped[str | None] = mapped_column(String(128), nullable=True)
    source: Mapped[str] = mapped_column(String(48), nullable=False, default="customer_provided")
    verification_status: Mapped[str] = mapped_column(String(32), nullable=False, default="customer_declared")


class PolicyExclusion(Base):
    __tablename__ = "policy_exclusions"

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    policy_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("policies.id", ondelete="CASCADE"),
        nullable=False,
    )
    customer_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("customer_profiles.id", ondelete="CASCADE"),
        nullable=False,
    )
    exclusion_category: Mapped[str] = mapped_column(String(64), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    source_document_reference: Mapped[str | None] = mapped_column(String(150), nullable=True)
    verification_status: Mapped[str] = mapped_column(String(32), nullable=False, default="customer_declared")


class PolicyDocument(Base):
    __tablename__ = "policy_documents"
    __table_args__ = (
        CheckConstraint(
            "document_type IN ('policy_schedule', 'renewal_document', 'endorsement', 'cancellation_document', 'system_summary', 'supporting_pdf')",
            name="ck_policy_documents_type",
        ),
        Index("ix_policy_documents_policy_ver", "policy_id", "version"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    policy_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("policies.id", ondelete="CASCADE"),
        nullable=False,
    )
    customer_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("customer_profiles.id", ondelete="CASCADE"),
        nullable=False,
    )
    document_type: Mapped[str] = mapped_column(String(48), nullable=False)
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    private_object_key: Mapped[str] = mapped_column(Text, unique=True, nullable=False)
    original_filename: Mapped[str] = mapped_column(String(255), nullable=False)
    content_type: Mapped[str] = mapped_column(String(100), nullable=False, default="application/pdf")
    file_size: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    source: Mapped[str] = mapped_column(String(48), nullable=False, default="customer_uploaded")
    sha256_checksum: Mapped[str | None] = mapped_column(String(64), nullable=True)
    is_official_contract: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    verification_status: Mapped[str] = mapped_column(String(32), nullable=False, default="document_uploaded")
    issued_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class PolicyVehicleAssociation(Base):
    __tablename__ = "policy_vehicle_associations"
    __table_args__ = (
        UniqueConstraint("policy_id", "vehicle_id", name="uq_policy_vehicle_assoc"),
        Index("ix_policy_vehicle_assoc_vehicle", "vehicle_id", "association_status"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    customer_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("customer_profiles.id", ondelete="CASCADE"),
        nullable=False,
    )
    vehicle_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("vehicles.id", ondelete="CASCADE"),
        nullable=False,
    )
    policy_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("policies.id", ondelete="CASCADE"),
        nullable=False,
    )
    association_status: Mapped[str] = mapped_column(String(32), nullable=False, default="active")
    verification_status: Mapped[str] = mapped_column(String(32), nullable=False, default="customer_declared")
    effective_from: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    effective_to: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )


class RenewalRequest(Base):
    __tablename__ = "renewal_requests"
    __table_args__ = (
        UniqueConstraint("customer_id", "idempotency_key", name="uq_renewal_requests_idempotency"),
        Index("ix_renewal_requests_customer_policy", "customer_id", "policy_id", "request_status"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    policy_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("policies.id", ondelete="CASCADE"),
        nullable=False,
    )
    customer_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("customer_profiles.id", ondelete="CASCADE"),
        nullable=False,
    )
    request_status: Mapped[str] = mapped_column(String(32), nullable=False, default="eligibility_pending")
    provider_reference: Mapped[str | None] = mapped_column(String(128), nullable=True)
    quote_reference: Mapped[str | None] = mapped_column(String(128), nullable=True)
    idempotency_key: Mapped[str | None] = mapped_column(String(128), nullable=True)
    failure_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    requested_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )


class PolicyChangeRequest(Base):
    __tablename__ = "policy_change_requests"
    __table_args__ = (
        Index("ix_policy_change_requests_policy", "customer_id", "policy_id", "request_status"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    policy_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("policies.id", ondelete="CASCADE"),
        nullable=False,
    )
    customer_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("customer_profiles.id", ondelete="CASCADE"),
        nullable=False,
    )
    change_type: Mapped[str] = mapped_column(String(48), nullable=False)
    proposed_data_json: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    supporting_document_refs: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    request_status: Mapped[str] = mapped_column(String(40), nullable=False, default="submitted")
    provider_reference: Mapped[str | None] = mapped_column(String(128), nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    effective_date: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    requested_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    completion_date: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )


class PolicyCancellationRequest(Base):
    __tablename__ = "policy_cancellation_requests"
    __table_args__ = (
        Index("ix_policy_cancellation_requests_policy", "customer_id", "policy_id", "request_status"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    policy_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("policies.id", ondelete="CASCADE"),
        nullable=False,
    )
    customer_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("customer_profiles.id", ondelete="CASCADE"),
        nullable=False,
    )
    cancellation_reason: Mapped[str] = mapped_column(Text, nullable=False)
    supporting_refs: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    request_status: Mapped[str] = mapped_column(String(40), nullable=False, default="submitted")
    provider_reference: Mapped[str | None] = mapped_column(String(128), nullable=True)
    terms_acknowledged: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    confirmed_cancellation_date: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    refund_amount_paise: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    refund_status: Mapped[str] = mapped_column(String(32), nullable=False, default="unavailable")
    requested_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )


class InsuranceQuote(Base):
    __tablename__ = "insurance_quotes"
    __table_args__ = (
        Index("ix_insurance_quotes_customer_vehicle", "customer_id", "vehicle_id", "quote_status"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    customer_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("customer_profiles.id", ondelete="CASCADE"),
        nullable=False,
    )
    vehicle_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("vehicles.id", ondelete="CASCADE"),
        nullable=False,
    )
    insurer_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("insurers.id", ondelete="SET NULL"),
        nullable=True,
    )
    provider_code: Mapped[str] = mapped_column(String(64), nullable=False)
    insurer_name: Mapped[str] = mapped_column(String(150), nullable=False)
    product_type: Mapped[str] = mapped_column(String(32), nullable=False)
    product_name: Mapped[str] = mapped_column(String(150), nullable=False)
    quote_status: Mapped[str] = mapped_column(String(32), nullable=False, default="requested")
    source_type: Mapped[str] = mapped_column(String(32), nullable=False, default="unavailable")
    base_premium_paise: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    tax_paise: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    total_premium_paise: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    currency: Mapped[str] = mapped_column(String(3), nullable=False, default="INR")
    idv_paise: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    compulsory_deductible_paise: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    voluntary_deductible_paise: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    coverage_snapshot_json: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    addons_snapshot_json: Mapped[list[dict[str, Any]]] = mapped_column(JSON, nullable=False, default=list)
    exclusions_snapshot_json: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    terms_url: Mapped[str | None] = mapped_column(String(255), nullable=True)
    provider_quote_reference: Mapped[str | None] = mapped_column(String(128), nullable=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )


class InsuranceProposal(Base):
    __tablename__ = "insurance_proposals"
    __table_args__ = (
        UniqueConstraint("customer_id", "idempotency_key", name="uq_insurance_proposals_idempotency"),
        Index("ix_insurance_proposals_customer", "customer_id", "proposal_status"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    quote_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("insurance_quotes.id", ondelete="RESTRICT"),
        nullable=False,
    )
    customer_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("customer_profiles.id", ondelete="CASCADE"),
        nullable=False,
    )
    provider_code: Mapped[str] = mapped_column(String(64), nullable=False)
    provider_reference: Mapped[str | None] = mapped_column(String(128), nullable=True)
    proposal_status: Mapped[str] = mapped_column(String(32), nullable=False, default="proposal_pending")
    terms_acknowledged: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    payment_reference: Mapped[str | None] = mapped_column(String(128), nullable=True)
    issuance_status: Mapped[str] = mapped_column(String(32), nullable=False, default="issuance_pending")
    issued_policy_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("policies.id", ondelete="SET NULL"),
        nullable=True,
    )
    idempotency_key: Mapped[str | None] = mapped_column(String(128), nullable=True)
    failure_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )
