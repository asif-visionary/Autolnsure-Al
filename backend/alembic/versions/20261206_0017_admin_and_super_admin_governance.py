"""Admin & Super Admin Governance, Product Versioning, Feature Flags, and AI Agent Config tables.

Revision ID: 20261206_0017
Revises: 20261206_0016
Create Date: 2026-12-06
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "20261206_0017"
down_revision: str | None = "20261206_0016"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "admin_announcements",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column("title", sa.String(180), nullable=False),
        sa.Column("body", sa.Text(), nullable=False),
        sa.Column("audience", sa.String(24), nullable=False, server_default="all_staff"),
        sa.Column("severity", sa.String(24), nullable=False, server_default="info"),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("created_by", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint("audience IN ('all_staff', 'admins', 'customers', 'all_users')", name="ck_admin_announcements_audience"),
        sa.CheckConstraint("severity IN ('info', 'warning', 'critical', 'maintenance')", name="ck_admin_announcements_severity"),
    )

    op.create_table(
        "approval_requests",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column("request_type", sa.String(32), nullable=False),
        sa.Column("resource_type", sa.String(48), nullable=False),
        sa.Column("resource_id", sa.String(64), nullable=False),
        sa.Column("summary", sa.String(255), nullable=False),
        sa.Column("payload_json", sa.JSON(), nullable=False),
        sa.Column("status", sa.String(24), nullable=False, server_default="pending"),
        sa.Column("requested_by", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("reviewed_by", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("review_note", sa.Text(), nullable=True),
        sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint("request_type IN ('product_publish', 'pricing_change', 'privileged_role', 'config_change', 'refund_override')", name="ck_approval_requests_type"),
        sa.CheckConstraint("status IN ('pending', 'approved', 'rejected', 'cancelled')", name="ck_approval_requests_status"),
    )
    op.create_index("ix_approval_requests_status", "approval_requests", ["status", "created_at"])

    op.create_table(
        "configuration_versions",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column("config_key", sa.String(96), nullable=False),
        sa.Column("category", sa.String(48), nullable=False, server_default="general"),
        sa.Column("version", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("value_json", sa.JSON(), nullable=False),
        sa.Column("description", sa.Text(), nullable=False, server_default=""),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("requires_super_admin", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("updated_by", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("config_key", "version", name="uq_config_key_version"),
    )
    op.create_index("ix_config_versions_key", "configuration_versions", ["config_key", "created_at"])

    op.create_table(
        "feature_flags",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column("flag_key", sa.String(96), nullable=False, unique=True),
        sa.Column("name", sa.String(120), nullable=False),
        sa.Column("description", sa.Text(), nullable=False, server_default=""),
        sa.Column("enabled", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("environment", sa.String(24), nullable=False, server_default="all"),
        sa.Column("updated_by", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )

    op.create_table(
        "motor_insurance_products",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column("code", sa.String(64), nullable=False, unique=True),
        sa.Column("name", sa.String(160), nullable=False),
        sa.Column("insurer_name", sa.String(120), nullable=False),
        sa.Column("vehicle_category", sa.String(32), nullable=False, server_default="private_car"),
        sa.Column("policy_type", sa.String(32), nullable=False, server_default="comprehensive"),
        sa.Column("base_premium_paise", sa.BigInteger(), nullable=False, server_default="500000"),
        sa.Column("coverage_summary", sa.Text(), nullable=False, server_default=""),
        sa.Column("exclusions_json", sa.JSON(), nullable=False),
        sa.Column("document_version", sa.String(32), nullable=False, server_default="v1.0"),
        sa.Column("source_reference", sa.String(200), nullable=False, server_default="IRDAI"),
        sa.Column("effective_date", sa.String(32), nullable=False, server_default="2026-12-01"),
        sa.Column("last_verified_date", sa.String(32), nullable=False, server_default="2026-12-01"),
        sa.Column("status", sa.String(24), nullable=False, server_default="draft"),
        sa.Column("approved_by", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint("vehicle_category IN ('two_wheeler', 'private_car', 'commercial_ltv', 'commercial_htv')", name="ck_motor_products_vehicle_cat"),
        sa.CheckConstraint("status IN ('draft', 'pending_approval', 'published', 'archived')", name="ck_motor_products_status"),
    )

    op.create_table(
        "product_versions",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column("insurance_type", sa.String(16), nullable=False),
        sa.Column("product_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("version_number", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("document_version", sa.String(32), nullable=False, server_default="v1.0"),
        sa.Column("source_reference", sa.String(200), nullable=False, server_default="IRDAI"),
        sa.Column("snapshot_json", sa.JSON(), nullable=False),
        sa.Column("status", sa.String(24), nullable=False, server_default="published"),
        sa.Column("created_by", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("approved_by", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint("insurance_type IN ('motor', 'health', 'life')", name="ck_product_versions_insurance_type"),
    )
    op.create_index("ix_product_versions_product", "product_versions", ["insurance_type", "product_id", "version_number"])

    op.create_table(
        "ai_agent_configs",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column("agent_code", sa.String(64), nullable=False, unique=True),
        sa.Column("name", sa.String(120), nullable=False),
        sa.Column("domain", sa.String(32), nullable=False),
        sa.Column("model_name", sa.String(64), nullable=False, server_default="qwen3.5:4b"),
        sa.Column("prompt_version", sa.String(32), nullable=False, server_default="v1.0"),
        sa.Column("allowed_tools_json", sa.JSON(), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("requires_human_approval", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("updated_by", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )


def downgrade() -> None:
    op.drop_table("ai_agent_configs")
    op.drop_index("ix_product_versions_product", table_name="product_versions")
    op.drop_table("product_versions")
    op.drop_table("motor_insurance_products")
    op.drop_table("feature_flags")
    op.drop_index("ix_config_versions_key", table_name="configuration_versions")
    op.drop_table("configuration_versions")
    op.drop_index("ix_approval_requests_status", table_name="approval_requests")
    op.drop_table("approval_requests")
    op.drop_table("admin_announcements")
