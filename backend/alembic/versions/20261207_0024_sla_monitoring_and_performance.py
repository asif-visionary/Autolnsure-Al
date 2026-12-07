"""Add SLA policies, SLA measurements, clock events, and operational bottlenecks.

Revision ID: 20261207_0024
Revises: 20261206_0023
Create Date: 2026-12-07 00:00:00.000000
"""

from __future__ import annotations

import sqlalchemy as sa

from alembic import op

revision = "20261207_0024"
down_revision = "20261206_0023"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "sla_policies",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("policy_code", sa.String(length=64), nullable=False, unique=True),
        sa.Column("name", sa.String(length=160), nullable=False),
        sa.Column("sla_category", sa.String(length=64), nullable=False),
        sa.Column("insurance_type", sa.String(length=16), nullable=False, server_default="all"),
        sa.Column("workflow_stage", sa.String(length=64), nullable=False),
        sa.Column("target_minutes", sa.Integer(), nullable=False),
        sa.Column("warning_threshold_minutes", sa.Integer(), nullable=False),
        sa.Column("clock_type", sa.String(length=24), nullable=False, server_default="calendar"),
        sa.Column("start_event", sa.String(length=64), nullable=False),
        sa.Column("stop_event", sa.String(length=64), nullable=False),
        sa.Column("pause_conditions_json", sa.JSON(), nullable=False, server_default="[]"),
        sa.Column("policy_version", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column(
            "effective_from",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.Column("created_by_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.CheckConstraint(
            "insurance_type IN ('all', 'motor', 'health', 'life')",
            name="ck_sla_policies_insurance_type",
        ),
        sa.CheckConstraint(
            "clock_type IN ('calendar', 'business_hours')",
            name="ck_sla_policies_clock_type",
        ),
        sa.CheckConstraint("target_minutes > 0", name="ck_sla_policies_target_positive"),
        sa.CheckConstraint(
            "warning_threshold_minutes > 0 AND warning_threshold_minutes <= target_minutes",
            name="ck_sla_policies_warning_bounds",
        ),
    )
    op.create_index(
        "ix_sla_policies_stage_active",
        "sla_policies",
        ["workflow_stage", "insurance_type", "is_active"],
    )

    op.create_table(
        "sla_measurements",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "policy_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("sla_policies.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("policy_version", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("target_minutes_snapshot", sa.Integer(), nullable=False),
        sa.Column("warning_threshold_minutes_snapshot", sa.Integer(), nullable=False),
        sa.Column("claim_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("claim_reference", sa.String(length=64), nullable=False),
        sa.Column("insurance_type", sa.String(length=16), nullable=False),
        sa.Column("sla_category", sa.String(length=64), nullable=False),
        sa.Column("clock_status", sa.String(length=24), nullable=False, server_default="NOT_STARTED"),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("paused_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("accumulated_pause_seconds", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("stopped_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("due_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("elapsed_seconds", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("is_breached", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("breached_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "department_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("departments.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("assigned_staff_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("attempt_number", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("idempotency_key", sa.String(length=160), nullable=False, unique=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.CheckConstraint(
            "insurance_type IN ('motor', 'health', 'life')",
            name="ck_sla_measurements_insurance_type",
        ),
        sa.CheckConstraint(
            "clock_status IN ('NOT_STARTED', 'RUNNING', 'PAUSED', 'STOPPED', 'BREACHED', 'COMPLETED', 'CANCELLED', 'REOPENED')",
            name="ck_sla_measurements_clock_status",
        ),
    )
    op.create_index("ix_sla_measurements_claim", "sla_measurements", ["claim_id", "sla_category"])
    op.create_index(
        "ix_sla_measurements_status_due",
        "sla_measurements",
        ["clock_status", "is_breached", "due_at"],
    )
    op.create_index(
        "ix_sla_measurements_dept_staff",
        "sla_measurements",
        ["department_id", "assigned_staff_id"],
    )

    op.create_table(
        "sla_clock_events",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "measurement_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("sla_measurements.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("event_type", sa.String(length=24), nullable=False),
        sa.Column("reason", sa.Text(), nullable=False, server_default=""),
        sa.Column("actor_user_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("metadata_json", sa.JSON(), nullable=False, server_default="{}"),
        sa.Column(
            "occurred_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.CheckConstraint(
            "event_type IN ('STARTED', 'PAUSED', 'RESUMED', 'STOPPED', 'BREACHED', 'REOPENED', 'CANCELLED')",
            name="ck_sla_clock_events_type",
        ),
    )
    op.create_index(
        "ix_sla_clock_events_measurement",
        "sla_clock_events",
        ["measurement_id", "occurred_at"],
    )

    op.create_table(
        "operational_bottlenecks",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("bottleneck_reference", sa.String(length=48), nullable=False, unique=True),
        sa.Column("idempotency_key", sa.String(length=160), nullable=False, unique=True),
        sa.Column("workflow_stage", sa.String(length=64), nullable=False),
        sa.Column(
            "department_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("departments.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("insurance_type", sa.String(length=16), nullable=False, server_default="all"),
        sa.Column("affected_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("median_wait_seconds", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("p90_wait_seconds", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("breach_rate_pct", sa.Float(), nullable=False, server_default="0.0"),
        sa.Column("rule_version", sa.String(length=32), nullable=False, server_default="bottleneck-v1"),
        sa.Column("recommendation", sa.Text(), nullable=False, server_default=""),
        sa.Column("status", sa.String(length=24), nullable=False, server_default="ACTIVE"),
        sa.Column(
            "detected_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.Column("resolved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.CheckConstraint(
            "insurance_type IN ('all', 'motor', 'health', 'life')",
            name="ck_operational_bottlenecks_insurance_type",
        ),
        sa.CheckConstraint(
            "status IN ('ACTIVE', 'RESOLVED')",
            name="ck_operational_bottlenecks_status",
        ),
    )
    op.create_index(
        "ix_operational_bottlenecks_status_stage",
        "operational_bottlenecks",
        ["status", "workflow_stage"],
    )


def downgrade() -> None:
    op.drop_index("ix_operational_bottlenecks_status_stage", table_name="operational_bottlenecks")
    op.drop_table("operational_bottlenecks")
    op.drop_index("ix_sla_clock_events_measurement", table_name="sla_clock_events")
    op.drop_table("sla_clock_events")
    op.drop_index("ix_sla_measurements_dept_staff", table_name="sla_measurements")
    op.drop_index("ix_sla_measurements_status_due", table_name="sla_measurements")
    op.drop_index("ix_sla_measurements_claim", table_name="sla_measurements")
    op.drop_table("sla_measurements")
    op.drop_index("ix_sla_policies_stage_active", table_name="sla_policies")
    op.drop_table("sla_policies")
