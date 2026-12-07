from __future__ import annotations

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
    Integer,
    String,
    Text,
    Uuid,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


class OperationalExceptionRule(Base):
    __tablename__ = "operational_exception_rules"
    __table_args__ = (
        CheckConstraint(
            "exception_category IN ('assignment', 'workflow_delay', 'document', 'ai_processing', 'customer_action', 'staff_operational', 'integration_system')",
            name="ck_op_exc_rules_category",
        ),
        CheckConstraint(
            "severity IN ('critical', 'high', 'medium', 'low', 'informational')",
            name="ck_op_exc_rules_severity",
        ),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    rule_code: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    exception_category: Mapped[str] = mapped_column(String(32), nullable=False)
    insurance_type: Mapped[str] = mapped_column(String(16), nullable=False, default="all")
    severity: Mapped[str] = mapped_column(String(20), nullable=False, default="medium")
    threshold_minutes: Mapped[int] = mapped_column(Integer, nullable=False, default=60)
    escalation_delay_minutes: Mapped[int] = mapped_column(Integer, nullable=False, default=120)
    is_enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    rule_version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    description: Mapped[str] = mapped_column(Text, nullable=False, default="")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )


class OperationalException(Base):
    __tablename__ = "operational_exceptions"
    __table_args__ = (
        CheckConstraint(
            "exception_category IN ('assignment', 'workflow_delay', 'document', 'ai_processing', 'customer_action', 'staff_operational', 'integration_system')",
            name="ck_op_exc_category",
        ),
        CheckConstraint(
            "severity IN ('critical', 'high', 'medium', 'low', 'informational')",
            name="ck_op_exc_severity",
        ),
        CheckConstraint(
            "exception_status IN ('OPEN', 'ACKNOWLEDGED', 'ASSIGNED', 'IN_PROGRESS', 'ESCALATED', 'PENDING_EXTERNAL_ACTION', 'RESOLVED', 'CLOSED', 'REOPENED')",
            name="ck_op_exc_status",
        ),
        Index("ix_op_exc_status_sev", "exception_status", "severity"),
        Index("ix_op_exc_claim", "claim_id"),
        Index("ix_op_exc_assignee", "assigned_staff_id"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    exception_reference: Mapped[str] = mapped_column(String(48), unique=True, nullable=False)
    idempotency_key: Mapped[str] = mapped_column(String(128), unique=True, nullable=False)
    claim_id: Mapped[UUID | None] = mapped_column(Uuid(as_uuid=True), nullable=True)
    claim_reference: Mapped[str | None] = mapped_column(String(64), nullable=True)
    insurance_type: Mapped[str] = mapped_column(String(16), nullable=False, default="motor")
    exception_category: Mapped[str] = mapped_column(String(32), nullable=False)
    exception_code: Mapped[str] = mapped_column(String(64), nullable=False)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False, default="")
    severity: Mapped[str] = mapped_column(String(20), nullable=False, default="medium")
    exception_status: Mapped[str] = mapped_column(String(32), nullable=False, default="OPEN")
    assigned_staff_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("staff_profiles.id", ondelete="SET NULL"), nullable=True
    )
    assigned_department_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("departments.id", ondelete="SET NULL"), nullable=True
    )
    due_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    detected_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    acknowledged_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    escalated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    closed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    current_escalation_level: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    source_event_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    source_record_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    detection_rule_version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    visibility_scope: Mapped[str] = mapped_column(String(32), nullable=False, default="admin_staff")
    resolution_summary: Mapped[str | None] = mapped_column(Text, nullable=True)
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )


class OperationalExceptionAssignment(Base):
    __tablename__ = "operational_exception_assignments"
    __table_args__ = (Index("ix_op_exc_assign_exc", "exception_id", "assigned_at"),)

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    exception_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("operational_exceptions.id", ondelete="CASCADE"),
        nullable=False,
    )
    previous_staff_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("staff_profiles.id", ondelete="SET NULL"), nullable=True
    )
    staff_user_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("staff_profiles.id", ondelete="RESTRICT"), nullable=False
    )
    department_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("departments.id", ondelete="SET NULL"), nullable=True
    )
    assigned_by_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("staff_profiles.id", ondelete="RESTRICT"), nullable=False
    )
    assignment_type: Mapped[str] = mapped_column(String(24), nullable=False, default="assign")
    reason: Mapped[str] = mapped_column(Text, nullable=False, default="")
    is_current: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    assigned_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class OperationalExceptionEscalation(Base):
    __tablename__ = "operational_exception_escalations"
    __table_args__ = (Index("ix_op_exc_esc_exc", "exception_id", "created_at"),)

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    exception_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("operational_exceptions.id", ondelete="CASCADE"),
        nullable=False,
    )
    escalation_level: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    escalated_by_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("staff_profiles.id", ondelete="RESTRICT"), nullable=False
    )
    target_staff_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("staff_profiles.id", ondelete="SET NULL"), nullable=True
    )
    target_role: Mapped[str] = mapped_column(String(64), nullable=False)
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="PENDING")
    acknowledged_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class OperationalExceptionEvent(Base):
    __tablename__ = "operational_exception_events"
    __table_args__ = (Index("ix_op_exc_events_exc", "exception_id", "occurred_at"),)

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    exception_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("operational_exceptions.id", ondelete="CASCADE"),
        nullable=False,
    )
    claim_id: Mapped[UUID | None] = mapped_column(Uuid(as_uuid=True), nullable=True)
    actor_user_id: Mapped[UUID | None] = mapped_column(Uuid(as_uuid=True), nullable=True)
    actor_role: Mapped[str] = mapped_column(String(64), nullable=False, default="system")
    action: Mapped[str] = mapped_column(String(64), nullable=False)
    previous_state: Mapped[str | None] = mapped_column(String(32), nullable=True)
    new_state: Mapped[str | None] = mapped_column(String(32), nullable=True)
    reason: Mapped[str] = mapped_column(Text, nullable=False, default="")
    source: Mapped[str] = mapped_column(String(32), nullable=False, default="platform")
    correlation_id: Mapped[str] = mapped_column(String(64), nullable=False)
    details_json: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    occurred_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
