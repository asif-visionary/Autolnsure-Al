"""SQLAlchemy 2.x ORM models for Motor Insurance Claims Officer Structured Assessments, Reviews, Evidence, Events & Amendments."""

from datetime import datetime
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import (
    JSON,
    BigInteger,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    Uuid,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


class MotorClaimAssessment(Base):
    __tablename__ = "motor_claim_assessments"
    __table_args__ = (
        CheckConstraint(
            "assessment_status IN ('DRAFT', 'IN_PROGRESS', 'SUBMITTED', "
            "'ADDITIONAL_INFORMATION_REQUIRED', 'RETURNED_FOR_REVISION', 'COMPLETED', 'SUPERSEDED')",
            name="ck_motor_claim_assess_status",
        ),
        CheckConstraint(
            "assessment_outcome IN ('READY_FOR_AUTHORISED_DECISION', 'ADDITIONAL_INFORMATION_REQUIRED', "
            "'REFER_TO_FRAUD_INVESTIGATION', 'REFER_TO_UNDERWRITING', 'REFER_TO_SUPERVISOR', "
            "'FURTHER_TECHNICAL_ASSESSMENT_REQUIRED', 'ASSESSMENT_INCOMPLETE')",
            name="ck_motor_claim_assess_outcome",
        ),
        Index("ix_motor_claim_assess_claim_ver", "claim_id", "assessment_version"),
        Index("ix_motor_claim_assess_author_status", "author_user_id", "assessment_status"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    assessment_reference: Mapped[str] = mapped_column(String(48), unique=True, nullable=False)
    claim_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("claims.id", ondelete="CASCADE"),
        nullable=False,
    )
    author_user_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("staff_profiles.id", ondelete="RESTRICT"),
        nullable=False,
    )
    assigned_staff_assignment_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("staff_assignments.id", ondelete="SET NULL"),
        nullable=True,
    )
    assessment_version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    review_category: Mapped[str] = mapped_column(String(64), nullable=False, default="standard_motor_review")
    assessment_status: Mapped[str] = mapped_column(String(36), nullable=False, default="DRAFT")
    assessment_outcome: Mapped[str] = mapped_column(
        String(48), nullable=False, default="ASSESSMENT_INCOMPLETE"
    )
    assessment_summary: Mapped[str] = mapped_column(Text, nullable=False, default="")
    key_findings: Mapped[str] = mapped_column(Text, nullable=False, default="")
    supporting_evidence_summary: Mapped[str] = mapped_column(Text, nullable=False, default="")
    unresolved_issues: Mapped[str] = mapped_column(Text, nullable=False, default="")
    missing_information: Mapped[str] = mapped_column(Text, nullable=False, default="")
    risk_discrepancy_observations: Mapped[str] = mapped_column(Text, nullable=False, default="")
    recommended_next_action: Mapped[str] = mapped_column(Text, nullable=False, default="")
    recommended_assessment_paise: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    recommended_assessment_basis: Mapped[str | None] = mapped_column(String(128), nullable=True)
    currency: Mapped[str] = mapped_column(String(3), nullable=False, default="INR")
    submitted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )


class MotorClaimAssessmentReview(Base):
    """Per-section structured review (document_review, claim_review, policy_coverage_review, ml_review, fraud_review)."""

    __tablename__ = "motor_claim_assessment_reviews"
    __table_args__ = (
        CheckConstraint(
            "review_category IN ('document_review', 'claim_review', 'policy_coverage_review', "
            "'ml_assessment_review', 'fraud_investigation_review')",
            name="ck_motor_assess_review_cat",
        ),
        CheckConstraint(
            "review_status IN ('VERIFIED', 'NOT_VERIFIED', 'ADDITIONAL_INFORMATION_REQUIRED', "
            "'NOT_APPLICABLE', 'REQUIRES_SPECIALIST_REVIEW')",
            name="ck_motor_assess_review_status",
        ),
        Index("ix_motor_assess_reviews_assess", "assessment_id", "review_category"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    assessment_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("motor_claim_assessments.id", ondelete="CASCADE"),
        nullable=False,
    )
    review_category: Mapped[str] = mapped_column(String(48), nullable=False)
    review_status: Mapped[str] = mapped_column(String(36), nullable=False, default="NOT_VERIFIED")
    findings: Mapped[str] = mapped_column(Text, nullable=False, default="")
    observations: Mapped[str] = mapped_column(Text, nullable=False, default="")
    checklist_json: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )


class MotorClaimAssessmentEvidence(Base):
    __tablename__ = "motor_claim_assessment_evidence"
    __table_args__ = (
        Index("ix_motor_assess_evidence_assess", "assessment_id", "created_at"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    assessment_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("motor_claim_assessments.id", ondelete="CASCADE"),
        nullable=False,
    )
    document_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("documents.id", ondelete="SET NULL"),
        nullable=True,
    )
    ml_result_id: Mapped[UUID | None] = mapped_column(Uuid(as_uuid=True), nullable=True)
    fraud_investigation_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("motor_fraud_investigations.id", ondelete="SET NULL"),
        nullable=True,
    )
    evidence_category: Mapped[str] = mapped_column(String(64), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    source_reference: Mapped[str] = mapped_column(String(255), nullable=False, default="")
    added_by: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class MotorClaimAssessmentEvent(Base):
    __tablename__ = "motor_claim_assessment_events"
    __table_args__ = (
        Index("ix_motor_assess_events_assess_created", "assessment_id", "created_at"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    assessment_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("motor_claim_assessments.id", ondelete="CASCADE"),
        nullable=False,
    )
    actor_user_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    event_type: Mapped[str] = mapped_column(String(64), nullable=False)
    previous_status: Mapped[str | None] = mapped_column(String(36), nullable=True)
    new_status: Mapped[str | None] = mapped_column(String(36), nullable=True)
    reason: Mapped[str] = mapped_column(Text, nullable=False, default="")
    metadata_json: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class MotorClaimAssessmentAmendment(Base):
    """Formal addenda/amendments recorded after submission without overwriting original submitted assessment."""

    __tablename__ = "motor_claim_assessment_amendments"
    __table_args__ = (
        Index("ix_motor_assess_amendments_assess", "assessment_id", "created_at"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    assessment_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("motor_claim_assessments.id", ondelete="CASCADE"),
        nullable=False,
    )
    author_user_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    amendment_reason: Mapped[str] = mapped_column(Text, nullable=False)
    amendment_notes: Mapped[str] = mapped_column(Text, nullable=False)
    recommended_outcome: Mapped[str | None] = mapped_column(String(48), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
