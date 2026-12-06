"""Pydantic v2 schemas for the Admin Portal and Super Admin Portal."""

from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, EmailStr, Field

# ---------------------------------------------------------------------------
# 1. Admin Dashboard & Analytics
# ---------------------------------------------------------------------------


class AdminDashboardKpis(BaseModel):
    total_customers: int
    active_staff: int
    active_policies: int
    applications_under_review: int
    pending_claims: int
    escalated_claims: int
    documents_awaiting_verification: int
    failed_payments: int
    active_ai_services: int


class AdminAnalyticsBreakdowns(BaseModel):
    policies_by_category: dict[str, int]
    claims_by_category: dict[str, int]
    applications_by_status: dict[str, int]
    staff_by_role: dict[str, int]
    payments_by_status: dict[str, int]


class AdminDashboardResponse(BaseModel):
    kpis: AdminDashboardKpis
    breakdowns: AdminAnalyticsBreakdowns
    recent_audit_events: list[dict[str, Any]]
    active_announcements: list["AdminAnnouncementItem"]


# ---------------------------------------------------------------------------
# 2. Customers, Departments, Designations & Roles Matrix
# ---------------------------------------------------------------------------


class AdminCustomerItem(BaseModel):
    id: UUID
    display_name: str | None
    city: str | None
    state: str | None
    preferred_language: str
    account_status: str
    mfa_enrolled: bool
    onboarding_completed: bool
    policies_count: int
    claims_count: int
    created_at: datetime


class AdminCustomerStatusRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    account_status: Literal["active", "suspended", "disabled"]
    reason: str = Field(min_length=5, max_length=500)


class DepartmentItem(BaseModel):
    id: UUID
    code: str
    name: str
    description: str
    is_active: bool
    created_at: datetime


class DepartmentCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    code: str = Field(min_length=2, max_length=64, pattern="^[a-z0-9_]+$")
    name: str = Field(min_length=2, max_length=120)
    description: str = Field(default="", max_length=500)


class DesignationItem(BaseModel):
    id: UUID
    code: str
    title: str
    level: int


class DesignationCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    code: str = Field(min_length=2, max_length=64, pattern="^[a-z0-9_]+$")
    title: str = Field(min_length=2, max_length=120)
    level: int = Field(default=1, ge=1, le=20)


class RoleMatrixItem(BaseModel):
    role_code: str
    role_name: str
    requires_mfa: bool
    permissions: list[str]
    assigned_users_count: int


class RolePermissionsUpdateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    permissions: list[str] = Field(min_length=1, max_length=100)
    reason: str = Field(min_length=5, max_length=500)


# ---------------------------------------------------------------------------
# 3. Insurance Products Governance (Motor, Health, Life)
# ---------------------------------------------------------------------------


class AdminProductItem(BaseModel):
    id: UUID
    insurance_type: Literal["motor", "health", "life"]
    code: str
    name: str
    insurer_name: str
    category: str
    status: str
    source_reference: str
    last_verified_date: str
    is_active: bool


class MotorProductCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    code: str = Field(min_length=3, max_length=64)
    name: str = Field(min_length=3, max_length=160)
    insurer_name: str = Field(min_length=2, max_length=120)
    vehicle_category: Literal["two_wheeler", "private_car", "commercial_ltv", "commercial_htv"] = "private_car"
    policy_type: str = Field(default="comprehensive", max_length=32)
    base_premium_paise: int = Field(ge=100_00)
    coverage_summary: str = Field(default="", max_length=2000)
    exclusions: list[str] = Field(default_factory=list)
    document_version: str = Field(default="v1.0", max_length=32)
    source_reference: str = Field(default="IRDAI", max_length=200)


class ProductStatusUpdateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: Literal["draft", "pending_approval", "published", "archived"]
    reason: str = Field(min_length=5, max_length=500)


# ---------------------------------------------------------------------------
# 4. Claim & Application Oversight
# ---------------------------------------------------------------------------


class AdminClaimReassignRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    assigned_to_id: UUID
    insurance_type: Literal["motor", "health", "life"] = "motor"
    reason: str = Field(min_length=5, max_length=500)


# ---------------------------------------------------------------------------
# 5. AI & Agent Operations
# ---------------------------------------------------------------------------


class AIAgentConfigItem(BaseModel):
    id: UUID
    agent_code: str
    name: str
    domain: str
    model_name: str
    prompt_version: str
    allowed_tools: list[str]
    is_active: bool
    requires_human_approval: bool


class AIAgentUpdateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    model_name: Literal["qwen3.5:4b", "qwen3:4b", "gemma3:4b"] | None = None
    prompt_version: str | None = Field(default=None, max_length=32)
    allowed_tools: list[str] | None = None
    is_active: bool | None = None
    requires_human_approval: bool | None = None


class AIOperationsStatusResponse(BaseModel):
    provider: str
    ollama_base_url: str
    available_models: list[str]
    agents: list[AIAgentConfigItem]
    total_copilot_runs: int
    avg_latency_ms: float
    pending_human_approvals: int


# ---------------------------------------------------------------------------
# 6. Announcements, Settings & Approvals
# ---------------------------------------------------------------------------


class AdminAnnouncementItem(BaseModel):
    id: UUID
    title: str
    body: str
    audience: str
    severity: str
    is_active: bool
    created_at: datetime


class AdminAnnouncementCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str = Field(min_length=3, max_length=180)
    body: str = Field(min_length=5, max_length=2000)
    audience: Literal["all_staff", "admins", "customers", "all_users"] = "all_staff"
    severity: Literal["info", "warning", "critical", "maintenance"] = "info"


class FeatureFlagItem(BaseModel):
    id: UUID
    flag_key: str
    name: str
    description: str
    enabled: bool
    environment: str
    updated_at: datetime


class FeatureFlagUpdateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str | None = Field(default=None, max_length=120)
    description: str | None = Field(default=None, max_length=500)
    enabled: bool
    environment: Literal["all", "local", "staging", "production"] = "all"


class ConfigVersionItem(BaseModel):
    id: UUID
    config_key: str
    category: str
    version: int
    value_json: dict[str, Any]
    description: str
    is_active: bool
    requires_super_admin: bool
    created_at: datetime


class ConfigUpdateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    config_key: str = Field(min_length=2, max_length=96)
    category: str = Field(default="general", max_length=48)
    value_json: dict[str, Any]
    description: str = Field(default="", max_length=500)
    requires_super_admin: bool = False


class ApprovalRequestItem(BaseModel):
    id: UUID
    request_type: str
    resource_type: str
    resource_id: str
    summary: str
    status: str
    requested_by: UUID
    reviewed_by: UUID | None
    review_note: str | None
    created_at: datetime


class ApprovalDecisionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    decision: Literal["approved", "rejected"]
    note: str = Field(min_length=3, max_length=500)


# ---------------------------------------------------------------------------
# 7. Super Admin Governance & System Health
# ---------------------------------------------------------------------------


class SuperAdminDashboardResponse(BaseModel):
    total_customers: int
    total_employees: int
    admin_accounts: int
    super_admin_accounts: int
    active_insurance_products: int
    active_policies: int
    pending_approvals: int
    security_alerts_count: int
    system_health: dict[str, Any]


class SuperAdminInviteAdminRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    email: EmailStr
    full_name: str = Field(min_length=2, max_length=150)
    role_code: Literal["admin", "super_admin"] = "admin"


class SuperAdminRevokeRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    reason: str = Field(min_length=5, max_length=500)
