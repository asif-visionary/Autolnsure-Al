"""FastAPI routes for the Admin Portal (/api/v1/admin/*) and Super Admin Portal (/api/v1/super-admin/*)."""

from datetime import datetime
from typing import Any
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.modules.admin.exceptions_schemas import (
    EligibleAssigneeItem,
    ExceptionAssignRequest,
    ExceptionAuditEventItem,
    ExceptionCreateRequest,
    ExceptionDetectionRunResponse,
    ExceptionEscalateRequest,
    ExceptionReopenRequest,
    ExceptionResolveRequest,
    ExceptionRuleCreateRequest,
    ExceptionRuleItem,
    ExceptionRuleUpdateRequest,
    ExceptionStatusUpdateRequest,
    OperationalExceptionDetailResponse,
    OperationalExceptionListResponse,
    OperationalExceptionsOverviewResponse,
)
from app.modules.admin.exceptions_service import OperationalExceptionsService
from app.modules.admin.reporting_schemas import (
    AdminClaimsReportListResponse,
    AdminDecisionsReportResponse,
    AdminReportsOverviewResponse,
    AdminSettlementsReportResponse,
    AdminStatusDistributionResponse,
    AdminSubmissionTrendsResponse,
)
from app.modules.admin.reporting_service import AdminReportingService
from app.modules.admin.schemas import (
    AdminAnnouncementCreateRequest,
    AdminAnnouncementItem,
    AdminClaimReassignRequest,
    AdminCustomerItem,
    AdminCustomerStatusRequest,
    AdminDashboardResponse,
    AdminProductItem,
    AIAgentConfigItem,
    AIAgentUpdateRequest,
    AIOperationsStatusResponse,
    ApprovalDecisionRequest,
    ApprovalRequestItem,
    ConfigUpdateRequest,
    ConfigVersionItem,
    DepartmentCreateRequest,
    DepartmentItem,
    DesignationCreateRequest,
    DesignationItem,
    FeatureFlagItem,
    FeatureFlagUpdateRequest,
    MotorProductCreateRequest,
    ProductStatusUpdateRequest,
    RoleMatrixItem,
    RolePermissionsUpdateRequest,
    SuperAdminDashboardResponse,
    SuperAdminInviteAdminRequest,
    SuperAdminRevokeRequest,
)
from app.modules.admin.service import AdminPortalService
from app.modules.admin.sla_schemas import (
    BottleneckDetectionRequest,
    DepartmentPerformanceItem,
    OperationalBottleneckItem,
    PerformanceOverviewResponse,
    ProcessingTimesResponse,
    SLAClockActionRequest,
    SLAEvaluationRunResponse,
    SLAMeasurementDetailResponse,
    SLAPolicyCreateRequest,
    SLAPolicyItem,
    SLAPolicyUpdateRequest,
    SLASummaryResponse,
    StaffWorkloadAnalyticsItem,
    StagePerformanceItem,
)
from app.modules.admin.sla_service import SLAPerformanceService
from app.modules.admin.super_admin_schemas import (
    AdminDirectoryItem,
    AdminStatusUpdateRequest,
    BackgroundJobHealthItem,
    BackupOversightResponse,
    GlobalAuditItem,
    IntegrationStatusItem,
    MaintenanceWindowCreateRequest,
    MaintenanceWindowItem,
    MaintenanceWindowUpdateRequest,
    PlatformAlertItem,
    PlatformAlertUpdateRequest,
    PlatformOverviewResponse,
    SecurityIncidentCreateRequest,
    SecurityIncidentItem,
    SecurityIncidentUpdateRequest,
    SecurityOverviewResponse,
)
from app.modules.admin.super_admin_service import SuperAdminGovernanceService
from app.modules.admin.workforce_schemas import (
    AdminDepartmentDetailResponse,
    AdminDepartmentMemberRequest,
    AdminDepartmentUpdateRequest,
    AdminStaffAuditEventItem,
    AdminStaffAvailabilityUpdateRequest,
    AdminStaffCapacityUpdateRequest,
    AdminStaffDetailResponse,
    AdminStaffDirectoryResponse,
    AdminStaffProfileUpdateRequest,
    AdminStaffRoleUpdateRequest,
    AdminWorkloadOverviewResponse,
    DepartmentWorkloadItem,
    PermissionCatalogItem,
    UnassignedWorkItem,
)
from app.modules.admin.workforce_service import AdminWorkforceService
from app.modules.staff.assignment_service import StaffAssignmentService
from app.modules.staff.rbac import StaffPrincipal, require_staff_permissions

router = APIRouter(tags=["Admin & Super Admin Portals"])


# ---------------------------------------------------------------------------
# ADMIN PORTAL (/api/v1/admin/*)
# ---------------------------------------------------------------------------


@router.get("/admin/dashboard", response_model=AdminDashboardResponse)
async def get_admin_dashboard(
    _staff: StaffPrincipal = Depends(require_staff_permissions("admin.staff.manage")),
    db: AsyncSession = Depends(get_db),
) -> AdminDashboardResponse:
    return await AdminPortalService(db).get_admin_dashboard()


@router.get("/admin/customers", response_model=list[AdminCustomerItem])
async def list_admin_customers(
    q: str = Query(default=""),
    limit: int = Query(default=50, ge=1, le=200),
    _staff: StaffPrincipal = Depends(require_staff_permissions("admin.customers.manage")),
    db: AsyncSession = Depends(get_db),
) -> list[AdminCustomerItem]:
    return await AdminPortalService(db).list_customers(query=q, limit=limit)


@router.patch("/admin/customers/{customer_id}/status", response_model=AdminCustomerItem)
async def update_admin_customer_status(
    customer_id: UUID,
    payload: AdminCustomerStatusRequest,
    staff: StaffPrincipal = Depends(require_staff_permissions("admin.customers.manage")),
    db: AsyncSession = Depends(get_db),
) -> AdminCustomerItem:
    return await AdminPortalService(db).update_customer_status(staff, customer_id, payload)


@router.get("/admin/departments", response_model=list[DepartmentItem])
async def list_departments(
    _staff: StaffPrincipal = Depends(require_staff_permissions("admin.departments.manage")),
    db: AsyncSession = Depends(get_db),
) -> list[DepartmentItem]:
    return await AdminPortalService(db).list_departments()


@router.post("/admin/departments", response_model=DepartmentItem, status_code=status.HTTP_201_CREATED)
async def create_department(
    payload: DepartmentCreateRequest,
    staff: StaffPrincipal = Depends(require_staff_permissions("admin.departments.manage")),
    db: AsyncSession = Depends(get_db),
) -> DepartmentItem:
    return await AdminPortalService(db).create_department(staff, payload)


@router.get("/admin/designations", response_model=list[DesignationItem])
async def list_designations(
    _staff: StaffPrincipal = Depends(require_staff_permissions("admin.departments.manage")),
    db: AsyncSession = Depends(get_db),
) -> list[DesignationItem]:
    return await AdminPortalService(db).list_designations()


