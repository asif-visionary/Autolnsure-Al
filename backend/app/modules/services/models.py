"""SQLAlchemy 2.x models for Phase 7 Repair Tracking, Surveyors, Garages, Roadside Assistance & Support."""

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


# ---------------------------------------------------------------------------
# 1. Garages, Services & Insurer Cashless Network Affiliations
# ---------------------------------------------------------------------------
class Garage(Base):
    __tablename__ = "garages"
    __table_args__ = (
        CheckConstraint(
            "garage_status IN ('operational', 'temporarily_closed', 'permanently_closed', 'unknown')",
            name="ck_garages_status",
        ),
        CheckConstraint(
            "verification_status IN ('directory_listed', 'business_verified', 'network_affiliated', 'rejected', 'outdated')",
            name="ck_garages_verification",
        ),
        Index("ix_garages_city_postal", "city", "postal_code"),
        Index("ix_garages_status_verified", "garage_status", "verification_status"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    address: Mapped[str] = mapped_column(Text, nullable=False)
    city: Mapped[str] = mapped_column(String(100), nullable=False)
    state: Mapped[str] = mapped_column(String(100), nullable=False)
    postal_code: Mapped[str] = mapped_column(String(20), nullable=False)
    country: Mapped[str] = mapped_column(String(2), nullable=False, default="IN")
    latitude: Mapped[float | None] = mapped_column(Float, nullable=True)
    longitude: Mapped[float | None] = mapped_column(Float, nullable=True)
    verified_phone: Mapped[str | None] = mapped_column(String(32), nullable=True)
    opening_hours_text: Mapped[str | None] = mapped_column(String(200), nullable=True)
    website: Mapped[str | None] = mapped_column(String(255), nullable=True)
    garage_status: Mapped[str] = mapped_column(String(32), nullable=False, default="operational")
    verification_status: Mapped[str] = mapped_column(String(32), nullable=False, default="directory_listed")
    data_source: Mapped[str] = mapped_column(String(64), nullable=False, default="verified_partner_directory")
    last_verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )


class GarageServiceItem(Base):
    __tablename__ = "garage_services"
    __table_args__ = (
        Index("ix_garage_services_garage_type", "garage_id", "service_type"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    garage_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("garages.id", ondelete="CASCADE"), nullable=False
    )
    service_type: Mapped[str] = mapped_column(String(64), nullable=False)
    vehicle_categories_json: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    availability_status: Mapped[str] = mapped_column(String(32), nullable=False, default="available")
    source: Mapped[str] = mapped_column(String(64), nullable=False, default="verified_partner_directory")
    verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class InsurerGarageNetwork(Base):
    __tablename__ = "insurer_garage_networks"
    __table_args__ = (
        CheckConstraint(
            "network_status IN ('cashless_verified', 'network_affiliated', 'pending_verification', 'expired', 'revoked')",
            name="ck_insurer_garage_network_status",
        ),
        Index("ix_insurer_garage_networks_garage_insurer", "garage_id", "insurer_code", "network_status"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    garage_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("garages.id", ondelete="CASCADE"), nullable=False
    )
    insurer_code: Mapped[str] = mapped_column(String(64), nullable=False)
    insurer_name: Mapped[str] = mapped_column(String(150), nullable=False)
    network_status: Mapped[str] = mapped_column(String(32), nullable=False, default="pending_verification")
    eligible_product_types_json: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    vehicle_categories_json: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    effective_from: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    effective_to: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    verification_source: Mapped[str] = mapped_column(String(64), nullable=False)
    last_verified_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


# ---------------------------------------------------------------------------
# 2. Repair Jobs, Timeline Events, Surveyors, Estimates, Approvals & Delivery
# ---------------------------------------------------------------------------
class RepairJob(Base):
    __tablename__ = "repair_jobs"
    __table_args__ = (
        UniqueConstraint("repair_reference", name="uq_repair_jobs_reference"),
        Index("ix_repair_jobs_customer_status", "customer_id", "repair_status", "updated_at"),
        Index("ix_repair_jobs_claim", "claim_id"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    claim_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("claims.id", ondelete="RESTRICT"), nullable=False
    )
    customer_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("customer_profiles.id", ondelete="CASCADE"), nullable=False
    )
    vehicle_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("vehicles.id", ondelete="RESTRICT"), nullable=False
    )
    policy_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("policies.id", ondelete="RESTRICT"), nullable=False
    )
    garage_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("garages.id", ondelete="SET NULL"), nullable=True
    )
    repair_reference: Mapped[str] = mapped_column(String(40), nullable=False)
    repair_status: Mapped[str] = mapped_column(String(40), nullable=False, default="awaiting_garage_assignment")
    delay_reason_customer: Mapped[str | None] = mapped_column(Text, nullable=True)
    outstanding_info_note: Mapped[str | None] = mapped_column(Text, nullable=True)
    start_date: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    estimated_completion_date: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    estimated_completion_source: Mapped[str | None] = mapped_column(String(64), nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )


