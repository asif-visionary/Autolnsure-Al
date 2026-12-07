"""SQLAlchemy models for Admin SLA Monitoring and Operational Performance Analytics."""

from __future__ import annotations

from datetime import datetime
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import (
    JSON,
    Boolean,
    CheckConstraint,
    DateTime,
    Float,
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


class SLAPolicy(Base):
    """Configurable, versioned SLA policy for a workflow stage or overall claim."""

    __tablename__ = "sla_policies"
    __table_args__ = (
        CheckConstraint(
            "insurance_type IN ('all', 'motor', 'health', 'life')",
            name="ck_sla_policies_insurance_type",
        ),
        CheckConstraint(
            "clock_type IN ('calendar', 'business_hours')",
            name="ck_sla_policies_clock_type",
        ),
        CheckConstraint("target_minutes > 0", name="ck_sla_policies_target_positive"),
        CheckConstraint(
            "warning_threshold_minutes > 0 AND warning_threshold_minutes <= target_minutes",
            name="ck_sla_policies_warning_bounds",
        ),
        Index("ix_sla_policies_stage_active", "workflow_stage", "insurance_type", "is_active"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    policy_code: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    sla_category: Mapped[str] = mapped_column(String(64), nullable=False)
    insurance_type: Mapped[str] = mapped_column(String(16), nullable=False, default="all")
    workflow_stage: Mapped[str] = mapped_column(String(64), nullable=False)
    target_minutes: Mapped[int] = mapped_column(Integer, nullable=False)
    warning_threshold_minutes: Mapped[int] = mapped_column(Integer, nullable=False)
    clock_type: Mapped[str] = mapped_column(String(24), nullable=False, default="calendar")
    start_event: Mapped[str] = mapped_column(String(64), nullable=False)
    stop_event: Mapped[str] = mapped_column(String(64), nullable=False)
    pause_conditions_json: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    policy_version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    effective_from: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    created_by_id: Mapped[UUID | None] = mapped_column(Uuid(as_uuid=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )


class SLAMeasurement(Base):
    """Per-claim / per-stage SLA clock measurement preserving policy version snapshot."""

    __tablename__ = "sla_measurements"
    __table_args__ = (
        CheckConstraint(
            "insurance_type IN ('motor', 'health', 'life')",
            name="ck_sla_measurements_insurance_type",
        ),
        CheckConstraint(
            "clock_status IN ('NOT_STARTED', 'RUNNING', 'PAUSED', 'STOPPED', 'BREACHED', 'COMPLETED', 'CANCELLED', 'REOPENED')",
            name="ck_sla_measurements_clock_status",
        ),
        Index("ix_sla_measurements_claim", "claim_id", "sla_category"),
        Index("ix_sla_measurements_status_due", "clock_status", "is_breached", "due_at"),
        Index("ix_sla_measurements_dept_staff", "department_id", "assigned_staff_id"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    policy_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("sla_policies.id", ondelete="SET NULL"),
        nullable=True,
    )
    policy_version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    target_minutes_snapshot: Mapped[int] = mapped_column(Integer, nullable=False)
    warning_threshold_minutes_snapshot: Mapped[int] = mapped_column(Integer, nullable=False)
    claim_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    claim_reference: Mapped[str] = mapped_column(String(64), nullable=False)
    insurance_type: Mapped[str] = mapped_column(String(16), nullable=False)
    sla_category: Mapped[str] = mapped_column(String(64), nullable=False)
    clock_status: Mapped[str] = mapped_column(String(24), nullable=False, default="NOT_STARTED")
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    paused_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    accumulated_pause_seconds: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    stopped_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    due_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    elapsed_seconds: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    is_breached: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    breached_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    department_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("departments.id", ondelete="SET NULL"),
        nullable=True,
    )
    assigned_staff_id: Mapped[UUID | None] = mapped_column(Uuid(as_uuid=True), nullable=True)
    attempt_number: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    idempotency_key: Mapped[str] = mapped_column(String(160), unique=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )


class SLAClockEvent(Base):
    """Append-only audit trail for SLA clock state transitions."""

    __tablename__ = "sla_clock_events"
    __table_args__ = (
        CheckConstraint(
            "event_type IN ('STARTED', 'PAUSED', 'RESUMED', 'STOPPED', 'BREACHED', 'REOPENED', 'CANCELLED')",
            name="ck_sla_clock_events_type",
        ),
        Index("ix_sla_clock_events_measurement", "measurement_id", "occurred_at"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    measurement_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("sla_measurements.id", ondelete="CASCADE"),
        nullable=False,
    )
    event_type: Mapped[str] = mapped_column(String(24), nullable=False)
    reason: Mapped[str] = mapped_column(Text, nullable=False, default="")
    actor_user_id: Mapped[UUID | None] = mapped_column(Uuid(as_uuid=True), nullable=True)
    metadata_json: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    occurred_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class OperationalBottleneck(Base):
    """Detected operational queue or turnaround bottleneck with objective thresholds."""

    __tablename__ = "operational_bottlenecks"
    __table_args__ = (
        CheckConstraint(
            "insurance_type IN ('all', 'motor', 'health', 'life')",
            name="ck_operational_bottlenecks_insurance_type",
        ),
        CheckConstraint(
            "status IN ('ACTIVE', 'RESOLVED')",
            name="ck_operational_bottlenecks_status",
        ),
        Index("ix_operational_bottlenecks_status_stage", "status", "workflow_stage"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    bottleneck_reference: Mapped[str] = mapped_column(String(48), unique=True, nullable=False)
    idempotency_key: Mapped[str] = mapped_column(String(160), unique=True, nullable=False)
    workflow_stage: Mapped[str] = mapped_column(String(64), nullable=False)
    department_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("departments.id", ondelete="SET NULL"),
        nullable=True,
    )
    insurance_type: Mapped[str] = mapped_column(String(16), nullable=False, default="all")
    affected_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    median_wait_seconds: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    p90_wait_seconds: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    breach_rate_pct: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    rule_version: Mapped[str] = mapped_column(String(32), nullable=False, default="bottleneck-v1")
    recommendation: Mapped[str] = mapped_column(Text, nullable=False, default="")
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="ACTIVE")
    detected_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )
