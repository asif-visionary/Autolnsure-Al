"""SQLAlchemy 2.x ORM models for the AutoInsure AI Staff Portal (RBAC, Tasks, Notes, Audit, Fraud, Underwriting, Copilot)."""

from datetime import datetime
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import (
    JSON,
    BigInteger,
    Boolean,
    CheckConstraint,
    DateTime,
    Float,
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


class Department(Base):
    __tablename__ = "departments"

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    code: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False, default="")
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class Designation(Base):
    __tablename__ = "designations"

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    code: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    title: Mapped[str] = mapped_column(String(120), nullable=False)
    level: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class RoleDefinition(Base):
    __tablename__ = "roles"

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    code: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False, default="")
    requires_mfa: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    is_system: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class PermissionDefinition(Base):
    __tablename__ = "permissions"

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    code: Mapped[str] = mapped_column(String(96), unique=True, nullable=False)
    module: Mapped[str] = mapped_column(String(64), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False, default="")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class RolePermission(Base):
    __tablename__ = "role_permissions"
    __table_args__ = (
        UniqueConstraint("role_code", "permission_code", name="uq_role_permissions_pair"),
        Index("ix_role_permissions_role_code", "role_code"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    role_code: Mapped[str] = mapped_column(String(64), nullable=False)
    permission_code: Mapped[str] = mapped_column(String(96), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class StaffProfile(Base):
    __tablename__ = "staff_profiles"
    __table_args__ = (
        CheckConstraint(
            "insurance_scope IN ('all', 'motor', 'health', 'life')",
            name="ck_staff_profiles_insurance_scope",
        ),
        CheckConstraint(
            "employment_status IN ('active', 'on_leave', 'suspended', 'terminated')",
            name="ck_staff_profiles_employment_status",
        ),
        CheckConstraint(
            "account_status IN ('active', 'invited', 'suspended', 'deactivated')",
            name="ck_staff_profiles_account_status",
        ),
        Index("ix_staff_profiles_department", "department_id"),
        Index("ix_staff_profiles_supervisor", "supervisor_id"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True)
    employee_code: Mapped[str] = mapped_column(String(32), unique=True, nullable=False)
    full_name: Mapped[str] = mapped_column(String(150), nullable=False)
    work_email: Mapped[str] = mapped_column(String(255), unique=True, nullable=False)
    department_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("departments.id", ondelete="SET NULL"),
        nullable=True,
    )
    designation_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("designations.id", ondelete="SET NULL"),
        nullable=True,
    )
    supervisor_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("staff_profiles.id", ondelete="SET NULL"),
        nullable=True,
    )
    insurance_scope: Mapped[str] = mapped_column(String(16), nullable=False, default="all")
    employment_status: Mapped[str] = mapped_column(String(24), nullable=False, default="active")
    account_status: Mapped[str] = mapped_column(String(24), nullable=False, default="active")
    underwriting_authority_limit_paise: Mapped[int] = mapped_column(
        BigInteger, nullable=False, default=0
    )
    claims_authority_limit_paise: Mapped[int] = mapped_column(
        BigInteger, nullable=False, default=0
    )
    mfa_required: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    last_login_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    deactivated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )


