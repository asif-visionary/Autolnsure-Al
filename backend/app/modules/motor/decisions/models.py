"""SQLAlchemy 2.x ORM models for Motor Insurance Authorised Claim Decisions, Evidence, Audit Events, Approvals & Insurer Records."""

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


class MotorClaimDecisionRecord(Base):
    __tablename__ = "motor_claim_decisions"
    __table_args__ = (
        CheckConstraint(
            "decision_type IN ('APPROVE', 'REJECT', 'RETURN_FOR_CLARIFICATION', "
            "'REFER_TO_FRAUD_REVIEW', 'REFER_TO_INSURER', 'ESCALATE', 'DEFERRED_OR_PENDING')",
            name="ck_motor_dec_type",
        ),
        CheckConstraint(
            "decision_status IN ('DRAFT', 'PENDING_APPROVAL', 'APPROVED_BY_REVIEWER', "
            "'REJECTED_BY_REVIEWER', 'RETURNED_FOR_CLARIFICATION', 'REFERRED_TO_INSURER', "
            "'ESCALATED', 'SUPERSEDED')",
            name="ck_motor_dec_status",
        ),
        Index("ix_motor_dec_claim_ver", "claim_id", "decision_version"),
        Index("ix_motor_dec_reviewer_status", "reviewer_user_id", "decision_status"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    decision_reference: Mapped[str] = mapped_column(String(48), unique=True, nullable=False)
    claim_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("claims.id", ondelete="CASCADE"),
        nullable=False,
    )
    assessment_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("motor_claim_assessments.id", ondelete="RESTRICT"),
        nullable=False,
    )
    reviewer_user_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("staff_profiles.id", ondelete="RESTRICT"),
        nullable=False,
    )
    reviewer_role: Mapped[str] = mapped_column(String(64), nullable=False)
    decision_type: Mapped[str] = mapped_column(String(36), nullable=False, default="DEFERRED_OR_PENDING")
    decision_status: Mapped[str] = mapped_column(String(36), nullable=False, default="DRAFT")
    decision_summary: Mapped[str] = mapped_column(Text, nullable=False, default="")
    decision_justification: Mapped[str] = mapped_column(Text, nullable=False, default="")
    rejection_reason_category: Mapped[str | None] = mapped_column(String(64), nullable=True)
    policy_clause_reference: Mapped[str | None] = mapped_column(String(255), nullable=True)
    customer_facing_explanation: Mapped[str | None] = mapped_column(Text, nullable=True)
    approved_amount_paise: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    deductible_paise: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    currency: Mapped[str] = mapped_column(String(3), nullable=False, default="INR")
    authority_reference: Mapped[str | None] = mapped_column(String(128), nullable=True)
    decision_version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    previous_decision_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("motor_claim_decisions.id", ondelete="SET NULL"),
        nullable=True,
    )
    submitted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )


class MotorClaimDecisionEvidence(Base):
    __tablename__ = "motor_claim_decision_evidence"
    __table_args__ = (
        Index("ix_motor_dec_evidence_dec", "decision_id", "created_at"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    decision_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("motor_claim_decisions.id", ondelete="CASCADE"),
        nullable=False,
    )
    evidence_category: Mapped[str] = mapped_column(String(64), nullable=False)
    document_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("documents.id", ondelete="SET NULL"),
        nullable=True,
    )
    assessment_evidence_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("motor_claim_assessment_evidence.id", ondelete="SET NULL"),
        nullable=True,
    )
    fraud_investigation_reference: Mapped[str | None] = mapped_column(String(64), nullable=True)
    policy_document_reference: Mapped[str | None] = mapped_column(String(128), nullable=True)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    added_by: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class MotorClaimDecisionEvent(Base):
    """Append-only audit history for every decision action."""

    __tablename__ = "motor_claim_decision_events"
    __table_args__ = (
        Index("ix_motor_dec_events_dec_created", "decision_id", "created_at"),
        Index("ix_motor_dec_events_claim_created", "claim_id", "created_at"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    decision_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("motor_claim_decisions.id", ondelete="CASCADE"),
        nullable=False,
    )
    claim_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("claims.id", ondelete="CASCADE"),
        nullable=False,
    )
    actor_user_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    actor_role: Mapped[str] = mapped_column(String(64), nullable=False)
    event_type: Mapped[str] = mapped_column(String(64), nullable=False)
    previous_status: Mapped[str | None] = mapped_column(String(36), nullable=True)
    new_status: Mapped[str | None] = mapped_column(String(36), nullable=True)
    reason: Mapped[str] = mapped_column(Text, nullable=False, default="")
    request_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    metadata_json: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class MotorClaimDecisionApproval(Base):
    """Maker-checker second approval record when mandated by authority limits."""

    __tablename__ = "motor_claim_decision_approvals"
    __table_args__ = (
        CheckConstraint(
            "approval_status IN ('APPROVED', 'RETURNED', 'REJECTED')",
            name="ck_motor_dec_approval_status",
        ),
        Index("ix_motor_dec_approvals_dec", "decision_id", "created_at"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    decision_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("motor_claim_decisions.id", ondelete="CASCADE"),
        nullable=False,
    )
    approver_user_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    approval_status: Mapped[str] = mapped_column(String(24), nullable=False)
    approval_reason: Mapped[str] = mapped_column(Text, nullable=False)
    approved_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class InsurerDecisionRecord(Base):
    """Distinct external insurer referral and official decision response record."""

    __tablename__ = "insurer_decision_records"
    __table_args__ = (
        Index("ix_insurer_dec_claim", "claim_id", "created_at"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    claim_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("claims.id", ondelete="CASCADE"),
        nullable=False,
    )
    internal_decision_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("motor_claim_decisions.id", ondelete="CASCADE"),
        nullable=False,
    )
    insurer_reference: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    insurer_decision_status: Mapped[str] = mapped_column(
        String(48), nullable=False, default="REFERRED_PENDING_RESPONSE"
    )
    insurer_response_reference: Mapped[str | None] = mapped_column(String(128), nullable=True)
    received_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
