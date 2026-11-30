"""SQLAlchemy ORM read models for Phase 2 Dashboard, Activity Feed, Notifications, and Avatar Uploads."""

from datetime import date, datetime
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import (
    JSON,
    BigInteger,
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    SmallInteger,
    String,
    Text,
    UniqueConstraint,
    Uuid,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


class Vehicle(Base):
    __tablename__ = "vehicles"
    __table_args__ = (
        CheckConstraint(
            "fuel_type IN ('petrol', 'diesel', 'cng', 'ev', 'hybrid')",
            name="ck_vehicles_fuel_type",
        ),
        CheckConstraint(
            "vehicle_category IN ('two_wheeler', 'private_car', 'commercial_ltv', 'commercial_htv')",
            name="ck_vehicles_category",
        ),
        CheckConstraint(
            "verification_status IN ('unverified', 'not_submitted', 'pending_verification', 'verified', 'verification_failed', 'additional_info_required', 'manually_reviewed', 'verification_unavailable', 'ocr_matched', 'partner_verified', 'mismatch_flagged', 'archived')",
            name="ck_vehicles_verification_status",
        ),
        Index("ix_vehicles_customer_active", "customer_id", "deleted_at", "created_at"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    customer_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("customer_profiles.id", ondelete="CASCADE"),
        nullable=False,
    )
    registration_number: Mapped[str] = mapped_column(String(20), nullable=False)
    display_registration_number: Mapped[str | None] = mapped_column(String(28), nullable=True)
    registration_state: Mapped[str | None] = mapped_column(String(64), nullable=True)
    make: Mapped[str] = mapped_column(String(80), nullable=False)
    model: Mapped[str] = mapped_column(String(80), nullable=False)
    variant: Mapped[str | None] = mapped_column(String(80), nullable=True)
    manufacturing_year: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    fuel_type: Mapped[str] = mapped_column(String(32), nullable=False, default="petrol")
    vehicle_category: Mapped[str] = mapped_column(String(32), nullable=False, default="private_car")
    body_type: Mapped[str | None] = mapped_column(String(48), nullable=True)
    engine_cc: Mapped[int | None] = mapped_column(Integer, nullable=True)
    transmission: Mapped[str | None] = mapped_column(String(24), nullable=True)
    odometer_km: Mapped[int | None] = mapped_column(Integer, nullable=True)
    usage_type: Mapped[str] = mapped_column(String(24), nullable=False, default="private")
    purchase_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    estimated_value_paise: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    vin_masked: Mapped[str | None] = mapped_column(String(24), nullable=True)
    vin_encrypted: Mapped[str | None] = mapped_column(Text, nullable=True)
    chassis_hash: Mapped[str | None] = mapped_column(String(64), nullable=True)
    chassis_encrypted: Mapped[str | None] = mapped_column(Text, nullable=True)
    engine_hash: Mapped[str | None] = mapped_column(String(64), nullable=True)
    engine_encrypted: Mapped[str | None] = mapped_column(Text, nullable=True)
    vehicle_description: Mapped[str | None] = mapped_column(Text, nullable=True)
    vehicle_status: Mapped[str] = mapped_column(String(32), nullable=False, default="active")
    verification_status: Mapped[str] = mapped_column(String(32), nullable=False, default="not_submitted")
    verification_source: Mapped[str | None] = mapped_column(String(64), nullable=True)
    ownership_declaration: Mapped[str] = mapped_column(String(48), nullable=False, default="registered_owner")
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    archived_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )


class Policy(Base):
    __tablename__ = "policies"
    __table_args__ = (
        UniqueConstraint("insurer_code", "policy_number", name="uq_policies_insurer_policy_no"),
        CheckConstraint(
            "policy_type IN ('comprehensive', 'third_party', 'standalone_od')",
            name="ck_policies_type",
        ),
        CheckConstraint(
            "source_type IN ('verified_existing', 'partner_live', 'demonstration_sandbox', 'unverified_manual')",
            name="ck_policies_source_type",
        ),
        CheckConstraint(
            "status IN ('pending_verification', 'verified', 'pending_activation', 'active', 'expiring_soon', 'expired', 'cancelled', 'cancellation_pending', 'suspended', 'lapsed')",
            name="ck_policies_status",
        ),
        Index("ix_policies_customer_status_expiry", "customer_id", "status", "effective_to"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    customer_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("customer_profiles.id", ondelete="CASCADE"),
        nullable=False,
    )
    vehicle_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("vehicles.id", ondelete="RESTRICT"),
        nullable=False,
    )
    insurer_id: Mapped[UUID | None] = mapped_column(Uuid(as_uuid=True), nullable=True)
    policy_number: Mapped[str] = mapped_column(String(64), nullable=False)
    policy_number_masked: Mapped[str | None] = mapped_column(String(32), nullable=True)
    insurer_code: Mapped[str] = mapped_column(String(64), nullable=False)
    insurer_name: Mapped[str] = mapped_column(String(150), nullable=False)
    policy_type: Mapped[str] = mapped_column(String(32), nullable=False)
    product_name: Mapped[str | None] = mapped_column(String(150), nullable=True)
    source_type: Mapped[str] = mapped_column(String(32), nullable=False, default="unverified_manual")
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="pending_verification")
    insurer_raw_status: Mapped[str | None] = mapped_column(String(40), nullable=True)
    verification_status: Mapped[str] = mapped_column(String(32), nullable=False, default="customer_declared")
    information_source: Mapped[str] = mapped_column(String(48), nullable=False, default="customer_provided")
    idv_paise: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    premium_amount_paise: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    tax_paise: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    total_premium_paise: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    compulsory_deductible_paise: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    voluntary_deductible_paise: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    ncb_percentage: Mapped[int | None] = mapped_column(SmallInteger, nullable=True)
    currency: Mapped[str] = mapped_column(String(3), nullable=False, default="INR")
    coverage_summary_json: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    insurer_contact_json: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    provider_reference: Mapped[str | None] = mapped_column(String(128), nullable=True)
    issue_date: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    effective_from: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    effective_to: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    cancelled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    replaced_by_policy_id: Mapped[UUID | None] = mapped_column(Uuid(as_uuid=True), nullable=True)
    renewal_status: Mapped[str | None] = mapped_column(String(32), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )


