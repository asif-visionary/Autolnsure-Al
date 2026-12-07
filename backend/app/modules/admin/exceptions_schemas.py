from __future__ import annotations

from datetime import datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel, Field


class ExceptionMetricBucket(BaseModel):
    key: str
    label: str
    count: int


class OperationalExceptionsOverviewResponse(BaseModel):
    generated_at: datetime
    total_exceptions: int
    open_count: int
    unassigned_count: int
    in_progress_count: int
    overdue_count: int
    high_priority_count: int
    escalated_count: int
    resolved_count: int
    closed_count: int
    by_severity: list[ExceptionMetricBucket]
    by_category: list[ExceptionMetricBucket]
    by_insurance_type: list[ExceptionMetricBucket]


class OperationalExceptionItem(BaseModel):
    id: UUID
    exception_reference: str
    claim_id: UUID | None = None
    claim_reference: str | None = None
    insurance_type: str
    exception_category: str
    exception_code: str
    title: str
    description: str
    severity: str
    exception_status: str
    assigned_staff_id: UUID | None = None
    assigned_staff_name: str | None = None
    assigned_department_id: UUID | None = None
    assigned_department_name: str | None = None
    due_at: datetime | None = None
    is_overdue: bool = False
    detected_at: datetime
    acknowledged_at: datetime | None = None
    escalated_at: datetime | None = None
    resolved_at: datetime | None = None
    closed_at: datetime | None = None
    current_escalation_level: int
    detection_rule_version: int
    resolution_summary: str | None = None
    version: int
    created_at: datetime
    updated_at: datetime


class OperationalExceptionListResponse(BaseModel):
    generated_at: datetime
    total: int
    page: int
    page_size: int
    items: list[OperationalExceptionItem]


class ExceptionAssignmentHistoryItem(BaseModel):
    id: UUID
    previous_staff_id: UUID | None = None
    previous_staff_name: str | None = None
    staff_user_id: UUID
    staff_name: str
    department_id: UUID | None = None
    assigned_by_id: UUID
    assigned_by_name: str
    assignment_type: str
    reason: str
    is_current: bool
    assigned_at: datetime


class ExceptionEscalationItem(BaseModel):
    id: UUID
    escalation_level: int
    escalated_by_id: UUID
    escalated_by_name: str
    target_staff_id: UUID | None = None
    target_staff_name: str | None = None
    target_role: str
    reason: str
    status: str
    acknowledged_at: datetime | None = None
    resolved_at: datetime | None = None
    created_at: datetime


class ExceptionAuditEventItem(BaseModel):
    id: UUID
    exception_id: UUID
    claim_id: UUID | None = None
    actor_user_id: UUID | None = None
    actor_role: str
    action: str
    previous_state: str | None = None
    new_state: str | None = None
    reason: str
    source: str
    correlation_id: str
    details_json: dict[str, Any]
    occurred_at: datetime


class OperationalExceptionDetailResponse(BaseModel):
    exception: OperationalExceptionItem
    assignments: list[ExceptionAssignmentHistoryItem]
    escalations: list[ExceptionEscalationItem]
    events: list[ExceptionAuditEventItem]


class EligibleAssigneeItem(BaseModel):
    staff_user_id: UUID
    full_name: str
    role: str
    department_id: UUID | None = None
    department_name: str | None = None
    active_claim_assignments: int
    open_exceptions: int
    is_active: bool


class ExceptionRuleItem(BaseModel):
    id: UUID
    rule_code: str
    name: str
    exception_category: str
    insurance_type: str
    severity: str
    threshold_minutes: int
    escalation_delay_minutes: int
    is_enabled: bool
    rule_version: int
    description: str
    updated_at: datetime


class ExceptionCreateRequest(BaseModel):
    claim_id: UUID | None = None
    claim_reference: str | None = Field(default=None, max_length=64)
    insurance_type: str = Field(default="motor", max_length=16)
    exception_category: str = Field(..., max_length=32)
    exception_code: str = Field(..., min_length=2, max_length=64)
    title: str = Field(..., min_length=3, max_length=200)
    description: str = Field(default="", max_length=2000)
    severity: str = Field(default="medium")
    due_at: datetime | None = None


class ExceptionAssignRequest(BaseModel):
    staff_user_id: UUID
    department_id: UUID | None = None
    reason: str = Field(..., min_length=3, max_length=500)
    expected_version: int | None = None


class ExceptionEscalateRequest(BaseModel):
    target_staff_id: UUID | None = None
    target_role: str = Field(default="operations_supervisor", max_length=64)
    escalation_level: int = Field(default=1, ge=1, le=3)
    reason: str = Field(..., min_length=5, max_length=1000)


class ExceptionStatusUpdateRequest(BaseModel):
    new_status: str
    reason: str = Field(default="", max_length=1000)


class ExceptionResolveRequest(BaseModel):
    resolution_summary: str = Field(..., min_length=5, max_length=2000)


class ExceptionReopenRequest(BaseModel):
    reason: str = Field(..., min_length=5, max_length=1000)


class ExceptionRuleCreateRequest(BaseModel):
    rule_code: str = Field(..., min_length=3, max_length=64)
    name: str = Field(..., min_length=3, max_length=160)
    exception_category: str
    insurance_type: str = Field(default="all")
    severity: str = Field(default="medium")
    threshold_minutes: int = Field(default=60, ge=1, le=43200)
    escalation_delay_minutes: int = Field(default=120, ge=1, le=43200)
    is_enabled: bool = True
    description: str = Field(default="", max_length=1000)


class ExceptionRuleUpdateRequest(BaseModel):
    severity: str | None = None
    threshold_minutes: int | None = Field(default=None, ge=1, le=43200)
    escalation_delay_minutes: int | None = Field(default=None, ge=1, le=43200)
    is_enabled: bool | None = None
    description: str | None = Field(default=None, max_length=1000)


class ExceptionDetectionRunResponse(BaseModel):
    detected_created: int
    evaluated_claims: int
    rules_applied: int
    ran_at: datetime
