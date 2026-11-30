"""Pydantic schemas for Phase 7 Repair Tracking, Surveyors, Garages, Roadside & Support."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


# ---------------------------------------------------------------------------
# 1. Garages & Network Verification
# ---------------------------------------------------------------------------
class GarageServiceResponse(BaseModel):
    id: UUID
    service_type: str
    vehicle_categories: list[str]
    availability_status: str
    source: str
    verified_at: datetime | None


class InsurerNetworkStatusResponse(BaseModel):
    id: UUID
    insurer_code: str
    insurer_name: str
    network_status: str
    cashless_verified_now: bool
    eligible_product_types: list[str]
    vehicle_categories: list[str]
    effective_from: datetime
    effective_to: datetime | None
    verification_source: str
    last_verified_at: datetime


class GarageSummaryResponse(BaseModel):
    id: UUID
    name: str
    address: str
    city: str
    state: str
    postal_code: str
    country: str
    latitude: float | None
    longitude: float | None
    distance_km: float | None = None
    verified_phone: str | None
    opening_hours_text: str | None
    website: str | None
    garage_status: str
    verification_status: str
    data_source: str
    last_verified_at: datetime | None
    services: list[GarageServiceResponse] = Field(default_factory=list)
    network_affiliations: list[InsurerNetworkStatusResponse] = Field(default_factory=list)
    cashless_eligible_for_query: bool = False


class GarageSearchResponse(BaseModel):
    directory_available: bool
    map_available: bool
    map_provider: str
    map_tile_url_template: str | None
    map_attribution: str | None
    geocoding_available: bool
    items: list[GarageSummaryResponse]
    total: int
    message: str | None = None


# ---------------------------------------------------------------------------
# 2. Repair Tracking, Estimates, Approvals & Delivery
# ---------------------------------------------------------------------------
class RepairEventResponse(BaseModel):
    id: UUID
    repair_job_id: UUID
    event_type: str
    description: str
    source: str
    actor_type: str
    actor_reference: str | None
    attachment_document_id: UUID | None
    created_at: datetime


class RepairEstimateResponse(BaseModel):
    id: UUID
    repair_job_id: UUID
    estimate_reference: str
    estimate_version: int
    submitted_by: str
    parts_paise: int
    labour_paise: int
    tax_paise: int
    discount_paise: int
    estimate_amount_paise: int
    currency: str
    line_items: list[dict[str, Any]]
    estimate_status: str
    document_reference: str | None
    submitted_at: datetime


class RepairApprovalResponse(BaseModel):
    id: UUID
    repair_job_id: UUID
    estimate_id: UUID | None
    approval_status: str
    approved_scope: str | None
    approved_amount_paise: int
    currency: str
    conditions_customer: str | None
    authorization_source: str
    reference_document: str | None
    approved_at: datetime


class VehicleDeliveryResponse(BaseModel):
    id: UUID
    repair_job_id: UUID
    delivery_status: str
    quality_check_status: str
    pickup_location: str | None
    handover_notes: str | None
    final_invoice_reference: str | None
    scheduled_at: datetime | None
    delivered_at: datetime | None
    acknowledgement_reference: str | None
    updated_at: datetime


class DeliveryAcknowledgeRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    action: Literal["confirm_delivered", "dispute_delivery"]
    notes: str | None = Field(default=None, max_length=500)


class RepairJobSummaryResponse(BaseModel):
    id: UUID
    repair_reference: str
    claim_id: UUID
    claim_number: str | None = None
    vehicle_id: UUID
    vehicle_label: str | None = None
    policy_id: UUID
    garage: GarageSummaryResponse | None = None
    repair_status: str
    delay_reason_customer: str | None
    outstanding_info_note: str | None
    start_date: datetime | None
    estimated_completion_date: datetime | None
    estimated_completion_source: str | None
    completed_at: datetime | None
    updated_at: datetime


class RepairJobDetailResponse(RepairJobSummaryResponse):
    timeline: list[RepairEventResponse] = Field(default_factory=list)
    estimates: list[RepairEstimateResponse] = Field(default_factory=list)
    approvals: list[RepairApprovalResponse] = Field(default_factory=list)
    delivery: VehicleDeliveryResponse | None = None


# ---------------------------------------------------------------------------
# 3. Surveyor Assignments & Appointments
# ---------------------------------------------------------------------------
class SurveyorAssignmentResponse(BaseModel):
    id: UUID
    claim_id: UUID
    surveyor_display_name: str
    surveyor_reference: str
    organization_reference: str | None
    assignment_status: str
    contact_instructions: str | None
    created_at: datetime


class SurveyorAppointmentResponse(BaseModel):
    id: UUID
    assignment_id: UUID | None
    claim_id: UUID
    scheduled_at: datetime
    timezone: str
    location: str
    appointment_status: str
    preparation_checklist: list[str]
    reschedule_reference: str | None
    notes_customer: str | None
    created_at: datetime
    updated_at: datetime


class ClaimSurveyorSummaryResponse(BaseModel):
    claim_id: UUID
    assignment: SurveyorAssignmentResponse | None
    appointments: list[SurveyorAppointmentResponse]


class CreateSurveyorAppointmentRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    preferred_scheduled_at: datetime
    timezone: str = Field(default="Asia/Kolkata", min_length=3, max_length=64)
    location: str = Field(min_length=5, max_length=300)
    notes: str | None = Field(default=None, max_length=500)


class RescheduleSurveyorAppointmentRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    requested_scheduled_at: datetime
    timezone: str = Field(default="Asia/Kolkata", min_length=3, max_length=64)
    location: str | None = Field(default=None, min_length=5, max_length=300)
    reason: str = Field(min_length=5, max_length=500)


# ---------------------------------------------------------------------------
# 4. Roadside Assistance & Emergency Contacts
# ---------------------------------------------------------------------------
class RoadsideServiceCatalogItem(BaseModel):
    service_type: str
    display_name: str
    description: str
    live_dispatch_available: bool


class RoadsideServicesResponse(BaseModel):
    provider_mode: str
    live_dispatch_available: bool
    services: list[RoadsideServiceCatalogItem]
    notice: str


class CreateRoadsideRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    vehicle_id: UUID
    policy_id: UUID | None = None
    assistance_type: Literal["towing", "battery", "minor_repair"]
    location_address: str = Field(min_length=5, max_length=400)
    latitude_approx: float | None = Field(default=None, ge=-90.0, le=90.0)
    longitude_approx: float | None = Field(default=None, ge=-180.0, le=180.0)
    contact_phone: str = Field(min_length=6, max_length=24)
    issue_description: str = Field(min_length=5, max_length=1000)
    vehicle_condition: str | None = Field(default=None, max_length=64)
    obstructing_traffic: bool = False


class CancelRoadsideRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    reason: str = Field(min_length=3, max_length=300)


class RoadsideProviderAssignmentResponse(BaseModel):
    id: UUID
    provider_name: str
    assigned_resource_reference: str | None
    assignment_status: str
    estimated_arrival_at: datetime | None
    accepted_at: datetime | None
    updated_at: datetime


class RoadsideServiceEventResponse(BaseModel):
    id: UUID
    event_type: str
    description: str
    source: str
    created_at: datetime


class RoadsideRequestResponse(BaseModel):
    id: UUID
    public_request_reference: str
    vehicle_id: UUID
    policy_id: UUID | None
    assistance_type: str
    request_status: str
    coverage_eligibility_status: str
    eligibility_explanation: str | None
    location_address: str
    latitude_approx: float | None
    longitude_approx: float | None
    contact_phone_masked: str | None
    issue_description: str
    vehicle_condition: str | None
    obstructing_traffic: bool
    provider_reference: str | None
    assignment: RoadsideProviderAssignmentResponse | None = None
    submitted_at: datetime
    accepted_at: datetime | None
    completed_at: datetime | None
    updated_at: datetime


class EmergencyContactItem(BaseModel):
    category: str
    label: str
    phone: str
    jurisdiction: str
    source: str
    last_verified_at: datetime
    notes: str | None = None


class EmergencyContactsResponse(BaseModel):
    disclaimer: str
    contacts: list[EmergencyContactItem]


# ---------------------------------------------------------------------------
# 5. Customer Support Tickets
# ---------------------------------------------------------------------------
SupportCategory = Literal[
    "claim_assistance",
    "policy_support",
    "vehicle_support",
    "garage_repair_issue",
    "roadside_assistance",
    "payment_issue",
    "refund_question",
    "account_login",
    "document_issue",
    "general_inquiry",
    "complaint_grievance",
]


class CreateSupportTicketRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    category: SupportCategory
    subject: str = Field(min_length=4, max_length=200)
    description: str = Field(min_length=10, max_length=4000)
    preferred_contact_method: Literal["in_app", "email", "phone"] = "in_app"
    related_claim_id: UUID | None = None
    related_policy_id: UUID | None = None
    related_vehicle_id: UUID | None = None
    related_payment_id: UUID | None = None


class SupportMessageCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    message: str = Field(min_length=1, max_length=4000)


class SupportAttachmentLinkRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    document_id: UUID
    message_id: UUID | None = None


class SupportReopenRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    reason: str = Field(min_length=5, max_length=500)


class SupportFeedbackRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    rating: int = Field(ge=1, le=5)
    comment: str | None = Field(default=None, max_length=1000)


class SupportMessageResponse(BaseModel):
    id: UUID
    ticket_id: UUID
    sender_type: str
    sender_reference: str
    message: str
    created_at: datetime


class SupportAttachmentResponse(BaseModel):
    id: UUID
    ticket_id: UUID
    message_id: UUID | None
    document_id: UUID
    created_at: datetime


class SupportTicketSummaryResponse(BaseModel):
    id: UUID
    ticket_reference: str
    category: str
    subject: str
    status: str
    priority: str
    assigned_team: str | None
    preferred_contact_method: str
    related_claim_id: UUID | None
    related_policy_id: UUID | None
    related_vehicle_id: UUID | None
    related_payment_id: UUID | None
    resolution_summary: str | None
    feedback_rating: int | None
    created_at: datetime
    updated_at: datetime
    resolved_at: datetime | None


class SupportTicketDetailResponse(SupportTicketSummaryResponse):
    description: str
    feedback_comment: str | None
    messages: list[SupportMessageResponse] = Field(default_factory=list)
    attachments: list[SupportAttachmentResponse] = Field(default_factory=list)


# ---------------------------------------------------------------------------
# 6. Internal Staff / Authorized Provider Operations Schemas
# ---------------------------------------------------------------------------
class InternalCreateRepairJobRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    claim_id: UUID
    garage_id: UUID | None = None
    initial_status: str = "awaiting_garage_assignment"
    estimated_completion_date: datetime | None = None
    estimated_completion_source: str | None = None
    actor_reference: str = Field(min_length=2, max_length=128)


class InternalUpdateRepairStatusRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    target_status: str
    description: str = Field(min_length=3, max_length=500)
    garage_id: UUID | None = None
    delay_reason_customer: str | None = Field(default=None, max_length=500)
    estimated_completion_date: datetime | None = None
    estimated_completion_source: str | None = Field(default=None, max_length=64)
    customer_visible: bool = True
    actor_reference: str = Field(min_length=2, max_length=128)


class InternalAddEstimateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    estimate_reference: str = Field(min_length=2, max_length=64)
    submitted_by: Literal["garage", "surveyor"] = "garage"
    parts_paise: int = Field(ge=0)
    labour_paise: int = Field(ge=0)
    tax_paise: int = Field(ge=0)
    discount_paise: int = Field(default=0, ge=0)
    line_items: list[dict[str, Any]] = Field(default_factory=list)
    document_reference: str | None = Field(default=None, max_length=128)


class InternalUpdateApprovalRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    estimate_id: UUID | None = None
    approval_status: Literal[
        "approved", "partially_approved", "rejected", "additional_information_required"
    ]
    approved_scope: str | None = Field(default=None, max_length=1000)
    approved_amount_paise: int = Field(ge=0)
    conditions_customer: str | None = Field(default=None, max_length=1000)
    authorization_source: str = Field(min_length=2, max_length=64)
    approved_by_reference: str = Field(min_length=2, max_length=128)


class InternalUpdateDeliveryRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    delivery_status: str
    quality_check_status: str | None = None
    pickup_location: str | None = None
    handover_notes: str | None = None
    final_invoice_reference: str | None = None
    scheduled_at: datetime | None = None


class InternalAssignSurveyorRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    surveyor_display_name: str = Field(min_length=2, max_length=150)
    surveyor_reference: str = Field(min_length=2, max_length=64)
    organization_reference: str | None = Field(default=None, max_length=150)
    contact_instructions: str | None = Field(default=None, max_length=500)


class InternalConfirmAppointmentRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    target_status: Literal["pending_confirmation", "confirmed", "rescheduled", "completed", "cancelled", "unable_to_schedule"]
    scheduled_at: datetime | None = None
    location: str | None = None
    notes_customer: str | None = Field(default=None, max_length=500)


class InternalRoadsideDispatchUpdateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    target_status: str
    provider_name: str | None = Field(default=None, max_length=120)
    assigned_resource_reference: str | None = Field(default=None, max_length=128)
    estimated_arrival_at: datetime | None = None
    description: str = Field(min_length=3, max_length=500)


class InternalSupportReplyRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    message: str = Field(min_length=1, max_length=4000)
    visibility: Literal["customer_visible", "internal_only"] = "customer_visible"
    target_status: str | None = None
    assigned_team: str | None = Field(default=None, max_length=64)
    resolution_summary: str | None = Field(default=None, max_length=1000)
    staff_reference: str = Field(min_length=2, max_length=128)