class StaffInvitation(Base):
    __tablename__ = "staff_invitations"
    __table_args__ = (
        CheckConstraint(
            "status IN ('pending', 'accepted', 'revoked', 'expired')",
            name="ck_staff_invitations_status",
        ),
        CheckConstraint(
            "insurance_scope IN ('all', 'motor', 'health', 'life')",
            name="ck_staff_invitations_scope",
        ),
        Index("ix_staff_invitations_email", "email"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    email: Mapped[str] = mapped_column(String(255), nullable=False)
    full_name: Mapped[str] = mapped_column(String(150), nullable=False)
    role_code: Mapped[str] = mapped_column(String(64), nullable=False)
    department_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("departments.id", ondelete="SET NULL"),
        nullable=True,
    )
    designation_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("designations.id", ondelete="SET NULL"),
        nullable=True,
    )
    supervisor_id: Mapped[UUID | None] = mapped_column(Uuid(as_uuid=True), nullable=True)
    insurance_scope: Mapped[str] = mapped_column(String(16), nullable=False, default="all")
    invite_token_hash: Mapped[str] = mapped_column(String(128), unique=True, nullable=False)
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="pending")
    invited_by: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    accepted_user_id: Mapped[UUID | None] = mapped_column(Uuid(as_uuid=True), nullable=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    accepted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class StaffTask(Base):
    __tablename__ = "staff_tasks"
    __table_args__ = (
        CheckConstraint(
            "insurance_type IN ('motor', 'health', 'life', 'general')",
            name="ck_staff_tasks_insurance_type",
        ),
        CheckConstraint(
            "priority IN ('low', 'medium', 'high', 'urgent')",
            name="ck_staff_tasks_priority",
        ),
        CheckConstraint(
            "status IN ('new', 'assigned', 'in_progress', 'waiting_for_documents', 'escalated', 'completed', 'cancelled')",
            name="ck_staff_tasks_status",
        ),
        Index("ix_staff_tasks_assigned_status", "assigned_to_id", "status"),
        Index("ix_staff_tasks_due_at", "due_at"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    task_reference: Mapped[str] = mapped_column(String(32), unique=True, nullable=False)
    assigned_to_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("staff_profiles.id", ondelete="SET NULL"),
        nullable=True,
    )
    supervisor_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("staff_profiles.id", ondelete="SET NULL"),
        nullable=True,
    )
    department_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("departments.id", ondelete="SET NULL"),
        nullable=True,
    )
    insurance_type: Mapped[str] = mapped_column(String(16), nullable=False, default="general")
    task_category: Mapped[str] = mapped_column(String(48), nullable=False, default="general")
    related_entity_type: Mapped[str] = mapped_column(String(32), nullable=False, default="general")
    related_entity_id: Mapped[UUID | None] = mapped_column(Uuid(as_uuid=True), nullable=True)
    related_reference: Mapped[str] = mapped_column(String(64), nullable=False, default="")
    priority: Mapped[str] = mapped_column(String(16), nullable=False, default="medium")
    title: Mapped[str] = mapped_column(String(180), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False, default="")
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="new")
    assigned_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    due_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_by: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )


