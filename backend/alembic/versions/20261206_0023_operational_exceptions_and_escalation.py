"""Operational Exceptions Management, Rules, Assignments, Escalations & Audit Events."""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "20261206_0023"
down_revision: str | Sequence[str] | None = "20261206_0022"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "operational_exception_rules",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column("rule_code", sa.String(64), nullable=False, unique=True),
        sa.Column("name", sa.String(160), nullable=False),
        sa.Column("exception_category", sa.String(32), nullable=False),
        sa.Column("insurance_type", sa.String(16), nullable=False, server_default="all"),
        sa.Column("severity", sa.String(20), nullable=False, server_default="medium"),
        sa.Column("threshold_minutes", sa.Integer(), nullable=False, server_default="60"),
        sa.Column("escalation_delay_minutes", sa.Integer(), nullable=False, server_default="120"),
        sa.Column("is_enabled", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("rule_version", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("description", sa.Text(), nullable=False, server_default=""),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )

    op.create_table(
        "operational_exceptions",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column("exception_reference", sa.String(48), nullable=False, unique=True),
        sa.Column("idempotency_key", sa.String(128), nullable=False, unique=True),
        sa.Column("claim_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("claim_reference", sa.String(64), nullable=True),
        sa.Column("insurance_type", sa.String(16), nullable=False, server_default="motor"),
        sa.Column("exception_category", sa.String(32), nullable=False),
        sa.Column("exception_code", sa.String(64), nullable=False),
        sa.Column("title", sa.String(200), nullable=False),
        sa.Column("description", sa.Text(), nullable=False, server_default=""),
        sa.Column("severity", sa.String(20), nullable=False, server_default="medium"),
        sa.Column("exception_status", sa.String(32), nullable=False, server_default="OPEN"),
        sa.Column(
            "assigned_staff_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("staff_profiles.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "assigned_department_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("departments.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("due_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("detected_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("acknowledged_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("escalated_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("resolved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("closed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("current_escalation_level", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("source_event_id", sa.String(64), nullable=True),
        sa.Column("source_record_id", sa.String(64), nullable=True),
        sa.Column("detection_rule_version", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("visibility_scope", sa.String(32), nullable=False, server_default="admin_staff"),
        sa.Column("resolution_summary", sa.Text(), nullable=True),
        sa.Column("version", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_op_exc_status_sev", "operational_exceptions", ["exception_status", "severity"])
    op.create_index("ix_op_exc_claim", "operational_exceptions", ["claim_id"])
    op.create_index("ix_op_exc_assignee", "operational_exceptions", ["assigned_staff_id"])

    op.create_table(
        "operational_exception_assignments",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column(
            "exception_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("operational_exceptions.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "previous_staff_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("staff_profiles.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "staff_user_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("staff_profiles.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column(
            "department_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("departments.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "assigned_by_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("staff_profiles.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("assignment_type", sa.String(24), nullable=False, server_default="assign"),
        sa.Column("reason", sa.Text(), nullable=False, server_default=""),
        sa.Column("is_current", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("assigned_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )

    op.create_table(
        "operational_exception_escalations",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column(
            "exception_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("operational_exceptions.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("escalation_level", sa.Integer(), nullable=False, server_default="1"),
        sa.Column(
            "escalated_by_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("staff_profiles.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column(
            "target_staff_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("staff_profiles.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("target_role", sa.String(64), nullable=False),
        sa.Column("reason", sa.Text(), nullable=False),
        sa.Column("status", sa.String(24), nullable=False, server_default="PENDING"),
        sa.Column("acknowledged_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("resolved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )

    op.create_table(
        "operational_exception_events",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column(
            "exception_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("operational_exceptions.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("claim_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("actor_user_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("actor_role", sa.String(64), nullable=False, server_default="system"),
        sa.Column("action", sa.String(64), nullable=False),
        sa.Column("previous_state", sa.String(32), nullable=True),
        sa.Column("new_state", sa.String(32), nullable=True),
        sa.Column("reason", sa.Text(), nullable=False, server_default=""),
        sa.Column("source", sa.String(32), nullable=False, server_default="platform"),
        sa.Column("correlation_id", sa.String(64), nullable=False),
        sa.Column("details_json", sa.JSON(), nullable=False, server_default="{}"),
        sa.Column("occurred_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )


def downgrade() -> None:
    op.drop_table("operational_exception_events")
    op.drop_table("operational_exception_escalations")
    op.drop_table("operational_exception_assignments")
    op.drop_index("ix_op_exc_assignee", table_name="operational_exceptions")
    op.drop_index("ix_op_exc_claim", table_name="operational_exceptions")
    op.drop_index("ix_op_exc_status_sev", table_name="operational_exceptions")
    op.drop_table("operational_exceptions")
    op.drop_table("operational_exception_rules")
