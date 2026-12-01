"""SQLAlchemy 2.x models for the Life Insurance Management Module."""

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


class LifeInsuranceProduct(Base):
    __tablename__ = "life_insurance_products"
    __table_args__ = (
        CheckConstraint(
            "product_category IN ('term_life', 'trop', 'flexible_term', 'whole_life', 'ulip', 'endowment', 'money_back', 'child_plan', 'pension_annuity')",
            name="ck_life_products_category",
        ),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    code: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    insurer_name: Mapped[str] = mapped_column(String(120), nullable=False)
    product_category: Mapped[str] = mapped_column(String(32), nullable=False)
    orientation: Mapped[str] = mapped_column(String(32), nullable=False, default="protection")
    min_sum_assured_paise: Mapped[int] = mapped_column(BigInteger, nullable=False)
    max_sum_assured_paise: Mapped[int] = mapped_column(BigInteger, nullable=False)
    min_entry_age: Mapped[int] = mapped_column(Integer, nullable=False, default=18)
    max_entry_age: Mapped[int] = mapped_column(Integer, nullable=False, default=65)
    min_policy_term_years: Mapped[int] = mapped_column(Integer, nullable=False, default=5)
    max_policy_term_years: Mapped[int] = mapped_column(Integer, nullable=False, default=40)
    payment_modes_json: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    death_benefit_summary: Mapped[str] = mapped_column(String(240), nullable=False)
    maturity_benefit_summary: Mapped[str] = mapped_column(String(240), nullable=False)
    return_of_premium_available: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    flexible_cover_supported: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    riders_json: Mapped[list[dict[str, Any]]] = mapped_column(JSON, nullable=False, default=list)
    medical_underwriting_summary: Mapped[str] = mapped_column(String(240), nullable=False)
    exclusions_json: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    grace_period_days: Mapped[int] = mapped_column(Integer, nullable=False, default=30)
    revival_window_years: Mapped[int] = mapped_column(Integer, nullable=False, default=5)
    free_look_days: Mapped[int] = mapped_column(Integer, nullable=False, default=30)
    base_rate_per_lakh_paise: Mapped[int] = mapped_column(Integer, nullable=False, default=9_500)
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


class LifeInsuranceApplication(Base):
    __tablename__ = "life_insurance_applications"
    __table_args__ = (
        CheckConstraint(
            "application_status IN ('draft', 'information_pending', 'submitted', 'kyc_pending', 'medical_assessment_pending', 'financial_underwriting_pending', 'additional_information_required', 'under_review', 'approved', 'rejected', 'policy_issued', 'cancelled')",
            name="ck_life_applications_status",
        ),
        UniqueConstraint("customer_id", "idempotency_key", name="uq_life_apps_idem"),
        Index("ix_life_apps_customer", "customer_id", "created_at"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    customer_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("customer_profiles.id", ondelete="CASCADE"),
        nullable=False,
    )
    product_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("life_insurance_products.id", ondelete="RESTRICT"),
        nullable=False,
    )
    application_reference: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    applicant_name: Mapped[str] = mapped_column(String(120), nullable=False)
    applicant_age: Mapped[int] = mapped_column(Integer, nullable=False)
    tobacco_user: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    occupation: Mapped[str] = mapped_column(String(120), nullable=False)
    annual_income_paise: Mapped[int] = mapped_column(BigInteger, nullable=False)
    sum_assured_paise: Mapped[int] = mapped_column(BigInteger, nullable=False)
    policy_term_years: Mapped[int] = mapped_column(Integer, nullable=False)
    payment_frequency: Mapped[str] = mapped_column(String(24), nullable=False, default="annual")
    selected_riders_json: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    medical_disclosures: Mapped[str | None] = mapped_column(Text, nullable=True)
    consent_accepted: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    application_status: Mapped[str] = mapped_column(String(40), nullable=False, default="submitted")
    idempotency_key: Mapped[str | None] = mapped_column(String(128), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )


class LifeInsurancePolicy(Base):
    __tablename__ = "life_insurance_policies"
    __table_args__ = (
        CheckConstraint(
            "policy_status IN ('demo_issued', 'active', 'grace_period', 'lapsed', 'matured', 'cancelled')",
            name="ck_life_policies_status",
        ),
        Index("ix_life_policies_customer", "customer_id", "created_at"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    customer_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("customer_profiles.id", ondelete="CASCADE"),
        nullable=False,
    )
    product_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("life_insurance_products.id", ondelete="RESTRICT"),
        nullable=False,
    )
    application_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("life_insurance_applications.id", ondelete="CASCADE"),
        nullable=False,
    )
    policy_reference: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    insurer_name: Mapped[str] = mapped_column(String(120), nullable=False)
    plan_name: Mapped[str] = mapped_column(String(160), nullable=False)
    life_assured_name: Mapped[str] = mapped_column(String(120), nullable=False)
    sum_assured_paise: Mapped[int] = mapped_column(BigInteger, nullable=False)
    policy_term_years: Mapped[int] = mapped_column(Integer, nullable=False)
    annual_premium_paise: Mapped[int] = mapped_column(BigInteger, nullable=False)
    gst_paise: Mapped[int] = mapped_column(BigInteger, nullable=False)
    total_premium_paise: Mapped[int] = mapped_column(BigInteger, nullable=False)
    payment_frequency: Mapped[str] = mapped_column(String(24), nullable=False, default="annual")
    policy_status: Mapped[str] = mapped_column(String(32), nullable=False, default="demo_issued")
    is_demonstration: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    commencement_date: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    next_due_date: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class LifeInsuranceNominee(Base):
    __tablename__ = "life_insurance_nominees"
    __table_args__ = (Index("ix_life_nominees_policy", "policy_id"),)

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    policy_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("life_insurance_policies.id", ondelete="CASCADE"),
        nullable=False,
    )
    customer_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("customer_profiles.id", ondelete="CASCADE"),
        nullable=False,
    )
    full_name: Mapped[str] = mapped_column(String(120), nullable=False)
    relationship: Mapped[str] = mapped_column(String(48), nullable=False)
    date_of_birth: Mapped[str] = mapped_column(String(16), nullable=False)
    share_percent: Mapped[int] = mapped_column(Integer, nullable=False, default=100)
    appointee_name: Mapped[str | None] = mapped_column(String(120), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class LifeInsuranceClaim(Base):
    __tablename__ = "life_insurance_claims"
    __table_args__ = (
        CheckConstraint(
            "claim_status IN ('draft', 'submitted', 'documents_pending', 'under_review', 'additional_information_required', 'investigation_in_progress', 'approved', 'rejected', 'payment_processing', 'settled')",
            name="ck_life_claims_status",
        ),
        Index("ix_life_claims_customer", "customer_id", "created_at"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    customer_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("customer_profiles.id", ondelete="CASCADE"),
        nullable=False,
    )
    policy_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("life_insurance_policies.id", ondelete="RESTRICT"),
        nullable=False,
    )
    claim_reference: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    life_assured_name: Mapped[str] = mapped_column(String(120), nullable=False)
    date_of_death: Mapped[str] = mapped_column(String(16), nullable=False)
    cause_of_death: Mapped[str | None] = mapped_column(String(240), nullable=True)
    claimant_name: Mapped[str] = mapped_column(String(120), nullable=False)
    claimant_relationship: Mapped[str] = mapped_column(String(48), nullable=False)
    claim_status: Mapped[str] = mapped_column(String(40), nullable=False, default="submitted")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )


class LifeClaimDocument(Base):
    __tablename__ = "life_insurance_claim_documents"
    __table_args__ = (
        UniqueConstraint("claim_id", "sha256_checksum", name="uq_life_claim_doc_sha256"),
        Index("ix_life_claim_docs_claim", "claim_id"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    claim_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("life_insurance_claims.id", ondelete="CASCADE"),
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
    ocr_status: Mapped[str] = mapped_column(String(32), nullable=False, default="extracted_for_verification")
    extracted_fields_json: Mapped[dict[str, Any]] = mapped_column(
        JSON, nullable=False, default=dict
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class LifeAuditLog(Base):
    __tablename__ = "life_insurance_audit_logs"
    __table_args__ = (Index("ix_life_audit_customer", "customer_id", "created_at"),)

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