class Claim(Base):
    __tablename__ = "claims"
    __table_args__ = (
        UniqueConstraint("claim_number", name="uq_claims_claim_number"),
        UniqueConstraint("customer_id", "idempotency_key", name="uq_claims_customer_idempotency"),
        Index("ix_claims_customer_status", "customer_id", "customer_status", "created_at"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    claim_number: Mapped[str] = mapped_column(String(32), nullable=False)
    customer_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("customer_profiles.id", ondelete="CASCADE"),
        nullable=False,
    )
    policy_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("policies.id", ondelete="RESTRICT"),
        nullable=False,
    )
    vehicle_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("vehicles.id", ondelete="RESTRICT"),
        nullable=False,
    )
    insurer_id: Mapped[UUID | None] = mapped_column(Uuid(as_uuid=True), nullable=True)
    insurer_claim_reference: Mapped[str | None] = mapped_column(String(128), nullable=True)
    insurer_registration_status: Mapped[str] = mapped_column(
        String(32), nullable=False, default="not_registered"
    )
    claim_type: Mapped[str] = mapped_column(String(32), nullable=False, default="accident_damage")
    internal_status: Mapped[str] = mapped_column(String(40), nullable=False, default="submitted")
    customer_status: Mapped[str] = mapped_column(String(40), nullable=False, default="submitted")
    accident_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    accident_timezone: Mapped[str] = mapped_column(String(64), nullable=False, default="Asia/Kolkata")
    reported_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    accident_type: Mapped[str] = mapped_column(String(48), nullable=False, default="collision")
    accident_description: Mapped[str | None] = mapped_column(Text, nullable=True)
    accident_location_address: Mapped[str | None] = mapped_column(Text, nullable=True)
    accident_city: Mapped[str | None] = mapped_column(String(100), nullable=True)
    accident_state: Mapped[str | None] = mapped_column(String(100), nullable=True)
    accident_postal_code: Mapped[str | None] = mapped_column(String(20), nullable=True)
    accident_country: Mapped[str] = mapped_column(String(2), nullable=False, default="IN")
    latitude: Mapped[float | None] = mapped_column(Numeric(9, 6), nullable=True)
    longitude: Mapped[float | None] = mapped_column(Numeric(9, 6), nullable=True)
    location_consent_granted: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    circumstances_json: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    third_party_details_json: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    eligibility_evaluation_status: Mapped[str] = mapped_column(
        String(40), nullable=False, default="pending_review"
    )
    eligibility_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    customer_estimated_amount_paise: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    currency: Mapped[str] = mapped_column(String(3), nullable=False, default="INR")
    declaration_accepted: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    declaration_version: Mapped[str | None] = mapped_column(String(32), nullable=True)
    declaration_accepted_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    draft_step: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    idempotency_key: Mapped[str | None] = mapped_column(String(128), nullable=True)
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    # Internal-only column; NEVER serialized in customer schemas or selectable by customer roles.
    fraud_review_flagged: Mapped[bool] = mapped_column(nullable=False, default=False)
    submitted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )


class CustomerActivityEvent(Base):
    """Dedicated customer-visible domain activity feed (never mixes security auth_audit_events)."""

    __tablename__ = "customer_activity_events"
    __table_args__ = (
        Index("ix_activity_events_customer_time", "customer_id", "occurred_at", "id"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    customer_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("customer_profiles.id", ondelete="CASCADE"),
        nullable=False,
    )
    event_type: Mapped[str] = mapped_column(String(64), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    related_resource_type: Mapped[str | None] = mapped_column(String(48), nullable=True)
    related_resource_id: Mapped[UUID | None] = mapped_column(Uuid(as_uuid=True), nullable=True)
    dedup_key: Mapped[str | None] = mapped_column(String(128), nullable=True)
    occurred_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class Notification(Base):
    __tablename__ = "notifications"
    __table_args__ = (
        UniqueConstraint("customer_id", "channel", "dedup_key", name="uq_notifications_dedup"),
        CheckConstraint(
            "channel IN ('in_app', 'email', 'sms', 'whatsapp')",
            name="ck_notifications_channel",
        ),
        Index("ix_notifications_customer_read_created", "customer_id", "read_at", "created_at"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    customer_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("customer_profiles.id", ondelete="CASCADE"),
        nullable=False,
    )
    channel: Mapped[str] = mapped_column(String(24), nullable=False, default="in_app")
    event_type: Mapped[str] = mapped_column(String(64), nullable=False)
    dedup_key: Mapped[str] = mapped_column(String(128), nullable=False)
    title: Mapped[str] = mapped_column(String(180), nullable=False)
    body: Mapped[str] = mapped_column(Text, nullable=False)
    action_url: Mapped[str | None] = mapped_column(String(255), nullable=True)
    delivery_status: Mapped[str] = mapped_column(String(32), nullable=False, default="delivered")
    read_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class AvatarUploadSession(Base):
    __tablename__ = "avatar_upload_sessions"
    __table_args__ = (
        CheckConstraint(
            "status IN ('upload_pending', 'verified', 'replaced', 'removed', 'expired', 'failed')",
            name="ck_avatar_upload_sessions_status",
        ),
        Index("ix_avatar_uploads_customer_status", "customer_id", "status", "expires_at"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    customer_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("customer_profiles.id", ondelete="CASCADE"),
        nullable=False,
    )
    object_key: Mapped[str] = mapped_column(Text, nullable=False, unique=True)
    declared_mime_type: Mapped[str] = mapped_column(String(64), nullable=False)
    expected_size_bytes: Mapped[int] = mapped_column(Integer, nullable=False)
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="upload_pending")
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
