"""Pydantic v2 schemas for Phase 9: Communications, Grievances, Education, Preferences & Privacy."""

from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator

CHANNEL_TYPES = Literal["in_app", "email", "sms", "whatsapp"]
LANGUAGE_TYPES = Literal["en", "ta"]
TEXT_SIZE_TYPES = Literal["standard", "large", "extra_large"]
GRIEVANCE_CATEGORIES = Literal[
    "claim_delay",
    "claim_rejection_dispute",
    "settlement_amount_dispute",
    "policy_issuance_error",
    "billing_refund_dispute",
    "service_quality",
    "privacy_data_concern",
    "other",
]
GRIEVANCE_PRIORITY = Literal["normal", "high", "urgent"]
PRIVACY_REQUEST_TYPES = Literal[
    "data_export",
    "data_correction",
    "consent_withdrawal",
    "account_deletion",
]


# ---------------------------------------------------------------------------
# Notifications & Preferences
# ---------------------------------------------------------------------------
class ChannelAvailabilityResponse(BaseModel):
    channel: CHANNEL_TYPES
    configured: bool
    status: Literal["available", "unavailable"]
    reason: str


class NotificationItemResponse(BaseModel):
    id: UUID
    channel: str
    event_type: str
    title: str
    body: str
    action_url: str | None = None
    delivery_status: str
    read_at: datetime | None = None
    created_at: datetime
    why_received_reason: str | None = None
    source_reference_type: str | None = None
    source_reference_id: UUID | None = None


class NotificationCenterResponse(BaseModel):
    items: list[NotificationItemResponse]
    unread_count: int
    total_count: int
    channel_availability: list[ChannelAvailabilityResponse]


class NotificationDeliveryAttemptResponse(BaseModel):
    id: UUID
    channel: str
    provider_name: str
    attempt_number: int
    status: str
    provider_response_code: str | None = None
    error_detail: str | None = None
    created_at: datetime


class NotificationDetailResponse(BaseModel):
    notification: NotificationItemResponse
    why_received_reason: str
    source_reference_type: str | None = None
    source_reference_id: UUID | None = None
    delivery_attempts: list[NotificationDeliveryAttemptResponse]


class MarkAllReadResponse(BaseModel):
    marked_count: int


class NotificationPreferenceResponse(BaseModel):
    in_app_enabled: bool
    email_enabled: bool
    sms_enabled: bool
    whatsapp_enabled: bool
    claims_updates: bool
    payment_reminders: bool
    renewal_reminders: bool
    document_alerts: bool
    repair_roadside_alerts: bool
    grievance_updates: bool
    security_alerts: bool
    marketing_updates: bool
    quiet_hours_start: str | None = None
    quiet_hours_end: str | None = None
    timezone: str
    updated_at: datetime
    channel_availability: list[ChannelAvailabilityResponse]


class NotificationPreferenceUpdateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    email_enabled: bool | None = None
    sms_enabled: bool | None = None
    whatsapp_enabled: bool | None = None
    claims_updates: bool | None = None
    payment_reminders: bool | None = None
    renewal_reminders: bool | None = None
    document_alerts: bool | None = None
    repair_roadside_alerts: bool | None = None
    grievance_updates: bool | None = None
    security_alerts: bool | None = None
    marketing_updates: bool | None = None
    quiet_hours_start: str | None = Field(default=None, pattern=r"^([01]\d|2[0-3]):[0-5]\d$")
    quiet_hours_end: str | None = Field(default=None, pattern=r"^([01]\d|2[0-3]):[0-5]\d$")
    timezone: str | None = Field(default=None, min_length=2, max_length=64)


class NotificationWebhookAckResponse(BaseModel):
    status: Literal["processed", "duplicate_ignored"]
    provider_event_id: str


# ---------------------------------------------------------------------------
# Grievances & Escalations
# ---------------------------------------------------------------------------
class GrievanceCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    category: GRIEVANCE_CATEGORIES
    subject: str = Field(..., min_length=5, max_length=200)
    description: str = Field(..., min_length=15, max_length=4000)
    priority: GRIEVANCE_PRIORITY = "normal"
    related_claim_id: UUID | None = None
    related_policy_id: UUID | None = None
    related_payment_id: UUID | None = None
    related_ticket_id: UUID | None = None
    idempotency_key: str = Field(..., min_length=8, max_length=128)


class GrievanceMessageCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    message: str = Field(..., min_length=2, max_length=4000)


class GrievanceAttachmentCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    document_id: UUID | None = None
    file_name: str = Field(..., min_length=1, max_length=200)
    mime_type: str = Field(..., min_length=3, max_length=80)
    size_bytes: int = Field(..., ge=1, le=25 * 1024 * 1024)


class GrievanceEscalateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    reason: str = Field(..., min_length=10, max_length=2000)


class GrievanceFeedbackRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    rating: int = Field(..., ge=1, le=5)
    comment: str | None = Field(default=None, max_length=1500)


class GrievanceEventResponse(BaseModel):
    id: UUID
    event_type: str
    from_status: str | None = None
    to_status: str | None = None
    actor_type: str
    description: str
    created_at: datetime