class RepairEvent(Base):
    __tablename__ = "repair_events"
    __table_args__ = (
        Index("ix_repair_events_job_created", "repair_job_id", "created_at"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    repair_job_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("repair_jobs.id", ondelete="CASCADE"), nullable=False
    )
    customer_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("customer_profiles.id", ondelete="CASCADE"), nullable=False
    )
    event_type: Mapped[str] = mapped_column(String(64), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    customer_visible: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    source: Mapped[str] = mapped_column(String(64), nullable=False)
    actor_type: Mapped[str] = mapped_column(String(32), nullable=False)
    actor_reference: Mapped[str | None] = mapped_column(String(128), nullable=True)
    attachment_document_id: Mapped[UUID | None] = mapped_column(Uuid(as_uuid=True), nullable=True)
    dedup_key: Mapped[str | None] = mapped_column(String(128), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())


class SurveyorAssignment(Base):
    __tablename__ = "surveyor_assignments"
    __table_args__ = (
        Index("ix_surveyor_assignments_claim", "claim_id"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    claim_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("claims.id", ondelete="CASCADE"), nullable=False
    )
    customer_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("customer_profiles.id", ondelete="CASCADE"), nullable=False
    )
    surveyor_display_name: Mapped[str] = mapped_column(String(150), nullable=False)
    surveyor_reference: Mapped[str] = mapped_column(String(64), nullable=False)
    organization_reference: Mapped[str | None] = mapped_column(String(150), nullable=True)
    assignment_status: Mapped[str] = mapped_column(String(32), nullable=False, default="assigned")
    contact_instructions: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())


class SurveyorAppointment(Base):
    __tablename__ = "surveyor_appointments"
    __table_args__ = (
        Index("ix_surveyor_appointments_customer_status", "customer_id", "appointment_status", "scheduled_at"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    assignment_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("surveyor_assignments.id", ondelete="SET NULL"), nullable=True
    )
    claim_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("claims.id", ondelete="CASCADE"), nullable=False
    )
    customer_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("customer_profiles.id", ondelete="CASCADE"), nullable=False
    )
    scheduled_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    timezone: Mapped[str] = mapped_column(String(64), nullable=False, default="Asia/Kolkata")
    location: Mapped[str] = mapped_column(Text, nullable=False)
    appointment_status: Mapped[str] = mapped_column(String(32), nullable=False, default="requested")
    preparation_checklist_json: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    reschedule_reference: Mapped[str | None] = mapped_column(String(128), nullable=True)
    notes_customer: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )


class RepairEstimate(Base):
    __tablename__ = "repair_estimates"
    __table_args__ = (
        CheckConstraint("estimate_amount_paise >= 0", name="ck_repair_estimates_nonneg"),
        Index("ix_repair_estimates_job_version", "repair_job_id", "estimate_version"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    repair_job_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("repair_jobs.id", ondelete="CASCADE"), nullable=False
    )
    customer_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("customer_profiles.id", ondelete="CASCADE"), nullable=False
    )
    estimate_reference: Mapped[str] = mapped_column(String(64), nullable=False)
    estimate_version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    submitted_by: Mapped[str] = mapped_column(String(48), nullable=False)  # garage | surveyor | customer_upload
    parts_paise: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    labour_paise: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    tax_paise: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    discount_paise: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    estimate_amount_paise: Mapped[int] = mapped_column(BigInteger, nullable=False)
    currency: Mapped[str] = mapped_column(String(3), nullable=False, default="INR")
    line_items_json: Mapped[list[dict[str, Any]]] = mapped_column(JSON, nullable=False, default=list)
    estimate_status: Mapped[str] = mapped_column(String(40), nullable=False, default="pending")
    document_reference: Mapped[str | None] = mapped_column(String(128), nullable=True)
    submitted_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())