@router.post("/admin/designations", response_model=DesignationItem, status_code=status.HTTP_201_CREATED)
async def create_designation(
    payload: DesignationCreateRequest,
    staff: StaffPrincipal = Depends(require_staff_permissions("admin.departments.manage")),
    db: AsyncSession = Depends(get_db),
) -> DesignationItem:
    return await AdminPortalService(db).create_designation(staff, payload)


@router.get("/admin/roles", response_model=list[RoleMatrixItem])
async def get_roles_matrix(
    _staff: StaffPrincipal = Depends(require_staff_permissions("admin.roles.manage")),
    db: AsyncSession = Depends(get_db),
) -> list[RoleMatrixItem]:
    return await AdminPortalService(db).get_roles_matrix()


@router.put("/admin/roles/{role_code}/permissions", response_model=RoleMatrixItem)
async def update_role_permissions(
    role_code: str,
    payload: RolePermissionsUpdateRequest,
    staff: StaffPrincipal = Depends(require_staff_permissions("admin.roles.manage")),
    db: AsyncSession = Depends(get_db),
) -> RoleMatrixItem:
    return await AdminPortalService(db).update_role_permissions(staff, role_code, payload)


@router.get("/admin/products", response_model=list[AdminProductItem])
async def list_admin_products(
    _staff: StaffPrincipal = Depends(require_staff_permissions("admin.products.manage")),
    db: AsyncSession = Depends(get_db),
) -> list[AdminProductItem]:
    return await AdminPortalService(db).list_all_products()


@router.post("/admin/products/motor", response_model=AdminProductItem, status_code=status.HTTP_201_CREATED)
async def create_motor_product(
    payload: MotorProductCreateRequest,
    staff: StaffPrincipal = Depends(require_staff_permissions("admin.products.manage")),
    db: AsyncSession = Depends(get_db),
) -> AdminProductItem:
    return await AdminPortalService(db).create_motor_product(staff, payload)


@router.patch("/admin/products/motor/{product_id}/status", response_model=AdminProductItem)
async def update_motor_product_status(
    product_id: UUID,
    payload: ProductStatusUpdateRequest,
    staff: StaffPrincipal = Depends(require_staff_permissions("admin.products.manage")),
    db: AsyncSession = Depends(get_db),
) -> AdminProductItem:
    return await AdminPortalService(db).update_motor_product_status(staff, product_id, payload)


