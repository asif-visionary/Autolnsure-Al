"""Add system notification templates and notification audit logs.

Revision ID: 20261207_0027
Revises: 20261207_0026
Create Date: 2026-12-07 02:30:00.000000
"""

from __future__ import annotations

import sqlalchemy as sa

from alembic import op

revision = "20261207_0027"
down_revision = "20261207_0026"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "system_notification_templates",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("template_code", sa.String(length=80), nullable=False, unique=True),
        sa.Column("event_type", sa.String(length=64), nullable=False),
        sa.Column("channel", sa.String(length=24), nullable=False, server_default="in_app"),
        sa.Column("language", sa.String(length=12), nullable=False, server_default="en"),
        sa.Column("subject", sa.String(length=180), nullable=False),
        sa.Column("body", sa.Text(), nullable=False),
        sa.Column("supported_variables_json", sa.JSON(), nullable=False, server_default="[]"),
        sa.Column("version", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("updated_by_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint(
            "channel IN ('in_app', 'email', 'sms', 'whatsapp')",
            name="ck_sys_notif_tpl_channel",
        ),
    )
    op.create_index(
        "ix_sys_notif_tpl_event_lang",
        "system_notification_templates",
        ["event_type", "channel", "language", "is_active"],
    )

    op.create_table(
        "system_notification_audit_logs",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("entity_type", sa.String(length=48), nullable=False),
        sa.Column("entity_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("actor_user_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("actor_role", sa.String(length=64), nullable=False, server_default="system"),
        sa.Column("action", sa.String(length=64), nullable=False),
        sa.Column("details_json", sa.JSON(), nullable=False, server_default="{}"),
        sa.Column("occurred_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index(
        "ix_sys_notif_audit_entity",
        "system_notification_audit_logs",
        ["entity_type", "entity_id", "occurred_at"],
    )


def downgrade() -> None:
    op.drop_index("ix_sys_notif_audit_entity", table_name="system_notification_audit_logs")
    op.drop_table("system_notification_audit_logs")
    op.drop_index("ix_sys_notif_tpl_event_lang", table_name="system_notification_templates")
    op.drop_table("system_notification_templates")