class RepairApproval(Base):
    __tablename__ = "repair_approvals"
    __table_args__ = (
        CheckConstraint("approved_amount_paise >= 0", name="ck_repair_approvals_nonneg"),
        Index("ix_repair_approvals_job", "repair_job_id", "approved_at"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    repair_job_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("repair_jobs.id", ondelete="CASCADE"), nullable=False
    )
    customer_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("customer_profiles.id", ondelete="CASCADE"), nullable=False
    )
    estimate_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("repair_estimates.id", ondelete="SET NULL"), nullable=True
    )
    approval_status: Mapped[str] = mapped_column(String(40), nullable=False, default="pending")
    approved_scope: Mapped[str | None] = mapped_column(Text, nullable=True)
    approved_amount_paise: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    currency: Mapped[str] = mapped_column(String(3), nullable=False, default="INR")
    conditions_customer: Mapped[str | None] = mapped_column(Text, nullable=True)
    authorization_source: Mapped[str] = mapped_column(String(64), nullable=False)
    approved_by_reference: Mapped[str | None] = mapped_column(String(128), nullable=True)
    reference_document: Mapped[str | None] = mapped_column(String(128), nullable=True)
    approved_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())


class VehicleDelivery(Base):
    __tablename__ = "vehicle_deliveries"
    __table_args__ = (
        UniqueConstraint("repair_job_id", name="uq_vehicle_deliveries_repair_job"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    repair_job_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("repair_jobs.id", ondelete="CASCADE"), nullable=False
    )
    customer_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("customer_profiles.id", ondelete="CASCADE"), nullable=False
    )
    delivery_status: Mapped[str] = mapped_column(String(40), nullable=False, default="repair_not_completed")
    quality_check_status: Mapped[str] = mapped_column(String(40), nullable=False, default="pending")
    pickup_location: Mapped[str | None] = mapped_column(Text, nullable=True)
    handover_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    final_invoice_reference: Mapped[str | None] = mapped_column(String(128), nullable=True)
    scheduled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    delivered_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    acknowledgement_reference: Mapped[str | None] = mapped_column(String(128), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )


# ---------------------------------------------------------------------------
# 3. Roadside Assistance Requests, Provider Assignments & Service Events
# ---------------------------------------------------------------------------
class RoadsideAssistanceRequest(Base):
    __tablename__ = "roadside_assistance_requests"
    __table_args__ = (
        UniqueConstraint("public_request_reference", name="uq_roadside_public_ref"),
        UniqueConstraint("customer_id", "idempotency_key", name="uq_roadside_customer_idem"),
        Index("ix_roadside_customer_status", "customer_id", "request_status", "created_at"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    public_request_reference: Mapped[str] = mapped_column(String(40), nullable=False)
    customer_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("customer_profiles.id", ondelete="CASCADE"), nullable=False
    )
    vehicle_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("vehicles.id", ondelete="RESTRICT"), nullable=False
    )
    policy_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("policies.id", ondelete="SET NULL"), nullable=True
    )
    assistance_type: Mapped[str] = mapped_column(String(48), nullable=False)
    request_status: Mapped[str] = mapped_column(String(40), nullable=False, default="submitted")
    coverage_eligibility_status: Mapped[str] = mapped_column(
        String(40), nullable=False, default="eligibility_unknown"
    )
    eligibility_explanation: Mapped[str | None] = mapped_column(Text, nullable=True)
    location_address: Mapped[str] = mapped_column(Text, nullable=False)
    latitude_approx: Mapped[float | None] = mapped_column(Float, nullable=True)
    longitude_approx: Mapped[float | None] = mapped_column(Float, nullable=True)
    contact_phone_masked: Mapped[str | None] = mapped_column(String(32), nullable=True)
    issue_description: Mapped[str] = mapped_column(Text, nullable=False)
    vehicle_condition: Mapped[str | None] = mapped_column(String(64), nullable=True)
    obstructing_traffic: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    provider_reference: Mapped[str | None] = mapped_column(String(128), nullable=True)
    idempotency_key: Mapped[str] = mapped_column(String(128), nullable=False)
    submitted_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())
    accepted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )


class RoadsideProviderAssignment(Base):
    __tablename__ = "roadside_provider_assignments"
    __table_args__ = (
        Index("ix_roadside_assignments_request", "assistance_request_id"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    assistance_request_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("roadside_assistance_requests.id", ondelete="CASCADE"), nullable=False
    )
    customer_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("customer_profiles.id", ondelete="CASCADE"), nullable=False
    )
    provider_name: Mapped[str] = mapped_column(String(120), nullable=False)
    assigned_resource_reference: Mapped[str | None] = mapped_column(String(128), nullable=True)
    assignment_status: Mapped[str] = mapped_column(String(40), nullable=False, default="assigned")
    estimated_arrival_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    accepted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )


class RoadsideServiceEvent(Base):
    __tablename__ = "roadside_service_events"
    __table_args__ = (
        Index("ix_roadside_events_request_created", "assistance_request_id", "created_at"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    assistance_request_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("roadside_assistance_requests.id", ondelete="CASCADE"), nullable=False
    )
    customer_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("customer_profiles.id", ondelete="CASCADE"), nullable=False
    )
    event_type: Mapped[str] = mapped_column(String(64), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    source: Mapped[str] = mapped_column(String(64), nullable=False)
    provider_event_reference: Mapped[str | None] = mapped_column(String(128), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())


# ---------------------------------------------------------------------------
# 4. Customer Support Tickets, Messages (visibility-split) & Attachments
# ---------------------------------------------------------------------------
class SupportTicket(Base):
    __tablename__ = "support_tickets"
    __table_args__ = (
        UniqueConstraint("ticket_reference", name="uq_support_tickets_reference"),
        UniqueConstraint("customer_id", "idempotency_key", name="uq_support_tickets_customer_idem"),
        Index("ix_support_tickets_customer_status", "customer_id", "status", "updated_at"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    ticket_reference: Mapped[str] = mapped_column(String(40), nullable=False)
    customer_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("customer_profiles.id", ondelete="CASCADE"), nullable=False
    )
    category: Mapped[str] = mapped_column(String(48), nullable=False)
    subject: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    preferred_contact_method: Mapped[str] = mapped_column(String(32), nullable=False, default="in_app")
    related_claim_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("claims.id", ondelete="SET NULL"), nullable=True
    )
    related_policy_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("policies.id", ondelete="SET NULL"), nullable=True
    )
    related_vehicle_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("vehicles.id", ondelete="SET NULL"), nullable=True
    )
    related_payment_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("payments.id", ondelete="SET NULL"), nullable=True
    )
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="submitted")
    priority: Mapped[str] = mapped_column(String(24), nullable=False, default="normal")
    assigned_team: Mapped[str | None] = mapped_column(String(64), nullable=True)
    resolution_summary: Mapped[str | None] = mapped_column(Text, nullable=True)
    feedback_rating: Mapped[int | None] = mapped_column(Integer, nullable=True)
    feedback_comment: Mapped[str | None] = mapped_column(Text, nullable=True)
    idempotency_key: Mapped[str] = mapped_column(String(128), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class SupportTicketMessage(Base):
    __tablename__ = "support_ticket_messages"
    __table_args__ = (
        CheckConstraint(
            "visibility IN ('customer_visible', 'internal_only')",
            name="ck_support_ticket_messages_visibility",
        ),
        Index("ix_support_ticket_messages_ticket", "ticket_id", "created_at"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    ticket_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("support_tickets.id", ondelete="CASCADE"), nullable=False
    )
    customer_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("customer_profiles.id", ondelete="CASCADE"), nullable=False
    )
    sender_type: Mapped[str] = mapped_column(String(24), nullable=False)  # customer | staff | system
    sender_reference: Mapped[str] = mapped_column(String(128), nullable=False)
    message: Mapped[str] = mapped_column(Text, nullable=False)
    visibility: Mapped[str] = mapped_column(String(24), nullable=False, default="customer_visible")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())


class SupportTicketAttachment(Base):
    __tablename__ = "support_ticket_attachments"
    __table_args__ = (
        Index("ix_support_ticket_attachments_ticket", "ticket_id"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    ticket_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("support_tickets.id", ondelete="CASCADE"), nullable=False
    )
    customer_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("customer_profiles.id", ondelete="CASCADE"), nullable=False
    )
    message_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("support_ticket_messages.id", ondelete="SET NULL"), nullable=True
    )
    document_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("documents.id", ondelete="RESTRICT"), nullable=False
    )
    uploaded_by: Mapped[str] = mapped_column(String(128), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())


# ---------------------------------------------------------------------------
# 5. External Service Provider Integration Events (Internal/Webhook Inbox)
# ---------------------------------------------------------------------------
class ServiceIntegrationEvent(Base):
    __tablename__ = "service_integration_events"
    __table_args__ = (
        UniqueConstraint("provider", "external_reference", name="uq_service_integration_provider_ref"),
        Index("ix_service_integration_status", "processing_status", "received_at"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    provider: Mapped[str] = mapped_column(String(64), nullable=False)
    external_reference: Mapped[str] = mapped_column(String(128), nullable=False)
    event_type: Mapped[str] = mapped_column(String(64), nullable=False)
    signature_verification_status: Mapped[str] = mapped_column(String(24), nullable=False)
    processing_status: Mapped[str] = mapped_column(String(24), nullable=False, default="received")
    payload_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    safe_failure_category: Mapped[str | None] = mapped_column(String(64), nullable=True)
    received_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())
    processed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
