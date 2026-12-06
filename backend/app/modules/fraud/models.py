"""SQLAlchemy 2.x ORM models for Fraud Analyst Investigations, Immutable Notes, Evidence, Events & Outcomes."""

from datetime import datetime
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import (
    JSON,
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    String,
    Text,
    Uuid,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


class MotorFraudInvestigation(Base):
    __tablename__ = "motor_fraud_investigations"
    __table_args__ = (
        CheckConstraint(
            "investigation_status IN ('NEW', 'ASSIGNED', 'UNDER_INVESTIGATION', "
            "'ADDITIONAL_EVIDENCE_REQUIRED', 'AWAITING_SUPERVISOR_REVIEW', "
            "'ESCALATED', 'COMPLETED', 'CLOSED')",
            name="ck_motor_fraud_inv_status",
        ),
        CheckConstraint(
            "assignment_status IN ('ASSIGNED', 'UNASSIGNED', 'REASSIGNED')",
            name="ck_motor_fraud_inv_asg_status",
        ),
        CheckConstraint(
            "investigation_priority IN ('low', 'medium', 'high', 'critical')",
            name="ck_motor_fraud_inv_priority",
        ),
        Index("ix_motor_fraud_inv_claim", "claim_id", "created_at"),
        Index("ix_motor_fraud_inv_analyst_status", "assigned_analyst_id", "investigation_status"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    investigation_reference: Mapped[str] = mapped_column(String(48), unique=True, nullable=False)
    claim_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("claims.id", ondelete="CASCADE"),
        nullable=False,
    )
    fraud_assessment_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("motor_fraud_assessments.id", ondelete="SET NULL"),
        nullable=True,
    )
    assigned_analyst_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("staff_profiles.id", ondelete="SET NULL"),
        nullable=True,
    )
    investigation_priority: Mapped[str] = mapped_column(String(16), nullable=False, default="medium")
    investigation_status: Mapped[str] = mapped_column(String(36), nullable=False, default="NEW")
    assignment_status: Mapped[str] = mapped_column(String(16), nullable=False, default="UNASSIGNED")
    trigger_type: Mapped[str] = mapped_column(String(48), nullable=False, default="ml_high_risk")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class FraudInvestigationNote(Base):
    __tablename__ = "fraud_investigation_notes"
    __table_args__ = (
        CheckConstraint(
            "note_status IN ('draft', 'submitted', 'addendum')",
            name="ck_fraud_inv_notes_status",
        ),
        Index("ix_fraud_inv_notes_inv_created", "investigation_id", "created_at"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    investigation_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("motor_fraud_investigations.id", ondelete="CASCADE"),
        nullable=False,
    )
    author_user_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    note_category: Mapped[str] = mapped_column(String(64), nullable=False)
    investigation_summary: Mapped[str] = mapped_column(Text, nullable=False)
    observations: Mapped[str] = mapped_column(Text, nullable=False, default="")
    evidence_reviewed: Mapped[str] = mapped_column(Text, nullable=False, default="")
    identified_inconsistencies: Mapped[str] = mapped_column(Text, nullable=False, default="")
    potential_risk_indicators: Mapped[str] = mapped_column(Text, nullable=False, default="")
    supporting_document_refs_json: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    additional_evidence_required: Mapped[str] = mapped_column(Text, nullable=False, default="")
    recommended_next_action: Mapped[str] = mapped_column(Text, nullable=False, default="")
    note_status: Mapped[str] = mapped_column(String(16), nullable=False, default="submitted")
    parent_note_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("fraud_investigation_notes.id", ondelete="SET NULL"),
        nullable=True,
    )
    is_ai_assisted_draft: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )


class FraudInvestigationEvidence(Base):
    __tablename__ = "fraud_investigation_evidence"
    __table_args__ = (
        CheckConstraint(
            "source_type IN ('original_document', 'ocr_extracted', 'policy_record', "
            "'vehicle_record', 'claim_record', 'ai_indicator', 'analyst_observation', 'external_verified')",
            name="ck_fraud_inv_evidence_source",
        ),
        Index("ix_fraud_inv_evidence_inv", "investigation_id", "created_at"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    investigation_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("motor_fraud_investigations.id", ondelete="CASCADE"),
        nullable=False,
    )
    claim_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("claims.id", ondelete="CASCADE"),
        nullable=False,
    )
    document_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("documents.id", ondelete="SET NULL"),
        nullable=True,
    )
    evidence_category: Mapped[str] = mapped_column(String(64), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    source_type: Mapped[str] = mapped_column(String(32), nullable=False)
    source_reference: Mapped[str] = mapped_column(String(255), nullable=False, default="")
    added_by: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class FraudInvestigationEvent(Base):
    __tablename__ = "fraud_investigation_events"
    __table_args__ = (
        Index("ix_fraud_inv_events_inv_created", "investigation_id", "created_at"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    investigation_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("motor_fraud_investigations.id", ondelete="CASCADE"),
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


class FraudInvestigationOutcome(Base):
    __tablename__ = "fraud_investigation_outcomes"
    __table_args__ = (
        CheckConstraint(
            "outcome_type IN ('NO_SIGNIFICANT_CONCERN_IDENTIFIED', 'INCONSISTENCY_REQUIRES_CLARIFICATION', "
            "'ADDITIONAL_EVIDENCE_REQUIRED', 'FURTHER_INVESTIGATION_RECOMMENDED', "
            "'REFERRED_FOR_AUTHORISED_REVIEW', 'INSUFFICIENT_INFORMATION')",
            name="ck_fraud_inv_outcome_type",
        ),
        Index("ix_fraud_inv_outcomes_inv", "investigation_id", "submitted_at"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    investigation_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("motor_fraud_investigations.id", ondelete="CASCADE"),
        nullable=False,
    )
    analyst_user_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    outcome_type: Mapped[str] = mapped_column(String(64), nullable=False)
    outcome_summary: Mapped[str] = mapped_column(Text, nullable=False)
    final_note_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("fraud_investigation_notes.id", ondelete="SET NULL"),
        nullable=True,
    )
    submitted_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
