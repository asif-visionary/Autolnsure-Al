"""SQLAlchemy 2.x ORM models for Admin & Super Admin Governance, Product Versioning, AI Agent Configs, Announcements, and Feature Flags."""

from datetime import datetime
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import (
    JSON,
    BigInteger,
    Boolean,
    CheckConstraint,
    DateTime,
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


class AdminAnnouncement(Base):
    __tablename__ = "admin_announcements"
    __table_args__ = (
        CheckConstraint(
            "audience IN ('all_staff', 'admins', 'customers', 'all_users')",
            name="ck_admin_announcements_audience",
        ),
        CheckConstraint(
            "severity IN ('info', 'warning', 'critical', 'maintenance')",
            name="ck_admin_announcements_severity",
        ),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    title: Mapped[str] = mapped_column(String(180), nullable=False)
    body: Mapped[str] = mapped_column(Text, nullable=False)
    audience: Mapped[str] = mapped_column(String(24), nullable=False, default="all_staff")
    severity: Mapped[str] = mapped_column(String(24), nullable=False, default="info")
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_by: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class ApprovalRequest(Base):
    __tablename__ = "approval_requests"
    __table_args__ = (
        CheckConstraint(
            "request_type IN ('product_publish', 'pricing_change', 'privileged_role', 'config_change', 'refund_override')",
            name="ck_approval_requests_type",
        ),
        CheckConstraint(
            "status IN ('pending', 'approved', 'rejected', 'cancelled')",
            name="ck_approval_requests_status",
        ),
        Index("ix_approval_requests_status", "status", "created_at"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    request_type: Mapped[str] = mapped_column(String(32), nullable=False)
    resource_type: Mapped[str] = mapped_column(String(48), nullable=False)
    resource_id: Mapped[str] = mapped_column(String(64), nullable=False)
    summary: Mapped[str] = mapped_column(String(255), nullable=False)
    payload_json: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="pending")
    requested_by: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    reviewed_by: Mapped[UUID | None] = mapped_column(Uuid(as_uuid=True), nullable=True)
    review_note: Mapped[str | None] = mapped_column(Text, nullable=True)
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class ConfigurationVersion(Base):
    __tablename__ = "configuration_versions"
    __table_args__ = (
        UniqueConstraint("config_key", "version", name="uq_config_key_version"),
        Index("ix_config_versions_key", "config_key", "created_at"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    config_key: Mapped[str] = mapped_column(String(96), nullable=False)
    category: Mapped[str] = mapped_column(String(48), nullable=False, default="general")
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    value_json: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    description: Mapped[str] = mapped_column(Text, nullable=False, default="")
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    requires_super_admin: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    updated_by: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class FeatureFlag(Base):
    __tablename__ = "feature_flags"

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    flag_key: Mapped[str] = mapped_column(String(96), unique=True, nullable=False)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False, default="")
    enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    environment: Mapped[str] = mapped_column(String(24), nullable=False, default="all")
    updated_by: Mapped[UUID | None] = mapped_column(Uuid(as_uuid=True), nullable=True)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )


class MotorInsuranceProduct(Base):
    __tablename__ = "motor_insurance_products"
    __table_args__ = (
        CheckConstraint(
            "vehicle_category IN ('two_wheeler', 'private_car', 'commercial_ltv', 'commercial_htv')",
            name="ck_motor_products_vehicle_cat",
        ),
        CheckConstraint(
            "status IN ('draft', 'pending_approval', 'published', 'archived')",
            name="ck_motor_products_status",
        ),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    code: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    insurer_name: Mapped[str] = mapped_column(String(120), nullable=False)
    vehicle_category: Mapped[str] = mapped_column(String(32), nullable=False, default="private_car")
    policy_type: Mapped[str] = mapped_column(String(32), nullable=False, default="comprehensive")
    base_premium_paise: Mapped[int] = mapped_column(BigInteger, nullable=False, default=500_000)
    coverage_summary: Mapped[str] = mapped_column(Text, nullable=False, default="")
    exclusions_json: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    document_version: Mapped[str] = mapped_column(String(32), nullable=False, default="v1.0")
    source_reference: Mapped[str] = mapped_column(String(200), nullable=False, default="IRDAI")
    effective_date: Mapped[str] = mapped_column(String(32), nullable=False, default="2026-12-01")
    last_verified_date: Mapped[str] = mapped_column(String(32), nullable=False, default="2026-12-01")
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="draft")
    approved_by: Mapped[UUID | None] = mapped_column(Uuid(as_uuid=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )


class ProductVersion(Base):
    __tablename__ = "product_versions"
    __table_args__ = (
        CheckConstraint(
            "insurance_type IN ('motor', 'health', 'life')",
            name="ck_product_versions_insurance_type",
        ),
        Index("ix_product_versions_product", "insurance_type", "product_id", "version_number"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    insurance_type: Mapped[str] = mapped_column(String(16), nullable=False)
    product_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    version_number: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    document_version: Mapped[str] = mapped_column(String(32), nullable=False, default="v1.0")
    source_reference: Mapped[str] = mapped_column(String(200), nullable=False, default="IRDAI")
    snapshot_json: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="published")
    created_by: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    approved_by: Mapped[UUID | None] = mapped_column(Uuid(as_uuid=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class AIAgentConfig(Base):
    __tablename__ = "ai_agent_configs"

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    agent_code: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    domain: Mapped[str] = mapped_column(String(32), nullable=False)
    model_name: Mapped[str] = mapped_column(String(64), nullable=False, default="qwen3.5:4b")
    prompt_version: Mapped[str] = mapped_column(String(32), nullable=False, default="v1.0")
    allowed_tools_json: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    requires_human_approval: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    updated_by: Mapped[UUID | None] = mapped_column(Uuid(as_uuid=True), nullable=True)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )
