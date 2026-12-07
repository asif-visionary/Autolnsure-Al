"""Add Super Admin security incidents, maintenance windows, and platform alerts.

Revision ID: 20261207_0026
Revises: 20261207_0025
Create Date: 2026-12-07 02:00:00.000000
"""

from __future__ import annotations

import sqlalchemy as sa

from alembic import op

revision = "20261207_0026"
down_revision = "20261207_0025"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "super_admin_security_incidents",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("incident_reference", sa.String(length=48), nullable=False, unique=True),
        sa.Column("category", sa.String(length=64), nullable=False),
        sa.Column("severity", sa.String(length=20), nullable=False, server_default="MEDIUM"),
        sa.Column("status", sa.String(length=24), nullable=False, server_default="DETECTED"),
        sa.Column("affected_service", sa.String(length=64), nullable=False, server_default="platform"),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column("description", sa.Text(), nullable=False, server_default=""),
        sa.Column("assigned_investigator_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("resolution_summary", sa.Text(), nullable=True),
        sa.Column("detected_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("resolved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_sa_sec_inc_status_sev", "super_admin_security_incidents", ["status", "severity"])

    op.create_table(
        "super_admin_maintenance_windows",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("window_reference", sa.String(length=48), nullable=False, unique=True),
        sa.Column("title", sa.String(length=160), nullable=False),
        sa.Column("description", sa.Text(), nullable=False, server_default=""),
        sa.Column("affected_services_json", sa.JSON(), nullable=False, server_default="[]"),
        sa.Column("status", sa.String(length=24), nullable=False, server_default="SCHEDULED"),
        sa.Column("maintenance_mode_enabled", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("scheduled_start", sa.DateTime(timezone=True), nullable=False),
        sa.Column("scheduled_end", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_by_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("updated_by_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_sa_maint_status_start", "super_admin_maintenance_windows", ["status", "scheduled_start"])

    op.create_table(
        "super_admin_platform_alerts",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("alert_reference", sa.String(length=48), nullable=False, unique=True),
        sa.Column("idempotency_key", sa.String(length=128), nullable=False, unique=True),
        sa.Column("category", sa.String(length=64), nullable=False),
        sa.Column("severity", sa.String(length=20), nullable=False, server_default="MEDIUM"),
        sa.Column("service_name", sa.String(length=64), nullable=False),
        sa.Column("message", sa.Text(), nullable=False),
        sa.Column("status", sa.String(length=24), nullable=False, server_default="OPEN"),
        sa.Column("assigned_to_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("resolution_notes", sa.Text(), nullable=True),
        sa.Column("detected_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("resolved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_sa_alert_status_sev", "super_admin_platform_alerts", ["status", "severity"])


def downgrade() -> None:
    op.drop_index("ix_sa_alert_status_sev", table_name="super_admin_platform_alerts")
    op.drop_table("super_admin_platform_alerts")
    op.drop_index("ix_sa_maint_status_start", table_name="super_admin_maintenance_windows")
    op.drop_table("super_admin_maintenance_windows")
    op.drop_index("ix_sa_sec_inc_status_sev", table_name="super_admin_security_incidents")
    op.drop_table("super_admin_security_incidents")
