"""FastAPI routes for the Admin Portal (/api/v1/admin/*) and Super Admin Portal (/api/v1/super-admin/*)."""

from datetime import datetime
from typing import Any
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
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