class GrievanceMessageResponse(BaseModel):
    id: UUID
    sender_type: str
    message: str
    created_at: datetime


class GrievanceAttachmentResponse(BaseModel):
    id: UUID
    document_id: UUID | None = None
    file_name: str
    mime_type: str
    size_bytes: int
    created_at: datetime


class GrievanceSummaryResponse(BaseModel):
    id: UUID
    grievance_reference: str
    category: str
    subject: str
    status: str
    priority: str
    escalation_level: str
    external_insurer_status: str
    sla_due_at: datetime | None = None
    created_at: datetime
    updated_at: datetime


class GrievanceDetailResponse(BaseModel):
    id: UUID
    grievance_reference: str
    category: str
    subject: str
    description: str
    status: str
    priority: str
    escalation_level: str
    grievance_officer_team: str | None = None
    external_insurer_status: str
    external_insurer_status_note: str
    external_insurer_reference: str | None = None
    related_claim_id: UUID | None = None
    related_policy_id: UUID | None = None
    related_payment_id: UUID | None = None
    related_ticket_id: UUID | None = None
    sla_due_at: datetime | None = None
    acknowledged_at: datetime | None = None
    escalated_at: datetime | None = None
    resolved_at: datetime | None = None
    closed_at: datetime | None = None
    resolution_summary: str | None = None
    feedback_rating: int | None = None
    feedback_comment: str | None = None
    created_at: datetime
    updated_at: datetime
    events: list[GrievanceEventResponse]
    messages: list[GrievanceMessageResponse]
    attachments: list[GrievanceAttachmentResponse]


class GrievanceListResponse(BaseModel):
    items: list[GrievanceSummaryResponse]
    total_count: int
    regulator_guidance: dict[str, str]


# ---------------------------------------------------------------------------
# Insurance Education (Glossary, Accident Guidance, Comparison)
# ---------------------------------------------------------------------------
class GlossaryEntryResponse(BaseModel):
    slug: str
    term: str
    term_ta: str
    category: str
    plain_english_summary: str
    plain_tamil_summary: str
    example: str
    source_note: str


class AccidentGuidanceStepResponse(BaseModel):
    step_number: int
    title: str
    title_ta: str
    checklist: list[str]
    checklist_ta: list[str]
    safety_note: str


class PolicyComparisonRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    policy_ids: list[UUID] = Field(..., min_length=2, max_length=3)

    @field_validator("policy_ids")
    @classmethod
    def ensure_unique_ids(cls, value: list[UUID]) -> list[UUID]:
        if len(set(value)) != len(value):
            raise ValueError("Policy IDs for comparison must be distinct.")
        return value


class PolicyComparisonItemResponse(BaseModel):
    policy_id: UUID
    policy_number: str
    insurer_name: str
    policy_type: str
    status: str
    idv_paise: int
    premium_paise: int
    deductible_paise: int | None = None
    ncb_percent: int | None = None
    add_ons: list[str]
    start_date: str | None = None
    end_date: str | None = None
    provenance_note: str


class PolicyComparisonResponse(BaseModel):
    items: list[PolicyComparisonItemResponse]
    disclaimer: str


# ---------------------------------------------------------------------------
# Accessibility & Language Preferences, Privacy/Consent & Account Deletion
# ---------------------------------------------------------------------------
class CustomerSettingsResponse(BaseModel):
    preferred_language: LANGUAGE_TYPES
    text_size: TEXT_SIZE_TYPES
    high_contrast: bool
    reduced_motion: bool
    screen_reader_hints: bool
    date_format: str
    currency_display: str
    updated_at: datetime


class CustomerSettingsUpdateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    preferred_language: LANGUAGE_TYPES | None = None
    text_size: TEXT_SIZE_TYPES | None = None
    high_contrast: bool | None = None
    reduced_motion: bool | None = None
    screen_reader_hints: bool | None = None
    date_format: Literal["DD/MM/YYYY", "YYYY-MM-DD"] | None = None


class PrivacyOverviewResponse(BaseModel):
    privacy_policy_version: str
    terms_of_service_version: str
    data_categories_collected: list[dict[str, str]]
    consents: list[dict[str, Any]]
    active_deletion_request: dict[str, Any] | None = None
    recent_privacy_requests: list[dict[str, Any]]


class PrivacyRequestCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    request_type: PRIVACY_REQUEST_TYPES
    reason: str | None = Field(default=None, max_length=1500)


class AccountDeletionRequestCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    reason: str = Field(..., min_length=5, max_length=1500)
    confirm_phrase: str = Field(..., min_length=6, max_length=40)


class DeletionHoldResponse(BaseModel):
    id: UUID
    hold_type: str
    resource_type: str
    resource_id: UUID | None = None
    reason: str
    is_blocking: bool


class PrivacyRequestResponse(BaseModel):
    id: UUID
    request_reference: str
    request_type: str
    status: str
    reason: str | None = None
    hold_summary: str | None = None
    holds: list[DeletionHoldResponse]
    requested_at: datetime
    completed_at: datetime | None = None
    cancelled_at: datetime | None = None
