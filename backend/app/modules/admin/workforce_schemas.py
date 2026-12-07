from __future__ import annotations

from datetime import datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel, Field


class AdminStaffDirectoryItem(BaseModel):
    staff_id: UUID
    employee_code: str
    full_name: str
    work_email: str
    role: str
    role_display_name: str
    department_id: UUID | None = None
    department_name: str | None = None
    designation_id: UUID | None = None
    designation_title: str | None = None
    insurance_scope: str
    employment_status: str
    account_status: str
    availability_status: str
    is_available: bool
    maximum_active_assignments: int | None = None
    active_claims: int
    open_exceptions: int
    pending_tasks: int
    workload_percentage: float | None = None
    joined_at: datetime
    last_login_at: datetime | None = None


class AdminStaffDirectoryResponse(BaseModel):
    total: int
    page: int
    page_size: int
    items: list[AdminStaffDirectoryItem]


class AdminStaffAuditEventItem(BaseModel):
    id: UUID
    actor_id: UUID
    actor_role: str
    action: str
    resource_type: str
    resource_id: str
    details_json: dict[str, Any]
    created_at: datetime


class AdminStaffDetailResponse(BaseModel):
    staff: AdminStaffDirectoryItem
    permissions: list[str]
    history: list[AdminStaffAuditEventItem]


class AdminStaffProfileUpdateRequest(BaseModel):
    full_name: str | None = Field(default=None, min_length=2, max_length=120)
    department_id: UUID | None = None
    designation_id: UUID | None = None
    insurance_scope: str | None = None


class AdminStaffRoleUpdateRequest(BaseModel):
    new_role: str
    reason: str = Field(..., min_length=3, max_length=500)


class AdminStaffAvailabilityUpdateRequest(BaseModel):
    availability_status: str
    is_available: bool
    reason: str = Field(default="", max_length=500)


class AdminStaffCapacityUpdateRequest(BaseModel):
    maximum_active_assignments: int = Field(..., ge=1, le=200)
    reason: str = Field(default="", max_length=500)


class AdminDepartmentUpdateRequest(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=120)
    description: str | None = Field(default=None, max_length=500)
    is_active: bool | None = None


class AdminDepartmentMemberRequest(BaseModel):
    staff_user_id: UUID
    reason: str = Field(default="Department membership update", max_length=500)


class AdminDepartmentDetailResponse(BaseModel):
    id: UUID
    code: str
    name: str
    description: str
    is_active: bool
    staff_count: int
    active_claims: int
    open_exceptions: int
    members: list[AdminStaffDirectoryItem]


class PermissionCatalogItem(BaseModel):
    code: str
    module: str
    description: str


class AdminWorkloadOverviewResponse(BaseModel):
    generated_at: datetime
    total_staff: int
    active_staff: int
    available_staff: int
    assigned_claims: int
    open_exceptions: int
    pending_tasks: int
    unassigned_claims: int
    unassigned_exceptions: int


class DepartmentWorkloadItem(BaseModel):
    department_id: UUID
    code: str
    name: str
    is_active: bool
    staff_count: int
    active_claims: int
    open_exceptions: int


class UnassignedWorkItem(BaseModel):
    work_type: str
    id: UUID
    reference: str
    insurance_type: str
    status_or_severity: str
    created_at: datetime