@router.post("/admin/claims/{claim_id}/reassign")
async def reassign_claim_task(
    claim_id: UUID,
    payload: AdminClaimReassignRequest,
    staff: StaffPrincipal = Depends(require_staff_permissions("admin.staff.manage")),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    return await AdminPortalService(db).reassign_claim_task(staff, claim_id, payload)


@router.get("/admin/ai/status", response_model=AIOperationsStatusResponse)
async def get_ai_operations_status(
    _staff: StaffPrincipal = Depends(require_staff_permissions("admin.ai.manage")),
    db: AsyncSession = Depends(get_db),
) -> AIOperationsStatusResponse:
    return await AdminPortalService(db).get_ai_operations_status()


@router.put("/admin/ai/agents/{agent_code}", response_model=AIAgentConfigItem)
async def update_ai_agent(
    agent_code: str,
    payload: AIAgentUpdateRequest,
    staff: StaffPrincipal = Depends(require_staff_permissions("admin.ai.manage")),
    db: AsyncSession = Depends(get_db),
) -> AIAgentConfigItem:
    return await AdminPortalService(db).update_ai_agent(staff, agent_code, payload)


@router.post("/admin/announcements", response_model=AdminAnnouncementItem, status_code=status.HTTP_201_CREATED)
async def create_admin_announcement(
    payload: AdminAnnouncementCreateRequest,
    staff: StaffPrincipal = Depends(require_staff_permissions("admin.settings.manage")),
    db: AsyncSession = Depends(get_db),
) -> AdminAnnouncementItem:
    return await AdminPortalService(db).create_announcement(staff, payload)


@router.get("/admin/settings/versions", response_model=list[ConfigVersionItem])
async def list_admin_config_versions(
    _staff: StaffPrincipal = Depends(require_staff_permissions("admin.settings.manage")),
    db: AsyncSession = Depends(get_db),
) -> list[ConfigVersionItem]:
    return await AdminPortalService(db).list_config_versions()


@router.post("/admin/settings/versions", response_model=ConfigVersionItem, status_code=status.HTTP_201_CREATED)
async def create_admin_config_version(
    payload: ConfigUpdateRequest,
    staff: StaffPrincipal = Depends(require_staff_permissions("admin.settings.manage")),
    db: AsyncSession = Depends(get_db),
) -> ConfigVersionItem:
    return await AdminPortalService(db).upsert_config_version(staff, payload)


# ---------------------------------------------------------------------------
# SUPER ADMIN PORTAL (/api/v1/super-admin/*)
# ---------------------------------------------------------------------------


@router.get("/super-admin/dashboard", response_model=SuperAdminDashboardResponse)
async def get_super_admin_dashboard(
    _staff: StaffPrincipal = Depends(require_staff_permissions("super_admin.system_health.read")),
    db: AsyncSession = Depends(get_db),
) -> SuperAdminDashboardResponse:
    return await AdminPortalService(db).get_super_admin_dashboard()


@router.post("/super-admin/admins/invite", status_code=status.HTTP_201_CREATED)
async def invite_privileged_admin(
    payload: SuperAdminInviteAdminRequest,
    staff: StaffPrincipal = Depends(require_staff_permissions("super_admin.admins.manage")),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    return await AdminPortalService(db).invite_privileged_admin(staff, payload)


@router.post("/super-admin/admins/{user_id}/revoke")
async def emergency_revoke_admin(
    user_id: UUID,
    payload: SuperAdminRevokeRequest,
    staff: StaffPrincipal = Depends(require_staff_permissions("super_admin.security.manage")),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    return await AdminPortalService(db).emergency_revoke_admin(staff, user_id, payload)


@router.get("/super-admin/feature-flags", response_model=list[FeatureFlagItem])
async def list_super_admin_feature_flags(
    _staff: StaffPrincipal = Depends(require_staff_permissions("super_admin.config.manage")),
    db: AsyncSession = Depends(get_db),
) -> list[FeatureFlagItem]:
    return await AdminPortalService(db).list_feature_flags()


@router.put("/super-admin/feature-flags/{flag_key}", response_model=FeatureFlagItem)
async def upsert_super_admin_feature_flag(
    flag_key: str,
    payload: FeatureFlagUpdateRequest,
    staff: StaffPrincipal = Depends(require_staff_permissions("super_admin.config.manage")),
    db: AsyncSession = Depends(get_db),
) -> FeatureFlagItem:
    return await AdminPortalService(db).upsert_feature_flag(staff, flag_key, payload)


@router.get("/super-admin/approvals", response_model=list[ApprovalRequestItem])
async def list_super_admin_approvals(
    _staff: StaffPrincipal = Depends(require_staff_permissions("super_admin.approvals.manage")),
    db: AsyncSession = Depends(get_db),
) -> list[ApprovalRequestItem]:
    return await AdminPortalService(db).list_approval_requests()


@router.post("/super-admin/approvals/{request_id}/decide", response_model=ApprovalRequestItem)
async def decide_super_admin_approval(
    request_id: UUID,
    payload: ApprovalDecisionRequest,
    staff: StaffPrincipal = Depends(require_staff_permissions("super_admin.approvals.manage")),
    db: AsyncSession = Depends(get_db),
) -> ApprovalRequestItem:
    return await AdminPortalService(db).decide_approval_request(staff, request_id, payload)


# ---------------------------------------------------------------------------
# ADMIN & SUPERVISOR ASSIGNMENT MANAGEMENT (/api/v1/admin/assignments*)
# ---------------------------------------------------------------------------


@router.get("/admin/assignments")
async def list_admin_assignments(
    limit: int = Query(default=100, ge=1, le=200),
    _staff: StaffPrincipal = Depends(require_staff_permissions("tasks.assign.team")),
    db: AsyncSession = Depends(get_db),
) -> list[dict[str, Any]]:
    return await StaffAssignmentService(db).list_admin_assignments(unassigned_only=False, limit=limit)


@router.get("/admin/assignments/unassigned")
async def list_unassigned_claims(
    limit: int = Query(default=100, ge=1, le=200),
    _staff: StaffPrincipal = Depends(require_staff_permissions("tasks.assign.team")),
    db: AsyncSession = Depends(get_db),
) -> list[dict[str, Any]]:
    return await StaffAssignmentService(db).list_admin_assignments(unassigned_only=True, limit=limit)


@router.post("/admin/assignments/manual")
async def manual_assign_claim(
    claim_id: UUID = Query(...),
    staff_user_id: UUID = Query(...),
    reason: str = Query(..., min_length=3, max_length=500),
    priority: str = Query(default="medium"),
    staff: StaffPrincipal = Depends(require_staff_permissions("tasks.assign.team")),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    return await StaffAssignmentService(db).manual_assign_claim(
        staff,
        claim_id=claim_id,
        target_staff_id=staff_user_id,
        reason=reason,
        priority=priority,
    )


@router.post("/admin/assignments/{assignment_id}/reassign")
async def reassign_claim_assignment(
    assignment_id: UUID,
    staff_user_id: UUID = Query(...),
    reason: str = Query(..., min_length=3, max_length=500),
    staff: StaffPrincipal = Depends(require_staff_permissions("tasks.assign.team")),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    return await StaffAssignmentService(db).reassign_assignment(
        staff,
        assignment_id=assignment_id,
        target_staff_id=staff_user_id,
        reason=reason,
    )


@router.get("/admin/staff/workload")
async def get_admin_staff_workload(
    _staff: StaffPrincipal = Depends(require_staff_permissions("tasks.assign.team")),
    db: AsyncSession = Depends(get_db),
) -> list[dict[str, Any]]:
    return await StaffAssignmentService(db).get_staff_workload()


# ---------------------------------------------------------------------------
# ADMIN STAFF, DEPARTMENT, ROLE & WORKLOAD MANAGEMENT
# ---------------------------------------------------------------------------


@router.get("/admin/staff", response_model=AdminStaffDirectoryResponse)
async def list_admin_staff_directory(
    search: str | None = Query(default=None),
    role: str | None = Query(default=None),
    department_id: UUID | None = Query(default=None),
    account_status: str | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=200),
    _staff: StaffPrincipal = Depends(require_staff_permissions("admin.staff.manage")),
    db: AsyncSession = Depends(get_db),
) -> AdminStaffDirectoryResponse:
    return await AdminWorkforceService(db).list_staff_directory(
        search=search,
        role=role,
        department_id=department_id,
        account_status=account_status,
        page=page,
        page_size=page_size,
    )


@router.get("/admin/staff/{staff_id}", response_model=AdminStaffDetailResponse)
async def get_admin_staff_detail(
    staff_id: UUID,
    _staff: StaffPrincipal = Depends(require_staff_permissions("admin.staff.manage")),
    db: AsyncSession = Depends(get_db),
) -> AdminStaffDetailResponse:
    return await AdminWorkforceService(db).get_staff_detail(staff_id)


@router.patch("/admin/staff/{staff_id}", response_model=AdminStaffDetailResponse)
async def update_admin_staff_profile(
    staff_id: UUID,
    payload: AdminStaffProfileUpdateRequest,
    staff: StaffPrincipal = Depends(require_staff_permissions("admin.staff.manage")),
    db: AsyncSession = Depends(get_db),
) -> AdminStaffDetailResponse:
    return await AdminWorkforceService(db).update_staff_profile(staff, staff_id, payload)


@router.patch("/admin/staff/{staff_id}/role", response_model=AdminStaffDetailResponse)
async def update_admin_staff_role(
    staff_id: UUID,
    payload: AdminStaffRoleUpdateRequest,
    staff: StaffPrincipal = Depends(require_staff_permissions("admin.roles.manage")),
    db: AsyncSession = Depends(get_db),
) -> AdminStaffDetailResponse:
    return await AdminWorkforceService(db).update_staff_role(staff, staff_id, payload)


@router.patch("/admin/staff/{staff_id}/availability", response_model=AdminStaffDetailResponse)
async def update_admin_staff_availability(
    staff_id: UUID,
    payload: AdminStaffAvailabilityUpdateRequest,
    staff: StaffPrincipal = Depends(require_staff_permissions("admin.staff.manage")),
    db: AsyncSession = Depends(get_db),
) -> AdminStaffDetailResponse:
    return await AdminWorkforceService(db).update_staff_availability(staff, staff_id, payload)


@router.patch("/admin/staff/{staff_id}/capacity", response_model=AdminStaffDetailResponse)
async def update_admin_staff_capacity(
    staff_id: UUID,
    payload: AdminStaffCapacityUpdateRequest,
    staff: StaffPrincipal = Depends(require_staff_permissions("admin.staff.manage")),
    db: AsyncSession = Depends(get_db),
) -> AdminStaffDetailResponse:
    return await AdminWorkforceService(db).update_staff_capacity(staff, staff_id, payload)


@router.get("/admin/staff/{staff_id}/history", response_model=list[AdminStaffAuditEventItem])
async def get_admin_staff_history(
    staff_id: UUID,
    _staff: StaffPrincipal = Depends(require_staff_permissions("admin.audit.read")),
    db: AsyncSession = Depends(get_db),
) -> list[AdminStaffAuditEventItem]:
    detail = await AdminWorkforceService(db).get_staff_detail(staff_id)
    return detail.history


@router.get("/admin/departments/{department_id}", response_model=AdminDepartmentDetailResponse)
async def get_admin_department_detail(
    department_id: UUID,
    _staff: StaffPrincipal = Depends(require_staff_permissions("admin.departments.manage")),
    db: AsyncSession = Depends(get_db),
) -> AdminDepartmentDetailResponse:
    return await AdminWorkforceService(db).get_department_detail(department_id)


@router.patch("/admin/departments/{department_id}", response_model=AdminDepartmentDetailResponse)
async def update_admin_department(
    department_id: UUID,
    payload: AdminDepartmentUpdateRequest,
    staff: StaffPrincipal = Depends(require_staff_permissions("admin.departments.manage")),
    db: AsyncSession = Depends(get_db),
) -> AdminDepartmentDetailResponse:
    return await AdminWorkforceService(db).update_department(staff, department_id, payload)


@router.post("/admin/departments/{department_id}/members", response_model=AdminDepartmentDetailResponse)
async def add_admin_department_member(
    department_id: UUID,
    payload: AdminDepartmentMemberRequest,
    staff: StaffPrincipal = Depends(require_staff_permissions("admin.departments.manage")),
    db: AsyncSession = Depends(get_db),
) -> AdminDepartmentDetailResponse:
    return await AdminWorkforceService(db).add_department_member(staff, department_id, payload)


@router.delete(
    "/admin/departments/{department_id}/members/{staff_id}",
    response_model=AdminDepartmentDetailResponse,
)
async def remove_admin_department_member(
    department_id: UUID,
    staff_id: UUID,
    staff: StaffPrincipal = Depends(require_staff_permissions("admin.departments.manage")),
    db: AsyncSession = Depends(get_db),
) -> AdminDepartmentDetailResponse:
    return await AdminWorkforceService(db).remove_department_member(staff, department_id, staff_id)


@router.get("/admin/permissions", response_model=list[PermissionCatalogItem])
async def list_admin_permissions(
    _staff: StaffPrincipal = Depends(require_staff_permissions("admin.roles.manage")),
    db: AsyncSession = Depends(get_db),
) -> list[PermissionCatalogItem]:
    return await AdminWorkforceService(db).list_permissions_catalog()


@router.get("/admin/workload/overview", response_model=AdminWorkloadOverviewResponse)
async def get_admin_workload_overview(
    _staff: StaffPrincipal = Depends(require_staff_permissions("tasks.assign.team")),
    db: AsyncSession = Depends(get_db),
) -> AdminWorkloadOverviewResponse:
    return await AdminWorkforceService(db).get_workload_overview()


@router.get("/admin/workload/departments", response_model=list[DepartmentWorkloadItem])
async def list_admin_department_workloads(
    _staff: StaffPrincipal = Depends(require_staff_permissions("tasks.assign.team")),
    db: AsyncSession = Depends(get_db),
) -> list[DepartmentWorkloadItem]:
    return await AdminWorkforceService(db).list_department_workloads()


@router.get("/admin/workload/unassigned", response_model=list[UnassignedWorkItem])
async def list_admin_unassigned_work(
    _staff: StaffPrincipal = Depends(require_staff_permissions("tasks.assign.team")),
    db: AsyncSession = Depends(get_db),
) -> list[UnassignedWorkItem]:
    return await AdminWorkforceService(db).list_unassigned_work()


# ---------------------------------------------------------------------------
# ADMIN OPERATIONS MONITORING & CLAIM REPORTING (/api/v1/admin/reports/*)
# ---------------------------------------------------------------------------


@router.get("/admin/reports/overview", response_model=AdminReportsOverviewResponse)
async def get_admin_reports_overview(
    insurance_type: str | None = Query(default=None),
    date_from: datetime | None = Query(default=None),
    date_to: datetime | None = Query(default=None),
    _staff: StaffPrincipal = Depends(require_staff_permissions("admin.staff.manage", "reports.read")),
    db: AsyncSession = Depends(get_db),
) -> AdminReportsOverviewResponse:
    return await AdminReportingService(db).get_overview(
        insurance_type=insurance_type,
        date_from=date_from,
        date_to=date_to,
    )


@router.get("/admin/reports/claims", response_model=AdminClaimsReportListResponse)
async def list_admin_claim_reports(
    insurance_type: str | None = Query(default=None),
    claim_status: str | None = Query(default=None),
    assignment_status: str | None = Query(default=None),
    search: str | None = Query(default=None),
    date_from: datetime | None = Query(default=None),
    date_to: datetime | None = Query(default=None),
    sort: str = Query(default="newest"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=200),
    _staff: StaffPrincipal = Depends(require_staff_permissions("admin.staff.manage", "reports.read")),
    db: AsyncSession = Depends(get_db),
) -> AdminClaimsReportListResponse:
    return await AdminReportingService(db).list_claims(
        insurance_type=insurance_type,
        claim_status=claim_status,
        assignment_status=assignment_status,
        search=search,
        date_from=date_from,
        date_to=date_to,
        sort=sort,
        page=page,
        page_size=page_size,
    )


@router.get("/admin/reports/status-distribution", response_model=AdminStatusDistributionResponse)
async def get_admin_status_distribution(
    insurance_type: str | None = Query(default=None),
    date_from: datetime | None = Query(default=None),
    date_to: datetime | None = Query(default=None),
    _staff: StaffPrincipal = Depends(require_staff_permissions("admin.staff.manage", "reports.read")),
    db: AsyncSession = Depends(get_db),
) -> AdminStatusDistributionResponse:
    return await AdminReportingService(db).get_status_distribution(
        insurance_type=insurance_type,
        date_from=date_from,
        date_to=date_to,
    )


@router.get("/admin/reports/submission-trends", response_model=AdminSubmissionTrendsResponse)
async def get_admin_submission_trends(
    granularity: str = Query(default="daily"),
    insurance_type: str | None = Query(default=None),
    date_from: datetime | None = Query(default=None),
    date_to: datetime | None = Query(default=None),
    _staff: StaffPrincipal = Depends(require_staff_permissions("admin.staff.manage", "reports.read")),
    db: AsyncSession = Depends(get_db),
) -> AdminSubmissionTrendsResponse:
    return await AdminReportingService(db).get_submission_trends(
        granularity=granularity,
        insurance_type=insurance_type,
        date_from=date_from,
        date_to=date_to,
    )


@router.get("/admin/reports/pending", response_model=AdminClaimsReportListResponse)
async def get_admin_pending_claims_report(
    insurance_type: str | None = Query(default=None),
    search: str | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=200),
    _staff: StaffPrincipal = Depends(require_staff_permissions("admin.staff.manage", "reports.read")),
    db: AsyncSession = Depends(get_db),
) -> AdminClaimsReportListResponse:
    return await AdminReportingService(db).list_pending_claims(
        insurance_type=insurance_type,
        search=search,
        page=page,
        page_size=page_size,
    )


@router.get("/admin/reports/decisions", response_model=AdminDecisionsReportResponse)
async def get_admin_decisions_report(
    date_from: datetime | None = Query(default=None),
    date_to: datetime | None = Query(default=None),
    limit: int = Query(default=100, ge=1, le=200),
    _staff: StaffPrincipal = Depends(require_staff_permissions("admin.staff.manage", "reports.read")),
    db: AsyncSession = Depends(get_db),
) -> AdminDecisionsReportResponse:
    return await AdminReportingService(db).get_decisions_report(
        date_from=date_from,
        date_to=date_to,
        limit=limit,
    )


@router.get("/admin/reports/settlements", response_model=AdminSettlementsReportResponse)
async def get_admin_settlements_report(
    date_from: datetime | None = Query(default=None),
    date_to: datetime | None = Query(default=None),
    limit: int = Query(default=100, ge=1, le=200),
    _staff: StaffPrincipal = Depends(require_staff_permissions("admin.staff.manage", "reports.read")),
    db: AsyncSession = Depends(get_db),
) -> AdminSettlementsReportResponse:
    return await AdminReportingService(db).get_settlements_report(
        date_from=date_from,
        date_to=date_to,
        limit=limit,
    )


@router.get("/admin/reports/claims/export")
async def export_admin_claims_csv(
    insurance_type: str | None = Query(default=None),
    claim_status: str | None = Query(default=None),
    assignment_status: str | None = Query(default=None),
    search: str | None = Query(default=None),
    date_from: datetime | None = Query(default=None),
    date_to: datetime | None = Query(default=None),
    staff: StaffPrincipal = Depends(require_staff_permissions("admin.staff.manage", "reports.read")),
    db: AsyncSession = Depends(get_db),
) -> Response:
    csv_text = await AdminReportingService(db).export_claims_csv(
        staff,
        insurance_type=insurance_type,
        claim_status=claim_status,
        assignment_status=assignment_status,
        search=search,
        date_from=date_from,
        date_to=date_to,
    )
    return Response(
        content=csv_text,
        media_type="text/csv; charset=utf-8",
        headers={
            "Content-Disposition": 'attachment; filename="admin-claims-report.csv"',
            "Cache-Control": "no-store",
        },
    )


# ---------------------------------------------------------------------------
# ADMIN OPERATIONAL EXCEPTIONS MANAGEMENT & ESCALATION (/api/v1/admin/exceptions*)
# ---------------------------------------------------------------------------


@router.get("/admin/exceptions/overview", response_model=OperationalExceptionsOverviewResponse)
async def get_admin_exceptions_overview(
    _staff: StaffPrincipal = Depends(require_staff_permissions("exceptions.read", "reports.read")),
    db: AsyncSession = Depends(get_db),
) -> OperationalExceptionsOverviewResponse:
    return await OperationalExceptionsService(db).get_overview()


@router.post("/admin/exceptions/detect", response_model=ExceptionDetectionRunResponse)
async def run_admin_exception_detection(
    _staff: StaffPrincipal = Depends(require_staff_permissions("exceptions.read", "tasks.assign.team")),
    db: AsyncSession = Depends(get_db),
) -> ExceptionDetectionRunResponse:
    return await OperationalExceptionsService(db).run_detection()


@router.get("/admin/exceptions/eligible-assignees", response_model=list[EligibleAssigneeItem])
async def list_eligible_exception_assignees(
    _staff: StaffPrincipal = Depends(require_staff_permissions("exceptions.assign")),
    db: AsyncSession = Depends(get_db),
) -> list[EligibleAssigneeItem]:
    return await OperationalExceptionsService(db).list_eligible_assignees()


@router.get("/admin/exceptions/rules", response_model=list[ExceptionRuleItem])
async def list_admin_exception_rules(
    _staff: StaffPrincipal = Depends(require_staff_permissions("exceptions.rules.read")),
    db: AsyncSession = Depends(get_db),
) -> list[ExceptionRuleItem]:
    return await OperationalExceptionsService(db).list_rules()


@router.post(
    "/admin/exceptions/rules",
    response_model=ExceptionRuleItem,
    status_code=status.HTTP_201_CREATED,
)
async def create_admin_exception_rule(
    payload: ExceptionRuleCreateRequest,
    staff: StaffPrincipal = Depends(require_staff_permissions("exceptions.rules.manage")),
    db: AsyncSession = Depends(get_db),
) -> ExceptionRuleItem:
    return await OperationalExceptionsService(db).create_rule(staff, payload)


@router.patch("/admin/exceptions/rules/{rule_id}", response_model=ExceptionRuleItem)
async def update_admin_exception_rule(
    rule_id: UUID,
    payload: ExceptionRuleUpdateRequest,
    staff: StaffPrincipal = Depends(require_staff_permissions("exceptions.rules.manage")),
    db: AsyncSession = Depends(get_db),
) -> ExceptionRuleItem:
    return await OperationalExceptionsService(db).update_rule(staff, rule_id, payload)


@router.get("/admin/exceptions", response_model=OperationalExceptionListResponse)
async def list_admin_exceptions(
    search: str | None = Query(default=None),
    exception_category: str | None = Query(default=None),
    severity: str | None = Query(default=None),
    exception_status: str | None = Query(default=None),
    insurance_type: str | None = Query(default=None),
    assigned_staff_id: UUID | None = Query(default=None),
    unassigned_only: bool = Query(default=False),
    overdue_only: bool = Query(default=False),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=200),
    _staff: StaffPrincipal = Depends(require_staff_permissions("exceptions.read", "tasks.assign.team")),
    db: AsyncSession = Depends(get_db),
) -> OperationalExceptionListResponse:
    return await OperationalExceptionsService(db).list_exceptions(
        search=search,
        exception_category=exception_category,
        severity=severity,
        exception_status=exception_status,
        insurance_type=insurance_type,
        assigned_staff_id=assigned_staff_id,
        unassigned_only=unassigned_only,
        overdue_only=overdue_only,
        page=page,
        page_size=page_size,
    )


@router.post(
    "/admin/exceptions",
    response_model=OperationalExceptionDetailResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_admin_exception(
    payload: ExceptionCreateRequest,
    staff: StaffPrincipal = Depends(require_staff_permissions("exceptions.create")),
    db: AsyncSession = Depends(get_db),
) -> OperationalExceptionDetailResponse:
    return await OperationalExceptionsService(db).create_manual_exception(staff, payload)


@router.get("/admin/exceptions/{exception_id}", response_model=OperationalExceptionDetailResponse)
async def get_admin_exception_detail(
    exception_id: UUID,
    _staff: StaffPrincipal = Depends(require_staff_permissions("exceptions.read", "tasks.assign.team")),
    db: AsyncSession = Depends(get_db),
) -> OperationalExceptionDetailResponse:
    return await OperationalExceptionsService(db).get_exception_detail(exception_id)


@router.get("/admin/exceptions/{exception_id}/history", response_model=list[ExceptionAuditEventItem])
async def get_admin_exception_history(
    exception_id: UUID,
    _staff: StaffPrincipal = Depends(require_staff_permissions("exceptions.history.read")),
    db: AsyncSession = Depends(get_db),
) -> list[ExceptionAuditEventItem]:
    detail = await OperationalExceptionsService(db).get_exception_detail(exception_id)
    return detail.events


@router.post("/admin/exceptions/{exception_id}/assign", response_model=OperationalExceptionDetailResponse)
async def assign_admin_exception(
    exception_id: UUID,
    payload: ExceptionAssignRequest,
    staff: StaffPrincipal = Depends(require_staff_permissions("exceptions.assign")),
    db: AsyncSession = Depends(get_db),
) -> OperationalExceptionDetailResponse:
    return await OperationalExceptionsService(db).assign_exception(staff, exception_id, payload)


@router.post("/admin/exceptions/{exception_id}/reassign", response_model=OperationalExceptionDetailResponse)
async def reassign_admin_exception(
    exception_id: UUID,
    payload: ExceptionAssignRequest,
    staff: StaffPrincipal = Depends(require_staff_permissions("exceptions.reassign")),
    db: AsyncSession = Depends(get_db),
) -> OperationalExceptionDetailResponse:
    return await OperationalExceptionsService(db).reassign_exception(staff, exception_id, payload)


@router.post("/admin/exceptions/{exception_id}/escalate", response_model=OperationalExceptionDetailResponse)
async def escalate_admin_exception(
    exception_id: UUID,
    payload: ExceptionEscalateRequest,
    staff: StaffPrincipal = Depends(require_staff_permissions("exceptions.escalate")),
    db: AsyncSession = Depends(get_db),
) -> OperationalExceptionDetailResponse:
    return await OperationalExceptionsService(db).escalate_exception(staff, exception_id, payload)


@router.patch("/admin/exceptions/{exception_id}/status", response_model=OperationalExceptionDetailResponse)
async def update_admin_exception_status(
    exception_id: UUID,
    payload: ExceptionStatusUpdateRequest,
    staff: StaffPrincipal = Depends(require_staff_permissions("exceptions.read", "tasks.assign.team")),
    db: AsyncSession = Depends(get_db),
) -> OperationalExceptionDetailResponse:
    return await OperationalExceptionsService(db).update_status(staff, exception_id, payload)


@router.post("/admin/exceptions/{exception_id}/resolve", response_model=OperationalExceptionDetailResponse)
async def resolve_admin_exception(
    exception_id: UUID,
    payload: ExceptionResolveRequest,
    staff: StaffPrincipal = Depends(require_staff_permissions("exceptions.resolve")),
    db: AsyncSession = Depends(get_db),
) -> OperationalExceptionDetailResponse:
    return await OperationalExceptionsService(db).resolve_exception(staff, exception_id, payload)


@router.post("/admin/exceptions/{exception_id}/close", response_model=OperationalExceptionDetailResponse)
async def close_admin_exception(
    exception_id: UUID,
    staff: StaffPrincipal = Depends(require_staff_permissions("exceptions.close")),
    db: AsyncSession = Depends(get_db),
) -> OperationalExceptionDetailResponse:
    return await OperationalExceptionsService(db).close_exception(staff, exception_id)


@router.post("/admin/exceptions/{exception_id}/reopen", response_model=OperationalExceptionDetailResponse)
async def reopen_admin_exception(
    exception_id: UUID,
    payload: ExceptionReopenRequest,
    staff: StaffPrincipal = Depends(require_staff_permissions("exceptions.reopen")),
    db: AsyncSession = Depends(get_db),
) -> OperationalExceptionDetailResponse:
    return await OperationalExceptionsService(db).reopen_exception(staff, exception_id, payload)


# ---------------------------------------------------------------------------
# STAFF PORTAL ASSIGNED EXCEPTIONS (/api/v1/staff/exceptions*)
# ---------------------------------------------------------------------------


@router.get("/staff/exceptions/my", response_model=OperationalExceptionListResponse)
async def list_my_staff_exceptions(
    staff: StaffPrincipal = Depends(require_staff_permissions("exceptions.read")),
    db: AsyncSession = Depends(get_db),
) -> OperationalExceptionListResponse:
    return await OperationalExceptionsService(db).list_exceptions(
        assigned_staff_id=staff.user_id,
        page=1,
        page_size=100,
    )


@router.post("/staff/exceptions/{exception_id}/acknowledge", response_model=OperationalExceptionDetailResponse)
async def acknowledge_my_staff_exception(
    exception_id: UUID,
    staff: StaffPrincipal = Depends(require_staff_permissions("exceptions.read")),
    db: AsyncSession = Depends(get_db),
) -> OperationalExceptionDetailResponse:
    svc = OperationalExceptionsService(db)
    detail = await svc.get_exception_detail(exception_id)
    if detail.exception.assigned_staff_id != staff.user_id and not staff.has_permission("tasks.assign.team"):
        from fastapi import HTTPException
        raise HTTPException(status_code=403, detail="Not assigned to this exception.")
    return await svc.update_status(
        staff,
        exception_id,
        ExceptionStatusUpdateRequest(new_status="ACKNOWLEDGED", reason="Acknowledged by assigned staff."),
    )


@router.post("/staff/exceptions/{exception_id}/escalate", response_model=OperationalExceptionDetailResponse)
async def escalate_my_staff_exception(
    exception_id: UUID,
    payload: ExceptionEscalateRequest,
    staff: StaffPrincipal = Depends(require_staff_permissions("exceptions.escalate")),
    db: AsyncSession = Depends(get_db),
) -> OperationalExceptionDetailResponse:
    svc = OperationalExceptionsService(db)
    detail = await svc.get_exception_detail(exception_id)
    if detail.exception.assigned_staff_id != staff.user_id and not staff.has_permission("tasks.assign.team"):
        from fastapi import HTTPException
        raise HTTPException(status_code=403, detail="Not assigned to this exception.")
    return await svc.escalate_exception(staff, exception_id, payload)


@router.post("/staff/exceptions/{exception_id}/resolve", response_model=OperationalExceptionDetailResponse)
async def resolve_my_staff_exception(
    exception_id: UUID,
    payload: ExceptionResolveRequest,
    staff: StaffPrincipal = Depends(require_staff_permissions("exceptions.resolve")),
    db: AsyncSession = Depends(get_db),
) -> OperationalExceptionDetailResponse:
    svc = OperationalExceptionsService(db)
    detail = await svc.get_exception_detail(exception_id)
    if detail.exception.assigned_staff_id != staff.user_id and not staff.has_permission("tasks.assign.team"):
        from fastapi import HTTPException
        raise HTTPException(status_code=403, detail="Not assigned to this exception.")
    return await svc.resolve_exception(staff, exception_id, payload)


# ---------------------------------------------------------------------------
# SLA Monitoring & Operational Performance Analytics Routes
# ---------------------------------------------------------------------------


@router.get("/admin/performance/overview", response_model=PerformanceOverviewResponse)
async def get_performance_overview(
    insurance_type: str = Query(default="all", pattern="^(all|motor|health|life)$"),
    _staff: StaffPrincipal = Depends(require_staff_permissions("performance.read")),
    db: AsyncSession = Depends(get_db),
) -> PerformanceOverviewResponse:
    return await SLAPerformanceService(db).get_performance_overview(insurance_type=insurance_type)


@router.get("/admin/performance/sla-summary", response_model=SLASummaryResponse)
async def get_sla_summary(
    insurance_type: str = Query(default="all", pattern="^(all|motor|health|life)$"),
    clock_status: str | None = Query(default=None),
    limit: int = Query(default=100, ge=1, le=500),
    _staff: StaffPrincipal = Depends(require_staff_permissions("sla.read")),
    db: AsyncSession = Depends(get_db),
) -> SLASummaryResponse:
    return await SLAPerformanceService(db).get_sla_summary(
        insurance_type=insurance_type, clock_status=clock_status, limit=limit
    )


@router.get("/admin/performance/processing-times", response_model=ProcessingTimesResponse)
async def get_processing_times(
    insurance_type: str = Query(default="all", pattern="^(all|motor|health|life)$"),
    _staff: StaffPrincipal = Depends(require_staff_permissions("performance.read")),
    db: AsyncSession = Depends(get_db),
) -> ProcessingTimesResponse:
    return await SLAPerformanceService(db).get_processing_times(insurance_type=insurance_type)


@router.get("/admin/performance/stages", response_model=list[StagePerformanceItem])
async def get_stage_performance(
    insurance_type: str = Query(default="all", pattern="^(all|motor|health|life)$"),
    _staff: StaffPrincipal = Depends(require_staff_permissions("performance.read")),
    db: AsyncSession = Depends(get_db),
) -> list[StagePerformanceItem]:
    return await SLAPerformanceService(db).get_stage_metrics(insurance_type=insurance_type)


@router.get("/admin/performance/departments", response_model=list[DepartmentPerformanceItem])
async def get_department_performance(
    _staff: StaffPrincipal = Depends(require_staff_permissions("performance.read_departments")),
    db: AsyncSession = Depends(get_db),
) -> list[DepartmentPerformanceItem]:
    return await SLAPerformanceService(db).get_department_performance()


@router.get("/admin/performance/staff-workload", response_model=list[StaffWorkloadAnalyticsItem])
async def get_staff_workload_analytics(
    _staff: StaffPrincipal = Depends(require_staff_permissions("performance.read_staff")),
    db: AsyncSession = Depends(get_db),
) -> list[StaffWorkloadAnalyticsItem]:
    return await SLAPerformanceService(db).get_staff_workload_analytics()


@router.get("/admin/performance/bottlenecks", response_model=list[OperationalBottleneckItem])
async def list_operational_bottlenecks(
    _staff: StaffPrincipal = Depends(require_staff_permissions("bottlenecks.read")),
    db: AsyncSession = Depends(get_db),
) -> list[OperationalBottleneckItem]:
    return await SLAPerformanceService(db).detect_and_list_bottlenecks(run_detection=False)


@router.post("/admin/performance/bottlenecks/detect", response_model=list[OperationalBottleneckItem])
async def detect_operational_bottlenecks(
    payload: BottleneckDetectionRequest | None = None,
    _staff: StaffPrincipal = Depends(require_staff_permissions("bottlenecks.manage")),
    db: AsyncSession = Depends(get_db),
) -> list[OperationalBottleneckItem]:
    return await SLAPerformanceService(db).detect_and_list_bottlenecks(
        run_detection=True, config=payload
    )


@router.post("/admin/performance/evaluate", response_model=SLAEvaluationRunResponse)
async def evaluate_sla_clocks(
    raise_exceptions: bool = Query(default=True),
    staff: StaffPrincipal = Depends(require_staff_permissions("sla.manage")),
    db: AsyncSession = Depends(get_db),
) -> SLAEvaluationRunResponse:
    return await SLAPerformanceService(db).evaluate_sla_clocks(
        staff, raise_exceptions=raise_exceptions
    )


@router.get("/admin/performance/sla/{measurement_id}", response_model=SLAMeasurementDetailResponse)
async def get_sla_measurement_detail(
    measurement_id: UUID,
    _staff: StaffPrincipal = Depends(require_staff_permissions("sla.read")),
    db: AsyncSession = Depends(get_db),
) -> SLAMeasurementDetailResponse:
    return await SLAPerformanceService(db).get_measurement_detail(measurement_id)


@router.post(
    "/admin/performance/sla/{measurement_id}/pause",
    response_model=SLAMeasurementDetailResponse,
)
async def pause_sla_measurement(
    measurement_id: UUID,
    payload: SLAClockActionRequest,
    staff: StaffPrincipal = Depends(require_staff_permissions("sla.manage")),
    db: AsyncSession = Depends(get_db),
) -> SLAMeasurementDetailResponse:
    return await SLAPerformanceService(db).pause_measurement(staff, measurement_id, payload)


@router.post(
    "/admin/performance/sla/{measurement_id}/resume",
    response_model=SLAMeasurementDetailResponse,
)
async def resume_sla_measurement(
    measurement_id: UUID,
    payload: SLAClockActionRequest,
    staff: StaffPrincipal = Depends(require_staff_permissions("sla.manage")),
    db: AsyncSession = Depends(get_db),
) -> SLAMeasurementDetailResponse:
    return await SLAPerformanceService(db).resume_measurement(staff, measurement_id, payload)


@router.post(
    "/admin/performance/sla/{measurement_id}/stop",
    response_model=SLAMeasurementDetailResponse,
)
async def stop_sla_measurement(
    measurement_id: UUID,
    payload: SLAClockActionRequest,
    staff: StaffPrincipal = Depends(require_staff_permissions("sla.manage")),
    db: AsyncSession = Depends(get_db),
) -> SLAMeasurementDetailResponse:
    return await SLAPerformanceService(db).stop_measurement(staff, measurement_id, payload)


@router.post(
    "/admin/performance/sla/{measurement_id}/reopen",
    response_model=SLAMeasurementDetailResponse,
)
async def reopen_sla_measurement(
    measurement_id: UUID,
    payload: SLAClockActionRequest,
    staff: StaffPrincipal = Depends(require_staff_permissions("sla.manage")),
    db: AsyncSession = Depends(get_db),
) -> SLAMeasurementDetailResponse:
    return await SLAPerformanceService(db).reopen_measurement(staff, measurement_id, payload)


@router.get("/admin/sla-policies", response_model=list[SLAPolicyItem])
async def list_sla_policies(
    active_only: bool = Query(default=False),
    _staff: StaffPrincipal = Depends(require_staff_permissions("sla.read")),
    db: AsyncSession = Depends(get_db),
) -> list[SLAPolicyItem]:
    return await SLAPerformanceService(db).list_policies(active_only=active_only)


@router.post(
    "/admin/sla-policies",
    response_model=SLAPolicyItem,
    status_code=status.HTTP_201_CREATED,
)
async def create_sla_policy(
    payload: SLAPolicyCreateRequest,
    staff: StaffPrincipal = Depends(require_staff_permissions("sla.manage")),
    db: AsyncSession = Depends(get_db),
) -> SLAPolicyItem:
    return await SLAPerformanceService(db).create_policy(staff, payload)


@router.patch("/admin/sla-policies/{policy_id}", response_model=SLAPolicyItem)
async def update_sla_policy(
    policy_id: UUID,
    payload: SLAPolicyUpdateRequest,
    staff: StaffPrincipal = Depends(require_staff_permissions("sla.manage")),
    db: AsyncSession = Depends(get_db),
) -> SLAPolicyItem:
    return await SLAPerformanceService(db).update_policy(staff, policy_id, payload)


# ---------------------------------------------------------------------------
# Super Admin Platform Management, Security, Health, Maintenance & Governance
# ---------------------------------------------------------------------------


@router.get("/super-admin/platform/overview", response_model=PlatformOverviewResponse)
async def get_super_admin_platform_overview(
    _staff: StaffPrincipal = Depends(require_staff_permissions("super_admin.system_health.read")),
    db: AsyncSession = Depends(get_db),
) -> PlatformOverviewResponse:
    return await SuperAdminGovernanceService(db).get_platform_overview()


@router.get("/super-admin/integrations", response_model=list[IntegrationStatusItem])
async def get_super_admin_integrations(
    _staff: StaffPrincipal = Depends(require_staff_permissions("super_admin.integrations.read")),
    db: AsyncSession = Depends(get_db),
) -> list[IntegrationStatusItem]:
    return await SuperAdminGovernanceService(db).get_integrations_health()


@router.get("/super-admin/system/jobs", response_model=list[BackgroundJobHealthItem])
async def get_super_admin_system_jobs(
    _staff: StaffPrincipal = Depends(require_staff_permissions("super_admin.system_health.read")),
    db: AsyncSession = Depends(get_db),
) -> list[BackgroundJobHealthItem]:
    return await SuperAdminGovernanceService(db).get_background_jobs_health()


@router.get("/super-admin/administrators", response_model=list[AdminDirectoryItem])
async def list_super_admin_administrators(
    _staff: StaffPrincipal = Depends(require_staff_permissions("super_admin.admins.manage")),
    db: AsyncSession = Depends(get_db),
) -> list[AdminDirectoryItem]:
    return await SuperAdminGovernanceService(db).list_administrators()


@router.patch(
    "/super-admin/administrators/{admin_id}/status",
    response_model=AdminDirectoryItem,
)
async def update_super_admin_administrator_status(
    admin_id: UUID,
    payload: AdminStatusUpdateRequest,
    staff: StaffPrincipal = Depends(require_staff_permissions("super_admin.admins.manage")),
    db: AsyncSession = Depends(get_db),
) -> AdminDirectoryItem:
    return await SuperAdminGovernanceService(db).update_administrator_status(
        staff, admin_id, payload
    )


@router.get("/super-admin/security/overview", response_model=SecurityOverviewResponse)
async def get_super_admin_security_overview(
    _staff: StaffPrincipal = Depends(require_staff_permissions("super_admin.security.manage")),
    db: AsyncSession = Depends(get_db),
) -> SecurityOverviewResponse:
    return await SuperAdminGovernanceService(db).get_security_overview()


@router.post(
    "/super-admin/security/incidents",
    response_model=SecurityIncidentItem,
    status_code=status.HTTP_201_CREATED,
)
async def create_super_admin_security_incident(
    payload: SecurityIncidentCreateRequest,
    staff: StaffPrincipal = Depends(require_staff_permissions("super_admin.security.manage")),
    db: AsyncSession = Depends(get_db),
) -> SecurityIncidentItem:
    return await SuperAdminGovernanceService(db).create_security_incident(staff, payload)


@router.patch(
    "/super-admin/security/incidents/{incident_id}",
    response_model=SecurityIncidentItem,
)
async def update_super_admin_security_incident(
    incident_id: UUID,
    payload: SecurityIncidentUpdateRequest,
    staff: StaffPrincipal = Depends(require_staff_permissions("super_admin.security.manage")),
    db: AsyncSession = Depends(get_db),
) -> SecurityIncidentItem:
    return await SuperAdminGovernanceService(db).update_security_incident(
        staff, incident_id, payload
    )


@router.get("/super-admin/maintenance", response_model=list[MaintenanceWindowItem])
async def list_super_admin_maintenance(
    _staff: StaffPrincipal = Depends(require_staff_permissions("super_admin.maintenance.manage")),
    db: AsyncSession = Depends(get_db),
) -> list[MaintenanceWindowItem]:
    return await SuperAdminGovernanceService(db).list_maintenance_windows()


@router.post(
    "/super-admin/maintenance",
    response_model=MaintenanceWindowItem,
    status_code=status.HTTP_201_CREATED,
)
async def create_super_admin_maintenance(
    payload: MaintenanceWindowCreateRequest,
    staff: StaffPrincipal = Depends(require_staff_permissions("super_admin.maintenance.manage")),
    db: AsyncSession = Depends(get_db),
) -> MaintenanceWindowItem:
    return await SuperAdminGovernanceService(db).create_maintenance_window(staff, payload)


@router.patch(
    "/super-admin/maintenance/{window_id}",
    response_model=MaintenanceWindowItem,
)
async def update_super_admin_maintenance(
    window_id: UUID,
    payload: MaintenanceWindowUpdateRequest,
    staff: StaffPrincipal = Depends(require_staff_permissions("super_admin.maintenance.manage")),
    db: AsyncSession = Depends(get_db),
) -> MaintenanceWindowItem:
    return await SuperAdminGovernanceService(db).update_maintenance_window(
        staff, window_id, payload
    )


@router.get("/super-admin/alerts", response_model=list[PlatformAlertItem])
async def list_super_admin_alerts(
    _staff: StaffPrincipal = Depends(require_staff_permissions("super_admin.system_health.read")),
    db: AsyncSession = Depends(get_db),
) -> list[PlatformAlertItem]:
    return await SuperAdminGovernanceService(db).list_platform_alerts()


@router.patch("/super-admin/alerts/{alert_id}", response_model=PlatformAlertItem)
async def update_super_admin_alert(
    alert_id: UUID,
    payload: PlatformAlertUpdateRequest,
    staff: StaffPrincipal = Depends(require_staff_permissions("super_admin.system_health.read")),
    db: AsyncSession = Depends(get_db),
) -> PlatformAlertItem:
    return await SuperAdminGovernanceService(db).update_platform_alert(staff, alert_id, payload)


@router.get("/super-admin/backups", response_model=BackupOversightResponse)
async def get_super_admin_backups(
    _staff: StaffPrincipal = Depends(require_staff_permissions("super_admin.backups.read")),
    db: AsyncSession = Depends(get_db),
) -> BackupOversightResponse:
    return await SuperAdminGovernanceService(db).get_backup_oversight()


@router.get("/super-admin/audit", response_model=list[GlobalAuditItem])
async def list_super_admin_audit(
    limit: int = Query(default=100, ge=1, le=500),
    _staff: StaffPrincipal = Depends(require_staff_permissions("super_admin.audit.read")),
    db: AsyncSession = Depends(get_db),
) -> list[GlobalAuditItem]:
    return await SuperAdminGovernanceService(db).list_global_audit_history(limit=limit)


@router.get("/super-admin/monitoring/metrics")
async def get_super_admin_monitoring_metrics(
    _staff: StaffPrincipal = Depends(require_staff_permissions("super_admin.system_health.read")),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    return await SuperAdminGovernanceService(db).get_monitoring_metrics()


@router.post("/super-admin/monitoring/evaluate-alerts")
async def evaluate_super_admin_monitoring_alerts(
    staff: StaffPrincipal = Depends(require_staff_permissions("super_admin.security.manage")),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    return await SuperAdminGovernanceService(db).evaluate_and_create_alerts(staff)
