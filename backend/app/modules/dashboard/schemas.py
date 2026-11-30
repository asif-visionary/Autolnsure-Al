"""Strict Pydantic response schemas for Customer Dashboard, Activity Feed, and Notifications Preview."""

from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel

from app.modules.customers.schemas import ProfileCompletionSummary


class AccountOverviewSummary(BaseModel):
    user_id: UUID
    display_name: str | None
    first_name: str | None
    last_name: str | None
    email: str | None
    email_verification_status: Literal["verified", "pending"]
    phone_e164: str | None
    phone_verification_status: Literal["verified", "pending"]
    account_created_at: datetime
    onboarding_completed: bool
    onboarding_step: int
    has_avatar: bool
    avatar_url: str | None
    avatar_url_expires_at: datetime | None
    profile_completion: ProfileCompletionSummary


class DashboardStatistics(BaseModel):
    active_policy_count: int
    vehicle_count: int
    total_claim_count: int
    pending_claim_count: int
    policy_link_request_count: int
    verified_policy_link_count: int


class ActivePolicySummaryItem(BaseModel):
    policy_id: UUID
    masked_policy_number: str
    provider_name: str
    policy_type: str
    source_type: str
    vehicle_display: str
    vehicle_registration_normalized: str
    start_date: datetime
    expiry_date: datetime | None
    customer_visible_status: str
    coverage_summary: dict[str, Any] | None
    renewal_eligibility: str


class RenewalReminderItem(BaseModel):
    policy_id: UUID
    masked_policy_number: str
    provider_name: str
    vehicle_display: str
    expiry_date: datetime | None
    days_remaining: int | None
    reminder_category: str
    reminder_status: str
    action_available: bool
    action_route: str | None
    unavailable_reason: str | None


class CustomerActivityItem(BaseModel):
    activity_id: UUID
    event_type: str
    description: str
    created_at: datetime
    related_resource_type: str | None
    related_resource_id: UUID | None
    target_route: str | None


class ActivityFeedPageResponse(BaseModel):
    items: list[CustomerActivityItem]
    next_cursor: str | None
    has_more: bool
    total_returned: int
    generated_at: datetime


class NotificationPreviewItem(BaseModel):
    notification_id: UUID
    title: str
    description: str
    read_status: Literal["read", "unread"]
    read_at: datetime | None
    created_at: datetime
    action_url: str | None
    event_type: str


class NotificationsPreviewSection(BaseModel):
    unread_count: int
    items: list[NotificationPreviewItem]
    generated_at: datetime


class MarkNotificationReadResponse(BaseModel):
    notification: NotificationPreviewItem
    unread_count: int


class QuickActionItem(BaseModel):
    action_id: str
    label: str
    description: str
    route: str
    available: bool
    disabled_reason: str | None
    category: Literal["policies", "vehicles", "claims", "payments", "documents", "support", "ai", "profile"]


SectionState = Literal["ok", "empty", "unavailable"]


class DashboardSummaryResponse(BaseModel):
    account_overview: AccountOverviewSummary
    statistics: DashboardStatistics | None
    active_policies: list[ActivePolicySummaryItem] | None
    renewal_reminders: list[RenewalReminderItem] | None
    recent_activities: list[CustomerActivityItem] | None
    recent_activities_next_cursor: str | None = None
    recent_activities_has_more: bool = False
    notifications_preview: NotificationsPreviewSection | None
    quick_actions: list[QuickActionItem]
    section_states: dict[str, SectionState]
    section_errors: dict[str, str]
    generated_at: datetime
