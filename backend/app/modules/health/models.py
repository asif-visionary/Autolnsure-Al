"""SQLAlchemy 2.x models for the Health Insurance Management Module."""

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


class HealthInsuranceProduct(Base):
    __tablename__ = "health_insurance_products"
    __table_args__ = (
        CheckConstraint(
            "product_type IN ('individual', 'family_floater', 'parents', 'senior_citizen', 'arogya_sanjeevani', 'super_top_up')",
            name="ck_health_products_type",
        ),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    code: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    insurer_name: Mapped[str] = mapped_column(String(120), nullable=False)
    product_type: Mapped[str] = mapped_column(String(32), nullable=False)
    min_sum_insured_paise: Mapped[int] = mapped_column(BigInteger, nullable=False)
    max_sum_insured_paise: Mapped[int] = mapped_column(BigInteger, nullable=False)
    min_entry_age: Mapped[int] = mapped_column(Integer, nullable=False, default=18)
    max_entry_age: Mapped[int] = mapped_column(Integer, nullable=False, default=65)
    policy_duration_months: Mapped[int] = mapped_column(Integer, nullable=False, default=12)
    copayment_percent: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    room_rent_limit: Mapped[str] = mapped_column(String(160), nullable=False)
    icu_limit: Mapped[str] = mapped_column(String(160), nullable=False)
    initial_waiting_days: Mapped[int] = mapped_column(Integer, nullable=False, default=30)
    ped_waiting_months: Mapped[int] = mapped_column(Integer, nullable=False, default=36)
    specific_disease_waiting_months: Mapped[int] = mapped_column(Integer, nullable=False, default=24)
    pre_hospitalisation_days: Mapped[int] = mapped_column(Integer, nullable=False, default=30)
    post_hospitalisation_days: Mapped[int] = mapped_column(Integer, nullable=False, default=60)
    daycare_covered: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    ambulance_limit_paise: Mapped[int] = mapped_column(BigInteger, nullable=False, default=200_000)
    ayush_covered: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    modern_treatment_covered: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    ncb_summary: Mapped[str] = mapped_column(String(200), nullable=False)
    network_hospitals_info: Mapped[str] = mapped_column(String(200), nullable=False)
    exclusions_json: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    renewal_conditions: Mapped[str] = mapped_column(Text, nullable=False)
    base_annual_rate_bps: Mapped[int] = mapped_column(Integer, nullable=False, default=160)
    source_reference: Mapped[str] = mapped_column(String(200), nullable=False)
    last_verified_date: Mapped[str] = mapped_column(String(32), nullable=False)
    is_reference_only: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )


class HealthInsurancePlan(Base):
    __tablename__ = "health_insurance_plans"

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    product_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("health_insurance_products.id", ondelete="CASCADE"),
        nullable=False,
    )
    plan_name: Mapped[str] = mapped_column(String(160), nullable=False)
    sum_insured_paise: Mapped[int] = mapped_column(BigInteger, nullable=False)
    indicative_base_premium_paise: Mapped[int] = mapped_column(BigInteger, nullable=False)
    deductible_paise: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    highlights_json: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class HealthInsuranceQuote(Base):
    __tablename__ = "health_insurance_quotes"
    __table_args__ = (Index("ix_health_quotes_customer", "customer_id", "created_at"),)

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    customer_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("customer_profiles.id", ondelete="SET NULL"),
        nullable=True,
    )
    product_type: Mapped[str] = mapped_column(String(32), nullable=False)
    pincode: Mapped[str] = mapped_column(String(6), nullable=False)
    applicant_age: Mapped[int] = mapped_column(Integer, nullable=False)
    members_count: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    sum_insured_paise: Mapped[int] = mapped_column(BigInteger, nullable=False)
    deductible_paise: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    policy_duration_years: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    has_pre_existing_conditions: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    recommendations_json: Mapped[list[dict[str, Any]]] = mapped_column(
        JSON, nullable=False, default=list
    )
    is_indicative: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class HealthInsurancePolicy(Base):
    __tablename__ = "health_insurance_policies"
    __table_args__ = (
        CheckConstraint(
            "policy_status IN ('application_submitted', 'payment_pending', 'demo_issued', 'active', 'renewal_pending', 'expired', 'cancelled')",
            name="ck_health_policies_status",
        ),
        UniqueConstraint("customer_id", "idempotency_key", name="uq_health_policies_idem"),
        Index("ix_health_policies_customer", "customer_id", "created_at"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    customer_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("customer_profiles.id", ondelete="CASCADE"),
        nullable=False,
    )
    product_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("health_insurance_products.id", ondelete="RESTRICT"),
        nullable=False,
    )
    policy_reference: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    product_type: Mapped[str] = mapped_column(String(32), nullable=False)
    insurer_name: Mapped[str] = mapped_column(String(120), nullable=False)
    plan_name: Mapped[str] = mapped_column(String(160), nullable=False)
    pincode: Mapped[str] = mapped_column(String(6), nullable=False)
    sum_insured_paise: Mapped[int] = mapped_column(BigInteger, nullable=False)
    base_premium_paise: Mapped[int] = mapped_column(BigInteger, nullable=False)
    gst_paise: Mapped[int] = mapped_column(BigInteger, nullable=False)
    total_premium_paise: Mapped[int] = mapped_column(BigInteger, nullable=False)
    policy_duration_years: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    policy_status: Mapped[str] = mapped_column(
        String(32), nullable=False, default="application_submitted"
    )
    is_demonstration: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    medical_disclosure_consent: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    idempotency_key: Mapped[str | None] = mapped_column(String(128), nullable=True)
    start_date: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    expiry_date: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )


class HealthInsuredMember(Base):
    __tablename__ = "health_insured_members"
    __table_args__ = (Index("ix_health_members_policy", "policy_id"),)

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    policy_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("health_insurance_policies.id", ondelete="CASCADE"),
        nullable=False,
    )
    customer_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("customer_profiles.id", ondelete="CASCADE"),
        nullable=False,
    )
    full_name: Mapped[str] = mapped_column(String(120), nullable=False)
    relationship: Mapped[str] = mapped_column(String(32), nullable=False)
    age: Mapped[int] = mapped_column(Integer, nullable=False)
    date_of_birth: Mapped[str | None] = mapped_column(String(16), nullable=True)
    gender: Mapped[str | None] = mapped_column(String(24), nullable=True)
    medical_disclosures: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class HealthInsuranceClaim(Base):
    __tablename__ = "health_insurance_claims"
    __table_args__ = (
        CheckConstraint(
            "claim_type IN ('cashless', 'reimbursement', 'daycare', 'pre_post_hospitalisation')",
            name="ck_health_claims_type",
        ),
        CheckConstraint(
            "claim_status IN ('draft', 'submitted', 'documents_pending', 'under_review', 'additional_information_required', 'forwarded_to_insurer', 'approved', 'partially_approved', 'rejected', 'settled')",
            name="ck_health_claims_status",
        ),
        Index("ix_health_claims_customer", "customer_id", "created_at"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    customer_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("customer_profiles.id", ondelete="CASCADE"),
        nullable=False,
    )
    policy_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("health_insurance_policies.id", ondelete="RESTRICT"),
        nullable=False,
    )
    claim_reference: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    insured_member_name: Mapped[str] = mapped_column(String(120), nullable=False)
    claim_type: Mapped[str] = mapped_column(String(32), nullable=False)
    hospital_name: Mapped[str] = mapped_column(String(160), nullable=False)
    hospital_location: Mapped[str] = mapped_column(String(160), nullable=False)
    admission_date: Mapped[str] = mapped_column(String(16), nullable=False)
    discharge_date: Mapped[str | None] = mapped_column(String(16), nullable=True)
    treatment_category: Mapped[str] = mapped_column(String(80), nullable=False)
    provider_diagnosis: Mapped[str | None] = mapped_column(Text, nullable=True)
    claimed_amount_paise: Mapped[int] = mapped_column(BigInteger, nullable=False)
    claim_status: Mapped[str] = mapped_column(String(40), nullable=False, default="submitted")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )


class HealthClaimDocument(Base):
    __tablename__ = "health_insurance_claim_documents"
    __table_args__ = (
        UniqueConstraint("claim_id", "sha256_checksum", name="uq_health_claim_doc_sha256"),
        Index("ix_health_claim_docs_claim", "claim_id"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    claim_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("health_insurance_claims.id", ondelete="CASCADE"),
        nullable=False,
    )
    customer_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("customer_profiles.id", ondelete="CASCADE"),
        nullable=False,
    )
    document_category: Mapped[str] = mapped_column(String(48), nullable=False)
    original_filename: Mapped[str] = mapped_column(String(255), nullable=False)
    content_type: Mapped[str] = mapped_column(String(100), nullable=False)
    file_size: Mapped[int] = mapped_column(Integer, nullable=False)
    sha256_checksum: Mapped[str] = mapped_column(String(64), nullable=False)
    ocr_status: Mapped[str] = mapped_column(String(32), nullable=False, default="pending_review")
    extracted_fields_json: Mapped[dict[str, Any]] = mapped_column(
        JSON, nullable=False, default=dict
    )
    customer_confirmed: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class HealthAuditLog(Base):
    __tablename__ = "health_insurance_audit_logs"
    __table_args__ = (Index("ix_health_audit_customer", "customer_id", "created_at"),)

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    customer_id: Mapped[UUID | None] = mapped_column(Uuid(as_uuid=True), nullable=True)
    actor_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    actor_role: Mapped[str] = mapped_column(String(32), nullable=False)
    action: Mapped[str] = mapped_column(String(64), nullable=False)
    resource_type: Mapped[str] = mapped_column(String(48), nullable=False)
    resource_id: Mapped[str] = mapped_column(String(64), nullable=False)
    details_json: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )

