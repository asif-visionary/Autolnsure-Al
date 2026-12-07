"""Granular Staff RBAC matrix, permission resolution, and FastAPI dependencies."""

from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from uuid import UUID

from fastapi import Depends, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.database import get_db
from app.core.exceptions import AppError
from app.core.security import STAFF_ROLES, CurrentPrincipal, get_current_principal
from app.modules.staff.models import Department, Designation, RolePermission, StaffProfile

ROLE_DISPLAY_NAMES: dict[str, str] = {
    "claims_officer": "Claims Officer",
    "underwriter": "Underwriter",
    "document_verifier": "Document Verification Officer",
    "fraud_investigator": "Fraud and Risk Analyst",
    "customer_support": "Customer Support Executive",
    "finance_manager": "Finance Officer",
    "operations_supervisor": "Operations Supervisor",
    "admin": "Administrator",
    "super_admin": "Super Administrator",
}

PRIVILEGED_MFA_ROLES: frozenset[str] = frozenset(
    {
        "fraud_investigator",
        "finance_manager",
        "operations_supervisor",
        "admin",
        "super_admin",
    }
)

ALL_PERMISSIONS: tuple[tuple[str, str, str], ...] = (
    ("staff.dashboard.view", "dashboard", "View staff operations overview"),
    ("tasks.read.own", "tasks", "View assigned staff tasks"),
    ("tasks.write.own", "tasks", "Update own assigned tasks and notes"),
    ("tasks.assign.team", "tasks", "Assign or reassign team tasks"),
    ("claims.read", "claims", "View motor, health, and life claims"),
    ("claims.decide", "claims", "Record human claim decisions"),
    ("claims.escalate", "claims", "Escalate claims to supervisors or fraud"),
    ("applications.read", "underwriting", "View customer insurance applications"),
    ("applications.underwrite", "underwriting", "Record underwriting observations and decisions"),
    ("documents.read", "documents", "View customer documents and OCR results"),
    ("documents.verify", "documents", "Verify, reject, or correct OCR document fields"),
    ("fraud.read", "fraud", "View AI fraud alerts and risk scores"),
    ("fraud.investigate", "fraud", "Manage fraud investigation cases and outcomes"),
    ("copilot.use", "copilot", "Use InsureMate AI Staff Copilot"),
    ("customers.search", "customers", "Search scoped customer records"),
    ("support.read", "support", "View assigned support tickets and communications"),
    ("support.write", "support", "Update, escalate, and resolve support tickets"),
    ("finance.read", "finance", "View transactions, reserves, and reconciliation"),
    ("finance.refund.request", "finance", "Initiate refund requests"),
    ("finance.refund.approve", "finance", "Approve maker-checker refunds"),
    ("finance.settlement.read", "finance", "View finance settlement queue and instructions"),
    ("finance.settlement.prepare", "finance", "Prepare and submit settlement instructions and verify beneficiaries"),
    ("finance.settlement.approve", "finance", "Approve or reject settlement instructions (maker-checker)"),
    ("finance.payment.initiate", "finance", "Initiate payout instructions through configured providers"),
    ("finance.payment.read", "finance", "View payment attempts and provider transaction status"),
    ("finance.reconciliation.read", "finance", "View reconciliation batches and discrepancy items"),
    ("finance.reconciliation.import", "finance", "Import provider and bank statement records"),
    ("finance.reconciliation.execute", "finance", "Run automated settlement reconciliation"),
    ("finance.reconciliation.resolve", "finance", "Manually resolve reconciliation discrepancies"),
    ("finance.reports.export", "finance", "Export financial settlement and reconciliation reports"),
    ("supervisor.read", "supervisor", "View department workload and operational metrics"),
    ("reports.read", "reports", "View operational and analytics reports"),
    ("admin.staff.manage", "admin", "Invite, suspend, and deactivate staff accounts"),
    ("admin.roles.manage", "admin", "Assign staff roles and permissions"),
    ("admin.audit.read", "admin", "View platform and staff audit logs"),
    ("admin.customers.manage", "admin", "Manage and suspend customer accounts"),
    ("admin.departments.manage", "admin", "Create and manage departments and designations"),
    ("admin.products.manage", "admin", "Create, version, and publish insurance products"),
    ("admin.ai.manage", "admin", "Configure AI agents, models, and tool allowlists"),
    ("admin.settings.manage", "admin", "Manage general platform settings and announcements"),
    ("notifications.manage", "admin", "View system-wide notification delivery status and retry failed deliveries"),
    ("notifications.templates.manage", "admin", "Create, version, and manage notification templates"),
    ("exceptions.read", "exceptions", "View authorised operational exceptions"),
    ("exceptions.create", "exceptions", "Create manual operational exceptions"),
    ("exceptions.assign", "exceptions", "Assign operational exceptions to eligible staff"),
    ("exceptions.reassign", "exceptions", "Reassign operational exceptions"),
    ("exceptions.escalate", "exceptions", "Escalate operational exceptions"),
    ("exceptions.resolve", "exceptions", "Submit operational exception resolution"),
    ("exceptions.close", "exceptions", "Formally close resolved operational exceptions"),
    ("exceptions.reopen", "exceptions", "Reopen closed operational exceptions"),
    ("performance.read", "performance", "View overall operational performance and analytics"),
    ("performance.read_staff", "performance", "View staff workload and turnaround analytics"),
    ("performance.read_departments", "performance", "View department workload and turnaround analytics"),
    ("sla.read", "sla", "View SLA policies, clocks, and compliance metrics"),
    ("sla.manage", "sla", "Create, update, and version SLA policies and run evaluations"),
    ("bottlenecks.read", "bottlenecks", "View detected operational bottlenecks"),
    ("bottlenecks.manage", "bottlenecks", "Run bottleneck detection and update bottleneck statuses"),
    ("exceptions.rules.read", "exceptions", "View exception detection and SLA rules"),
    ("exceptions.rules.manage", "exceptions", "Configure exception detection and SLA rules"),
    ("exceptions.history.read", "exceptions", "Read operational exception audit history"),
    ("super_admin.admins.manage", "super_admin", "Manage Admin accounts and emergency revocations"),
    ("super_admin.security.manage", "super_admin", "Manage security policies, MFA, and incident controls"),
    ("super_admin.config.manage", "super_admin", "Manage global configuration versions and feature flags"),
    ("super_admin.system_health.read", "super_admin", "View platform-wide system and infrastructure health"),
    ("super_admin.approvals.manage", "super_admin", "Approve or reject privileged maker-checker requests"),
    ("super_admin.maintenance.manage", "super_admin", "Schedule and control platform maintenance windows"),
    ("super_admin.integrations.read", "super_admin", "Inspect integration configuration and health status"),
    ("super_admin.backups.read", "super_admin", "View backup and recovery oversight status"),
    ("super_admin.audit.read", "super_admin", "View global Super Admin governance audit history"),
)

ROLE_PERMISSION_MATRIX: dict[str, frozenset[str]] = {
    "claims_officer": frozenset(
        {
            "staff.dashboard.view",
            "tasks.read.own",
            "tasks.write.own",
            "claims.read",
            "claims.decide",
            "claims.escalate",
            "documents.read",
            "copilot.use",
            "reports.read",
            "exceptions.read",
            "exceptions.escalate",
            "exceptions.resolve",
            "exceptions.history.read",
        }
    ),
    "underwriter": frozenset(
        {
            "staff.dashboard.view",
            "tasks.read.own",
            "tasks.write.own",
            "applications.read",
            "applications.underwrite",
            "documents.read",
            "copilot.use",
            "reports.read",
        }
    ),
    "document_verifier": frozenset(
        {
            "staff.dashboard.view",
            "tasks.read.own",
            "tasks.write.own",
            "documents.read",
            "documents.verify",
            "claims.read",
            "applications.read",
            "copilot.use",
        }
    ),
    "fraud_investigator": frozenset(
        {
            "staff.dashboard.view",
            "tasks.read.own",
            "tasks.write.own",
            "claims.read",
            "claims.escalate",
            "documents.read",
            "fraud.read",
            "fraud.investigate",
            "copilot.use",
            "reports.read",
        }
    ),
    "customer_support": frozenset(
        {
            "staff.dashboard.view",
            "tasks.read.own",
            "tasks.write.own",
            "customers.search",
            "support.read",
            "support.write",
            "copilot.use",
        }
    ),
    "finance_manager": frozenset(
        {
            "staff.dashboard.view",
            "tasks.read.own",
            "tasks.write.own",
            "finance.read",
            "finance.refund.request",
            "finance.refund.approve",
            "finance.settlement.read",
            "finance.settlement.prepare",
            "finance.settlement.approve",
            "finance.payment.initiate",
            "finance.payment.read",
            "finance.reconciliation.read",
            "finance.reconciliation.import",
            "finance.reconciliation.execute",
            "finance.reconciliation.resolve",
            "finance.reports.export",
            "reports.read",
        }
    ),
    "operations_supervisor": frozenset(
        {
            "staff.dashboard.view",
            "tasks.read.own",
            "tasks.write.own",
            "tasks.assign.team",
            "claims.read",
            "claims.escalate",
            "applications.read",
            "documents.read",
            "fraud.read",
            "support.read",
            "support.write",
            "supervisor.read",
            "reports.read",
            "copilot.use",
            "exceptions.read",
            "exceptions.assign",
            "exceptions.reassign",
            "exceptions.escalate",
            "exceptions.resolve",
            "exceptions.close",
            "exceptions.rules.read",
            "exceptions.history.read",
            "performance.read",
            "performance.read_departments",
            "sla.read",
            "bottlenecks.read",
        }
    ),
    "admin": frozenset(code for code, mod, _ in ALL_PERMISSIONS if mod != "super_admin"),
    "super_admin": frozenset(code for code, _, _ in ALL_PERMISSIONS),
}