class StaffTaskEvent(Base):
    __tablename__ = "staff_task_events"
    __table_args__ = (Index("ix_staff_task_events_task_id", "task_id", "created_at"),)

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    task_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("staff_tasks.id", ondelete="CASCADE"),
        nullable=False,
    )
    actor_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    event_type: Mapped[str] = mapped_column(String(48), nullable=False)
    from_status: Mapped[str | None] = mapped_column(String(32), nullable=True)
    to_status: Mapped[str | None] = mapped_column(String(32), nullable=True)
    note: Mapped[str] = mapped_column(Text, nullable=False, default="")
    metadata_json: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class StaffInternalNote(Base):
    __tablename__ = "staff_internal_notes"
    __table_args__ = (
        CheckConstraint(
            "visibility IN ('staff_only', 'supervisor_only', 'fraud_restricted')",
            name="ck_staff_internal_notes_visibility",
        ),
        Index("ix_staff_internal_notes_entity", "entity_type", "entity_id", "created_at"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    entity_type: Mapped[str] = mapped_column(String(32), nullable=False)
    entity_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    author_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    visibility: Mapped[str] = mapped_column(String(24), nullable=False, default="staff_only")
    note_text: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class StaffNotification(Base):
    __tablename__ = "staff_notifications"
    __table_args__ = (
        CheckConstraint(
            "severity IN ('info', 'warning', 'urgent')",
            name="ck_staff_notifications_severity",
        ),
        Index("ix_staff_notifications_staff_read", "staff_id", "is_read", "created_at"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    staff_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    category: Mapped[str] = mapped_column(String(48), nullable=False, default="general")
    title: Mapped[str] = mapped_column(String(160), nullable=False)
    body: Mapped[str] = mapped_column(Text, nullable=False)
    severity: Mapped[str] = mapped_column(String(16), nullable=False, default="info")
    related_entity_type: Mapped[str | None] = mapped_column(String(32), nullable=True)
    related_entity_id: Mapped[UUID | None] = mapped_column(Uuid(as_uuid=True), nullable=True)
    is_read: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    read_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class StaffAuditLog(Base):
    __tablename__ = "staff_audit_logs"
    __table_args__ = (
        Index("ix_staff_audit_logs_actor", "actor_id", "created_at"),
        Index("ix_staff_audit_logs_resource", "resource_type", "resource_id"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    actor_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    actor_role: Mapped[str] = mapped_column(String(64), nullable=False)
    action: Mapped[str] = mapped_column(String(96), nullable=False)
    resource_type: Mapped[str] = mapped_column(String(48), nullable=False)
    resource_id: Mapped[str] = mapped_column(String(64), nullable=False)
    outcome: Mapped[str] = mapped_column(String(24), nullable=False, default="success")
    ip_hash: Mapped[str | None] = mapped_column(String(128), nullable=True)
    user_agent: Mapped[str | None] = mapped_column(String(255), nullable=True)
    details_json: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class FraudCase(Base):
    __tablename__ = "fraud_cases"
    __table_args__ = (
        CheckConstraint(
            "insurance_type IN ('motor', 'health', 'life')",
            name="ck_fraud_cases_insurance_type",
        ),
        CheckConstraint(
            "status IN ('new_alert', 'under_investigation', 'additional_evidence_required', 'escalated', 'closed', 'no_concern_identified')",
            name="ck_fraud_cases_status",
        ),
        Index("ix_fraud_cases_status", "status", "created_at"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    case_reference: Mapped[str] = mapped_column(String(32), unique=True, nullable=False)
    claim_id: Mapped[UUID | None] = mapped_column(Uuid(as_uuid=True), nullable=True)
    insurance_type: Mapped[str] = mapped_column(String(16), nullable=False, default="motor")
    claim_reference: Mapped[str] = mapped_column(String(64), nullable=False)
    risk_score: Mapped[float] = mapped_column(Float, nullable=False)
    risk_category: Mapped[str] = mapped_column(String(24), nullable=False)
    model_version: Mapped[str] = mapped_column(String(64), nullable=False, default="iforest-rules-v1")
    scoring_method: Mapped[str] = mapped_column(String(64), nullable=False)
    indicators_json: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    explanation_summary: Mapped[str] = mapped_column(Text, nullable=False, default="")
    status: Mapped[str] = mapped_column(String(36), nullable=False, default="new_alert")
    assigned_investigator_id: Mapped[UUID | None] = mapped_column(Uuid(as_uuid=True), nullable=True)
    escalated_to_id: Mapped[UUID | None] = mapped_column(Uuid(as_uuid=True), nullable=True)
    outcome_summary: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )


class UnderwritingDecision(Base):
    __tablename__ = "underwriting_decisions"
    __table_args__ = (
        CheckConstraint(
            "insurance_type IN ('motor', 'health', 'life')",
            name="ck_underwriting_decisions_insurance_type",
        ),
        CheckConstraint(
            "decision IN ('pending', 'info_requested', 'recommended_approve', 'approved', 'rejected', 'escalated')",
            name="ck_underwriting_decisions_decision",
        ),
        CheckConstraint(
            "risk_rating IN ('standard', 'substandard', 'high_risk', 'declined')",
            name="ck_underwriting_decisions_risk_rating",
        ),
        Index("ix_underwriting_app", "insurance_type", "application_id"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    application_reference: Mapped[str] = mapped_column(String(64), nullable=False)
    insurance_type: Mapped[str] = mapped_column(String(16), nullable=False)
    application_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    customer_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    underwriter_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    decision: Mapped[str] = mapped_column(String(32), nullable=False, default="pending")
    risk_rating: Mapped[str] = mapped_column(String(24), nullable=False, default="standard")
    observations: Mapped[str] = mapped_column(Text, nullable=False, default="")
    recommendation: Mapped[str] = mapped_column(Text, nullable=False, default="")
    conditions_json: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    coverage_amount_paise: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    within_delegated_authority: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )


class StaffCopilotRun(Base):
    __tablename__ = "staff_copilot_runs"
    __table_args__ = (
        CheckConstraint(
            "assistant_domain IN ('claims', 'document', 'motor', 'health', 'life', 'fraud')",
            name="ck_staff_copilot_domain",
        ),
        CheckConstraint(
            "human_approval_status IN ('not_required', 'pending', 'approved', 'rejected')",
            name="ck_staff_copilot_approval_status",
        ),
        Index("ix_staff_copilot_staff_created", "staff_id", "created_at"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    staff_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    assistant_domain: Mapped[str] = mapped_column(String(24), nullable=False)
    model_name: Mapped[str] = mapped_column(String(64), nullable=False)
    comparison_model_name: Mapped[str | None] = mapped_column(String(64), nullable=True)
    user_prompt_redacted: Mapped[str] = mapped_column(Text, nullable=False)
    tools_executed_json: Mapped[list[dict[str, Any]]] = mapped_column(
        JSON, nullable=False, default=list
    )
    response_summary: Mapped[str] = mapped_column(Text, nullable=False)
    comparison_summary: Mapped[str | None] = mapped_column(Text, nullable=True)
    requires_human_approval: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    human_approval_status: Mapped[str] = mapped_column(
        String(24), nullable=False, default="not_required"
    )
    approved_by: Mapped[UUID | None] = mapped_column(Uuid(as_uuid=True), nullable=True)
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    related_entity_type: Mapped[str | None] = mapped_column(String(32), nullable=True)
    related_entity_id: Mapped[UUID | None] = mapped_column(Uuid(as_uuid=True), nullable=True)
    latency_ms: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class StaffAvailability(Base):
    __tablename__ = "staff_availability"
    __table_args__ = (
        CheckConstraint(
            "availability_status IN ('available', 'busy', 'on_leave', 'offline')",
            name="ck_staff_availability_status",
        ),
        CheckConstraint(
            "maximum_active_assignments >= 1 AND maximum_active_assignments <= 200",
            name="ck_staff_availability_max_load",
        ),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    staff_user_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("staff_profiles.id", ondelete="CASCADE"),
        nullable=False,
        unique=True,
    )
    is_available: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    maximum_active_assignments: Mapped[int] = mapped_column(Integer, nullable=False, default=10)
    availability_status: Mapped[str] = mapped_column(
        String(24), nullable=False, default="available"
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )


class StaffAssignment(Base):
    __tablename__ = "staff_assignments"
    __table_args__ = (
        CheckConstraint(
            "insurance_type IN ('motor', 'health', 'life')",
            name="ck_staff_assignments_ins_type",
        ),
        CheckConstraint(
            "assignment_status IN ('unassigned', 'assigned', 'accepted', 'in_progress', 'waiting_for_information', 'completed', 'reassigned', 'cancelled')",
            name="ck_staff_assignments_status",
        ),
        CheckConstraint(
            "assignment_strategy IN ('automatic', 'manual')",
            name="ck_staff_assignments_strategy",
        ),
        CheckConstraint(
            "priority IN ('low', 'medium', 'high', 'urgent')",
            name="ck_staff_assignments_priority",
        ),
        Index(
            "ix_staff_assignments_staff_current",
            "staff_user_id",
            "is_current",
            "assignment_status",
        ),
        Index("ix_staff_assignments_claim_current", "claim_id", "is_current"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    claim_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    claim_reference: Mapped[str] = mapped_column(String(64), nullable=False)
    staff_user_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("staff_profiles.id", ondelete="SET NULL"),
        nullable=True,
    )
    assigned_by: Mapped[UUID | None] = mapped_column(Uuid(as_uuid=True), nullable=True)
    insurance_type: Mapped[str] = mapped_column(String(16), nullable=False, default="motor")
    assignment_status: Mapped[str] = mapped_column(
        String(32), nullable=False, default="unassigned"
    )
    assignment_strategy: Mapped[str] = mapped_column(
        String(24), nullable=False, default="automatic"
    )
    assignment_reason: Mapped[str] = mapped_column(Text, nullable=False, default="")
    priority: Mapped[str] = mapped_column(String(16), nullable=False, default="medium")
    is_current: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    assigned_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    accepted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    reassigned_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )


class StaffAssignmentEvent(Base):
    __tablename__ = "staff_assignment_events"
    __table_args__ = (
        Index("ix_staff_assignment_events_aid", "assignment_id", "created_at"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    assignment_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("staff_assignments.id", ondelete="CASCADE"),
        nullable=False,
    )
    actor_user_id: Mapped[UUID | None] = mapped_column(Uuid(as_uuid=True), nullable=True)
    action: Mapped[str] = mapped_column(String(48), nullable=False)
    previous_staff_user_id: Mapped[UUID | None] = mapped_column(Uuid(as_uuid=True), nullable=True)
    new_staff_user_id: Mapped[UUID | None] = mapped_column(Uuid(as_uuid=True), nullable=True)
    reason: Mapped[str] = mapped_column(Text, nullable=False, default="")
    metadata_json: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
