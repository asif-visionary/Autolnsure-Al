"""Pydantic schemas for Admin SLA Monitoring & Operational Performance Analytics."""

from __future__ import annotations

from datetime import datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel, Field, model_validator


class DurationStats(BaseModel):
    sample_count: int = 0
    avg_seconds: float | None = None
    median_seconds: float | None = None
    p90_seconds: float | None = None
    p95_seconds: float | None = None
    min_seconds: int | None = None
    max_seconds: int | None = None
    availability_note: str | None = None


class SLAPolicyCreateRequest(BaseModel):
    policy_code: str = Field(min_length=2, max_length=64)
    name: str = Field(min_length=2, max_length=160)
    sla_category: str = Field(min_length=2, max_length=64)
    insurance_type: str = Field(default="all", pattern="^(all|motor|health|life)$")
    workflow_stage: str = Field(min_length=2, max_length=64)
    target_minutes: int = Field(gt=0, le=525600)
    warning_threshold_minutes: int = Field(gt=0, le=525600)
    clock_type: str = Field(default="calendar", pattern="^(calendar|business_hours)$")
    start_event: str = Field(min_length=2, max_length=64)
    stop_event: str = Field(min_length=2, max_length=64)
    pause_conditions: list[str] = Field(default_factory=list)
    is_active: bool = True

    @model_validator(mode="after")
    def _validate_warning_threshold(self) -> SLAPolicyCreateRequest:
        if self.warning_threshold_minutes > self.target_minutes:
            raise ValueError("warning_threshold_minutes must be <= target_minutes")
        return self


class SLAPolicyUpdateRequest(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=160)
    target_minutes: int | None = Field(default=None, gt=0, le=525600)
    warning_threshold_minutes: int | None = Field(default=None, gt=0, le=525600)
    clock_type: str | None = Field(default=None, pattern="^(calendar|business_hours)$")
    pause_conditions: list[str] | None = None
    is_active: bool | None = None
    reason: str = Field(default="Policy threshold updated", max_length=500)


class SLAPolicyItem(BaseModel):
    id: UUID
    policy_code: str
    name: str
    sla_category: str
    insurance_type: str
    workflow_stage: str
    target_minutes: int
    warning_threshold_minutes: int
    clock_type: str
    start_event: str
    stop_event: str
    pause_conditions: list[str]
    policy_version: int
    is_active: bool
    effective_from: datetime
    created_at: datetime
    updated_at: datetime


class SLAClockEventItem(BaseModel):
    id: UUID
    event_type: str
    reason: str
    actor_user_id: UUID | None
    metadata: dict[str, Any]
    occurred_at: datetime


class SLAMeasurementItem(BaseModel):
    id: UUID
    policy_id: UUID | None
    policy_version: int
    target_minutes_snapshot: int
    warning_threshold_minutes_snapshot: int
    claim_id: UUID
    claim_reference: str
    insurance_type: str
    sla_category: str
    clock_status: str
    started_at: datetime | None
    paused_at: datetime | None
    accumulated_pause_seconds: int
    stopped_at: datetime | None
    due_at: datetime | None
    elapsed_seconds: int
    is_breached: bool
    breached_at: datetime | None
    department_id: UUID | None
    assigned_staff_id: UUID | None
    attempt_number: int
    created_at: datetime
    updated_at: datetime


class SLAMeasurementDetailResponse(BaseModel):
    measurement: SLAMeasurementItem
    events: list[SLAClockEventItem]


class SLAClockActionRequest(BaseModel):
    reason: str = Field(min_length=2, max_length=500)


class SLAEvaluationRunResponse(BaseModel):
    evaluated_at: datetime
    policies_evaluated: int
    measurements_created: int
    measurements_updated: int
    breaches_detected: int
    exceptions_created: int


class StagePerformanceItem(BaseModel):
    stage_key: str
    stage_label: str
    insurance_type: str
    stats: DurationStats
    backlog_count: int
    sla_evaluated_count: int
    sla_compliant_count: int
    sla_breached_count: int
    sla_no_policy_count: int
    sla_compliance_pct: float | None
    clock_type_note: str = "calendar_time"


class InsuranceModuleSummary(BaseModel):
    insurance_type: str
    total_claims: int
    completed_claims: int
    pending_claims: int
    overall_processing_stats: DurationStats
    pending_age_stats: DurationStats
    sla_evaluated_count: int
    sla_compliant_count: int
    sla_breached_count: int
    sla_no_policy_count: int
    sla_compliance_pct: float | None


class PerformanceOverviewResponse(BaseModel):
    generated_at: datetime
    clock_type_note: str = "Calendar time elapsed (UTC)"
    insurance_type_filter: str
    total_claims: int
    completed_claims: int
    pending_claims: int
    overall_processing_stats: DurationStats
    pending_age_stats: DurationStats
    sla_evaluated_count: int
    sla_compliant_count: int
    sla_breached_count: int
    sla_at_risk_count: int
    sla_paused_count: int
    sla_no_policy_count: int
    sla_compliance_pct: float | None
    active_bottlenecks_count: int
    modules: list[InsuranceModuleSummary]


class SLASummaryResponse(BaseModel):
    generated_at: datetime
    total_measurements: int
    evaluated_for_compliance: int
    compliant_count: int
    breached_count: int
    at_risk_count: int
    paused_count: int
    running_count: int
    compliance_pct: float | None
    denominator_note: str
    measurements: list[SLAMeasurementItem]


class ProcessingTimesResponse(BaseModel):
    generated_at: datetime
    insurance_type_filter: str
    overall: DurationStats
    pending_age: DurationStats
    by_module: list[InsuranceModuleSummary]


class DepartmentPerformanceItem(BaseModel):
    department_id: UUID | None
    department_name: str
    staff_count: int
    active_assignments: int
    completed_assignments: int
    turnaround_stats: DurationStats
    sla_evaluated_count: int
    sla_breached_count: int
    sla_compliance_pct: float | None


class StaffWorkloadAnalyticsItem(BaseModel):
    staff_user_id: UUID
    full_name: str
    role: str
    department_name: str | None
    availability_status: str
    active_assignments: int
    maximum_active_assignments: int
    utilization_pct: float | None
    completed_assignments: int
    avg_acknowledgement_seconds: float | None
    avg_turnaround_seconds: float | None
    breached_sla_count: int


class OperationalBottleneckItem(BaseModel):
    id: UUID
    bottleneck_reference: str
    workflow_stage: str
    department_id: UUID | None
    department_name: str | None
    insurance_type: str
    affected_count: int
    median_wait_seconds: int
    p90_wait_seconds: int
    breach_rate_pct: float
    rule_version: str
    recommendation: str
    status: str
    detected_at: datetime
    resolved_at: datetime | None


class BottleneckDetectionRequest(BaseModel):
    min_sample_size: int = Field(default=3, ge=1, le=1000)
    breach_rate_threshold_pct: float = Field(default=20.0, ge=0.0, le=100.0)
    p90_wait_threshold_seconds: int = Field(default=14400, ge=60, le=31536000)