@dataclass(frozen=True)
class StaffPrincipal:
    principal: CurrentPrincipal
    staff_profile: StaffProfile | None
    department_id: UUID | None
    department_name: str | None
    designation_title: str | None
    insurance_scope: str
    permissions: frozenset[str]

    @property
    def user_id(self) -> UUID:
        return self.principal.user_id

    @property
    def role(self) -> str:
        return self.principal.role

    def has_permission(self, permission: str) -> bool:
        return permission in self.permissions


async def resolve_effective_permissions(db: AsyncSession, role_code: str) -> frozenset[str]:
    rows = (
        await db.scalars(
            select(RolePermission.permission_code).where(RolePermission.role_code == role_code)
        )
    ).all()
    if rows:
        return frozenset(rows)
    return ROLE_PERMISSION_MATRIX.get(role_code, frozenset())


async def get_current_staff_principal(
    principal: CurrentPrincipal = Depends(get_current_principal),
    db: AsyncSession = Depends(get_db),
) -> StaffPrincipal:
    if principal.role not in STAFF_ROLES:
        raise AppError(
            code="FORBIDDEN_ROLE",
            message="Staff portal access is restricted to authorized employees.",
            status_code=status.HTTP_403_FORBIDDEN,
        )

    if principal.mfa_enrolled and principal.aal != "aal2":
        raise AppError(
            code="MFA_REQUIRED",
            message="Multi-factor authentication verification (AAL2) is required.",
            status_code=status.HTTP_403_FORBIDDEN,
        )

    if (
        principal.role in PRIVILEGED_MFA_ROLES
        and get_settings().app_env in {"staging", "production"}
        and principal.aal != "aal2"
    ):
        raise AppError(
            code="MFA_REQUIRED",
            message="Multi-factor authentication (AAL2) is mandatory for your role.",
            status_code=status.HTTP_403_FORBIDDEN,
        )

    staff_profile = await db.scalar(
        select(StaffProfile).where(StaffProfile.id == principal.user_id)
    )
    if staff_profile is not None:
        if staff_profile.account_status != "active" or staff_profile.employment_status != "active":
            raise AppError(
                code="STAFF_ACCOUNT_INACTIVE",
                message="Your staff employment or account status is not active.",
                status_code=status.HTTP_403_FORBIDDEN,
            )
        if staff_profile.mfa_required and principal.aal != "aal2":
            raise AppError(
                code="MFA_REQUIRED",
                message="Multi-factor authentication (AAL2) is mandatory for your role.",
                status_code=status.HTTP_403_FORBIDDEN,
            )

    department_name: str | None = None
    designation_title: str | None = None
    department_id = staff_profile.department_id if staff_profile else None
    if staff_profile and staff_profile.department_id:
        dept = await db.scalar(
            select(Department).where(Department.id == staff_profile.department_id)
        )
        department_name = dept.name if dept else None
    if staff_profile and staff_profile.designation_id:
        desig = await db.scalar(
            select(Designation).where(Designation.id == staff_profile.designation_id)
        )
        designation_title = desig.title if desig else None

    permissions = await resolve_effective_permissions(db, principal.role)
    return StaffPrincipal(
        principal=principal,
        staff_profile=staff_profile,
        department_id=department_id,
        department_name=department_name,
        designation_title=designation_title,
        insurance_scope=staff_profile.insurance_scope if staff_profile else "all",
        permissions=permissions,
    )


def require_staff_permissions(
    *required_permissions: str,
) -> Callable[[StaffPrincipal], Awaitable[StaffPrincipal]]:
    """Enforce staff role, active employment status, MFA, and granular permissions."""

    async def _checker(
        staff: StaffPrincipal = Depends(get_current_staff_principal),
    ) -> StaffPrincipal:
        missing = [perm for perm in required_permissions if perm not in staff.permissions]
        if missing:
            raise AppError(
                code="FORBIDDEN_PERMISSION",
                message=f"Missing required staff permission(s): {', '.join(missing)}.",
                status_code=status.HTTP_403_FORBIDDEN,
            )
        return staff

    return _checker
