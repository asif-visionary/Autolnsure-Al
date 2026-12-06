"""Service layer for Admin Portal and Super Admin Portal operations."""

from __future__ import annotations

import hashlib
import secrets
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID, uuid4

from fastapi import status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.database import verify_database_connectivity
from app.core.exceptions import AppError
from app.modules.admin.models import (
    AdminAnnouncement,
    AIAgentConfig,
    ApprovalRequest,
    ConfigurationVersion,
    FeatureFlag,
    MotorInsuranceProduct,
    ProductVersion,
)
from app.modules.admin.schemas import (
    AdminAnalyticsBreakdowns,
    AdminAnnouncementCreateRequest,
    AdminAnnouncementItem,
    AdminClaimReassignRequest,
    AdminCustomerItem,
    AdminCustomerStatusRequest,
    AdminDashboardKpis,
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
from app.modules.dashboard.models import Claim, Policy
from app.modules.documents.models import Document
from app.modules.health.models import (
    HealthInsuranceClaim,
    HealthInsurancePolicy,
    HealthInsuranceProduct,
)
from app.modules.identity.models import AuthAuditEvent, CustomerProfile, UserRole
from app.modules.life.models import (
    LifeInsuranceApplication,
    LifeInsuranceClaim,
    LifeInsurancePolicy,
    LifeInsuranceProduct,
)
from app.modules.payments.models import Payment
from app.modules.staff.models import (
    Department,
    Designation,
    RolePermission,
    StaffAuditLog,
    StaffCopilotRun,
    StaffInvitation,
    StaffProfile,
    StaffTask,
)
from app.modules.staff.rbac import (
    PRIVILEGED_MFA_ROLES,
    ROLE_DISPLAY_NAMES,
    ROLE_PERMISSION_MATRIX,
    StaffPrincipal,
    resolve_effective_permissions,
)


class AdminPortalService:
    def __init__(self, db: AsyncSession) -> None:
        self.db = db
        self.settings = get_settings()

    async def _audit(
        self,
        *,
        staff: StaffPrincipal,
        action: str,
        resource_type: str,
        resource_id: str,
        details: dict[str, Any] | None = None,
    ) -> None:
        self.db.add(
            StaffAuditLog(
                actor_id=staff.user_id,
                actor_role=staff.role,
                action=action,
                resource_type=resource_type,
                resource_id=resource_id,
                outcome="success",
                details_json=details or {},
            )
        )

    # -----------------------------------------------------------------------
    # 1. Admin Dashboard & Analytics
    # -----------------------------------------------------------------------

    async def get_admin_dashboard(self) -> AdminDashboardResponse:
        role_rows = (await self.db.scalars(select(UserRole))).all()
        staff_by_role: dict[str, int] = {}
        customer_count = 0
        for r in role_rows:
            if r.role == "customer":
                customer_count += 1
            else:
                staff_by_role[r.role] = staff_by_role.get(r.role, 0) + 1

        active_staff = int(
            await self.db.scalar(
                select(func.count())
                .select_from(StaffProfile)
                .where(StaffProfile.account_status == "active", StaffProfile.employment_status == "active")
            )
            or 0
        )

        m_pols = (await self.db.scalars(select(Policy))).all()
        h_pols = (await self.db.scalars(select(HealthInsurancePolicy))).all()
        l_pols = (await self.db.scalars(select(LifeInsurancePolicy))).all()

        active_motor = sum(1 for p in m_pols if p.status == "active")
        active_health = sum(1 for p in h_pols if p.policy_status == "active")
        active_life = sum(1 for p in l_pols if p.policy_status in {"active", "demo_issued"})

        m_claims = (await self.db.scalars(select(Claim))).all()
        h_claims = (await self.db.scalars(select(HealthInsuranceClaim))).all()
        l_claims = (await self.db.scalars(select(LifeInsuranceClaim))).all()

        pending_claims = (
            sum(1 for c in m_claims if c.internal_status not in {"settled", "rejected", "withdrawn", "closed"})
            + sum(1 for c in h_claims if c.claim_status not in {"settled", "rejected"})
            + sum(1 for c in l_claims if c.claim_status not in {"settled", "rejected"})
        )
        escalated_claims = sum(
            1 for c in m_claims if c.internal_status in {"fraud_review_pending", "investigation_review"} or c.fraud_review_flagged
        )

        l_apps = (await self.db.scalars(select(LifeInsuranceApplication))).all()
        apps_by_status: dict[str, int] = {}
        apps_under_review = 0
        for a in l_apps:
            apps_by_status[a.application_status] = apps_by_status.get(a.application_status, 0) + 1
            if a.application_status in {"submitted", "under_review", "kyc_pending", "medical_assessment_pending"}:
                apps_under_review += 1

        docs_pending = int(
            await self.db.scalar(
                select(func.count())
                .select_from(Document)
                .where(Document.verification_status.in_(["pending", "review_required", "source_verification_pending"]))
            )
            or 0
        )

        payments = (await self.db.scalars(select(Payment))).all()
        payments_by_status: dict[str, int] = {}
        failed_payments = 0
        for p in payments:
            payments_by_status[p.payment_status] = payments_by_status.get(p.payment_status, 0) + 1
            if "fail" in p.payment_status:
                failed_payments += 1

        active_ai_agents = int(
            await self.db.scalar(
                select(func.count()).select_from(AIAgentConfig).where(AIAgentConfig.is_active.is_(True))
            )
            or 0
        )

        audit_rows = (
            await self.db.scalars(select(StaffAuditLog).order_by(StaffAuditLog.created_at.desc()).limit(10))
        ).all()
        announcements = (
            await self.db.scalars(
                select(AdminAnnouncement)
                .where(AdminAnnouncement.is_active.is_(True))
                .order_by(AdminAnnouncement.created_at.desc())
                .limit(5)
            )
        ).all()

        return AdminDashboardResponse(
            kpis=AdminDashboardKpis(
                total_customers=customer_count,
                active_staff=active_staff,
                active_policies=active_motor + active_health + active_life,
                applications_under_review=apps_under_review,
                pending_claims=pending_claims,
                escalated_claims=escalated_claims,
                documents_awaiting_verification=docs_pending,
                failed_payments=failed_payments,
                active_ai_services=active_ai_agents if active_ai_agents > 0 else (1 if self.settings.insuremate_enabled else 0),
            ),
            breakdowns=AdminAnalyticsBreakdowns(
                policies_by_category={"motor": len(m_pols), "health": len(h_pols), "life": len(l_pols)},
                claims_by_category={"motor": len(m_claims), "health": len(h_claims), "life": len(l_claims)},
                applications_by_status=apps_by_status,
                staff_by_role=staff_by_role,
                payments_by_status=payments_by_status,
            ),
            recent_audit_events=[
                {
                    "id": str(a.id),
                    "actor_role": a.actor_role,
                    "action": a.action,
                    "resource_type": a.resource_type,
                    "created_at": a.created_at.isoformat(),
                }
                for a in audit_rows
            ],
            active_announcements=[
                AdminAnnouncementItem(
                    id=ann.id,
                    title=ann.title,
                    body=ann.body,
                    audience=ann.audience,
                    severity=ann.severity,
                    is_active=ann.is_active,
                    created_at=ann.created_at,
                )
                for ann in announcements
            ],
        )

    # -----------------------------------------------------------------------
    # 2. Customer Management
    # -----------------------------------------------------------------------

    async def list_customers(self, query: str = "", limit: int = 50) -> list[AdminCustomerItem]:
        stmt = (
            select(CustomerProfile)
            .join(UserRole, UserRole.user_id == CustomerProfile.id)
            .where(UserRole.role == "customer")
            .order_by(CustomerProfile.created_at.desc())
            .limit(limit)
        )
        if query.strip():
            like = f"%{query.strip()}%"
            stmt = stmt.where(
                (CustomerProfile.display_name.ilike(like))
                | (CustomerProfile.city.ilike(like))
                | (CustomerProfile.state.ilike(like))
            )
        rows = (await self.db.scalars(stmt)).all()
        items: list[AdminCustomerItem] = []
        for c in rows:
            pols = int(
                await self.db.scalar(select(func.count()).select_from(Policy).where(Policy.customer_id == c.id)) or 0
            )
            clms = int(
                await self.db.scalar(select(func.count()).select_from(Claim).where(Claim.customer_id == c.id)) or 0
            )
            items.append(
                AdminCustomerItem(
                    id=c.id,
                    display_name=c.display_name,
                    city=c.city,
                    state=c.state,
                    preferred_language=c.preferred_language,
                    account_status=c.account_status,
                    mfa_enrolled=c.mfa_enrolled,
                    onboarding_completed=c.onboarding_completed_at is not None,
                    policies_count=pols,
                    claims_count=clms,
                    created_at=c.created_at,
                )
            )
        return items

    async def update_customer_status(
        self,
        staff: StaffPrincipal,
        customer_id: UUID,
        payload: AdminCustomerStatusRequest,
    ) -> AdminCustomerItem:
        cust = await self.db.scalar(select(CustomerProfile).where(CustomerProfile.id == customer_id))
        if cust is None:
            raise AppError("CUSTOMER_NOT_FOUND", "Customer not found.", status.HTTP_404_NOT_FOUND)
        role_row = await self.db.scalar(select(UserRole).where(UserRole.user_id == customer_id))
        if role_row and role_row.role != "customer":
            raise AppError("INVALID_TARGET", "Use Staff/Admin management for employee accounts.", status.HTTP_400_BAD_REQUEST)

        cust.account_status = payload.account_status
        if payload.account_status in {"suspended", "disabled"}:
            cust.sessions_revoked_after = datetime.now(UTC)

        await self._audit(
            staff=staff,
            action="admin.customer_status_updated",
            resource_type="customer_profile",
            resource_id=str(cust.id),
            details={"status": payload.account_status, "reason": payload.reason},
        )
        await self.db.commit()
        await self.db.refresh(cust)
        return AdminCustomerItem(
            id=cust.id,
            display_name=cust.display_name,
            city=cust.city,
            state=cust.state,
            preferred_language=cust.preferred_language,
            account_status=cust.account_status,
            mfa_enrolled=cust.mfa_enrolled,
            onboarding_completed=cust.onboarding_completed_at is not None,
            policies_count=0,
            claims_count=0,
            created_at=cust.created_at,
        )

    # -----------------------------------------------------------------------
    # 3. Departments, Designations & RBAC Matrix
    # -----------------------------------------------------------------------

    async def list_departments(self) -> list[DepartmentItem]:
        rows = (await self.db.scalars(select(Department).order_by(Department.name.asc()))).all()
        return [
            DepartmentItem(
                id=d.id, code=d.code, name=d.name, description=d.description, is_active=d.is_active, created_at=d.created_at
            )
            for d in rows
        ]

    async def create_department(self, staff: StaffPrincipal, payload: DepartmentCreateRequest) -> DepartmentItem:
        existing = await self.db.scalar(select(Department).where(Department.code == payload.code))
        if existing:
            raise AppError("DEPARTMENT_EXISTS", "Department code already exists.", status.HTTP_409_CONFLICT)
        dept = Department(code=payload.code, name=payload.name, description=payload.description)
        self.db.add(dept)
        await self._audit(
            staff=staff, action="admin.department_created", resource_type="department", resource_id=payload.code
        )
        await self.db.commit()
        await self.db.refresh(dept)
        return DepartmentItem(
            id=dept.id,
            code=dept.code,
            name=dept.name,
            description=dept.description,
            is_active=dept.is_active,
            created_at=dept.created_at,
        )

    async def list_designations(self) -> list[DesignationItem]:
        rows = (await self.db.scalars(select(Designation).order_by(Designation.level.asc()))).all()
        return [DesignationItem(id=d.id, code=d.code, title=d.title, level=d.level) for d in rows]

    async def create_designation(self, staff: StaffPrincipal, payload: DesignationCreateRequest) -> DesignationItem:
        existing = await self.db.scalar(select(Designation).where(Designation.code == payload.code))
        if existing:
            raise AppError("DESIGNATION_EXISTS", "Designation code already exists.", status.HTTP_409_CONFLICT)
        desig = Designation(code=payload.code, title=payload.title, level=payload.level)
        self.db.add(desig)
        await self._audit(
            staff=staff, action="admin.designation_created", resource_type="designation", resource_id=payload.code
        )
        await self.db.commit()
        await self.db.refresh(desig)
        return DesignationItem(id=desig.id, code=desig.code, title=desig.title, level=desig.level)

    async def get_roles_matrix(self) -> list[RoleMatrixItem]:
        role_counts: dict[str, int] = {}
        for ur in (await self.db.scalars(select(UserRole))).all():
            role_counts[ur.role] = role_counts.get(ur.role, 0) + 1

        matrix: list[RoleMatrixItem] = []
        for code, display in ROLE_DISPLAY_NAMES.items():
            perms = sorted(await resolve_effective_permissions(self.db, code))
            matrix.append(
                RoleMatrixItem(
                    role_code=code,
                    role_name=display,
                    requires_mfa=code in PRIVILEGED_MFA_ROLES,
                    permissions=perms,
                    assigned_users_count=role_counts.get(code, 0),
                )
            )
        return matrix

    async def update_role_permissions(
        self,
        staff: StaffPrincipal,
        role_code: str,
        payload: RolePermissionsUpdateRequest,
    ) -> RoleMatrixItem:
        if role_code not in ROLE_PERMISSION_MATRIX:
            raise AppError("ROLE_NOT_FOUND", "Unknown role code.", status.HTTP_404_NOT_FOUND)
        if role_code == "super_admin" and staff.role != "super_admin":
            raise AppError(
                "SUPER_ADMIN_PRIVILEGE_REQUIRED",
                "Only Super Administrators may modify Super Admin permissions.",
                status.HTTP_403_FORBIDDEN,
            )
        if any(p.startswith("super_admin.") for p in payload.permissions) and staff.role != "super_admin":
            raise AppError(
                "SUPER_ADMIN_PRIVILEGE_REQUIRED",
                "Ordinary Administrators cannot grant super_admin permissions.",
                status.HTTP_403_FORBIDDEN,
            )

        existing = (
            await self.db.scalars(select(RolePermission).where(RolePermission.role_code == role_code))
        ).all()
        for row in existing:
            await self.db.delete(row)
        for perm in sorted(set(payload.permissions)):
            self.db.add(RolePermission(role_code=role_code, permission_code=perm))

        await self._audit(
            staff=staff,
            action="admin.role_permissions_updated",
            resource_type="role",
            resource_id=role_code,
            details={"reason": payload.reason, "count": len(payload.permissions)},
        )
        await self.db.commit()
        return RoleMatrixItem(
            role_code=role_code,
            role_name=ROLE_DISPLAY_NAMES.get(role_code, role_code),
            requires_mfa=role_code in PRIVILEGED_MFA_ROLES,
            permissions=sorted(set(payload.permissions)),
            assigned_users_count=0,
        )

    # -----------------------------------------------------------------------
    # 4. Insurance Products Governance (Motor, Health, Life)
    # -----------------------------------------------------------------------

    async def list_all_products(self) -> list[AdminProductItem]:
        items: list[AdminProductItem] = []

        for mp in (await self.db.scalars(select(MotorInsuranceProduct).order_by(MotorInsuranceProduct.created_at.desc()))).all():
            items.append(
                AdminProductItem(
                    id=mp.id,
                    insurance_type="motor",
                    code=mp.code,
                    name=mp.name,
                    insurer_name=mp.insurer_name,
                    category=mp.vehicle_category,
                    status=mp.status,
                    source_reference=mp.source_reference,
                    last_verified_date=mp.last_verified_date,
                    is_active=mp.status == "published",
                )
            )
        for hp in (await self.db.scalars(select(HealthInsuranceProduct).order_by(HealthInsuranceProduct.created_at.desc()))).all():
            items.append(
                AdminProductItem(
                    id=hp.id,
                    insurance_type="health",
                    code=hp.code,
                    name=hp.name,
                    insurer_name=hp.insurer_name,
                    category=hp.product_type,
                    status="published" if hp.is_active else "archived",
                    source_reference=hp.source_reference,
                    last_verified_date=hp.last_verified_date,
                    is_active=hp.is_active,
                )
            )
        for lp in (await self.db.scalars(select(LifeInsuranceProduct).order_by(LifeInsuranceProduct.created_at.desc()))).all():
            items.append(
                AdminProductItem(
                    id=lp.id,
                    insurance_type="life",
                    code=lp.code,
                    name=lp.name,
                    insurer_name=lp.insurer_name,
                    category=lp.product_category,
                    status="published" if lp.is_active else "archived",
                    source_reference=lp.source_reference,
                    last_verified_date=lp.last_verified_date,
                    is_active=lp.is_active,
                )
            )
        return items

    async def create_motor_product(
        self, staff: StaffPrincipal, payload: MotorProductCreateRequest
    ) -> AdminProductItem:
        existing = await self.db.scalar(
            select(MotorInsuranceProduct).where(MotorInsuranceProduct.code == payload.code)
        )
        if existing:
            raise AppError("PRODUCT_CODE_EXISTS", "Product code already exists.", status.HTTP_409_CONFLICT)

        prod = MotorInsuranceProduct(
            code=payload.code,
            name=payload.name,
            insurer_name=payload.insurer_name,
            vehicle_category=payload.vehicle_category,
            policy_type=payload.policy_type,
            base_premium_paise=payload.base_premium_paise,
            coverage_summary=payload.coverage_summary,
            exclusions_json=payload.exclusions,
            document_version=payload.document_version,
            source_reference=payload.source_reference,
            status="draft",
        )
        self.db.add(prod)
        await self.db.flush()
        self.db.add(
            ProductVersion(
                insurance_type="motor",
                product_id=prod.id,
                version_number=1,
                document_version=payload.document_version,
                source_reference=payload.source_reference,
                snapshot_json={"name": prod.name, "base_premium_paise": prod.base_premium_paise},
                status="draft",
                created_by=staff.user_id,
            )
        )
        await self._audit(
            staff=staff, action="admin.product_created", resource_type="motor_product", resource_id=str(prod.id)
        )
        await self.db.commit()
        await self.db.refresh(prod)
        return AdminProductItem(
            id=prod.id,
            insurance_type="motor",
            code=prod.code,
            name=prod.name,
            insurer_name=prod.insurer_name,
            category=prod.vehicle_category,
            status=prod.status,
            source_reference=prod.source_reference,
            last_verified_date=prod.last_verified_date,
            is_active=False,
        )

    async def update_motor_product_status(
        self,
        staff: StaffPrincipal,
        product_id: UUID,
        payload: ProductStatusUpdateRequest,
    ) -> AdminProductItem:
        prod = await self.db.scalar(
            select(MotorInsuranceProduct).where(MotorInsuranceProduct.id == product_id)
        )
        if prod is None:
            raise AppError("PRODUCT_NOT_FOUND", "Motor product not found.", status.HTTP_404_NOT_FOUND)
        prod.status = payload.status
        if payload.status == "published":
            prod.approved_by = staff.user_id
        if payload.status == "pending_approval":
            self.db.add(
                ApprovalRequest(
                    request_type="product_publish",
                    resource_type="motor_product",
                    resource_id=str(prod.id),
                    summary=f"Publish motor product {prod.name} ({prod.code})",
                    payload_json={"reason": payload.reason},
                    requested_by=staff.user_id,
                )
            )
        await self._audit(
            staff=staff,
            action="admin.product_status_updated",
            resource_type="motor_product",
            resource_id=str(prod.id),
            details={"status": payload.status, "reason": payload.reason},
        )
        await self.db.commit()
        await self.db.refresh(prod)
        return AdminProductItem(
            id=prod.id,
            insurance_type="motor",
            code=prod.code,
            name=prod.name,
            insurer_name=prod.insurer_name,
            category=prod.vehicle_category,
            status=prod.status,
            source_reference=prod.source_reference,
            last_verified_date=prod.last_verified_date,
            is_active=prod.status == "published",
        )

    # -----------------------------------------------------------------------
    # 5. Claim Reassignment Oversight
    # -----------------------------------------------------------------------

    async def reassign_claim_task(
        self,
        staff: StaffPrincipal,
        claim_id: UUID,
        payload: AdminClaimReassignRequest,
    ) -> dict[str, Any]:
        target_staff = await self.db.scalar(select(StaffProfile).where(StaffProfile.id == payload.assigned_to_id))
        if target_staff is None or target_staff.account_status != "active":
            raise AppError("STAFF_NOT_ACTIVE", "Target staff member is not active.", status.HTTP_404_NOT_FOUND)

        now = datetime.now(UTC)
        task = StaffTask(
            task_reference=f"TSK-{now.year}-{uuid4().hex[:6].upper()}",
            assigned_to_id=payload.assigned_to_id,
            supervisor_id=staff.user_id,
            insurance_type=payload.insurance_type,
            task_category="claim_review",
            related_entity_type="claim",
            related_entity_id=claim_id,
            related_reference=str(claim_id)[:12],
            priority="high",
            title=f"Admin Assigned Claim Review ({payload.insurance_type.upper()})",
            description=payload.reason,
            status="assigned",
            assigned_at=now,
            created_by=staff.user_id,
        )
        self.db.add(task)
        await self._audit(
            staff=staff,
            action="admin.claim_reassigned",
            resource_type="claim",
            resource_id=str(claim_id),
            details={"assigned_to_id": str(payload.assigned_to_id), "reason": payload.reason},
        )
        await self.db.commit()
        await self.db.refresh(task)
        return {"task_id": str(task.id), "task_reference": task.task_reference, "assigned_to_id": str(payload.assigned_to_id)}

    # -----------------------------------------------------------------------
    # 6. AI & Agent Operations
    # -----------------------------------------------------------------------

    async def get_ai_operations_status(self) -> AIOperationsStatusResponse:
        agents = (await self.db.scalars(select(AIAgentConfig).order_by(AIAgentConfig.name.asc()))).all()
        runs = (await self.db.scalars(select(StaffCopilotRun))).all()
        avg_lat = round(sum(r.latency_ms for r in runs) / len(runs), 2) if runs else 0.0
        pending_approvals = sum(1 for r in runs if r.human_approval_status == "pending")

        return AIOperationsStatusResponse(
            provider=self.settings.insuremate_provider,
            ollama_base_url=self.settings.ollama_base_url,
            available_models=["qwen3.5:4b", "qwen3:4b", "gemma3:4b"],
            agents=[
                AIAgentConfigItem(
                    id=a.id,
                    agent_code=a.agent_code,
                    name=a.name,
                    domain=a.domain,
                    model_name=a.model_name,
                    prompt_version=a.prompt_version,
                    allowed_tools=a.allowed_tools_json,
                    is_active=a.is_active,
                    requires_human_approval=a.requires_human_approval,
                )
                for a in agents
            ],
            total_copilot_runs=len(runs),
            avg_latency_ms=avg_lat,
            pending_human_approvals=pending_approvals,
        )

    async def update_ai_agent(
        self, staff: StaffPrincipal, agent_code: str, payload: AIAgentUpdateRequest
    ) -> AIAgentConfigItem:
        agent = await self.db.scalar(select(AIAgentConfig).where(AIAgentConfig.agent_code == agent_code))
        if agent is None:
            agent = AIAgentConfig(
                agent_code=agent_code,
                name=agent_code.replace("_", " ").title(),
                domain=agent_code.split("_")[0],
                allowed_tools_json=[],
            )
            self.db.add(agent)

        if payload.model_name is not None:
            agent.model_name = payload.model_name
        if payload.prompt_version is not None:
            agent.prompt_version = payload.prompt_version
        if payload.allowed_tools is not None:
            agent.allowed_tools_json = payload.allowed_tools
        if payload.is_active is not None:
            agent.is_active = payload.is_active
        if payload.requires_human_approval is not None:
            agent.requires_human_approval = payload.requires_human_approval
        agent.updated_by = staff.user_id

        await self._audit(
            staff=staff,
            action="admin.ai_agent_updated",
            resource_type="ai_agent_config",
            resource_id=agent_code,
            details={"model_name": agent.model_name, "is_active": agent.is_active},
        )
        await self.db.commit()
        await self.db.refresh(agent)
        return AIAgentConfigItem(
            id=agent.id,
            agent_code=agent.agent_code,
            name=agent.name,
            domain=agent.domain,
            model_name=agent.model_name,
            prompt_version=agent.prompt_version,
            allowed_tools=agent.allowed_tools_json,
            is_active=agent.is_active,
            requires_human_approval=agent.requires_human_approval,
        )

    # -----------------------------------------------------------------------
    # 7. Announcements, Feature Flags, Config Versions & Approvals
    # -----------------------------------------------------------------------

    async def create_announcement(
        self, staff: StaffPrincipal, payload: AdminAnnouncementCreateRequest
    ) -> AdminAnnouncementItem:
        ann = AdminAnnouncement(
            title=payload.title,
            body=payload.body,
            audience=payload.audience,
            severity=payload.severity,
            created_by=staff.user_id,
        )
        self.db.add(ann)
        await self._audit(
            staff=staff,
            action="admin.announcement_created",
            resource_type="announcement",
            resource_id=str(ann.id),
        )
        await self.db.commit()
        await self.db.refresh(ann)
        return AdminAnnouncementItem(
            id=ann.id,
            title=ann.title,
            body=ann.body,
            audience=ann.audience,
            severity=ann.severity,
            is_active=ann.is_active,
            created_at=ann.created_at,
        )

    async def list_feature_flags(self) -> list[FeatureFlagItem]:
        rows = (await self.db.scalars(select(FeatureFlag).order_by(FeatureFlag.flag_key.asc()))).all()
        return [
            FeatureFlagItem(
                id=f.id,
                flag_key=f.flag_key,
                name=f.name,
                description=f.description,
                enabled=f.enabled,
                environment=f.environment,
                updated_at=f.updated_at,
            )
            for f in rows
        ]

    async def upsert_feature_flag(
        self, staff: StaffPrincipal, flag_key: str, payload: FeatureFlagUpdateRequest
    ) -> FeatureFlagItem:
        flag = await self.db.scalar(select(FeatureFlag).where(FeatureFlag.flag_key == flag_key))
        if flag is None:
            flag = FeatureFlag(
                flag_key=flag_key,
                name=payload.name or flag_key,
                description=payload.description or "",
                enabled=payload.enabled,
                environment=payload.environment,
                updated_by=staff.user_id,
            )
            self.db.add(flag)
        else:
            if payload.name is not None:
                flag.name = payload.name
            if payload.description is not None:
                flag.description = payload.description
            flag.enabled = payload.enabled
            flag.environment = payload.environment
            flag.updated_by = staff.user_id

        await self._audit(
            staff=staff,
            action="super_admin.feature_flag_updated",
            resource_type="feature_flag",
            resource_id=flag_key,
            details={"enabled": payload.enabled},
        )
        await self.db.commit()
        await self.db.refresh(flag)
        return FeatureFlagItem(
            id=flag.id,
            flag_key=flag.flag_key,
            name=flag.name,
            description=flag.description,
            enabled=flag.enabled,
            environment=flag.environment,
            updated_at=flag.updated_at,
        )

    async def list_config_versions(self) -> list[ConfigVersionItem]:
        rows = (
            await self.db.scalars(
                select(ConfigurationVersion).order_by(ConfigurationVersion.created_at.desc()).limit(50)
            )
        ).all()
        return [
            ConfigVersionItem(
                id=c.id,
                config_key=c.config_key,
                category=c.category,
                version=c.version,
                value_json=c.value_json,
                description=c.description,
                is_active=c.is_active,
                requires_super_admin=c.requires_super_admin,
                created_at=c.created_at,
            )
            for c in rows
        ]

    async def upsert_config_version(
        self, staff: StaffPrincipal, payload: ConfigUpdateRequest
    ) -> ConfigVersionItem:
        if payload.requires_super_admin and staff.role != "super_admin":
            raise AppError(
                "SUPER_ADMIN_PRIVILEGE_REQUIRED",
                "Only Super Administrators may modify restricted global settings.",
                status.HTTP_403_FORBIDDEN,
            )
        prev = (
            await self.db.scalars(
                select(ConfigurationVersion)
                .where(ConfigurationVersion.config_key == payload.config_key)
                .order_by(ConfigurationVersion.version.desc())
            )
        ).all()
        next_ver = (prev[0].version + 1) if prev else 1
        for p in prev:
            p.is_active = False

        cfg = ConfigurationVersion(
            config_key=payload.config_key,
            category=payload.category,
            version=next_ver,
            value_json=payload.value_json,
            description=payload.description,
            is_active=True,
            requires_super_admin=payload.requires_super_admin,
            updated_by=staff.user_id,
        )
        self.db.add(cfg)
        await self._audit(
            staff=staff,
            action="config.version_created",
            resource_type="configuration_version",
            resource_id=f"{payload.config_key}:v{next_ver}",
        )
        await self.db.commit()
        await self.db.refresh(cfg)
        return ConfigVersionItem(
            id=cfg.id,
            config_key=cfg.config_key,
            category=cfg.category,
            version=cfg.version,
            value_json=cfg.value_json,
            description=cfg.description,
            is_active=cfg.is_active,
            requires_super_admin=cfg.requires_super_admin,
            created_at=cfg.created_at,
        )

    async def list_approval_requests(self) -> list[ApprovalRequestItem]:
        rows = (
            await self.db.scalars(select(ApprovalRequest).order_by(ApprovalRequest.created_at.desc()).limit(50))
        ).all()
        return [
            ApprovalRequestItem(
                id=a.id,
                request_type=a.request_type,
                resource_type=a.resource_type,
                resource_id=a.resource_id,
                summary=a.summary,
                status=a.status,
                requested_by=a.requested_by,
                reviewed_by=a.reviewed_by,
                review_note=a.review_note,
                created_at=a.created_at,
            )
            for a in rows
        ]

    async def decide_approval_request(
        self,
        staff: StaffPrincipal,
        request_id: UUID,
        payload: ApprovalDecisionRequest,
    ) -> ApprovalRequestItem:
        req = await self.db.scalar(select(ApprovalRequest).where(ApprovalRequest.id == request_id))
        if req is None:
            raise AppError("APPROVAL_NOT_FOUND", "Approval request not found.", status.HTTP_404_NOT_FOUND)
        if req.requested_by == staff.user_id:
            raise AppError(
                "MAKER_CHECKER_VIOLATION",
                "Maker-checker policy prohibits approving your own request.",
                status.HTTP_403_FORBIDDEN,
            )
        if req.status != "pending":
            raise AppError("APPROVAL_ALREADY_DECIDED", "Approval request already processed.", status.HTTP_409_CONFLICT)

        req.status = payload.decision
        req.reviewed_by = staff.user_id
        req.review_note = payload.note
        req.reviewed_at = datetime.now(UTC)

        await self._audit(
            staff=staff,
            action=f"super_admin.approval_{payload.decision}",
            resource_type="approval_request",
            resource_id=str(req.id),
            details={"request_type": req.request_type, "note": payload.note},
        )
        await self.db.commit()
        await self.db.refresh(req)
        return ApprovalRequestItem(
            id=req.id,
            request_type=req.request_type,
            resource_type=req.resource_type,
            resource_id=req.resource_id,
            summary=req.summary,
            status=req.status,
            requested_by=req.requested_by,
            reviewed_by=req.reviewed_by,
            review_note=req.review_note,
            created_at=req.created_at,
        )

    # -----------------------------------------------------------------------
    # 8. Super Admin Governance, Admins & System Health
    # -----------------------------------------------------------------------

    async def get_super_admin_dashboard(self) -> SuperAdminDashboardResponse:
        role_rows = (await self.db.scalars(select(UserRole))).all()
        total_customers = sum(1 for r in role_rows if r.role == "customer")
        total_employees = sum(1 for r in role_rows if r.role != "customer")
        admin_accounts = sum(1 for r in role_rows if r.role == "admin")
        super_admin_accounts = sum(1 for r in role_rows if r.role == "super_admin")

        active_motor_prods = int(
            await self.db.scalar(
                select(func.count()).select_from(MotorInsuranceProduct).where(MotorInsuranceProduct.status == "published")
            )
            or 0
        )
        active_health_prods = int(
            await self.db.scalar(
                select(func.count()).select_from(HealthInsuranceProduct).where(HealthInsuranceProduct.is_active.is_(True))
            )
            or 0
        )
        active_life_prods = int(
            await self.db.scalar(
                select(func.count()).select_from(LifeInsuranceProduct).where(LifeInsuranceProduct.is_active.is_(True))
            )
            or 0
        )
        active_policies = (
            int(await self.db.scalar(select(func.count()).select_from(Policy).where(Policy.status == "active")) or 0)
            + int(await self.db.scalar(select(func.count()).select_from(HealthInsurancePolicy)) or 0)
            + int(await self.db.scalar(select(func.count()).select_from(LifeInsurancePolicy)) or 0)
        )
        pending_approvals = int(
            await self.db.scalar(
                select(func.count()).select_from(ApprovalRequest).where(ApprovalRequest.status == "pending")
            )
            or 0
        )
        sec_alerts = int(
            await self.db.scalar(
                select(func.count())
                .select_from(AuthAuditEvent)
                .where(AuthAuditEvent.outcome.in_(["failure", "blocked"]))
            )
            or 0
        )
        db_ok = await verify_database_connectivity()

        return SuperAdminDashboardResponse(
            total_customers=total_customers,
            total_employees=total_employees,
            admin_accounts=admin_accounts,
            super_admin_accounts=super_admin_accounts,
            active_insurance_products=active_motor_prods + active_health_prods + active_life_prods,
            active_policies=active_policies,
            pending_approvals=pending_approvals,
            security_alerts_count=sec_alerts,
            system_health={
                "api": "healthy",
                "database": "healthy" if db_ok else "degraded",
                "ai_provider": self.settings.insuremate_provider,
                "storage_backend": self.settings.document_storage_backend,
                "payment_gateway_mode": self.settings.payment_gateway_mode,
                "app_env": self.settings.app_env,
            },
        )

    async def invite_privileged_admin(
        self, staff: StaffPrincipal, payload: SuperAdminInviteAdminRequest
    ) -> dict[str, Any]:
        raw_token = f"adm_inv_{secrets.token_urlsafe(24)}"
        inv = StaffInvitation(
            email=payload.email.lower(),
            full_name=payload.full_name,
            role_code=payload.role_code,
            insurance_scope="all",
            invite_token_hash=hashlib.sha256(raw_token.encode()).hexdigest(),
            status="pending",
            invited_by=staff.user_id,
            expires_at=datetime.now(UTC) + timedelta(days=3),
        )
        self.db.add(inv)
        await self._audit(
            staff=staff,
            action="super_admin.privileged_admin_invited",
            resource_type="staff_invitation",
            resource_id=str(inv.id),
            details={"role_code": payload.role_code},
        )
        await self.db.commit()
        return {
            "id": str(inv.id),
            "email": inv.email,
            "role_code": inv.role_code,
            "status": inv.status,
            "invite_token_preview": f"{raw_token[:12]}...",
        }

    async def emergency_revoke_admin(
        self,
        staff: StaffPrincipal,
        target_user_id: UUID,
        payload: SuperAdminRevokeRequest,
    ) -> dict[str, Any]:
        if target_user_id == staff.user_id:
            raise AppError(
                "CANNOT_REVOKE_SELF",
                "Super Admin cannot revoke their own active session via emergency revoke.",
                status.HTTP_400_BAD_REQUEST,
            )
        cust = await self.db.scalar(select(CustomerProfile).where(CustomerProfile.id == target_user_id))
        if cust:
            cust.account_status = "suspended"
            cust.sessions_revoked_after = datetime.now(UTC)
        sp = await self.db.scalar(select(StaffProfile).where(StaffProfile.id == target_user_id))
        if sp:
            sp.account_status = "suspended"
            sp.employment_status = "suspended"
            sp.deactivated_at = datetime.now(UTC)

        await self._audit(
            staff=staff,
            action="super_admin.emergency_access_revoked",
            resource_type="user_account",
            resource_id=str(target_user_id),
            details={"reason": payload.reason},
        )
        await self.db.commit()
        return {"user_id": str(target_user_id), "status": "revoked"}
