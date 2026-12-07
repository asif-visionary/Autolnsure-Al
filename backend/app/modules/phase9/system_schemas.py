"""Pydantic schemas for System-Wide Notifications, Templates, and Admin Delivery Monitoring."""

from __future__ import annotations

from datetime import datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel, Field


class SystemNotificationItem(BaseModel):
    id: UUID
    portal_scope: str  # customer | staff
    category: str
    severity: str
    title: str
    body: str
    action_url: str | None = None
    related_entity_type: str | None = None
    related_entity_id: UUID | None = None
    is_read: bool
    read_at: datetime | None = None
    created_at: datetime


class SystemNotificationListResponse(BaseModel):
    unread_count: int
    items: list[SystemNotificationItem]


class UnreadCountResponse(BaseModel):
    unread_count: int


class NotificationTemplateCreateRequest(BaseModel):
    template_code: str = Field(min_length=2, max_length=80)
    event_type: str = Field(min_length=2, max_length=64)
    channel: str = Field(default="in_app", pattern="^(in_app|email|sms|whatsapp)$")
    language: str = Field(default="en", min_length=2, max_length=12)
    subject: str = Field(min_length=2, max_length=180)
    body: str = Field(min_length=2, max_length=4000)
    supported_variables: list[str] = Field(default_factory=list)
    is_active: bool = True


class NotificationTemplateUpdateRequest(BaseModel):
    subject: str | None = Field(default=None, min_length=2, max_length=180)
    body: str | None = Field(default=None, min_length=2, max_length=4000)
    supported_variables: list[str] | None = None
    is_active: bool | None = None


class NotificationTemplateItem(BaseModel):
    id: UUID
    template_code: str
    event_type: str
    channel: str
    language: str
    subject: str
    body: str
    supported_variables: list[str]
    version: int
    is_active: bool
    created_at: datetime
    updated_at: datetime


class SystemEventDispatchRequest(BaseModel):
    event_type: str = Field(min_length=2, max_length=64)
    recipient_scope: str = Field(pattern="^(customer|staff|admin|super_admin)$")
    recipient_user_id: UUID | None = None
    claim_id: UUID | None = None
    category: str = Field(default="claims", max_length=48)
    severity: str = Field(default="info", pattern="^(info|warning|urgent)$")
    is_critical: bool = False
    language: str = Field(default="en", max_length=12)
    action_url: str | None = Field(default=None, max_length=255)
    dedup_key: str = Field(min_length=3, max_length=128)
    variables: dict[str, Any] = Field(default_factory=dict)


class SystemEventDispatchResponse(BaseModel):
    event_type: str
    recipients_notified: int
    outbox_created: int
    suppressed_or_skipped: int


class ChannelProviderStatusItem(BaseModel):
    channel: str
    configured: bool
    status: str  # CONFIGURED | NOT_CONFIGURED
    provider_mode: str


class AdminOutboxDeliveryItem(BaseModel):
    id: UUID
    customer_id: UUID
    channel: str
    event_type: str
    category: str
    is_critical: bool
    title: str
    status: str
    provider_name: str | None
    provider_message_id: str | None
    failure_reason: str | None
    created_at: datetime
    dispatched_at: datetime | None
    delivered_at: datetime | None


class AdminDeliveryOverviewResponse(BaseModel):
    generated_at: datetime
    total_outbox: int
    queued_count: int
    sent_count: int
    delivered_count: int
    failed_count: int
    unavailable_count: int
    suppressed_count: int
    channels: list[ChannelProviderStatusItem]
    recent_items: list[AdminOutboxDeliveryItem]
