"""Staff Portal RBAC, Staff Profiles, Invitations, Tasks, Notes, Audit Logs, Fraud, Underwriting, and Copilot tables.

Revision ID: 20261206_0016
Revises: 20261201_0015
Create Date: 2026-12-06
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "20261206_0016"
down_revision: str | None = "20261201_0015"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _is_postgres() -> bool:
    return op.get_bind().dialect.name == "postgresql"


def upgrade() -> None:
    if _is_postgres():
        op.execute("ALTER TABLE user_roles DROP CONSTRAINT IF EXISTS ck_user_roles_role")
        op.execute(
            """
            ALTER TABLE user_roles ADD CONSTRAINT ck_user_roles_role CHECK (
                role IN (
                    'customer',
                    'claims_officer',
                    'underwriter',
                    'document_verifier',
                    'fraud_investigator',
                    'customer_support',
                    'finance_manager',
                    'operations_supervisor',
                    'admin',
                    'super_admin'
                )
            )
            """
        )

    op.create_table(
        "departments",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column("code", sa.String(64), nullable=False, unique=True),
        sa.Column("name", sa.String(120), nullable=False),
        sa.Column("description", sa.Text(), nullable=False, server_default=""),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )

    op.create_table(
        "designations",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column("code", sa.String(64), nullable=False, unique=True),
        sa.Column("title", sa.String(120), nullable=False),
        sa.Column("level", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )

    op.create_table(
        "roles",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column("code", sa.String(64), nullable=False, unique=True),
        sa.Column("name", sa.String(120), nullable=False),
        sa.Column("description", sa.Text(), nullable=False, server_default=""),
        sa.Column("requires_mfa", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("is_system", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )

    op.create_table(
        "permissions",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column("code", sa.String(96), nullable=False, unique=True),
        sa.Column("module", sa.String(64), nullable=False),
        sa.Column("description", sa.Text(), nullable=False, server_default=""),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )

    op.create_table(
        "role_permissions",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column("role_code", sa.String(64), nullable=False),
        sa.Column("permission_code", sa.String(96), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("role_code", "permission_code", name="uq_role_permissions_pair"),
    )
    op.create_index("ix_role_permissions_role_code", "role_permissions", ["role_code"])

    op.create_table(
        "staff_profiles",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column("employee_code", sa.String(32), nullable=False, unique=True),
        sa.Column("full_name", sa.String(150), nullable=False),
        sa.Column("work_email", sa.String(255), nullable=False, unique=True),
        sa.Column("department_id", sa.Uuid(as_uuid=True), sa.ForeignKey("departments.id", ondelete="SET NULL"), nullable=True),
        sa.Column("designation_id", sa.Uuid(as_uuid=True), sa.ForeignKey("designations.id", ondelete="SET NULL"), nullable=True),
        sa.Column("supervisor_id", sa.Uuid(as_uuid=True), sa.ForeignKey("staff_profiles.id", ondelete="SET NULL"), nullable=True),
        sa.Column("insurance_scope", sa.String(16), nullable=False, server_default="all"),
        sa.Column("employment_status", sa.String(24), nullable=False, server_default="active"),
        sa.Column("account_status", sa.String(24), nullable=False, server_default="active"),
        sa.Column("underwriting_authority_limit_paise", sa.BigInteger(), nullable=False, server_default="0"),
        sa.Column("claims_authority_limit_paise", sa.BigInteger(), nullable=False, server_default="0"),
        sa.Column("mfa_required", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("last_login_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("deactivated_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint("insurance_scope IN ('all', 'motor', 'health', 'life')", name="ck_staff_profiles_insurance_scope"),
        sa.CheckConstraint("employment_status IN ('active', 'on_leave', 'suspended', 'terminated')", name="ck_staff_profiles_employment_status"),
        sa.CheckConstraint("account_status IN ('active', 'invited', 'suspended', 'deactivated')", name="ck_staff_profiles_account_status"),
    )
    op.create_index("ix_staff_profiles_department", "staff_profiles", ["department_id"])
    op.create_index("ix_staff_profiles_supervisor", "staff_profiles", ["supervisor_id"])

    op.create_table(
        "staff_invitations",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column("email", sa.String(255), nullable=False),
        sa.Column("full_name", sa.String(150), nullable=False),
        sa.Column("role_code", sa.String(64), nullable=False),
        sa.Column("department_id", sa.Uuid(as_uuid=True), sa.ForeignKey("departments.id", ondelete="SET NULL"), nullable=True),
        sa.Column("designation_id", sa.Uuid(as_uuid=True), sa.ForeignKey("designations.id", ondelete="SET NULL"), nullable=True),
        sa.Column("supervisor_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("insurance_scope", sa.String(16), nullable=False, server_default="all"),
        sa.Column("invite_token_hash", sa.String(128), nullable=False, unique=True),
        sa.Column("status", sa.String(24), nullable=False, server_default="pending"),
        sa.Column("invited_by", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("accepted_user_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("accepted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint("status IN ('pending', 'accepted', 'revoked', 'expired')", name="ck_staff_invitations_status"),
        sa.CheckConstraint("insurance_scope IN ('all', 'motor', 'health', 'life')", name="ck_staff_invitations_scope"),
    )
    op.create_index("ix_staff_invitations_email", "staff_invitations", ["email"])

    op.create_table(
        "staff_tasks",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column("task_reference", sa.String(32), nullable=False, unique=True),
        sa.Column("assigned_to_id", sa.Uuid(as_uuid=True), sa.ForeignKey("staff_profiles.id", ondelete="SET NULL"), nullable=True),
        sa.Column("supervisor_id", sa.Uuid(as_uuid=True), sa.ForeignKey("staff_profiles.id", ondelete="SET NULL"), nullable=True),
        sa.Column("department_id", sa.Uuid(as_uuid=True), sa.ForeignKey("departments.id", ondelete="SET NULL"), nullable=True),
        sa.Column("insurance_type", sa.String(16), nullable=False, server_default="general"),
        sa.Column("task_category", sa.String(48), nullable=False, server_default="general"),
        sa.Column("related_entity_type", sa.String(32), nullable=False, server_default="general"),
        sa.Column("related_entity_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("related_reference", sa.String(64), nullable=False, server_default=""),
        sa.Column("priority", sa.String(16), nullable=False, server_default="medium"),
        sa.Column("title", sa.String(180), nullable=False),
        sa.Column("description", sa.Text(), nullable=False, server_default=""),
        sa.Column("status", sa.String(32), nullable=False, server_default="new"),
        sa.Column("assigned_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("due_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_by", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint("insurance_type IN ('motor', 'health', 'life', 'general')", name="ck_staff_tasks_insurance_type"),
        sa.CheckConstraint("priority IN ('low', 'medium', 'high', 'urgent')", name="ck_staff_tasks_priority"),
        sa.CheckConstraint(
            "status IN ('new', 'assigned', 'in_progress', 'waiting_for_documents', 'escalated', 'completed', 'cancelled')",
            name="ck_staff_tasks_status",
        ),
    )
    op.create_index("ix_staff_tasks_assigned_status", "staff_tasks", ["assigned_to_id", "status"])
    op.create_index("ix_staff_tasks_due_at", "staff_tasks", ["due_at"])

    op.create_table(
        "staff_task_events",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column("task_id", sa.Uuid(as_uuid=True), sa.ForeignKey("staff_tasks.id", ondelete="CASCADE"), nullable=False),
        sa.Column("actor_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("event_type", sa.String(48), nullable=False),
        sa.Column("from_status", sa.String(32), nullable=True),
        sa.Column("to_status", sa.String(32), nullable=True),
        sa.Column("note", sa.Text(), nullable=False, server_default=""),
        sa.Column("metadata_json", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_staff_task_events_task_id", "staff_task_events", ["task_id", "created_at"])

    op.create_table(
        "staff_internal_notes",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column("entity_type", sa.String(32), nullable=False),
        sa.Column("entity_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("author_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("visibility", sa.String(24), nullable=False, server_default="staff_only"),
        sa.Column("note_text", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint("visibility IN ('staff_only', 'supervisor_only', 'fraud_restricted')", name="ck_staff_internal_notes_visibility"),
    )
    op.create_index("ix_staff_internal_notes_entity", "staff_internal_notes", ["entity_type", "entity_id", "created_at"])

    op.create_table(
        "staff_notifications",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column("staff_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("category", sa.String(48), nullable=False, server_default="general"),
        sa.Column("title", sa.String(160), nullable=False),
        sa.Column("body", sa.Text(), nullable=False),
        sa.Column("severity", sa.String(16), nullable=False, server_default="info"),
        sa.Column("related_entity_type", sa.String(32), nullable=True),
        sa.Column("related_entity_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("is_read", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("read_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint("severity IN ('info', 'warning', 'urgent')", name="ck_staff_notifications_severity"),
    )
    op.create_index("ix_staff_notifications_staff_read", "staff_notifications", ["staff_id", "is_read", "created_at"])

    op.create_table(
        "staff_audit_logs",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column("actor_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("actor_role", sa.String(64), nullable=False),
        sa.Column("action", sa.String(96), nullable=False),
        sa.Column("resource_type", sa.String(48), nullable=False),
        sa.Column("resource_id", sa.String(64), nullable=False),
        sa.Column("outcome", sa.String(24), nullable=False, server_default="success"),
        sa.Column("ip_hash", sa.String(128), nullable=True),
        sa.Column("user_agent", sa.String(255), nullable=True),
        sa.Column("details_json", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_staff_audit_logs_actor", "staff_audit_logs", ["actor_id", "created_at"])
    op.create_index("ix_staff_audit_logs_resource", "staff_audit_logs", ["resource_type", "resource_id"])

    op.create_table(
        "fraud_cases",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column("case_reference", sa.String(32), nullable=False, unique=True),
        sa.Column("claim_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("insurance_type", sa.String(16), nullable=False, server_default="motor"),
        sa.Column("claim_reference", sa.String(64), nullable=False),
        sa.Column("risk_score", sa.Float(), nullable=False),
        sa.Column("risk_category", sa.String(24), nullable=False),
        sa.Column("model_version", sa.String(64), nullable=False, server_default="iforest-rules-v1"),
        sa.Column("scoring_method", sa.String(64), nullable=False),
        sa.Column("indicators_json", sa.JSON(), nullable=False),
        sa.Column("explanation_summary", sa.Text(), nullable=False, server_default=""),
        sa.Column("status", sa.String(36), nullable=False, server_default="new_alert"),
        sa.Column("assigned_investigator_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("escalated_to_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("outcome_summary", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint("insurance_type IN ('motor', 'health', 'life')", name="ck_fraud_cases_insurance_type"),
        sa.CheckConstraint(
            "status IN ('new_alert', 'under_investigation', 'additional_evidence_required', 'escalated', 'closed', 'no_concern_identified')",
            name="ck_fraud_cases_status",
        ),
    )
    op.create_index("ix_fraud_cases_status", "fraud_cases", ["status", "created_at"])

    op.create_table(
        "underwriting_decisions",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column("application_reference", sa.String(64), nullable=False),
        sa.Column("insurance_type", sa.String(16), nullable=False),
        sa.Column("application_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("customer_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("underwriter_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("decision", sa.String(32), nullable=False, server_default="pending"),
        sa.Column("risk_rating", sa.String(24), nullable=False, server_default="standard"),
        sa.Column("observations", sa.Text(), nullable=False, server_default=""),
        sa.Column("recommendation", sa.Text(), nullable=False, server_default=""),
        sa.Column("conditions_json", sa.JSON(), nullable=False),
        sa.Column("coverage_amount_paise", sa.BigInteger(), nullable=False, server_default="0"),
        sa.Column("within_delegated_authority", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint("insurance_type IN ('motor', 'health', 'life')", name="ck_underwriting_decisions_insurance_type"),
        sa.CheckConstraint(
            "decision IN ('pending', 'info_requested', 'recommended_approve', 'approved', 'rejected', 'escalated')",
            name="ck_underwriting_decisions_decision",
        ),
        sa.CheckConstraint("risk_rating IN ('standard', 'substandard', 'high_risk', 'declined')", name="ck_underwriting_decisions_risk_rating"),
    )
    op.create_index("ix_underwriting_app", "underwriting_decisions", ["insurance_type", "application_id"])

    op.create_table(
        "staff_copilot_runs",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column("staff_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("assistant_domain", sa.String(24), nullable=False),
        sa.Column("model_name", sa.String(64), nullable=False),
        sa.Column("comparison_model_name", sa.String(64), nullable=True),
        sa.Column("user_prompt_redacted", sa.Text(), nullable=False),
        sa.Column("tools_executed_json", sa.JSON(), nullable=False),
        sa.Column("response_summary", sa.Text(), nullable=False),
        sa.Column("comparison_summary", sa.Text(), nullable=True),
        sa.Column("requires_human_approval", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("human_approval_status", sa.String(24), nullable=False, server_default="not_required"),
        sa.Column("approved_by", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("approved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("related_entity_type", sa.String(32), nullable=True),
        sa.Column("related_entity_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("latency_ms", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint("assistant_domain IN ('claims', 'document', 'motor', 'health', 'life', 'fraud')", name="ck_staff_copilot_domain"),
        sa.CheckConstraint("human_approval_status IN ('not_required', 'pending', 'approved', 'rejected')", name="ck_staff_copilot_approval_status"),
    )
    op.create_index("ix_staff_copilot_staff_created", "staff_copilot_runs", ["staff_id", "created_at"])


def downgrade() -> None:
    op.drop_index("ix_staff_copilot_staff_created", table_name="staff_copilot_runs")
    op.drop_table("staff_copilot_runs")
    op.drop_index("ix_underwriting_app", table_name="underwriting_decisions")
    op.drop_table("underwriting_decisions")
    op.drop_index("ix_fraud_cases_status", table_name="fraud_cases")
    op.drop_table("fraud_cases")
    op.drop_index("ix_staff_audit_logs_resource", table_name="staff_audit_logs")
    op.drop_index("ix_staff_audit_logs_actor", table_name="staff_audit_logs")
    op.drop_table("staff_audit_logs")
    op.drop_index("ix_staff_notifications_staff_read", table_name="staff_notifications")
    op.drop_table("staff_notifications")
    op.drop_index("ix_staff_internal_notes_entity", table_name="staff_internal_notes")
    op.drop_table("staff_internal_notes")
    op.drop_index("ix_staff_task_events_task_id", table_name="staff_task_events")
    op.drop_table("staff_task_events")
    op.drop_index("ix_staff_tasks_due_at", table_name="staff_tasks")
    op.drop_index("ix_staff_tasks_assigned_status", table_name="staff_tasks")
    op.drop_table("staff_tasks")
    op.drop_index("ix_staff_invitations_email", table_name="staff_invitations")
    op.drop_table("staff_invitations")
    op.drop_index("ix_staff_profiles_supervisor", table_name="staff_profiles")
    op.drop_index("ix_staff_profiles_department", table_name="staff_profiles")
    op.drop_table("staff_profiles")
    op.drop_index("ix_role_permissions_role_code", table_name="role_permissions")
    op.drop_table("role_permissions")
    op.drop_table("permissions")
    op.drop_table("roles")
    op.drop_table("designations")
    op.drop_table("departments")

    if _is_postgres():
        op.execute("ALTER TABLE user_roles DROP CONSTRAINT IF EXISTS ck_user_roles_role")
        op.execute(
            "ALTER TABLE user_roles ADD CONSTRAINT ck_user_roles_role CHECK (role IN ('customer', 'claims_officer', 'fraud_investigator', 'finance_manager', 'admin'))"
        )
