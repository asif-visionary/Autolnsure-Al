"""Pydantic schemas for Super Admin Platform Management, Security, Health, and Governance."""

from __future__ import annotations

from datetime import datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel, Field


class IntegrationStatusItem(BaseModel):
    integration_key: str
    name: str
    category: str
    configured: bool
    enabled: bool
    status: str  # CONNECTED | CONFIGURED | DEGRADED | UNAVAILABLE | NOT_CONFIGURED | UNKNOWN
    checked_at: datetime
    safe_note: str


class BackgroundJobHealthItem(BaseModel):
    job_group: str
    pending_or_active: int
    completed: int
    failed: int


class AdminDirectoryItem(BaseModel):
    user_id: UUID
    employee_code: str
    full_name: str
    work_email: str
    role: str
    account_status: str
    employment_status: str
    mfa_required: bool
    created_at: datetime


class AdminStatusUpdateRequest(BaseModel):
    account_status: str = Field(pattern="^(active|suspended|deactivated)$")
    reason: str = Field(min_length=3, max_length=500)


class PlatformOverviewResponse(BaseModel):
    generated_at: datetime
    platform_status: str  # HEALTHY | DEGRADED | UNAVAILABLE | MAINTENANCE
    database_status: str
    database_latency_ms: float | None
    storage_status: str
    auth_status: str
    payment_status: str
    ai_runtime_status: str
    ocr_status: str
    active_admins_count: int
    active_super_admins_count: int
    open_security_incidents_count: int
    open_alerts_count: int
    active_maintenance_count: int
    integrations: list[IntegrationStatusItem]
    background_jobs: list[BackgroundJobHealthItem]


class SecurityIncidentCreateRequest(BaseModel):
    category: str = Field(min_length=2, max_length=64)
    severity: str = Field(
        default="MEDIUM", pattern="^(INFORMATIONAL|LOW|MEDIUM|HIGH|CRITICAL)$"
    )
    affected_service: str = Field(default="platform", max_length=64)
    title: str = Field(min_length=3, max_length=200)
    description: str = Field(default="", max_length=2000)


class SecurityIncidentUpdateRequest(BaseModel):
    status: str | None = Field(
        default=None,
        pattern="^(DETECTED|ACKNOWLEDGED|INVESTIGATING|CONTAINED|RESOLVED|CLOSED)$",
    )
    assigned_investigator_id: UUID | None = None
    resolution_summary: str | None = Field(default=None, max_length=2000)


class SecurityIncidentItem(BaseModel):
    id: UUID
    incident_reference: str
    category: str
    severity: str
    status: str
    affected_service: str
    title: str
    description: str
    assigned_investigator_id: UUID | None
    resolution_summary: str | None
    detected_at: datetime
    resolved_at: datetime | None


class SecurityOverviewResponse(BaseModel):
    generated_at: datetime
    mfa_enforced_for_admins: bool
    auth_provider: str
    open_incidents_count: int
    critical_or_high_count: int
    recent_failed_audits_note: str
    incidents: list[SecurityIncidentItem]


class MaintenanceWindowCreateRequest(BaseModel):
    title: str = Field(min_length=3, max_length=160)
    description: str = Field(default="", max_length=2000)
    affected_services: list[str] = Field(default_factory=list)
    scheduled_start: datetime
    scheduled_end: datetime
    enable_maintenance_mode: bool = False


class MaintenanceWindowUpdateRequest(BaseModel):
    status: str = Field(pattern="^(SCHEDULED|ACTIVE|COMPLETED|CANCELLED)$")
    maintenance_mode_enabled: bool | None = None
    reason: str = Field(default="Maintenance status updated", max_length=500)


class MaintenanceWindowItem(BaseModel):
    id: UUID
    window_reference: str
    title: str
    description: str
    affected_services: list[str]
    status: str
    maintenance_mode_enabled: bool
    scheduled_start: datetime
    scheduled_end: datetime
    created_by_id: UUID
    created_at: datetime


class PlatformAlertItem(BaseModel):
    id: UUID
    alert_reference: str
    category: str
    severity: str
    service_name: str
    message: str
    status: str
    assigned_to_id: UUID | None
    resolution_notes: str | None
    detected_at: datetime
    resolved_at: datetime | None


class PlatformAlertUpdateRequest(BaseModel):
    status: str = Field(pattern="^(OPEN|ACKNOWLEDGED|INVESTIGATING|RESOLVED|CLOSED)$")
    resolution_notes: str | None = Field(default=None, max_length=1000)


class BackupOversightResponse(BaseModel):
    checked_at: datetime
    backup_provider: str
    management_mode: str
    automated_backups_verified: bool
    last_backup_status: str
    last_backup_at: datetime | None
    note: str


class GlobalAuditItem(BaseModel):
    id: UUID
    source: str
    actor_id: UUID | None
    actor_role: str
    action: str
    resource_type: str
    resource_id: str | None
    details: dict[str, Any]
    created_at: datetime
