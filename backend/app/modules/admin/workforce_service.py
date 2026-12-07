from __future__ import annotations

from collections import defaultdict
from datetime import UTC, datetime
from uuid import UUID

from fastapi import status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import AppError
from app.core.security import STAFF_ROLES
from app.modules.admin.exceptions_models import OperationalException
from app.modules.dashboard.models import Claim
from app.modules.health.models import HealthInsuranceClaim
from app.modules.identity.models import UserRole
from app.modules.life.models import LifeInsuranceClaim
from app.modules.staff.models import (
    Department,
    Designation,
    StaffAssignment,
    StaffAuditLog,
    StaffAvailability,
    StaffNotification,
    StaffProfile,
    StaffTask,
)
from app.modules.staff.rbac import (
    ALL_PERMISSIONS,
    ROLE_DISPLAY_NAMES,
    StaffPrincipal,
    resolve_effective_permissions,
)

from .workforce_schemas import (
    AdminDepartmentDetailResponse,
    AdminDepartmentMemberRequest,
    AdminDepartmentUpdateRequest,
    AdminStaffAuditEventItem,
    AdminStaffAvailabilityUpdateRequest,
    AdminStaffCapacityUpdateRequest,
    AdminStaffDetailResponse,
    AdminStaffDirectoryItem,
    AdminStaffDirectoryResponse,
    AdminStaffProfileUpdateRequest,
    AdminStaffRoleUpdateRequest,
    AdminWorkloadOverviewResponse,
    DepartmentWorkloadItem,
    PermissionCatalogItem,
    UnassignedWorkItem,
)

_TERMINAL_CLAIM_STATUSES = {
    "draft",
    "approved",
    "partially_approved",
    "rejected",
    "closed_rejected",
    "settled",
    "paid",
    "closed_settled",
    "closed",
}


def _ensure_utc(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    return dt.replace(tzinfo=UTC) if dt.tzinfo is None else dt.astimezone(UTC)


class AdminWorkforceService:
    def __init__(self, db: AsyncSession) -> None:
        self.db = db

    async def _build_directory_items(self) -> list[AdminStaffDirectoryItem]:
        profiles = (
            await self.db.execute(select(StaffProfile).order_by(StaffProfile.created_at.desc()))
        ).scalars().all()
        roles = {
            r.user_id: r.role
            for r in (await self.db.execute(select(UserRole))).scalars().all()
        }
        depts = {
            d.id: d.name
            for d in (await self.db.execute(select(Department))).scalars().all()
        }
        desigs = {
            dg.id: dg.title
            for dg in (await self.db.execute(select(Designation))).scalars().all()
        }
        avails = {
            av.staff_user_id: av
            for av in (await self.db.execute(select(StaffAvailability))).scalars().all()
        }

        active_claims_by_staff: dict[UUID, set[tuple[str, UUID]]] = defaultdict(set)
        for a in (
            await self.db.execute(
                select(StaffAssignment).where(
                    StaffAssignment.is_current.is_(True),
                    StaffAssignment.assignment_status.notin_(["completed", "cancelled", "reassigned"]),
                )
            )
        ).scalars().all():
            if a.staff_user_id is not None:
                active_claims_by_staff[a.staff_user_id].add((a.insurance_type, a.claim_id))

        open_exc_by_staff: dict[UUID, int] = defaultdict(int)
        for ex in (
            await self.db.execute(
                select(OperationalException).where(
                    OperationalException.exception_status.notin_(["RESOLVED", "CLOSED"])
                )
            )
        ).scalars().all():
            if ex.assigned_staff_id:
                open_exc_by_staff[ex.assigned_staff_id] += 1

        pending_tasks_by_staff: dict[UUID, int] = defaultdict(int)
        for tk in (
            await self.db.execute(
                select(StaffTask).where(StaffTask.status.notin_(["completed", "cancelled"]))
            )
        ).scalars().all():
            if tk.assigned_to_id:
                pending_tasks_by_staff[tk.assigned_to_id] += 1

        now = datetime.now(UTC)
        items: list[AdminStaffDirectoryItem] = []
        for p in profiles:
            role = roles.get(p.id, "claims_officer")
            av = avails.get(p.id)
            max_cap = av.maximum_active_assignments if av else None
            claim_cnt = len(active_claims_by_staff[p.id])
            exc_cnt = open_exc_by_staff[p.id]
            task_cnt = pending_tasks_by_staff[p.id]
            pct = (
                round(((claim_cnt + exc_cnt) / max_cap) * 100, 1)
                if max_cap and max_cap > 0
                else None
            )
            items.append(
                AdminStaffDirectoryItem(
                    staff_id=p.id,
                    employee_code=p.employee_code,
                    full_name=p.full_name,
                    work_email=p.work_email,
                    role=role,
                    role_display_name=ROLE_DISPLAY_NAMES.get(role, role),
                    department_id=p.department_id,
                    department_name=depts.get(p.department_id) if p.department_id else None,
                    designation_id=p.designation_id,
                    designation_title=desigs.get(p.designation_id) if p.designation_id else None,
                    insurance_scope=p.insurance_scope,
                    employment_status=p.employment_status,
                    account_status=p.account_status,
                    availability_status=av.availability_status if av else "not_configured",
                    is_available=av.is_available if av else (p.account_status == "active"),
                    maximum_active_assignments=max_cap,
                    active_claims=claim_cnt,
                    open_exceptions=exc_cnt,
                    pending_tasks=task_cnt,
                    workload_percentage=pct,
                    joined_at=_ensure_utc(p.created_at) or now,
                    last_login_at=_ensure_utc(p.last_login_at),
                )
            )
        return items

    async def list_staff_directory(
        self,
        *,
        search: str | None = None,
        role: str | None = None,
        department_id: UUID | None = None,
        account_status: str | None = None,
        page: int = 1,
        page_size: int = 25,
    ) -> AdminStaffDirectoryResponse:
        items = await self._build_directory_items()
        q = search.strip().lower() if search else None
        filtered: list[AdminStaffDirectoryItem] = []
        for i in items:
            if role and role != "all" and i.role != role:
                continue
            if department_id is not None and i.department_id != department_id:
                continue
            if account_status and account_status != "all" and i.account_status != account_status:
                continue
            if q:
                hay = f"{i.employee_code} {i.full_name} {i.work_email} {i.role_display_name} {i.department_name or ''}".lower()
                if q not in hay:
                    continue
            filtered.append(i)
        total = len(filtered)
        start = (page - 1) * page_size
        return AdminStaffDirectoryResponse(
            total=total,
            page=page,
            page_size=page_size,
            items=filtered[start : start + page_size],
        )

    async def get_staff_detail(self, staff_id: UUID) -> AdminStaffDetailResponse:
        items = await self._build_directory_items()
        target = next((i for i in items if i.staff_id == staff_id), None)
        if target is None:
            raise AppError(
                code="STAFF_NOT_FOUND",
                message="Staff member not found.",
                status_code=status.HTTP_404_NOT_FOUND,
            )
        perms = sorted(await resolve_effective_permissions(self.db, target.role))
        logs = (
            await self.db.execute(
                select(StaffAuditLog)
                .where(StaffAuditLog.resource_id == str(staff_id))
                .order_by(StaffAuditLog.created_at.desc())
                .limit(50)
            )
        ).scalars().all()
        now = datetime.now(UTC)
        return AdminStaffDetailResponse(
            staff=target,
            permissions=perms,
            history=[
                AdminStaffAuditEventItem(
                    id=lg.id,
                    actor_id=lg.actor_id,
                    actor_role=lg.actor_role,
                    action=lg.action,
                    resource_type=lg.resource_type,
                    resource_id=lg.resource_id,
                    details_json=lg.details_json,
                    created_at=_ensure_utc(lg.created_at) or now,
                )
                for lg in logs
            ],
        )

    async def update_staff_profile(
        self,
        actor: StaffPrincipal,
        staff_id: UUID,
        payload: AdminStaffProfileUpdateRequest,
    ) -> AdminStaffDetailResponse:
        prof = await self.db.scalar(select(StaffProfile).where(StaffProfile.id == staff_id))
        if prof is None:
            raise AppError(
                code="STAFF_NOT_FOUND",
                message="Staff member not found.",
                status_code=status.HTTP_404_NOT_FOUND,
            )
        before = {
            "full_name": prof.full_name,
            "department_id": str(prof.department_id) if prof.department_id else None,
            "designation_id": str(prof.designation_id) if prof.designation_id else None,
            "insurance_scope": prof.insurance_scope,
        }
        dept_changed = (
            payload.department_id is not None and payload.department_id != prof.department_id
        )
        if payload.full_name is not None:
            prof.full_name = payload.full_name
        if payload.department_id is not None:
            dept = await self.db.scalar(
                select(Department).where(Department.id == payload.department_id)
            )
            if dept is None or not dept.is_active:
                raise AppError(
                    code="INVALID_DEPARTMENT",
                    message="Selected department does not exist or is inactive.",
                    status_code=status.HTTP_400_BAD_REQUEST,
                )
            prof.department_id = payload.department_id
        if payload.designation_id is not None:
            prof.designation_id = payload.designation_id
        if payload.insurance_scope is not None:
            prof.insurance_scope = payload.insurance_scope

        self.db.add(
            StaffAuditLog(
                actor_id=actor.user_id,
                actor_role=actor.role,
                action="admin.staff.profile_updated",
                resource_type="staff_profile",
                resource_id=str(staff_id),
                details_json={
                    "before": before,
                    "after": {
                        "full_name": prof.full_name,
                        "department_id": str(prof.department_id) if prof.department_id else None,
                        "designation_id": str(prof.designation_id) if prof.designation_id else None,
                        "insurance_scope": prof.insurance_scope,
                    },
                },
            )
        )
        if dept_changed:
            self.db.add(
                StaffNotification(
                    staff_id=staff_id,
                    category="department_transfer",
                    title="Department Assignment Updated",
                    body="Your department assignment has been updated by an administrator.",
                    severity="info",
                    related_entity_type="staff_profile",
                    related_entity_id=staff_id,
                )
            )
        await self.db.commit()
        return await self.get_staff_detail(staff_id)

    async def update_staff_role(
        self,
        actor: StaffPrincipal,
        staff_id: UUID,
        payload: AdminStaffRoleUpdateRequest,
    ) -> AdminStaffDetailResponse:
        if actor.user_id == staff_id:
            raise AppError(
                code="SELF_ROLE_CHANGE_FORBIDDEN",
                message="You cannot modify your own role or privileges.",
                status_code=status.HTTP_403_FORBIDDEN,
            )
        if payload.new_role not in STAFF_ROLES:
            raise AppError(
                code="INVALID_ROLE",
                message=f"Unknown staff role: {payload.new_role}",
                status_code=status.HTTP_400_BAD_REQUEST,
            )
        if payload.new_role in {"admin", "super_admin"} and actor.role != "super_admin":
            raise AppError(
                code="PRIVILEGE_ESCALATION_BLOCKED",
                message="Only Super Admin may assign Admin or Super Admin roles.",
                status_code=status.HTTP_403_FORBIDDEN,
            )

        prof = await self.db.scalar(select(StaffProfile).where(StaffProfile.id == staff_id))
        role_row = await self.db.scalar(select(UserRole).where(UserRole.user_id == staff_id))
        if prof is None or role_row is None:
            raise AppError(
                code="STAFF_NOT_FOUND",
                message="Staff member not found.",
                status_code=status.HTTP_404_NOT_FOUND,
            )
        if role_row.role == "super_admin" and actor.role != "super_admin":
            raise AppError(
                code="PRIVILEGE_ESCALATION_BLOCKED",
                message="Ordinary Admin cannot modify a Super Admin account.",
                status_code=status.HTTP_403_FORBIDDEN,
            )

        prev_role = role_row.role
        role_row.role = payload.new_role

        self.db.add(
            StaffAuditLog(
                actor_id=actor.user_id,
                actor_role=actor.role,
                action="admin.staff.role_changed",
                resource_type="staff_profile",
                resource_id=str(staff_id),
                details_json={
                    "previous_role": prev_role,
                    "new_role": payload.new_role,
                    "reason": payload.reason,
                },
            )
        )
        self.db.add(
            StaffNotification(
                staff_id=staff_id,
                category="role_updated",
                title="Staff Role Updated",
                body=f"Your staff role was updated to {ROLE_DISPLAY_NAMES.get(payload.new_role, payload.new_role)}.",
                severity="info",
                related_entity_type="staff_profile",
                related_entity_id=staff_id,
            )
        )
        await self.db.commit()
        return await self.get_staff_detail(staff_id)

    async def update_staff_availability(
        self,
        actor: StaffPrincipal,
        staff_id: UUID,
        payload: AdminStaffAvailabilityUpdateRequest,
    ) -> AdminStaffDetailResponse:
        if payload.availability_status not in {"available", "busy", "on_leave", "offline"}:
            raise AppError(
                code="INVALID_AVAILABILITY",
                message="availability_status must be one of available, busy, on_leave, offline.",
                status_code=status.HTTP_400_BAD_REQUEST,
            )
        prof = await self.db.scalar(select(StaffProfile).where(StaffProfile.id == staff_id))
        if prof is None:
            raise AppError(
                code="STAFF_NOT_FOUND",
                message="Staff member not found.",
                status_code=status.HTTP_404_NOT_FOUND,
            )
        av = await self.db.scalar(
            select(StaffAvailability).where(StaffAvailability.staff_user_id == staff_id)
        )
        if av is None:
            av = StaffAvailability(
                staff_user_id=staff_id,
                availability_status=payload.availability_status,
                is_available=payload.is_available,
            )
            self.db.add(av)
        else:
            av.availability_status = payload.availability_status
            av.is_available = payload.is_available

        self.db.add(
            StaffAuditLog(
                actor_id=actor.user_id,
                actor_role=actor.role,
                action="admin.staff.availability_updated",
                resource_type="staff_profile",
                resource_id=str(staff_id),
                details_json={
                    "availability_status": payload.availability_status,
                    "is_available": payload.is_available,
                    "reason": payload.reason,
                },
            )
        )
        await self.db.commit()
        return await self.get_staff_detail(staff_id)

    async def update_staff_capacity(
        self,
        actor: StaffPrincipal,
        staff_id: UUID,
        payload: AdminStaffCapacityUpdateRequest,
    ) -> AdminStaffDetailResponse:
        prof = await self.db.scalar(select(StaffProfile).where(StaffProfile.id == staff_id))
        if prof is None:
            raise AppError(
                code="STAFF_NOT_FOUND",
                message="Staff member not found.",
                status_code=status.HTTP_404_NOT_FOUND,
            )
        av = await self.db.scalar(
            select(StaffAvailability).where(StaffAvailability.staff_user_id == staff_id)
        )
        if av is None:
            av = StaffAvailability(
                staff_user_id=staff_id,
                maximum_active_assignments=payload.maximum_active_assignments,
            )
            self.db.add(av)
        else:
            av.maximum_active_assignments = payload.maximum_active_assignments

        self.db.add(
            StaffAuditLog(
                actor_id=actor.user_id,
                actor_role=actor.role,
                action="admin.staff.capacity_updated",
                resource_type="staff_profile",
                resource_id=str(staff_id),
                details_json={
                    "maximum_active_assignments": payload.maximum_active_assignments,
                    "reason": payload.reason,
                },
            )
        )
        await self.db.commit()
        return await self.get_staff_detail(staff_id)

    async def get_department_detail(self, department_id: UUID) -> AdminDepartmentDetailResponse:
        dept = await self.db.scalar(select(Department).where(Department.id == department_id))
        if dept is None:
            raise AppError(
                code="DEPARTMENT_NOT_FOUND",
                message="Department not found.",
                status_code=status.HTTP_404_NOT_FOUND,
            )
        all_staff = await self._build_directory_items()
        members = [s for s in all_staff if s.department_id == department_id]
        open_exc = len(
            (
                await self.db.execute(
                    select(OperationalException).where(
                        OperationalException.assigned_department_id == department_id,
                        OperationalException.exception_status.notin_(["RESOLVED", "CLOSED"]),
                    )
                )
            ).scalars().all()
        )
        return AdminDepartmentDetailResponse(
            id=dept.id,
            code=dept.code,
            name=dept.name,
            description=dept.description,
            is_active=dept.is_active,
            staff_count=len(members),
            active_claims=sum(m.active_claims for m in members),
            open_exceptions=open_exc,
            members=members,
        )

    async def update_department(
        self,
        actor: StaffPrincipal,
        department_id: UUID,
        payload: AdminDepartmentUpdateRequest,
    ) -> AdminDepartmentDetailResponse:
        dept = await self.db.scalar(select(Department).where(Department.id == department_id))
        if dept is None:
            raise AppError(
                code="DEPARTMENT_NOT_FOUND",
                message="Department not found.",
                status_code=status.HTTP_404_NOT_FOUND,
            )
        if payload.is_active is False and dept.is_active:
            detail = await self.get_department_detail(department_id)
            if detail.active_claims > 0 or detail.open_exceptions > 0:
                raise AppError(
                    code="DEPARTMENT_HAS_ACTIVE_WORK",
                    message="Cannot deactivate department with active claim assignments or open exceptions. Reassign work first.",
                    status_code=status.HTTP_409_CONFLICT,
                )
        if payload.name is not None:
            dept.name = payload.name
        if payload.description is not None:
            dept.description = payload.description
        if payload.is_active is not None:
            dept.is_active = payload.is_active

        self.db.add(
            StaffAuditLog(
                actor_id=actor.user_id,
                actor_role=actor.role,
                action="admin.department.updated",
                resource_type="department",
                resource_id=str(department_id),
                details_json={"name": dept.name, "is_active": dept.is_active},
            )
        )
        await self.db.commit()
        return await self.get_department_detail(department_id)

    async def add_department_member(
        self,
        actor: StaffPrincipal,
        department_id: UUID,
        payload: AdminDepartmentMemberRequest,
    ) -> AdminDepartmentDetailResponse:
        await self.update_staff_profile(
            actor,
            payload.staff_user_id,
            AdminStaffProfileUpdateRequest(department_id=department_id),
        )
        return await self.get_department_detail(department_id)

    async def remove_department_member(
        self,
        actor: StaffPrincipal,
        department_id: UUID,
        staff_id: UUID,
    ) -> AdminDepartmentDetailResponse:
        prof = await self.db.scalar(
            select(StaffProfile).where(
                StaffProfile.id == staff_id, StaffProfile.department_id == department_id
            )
        )
        if prof is None:
            raise AppError(
                code="MEMBER_NOT_FOUND",
                message="Staff member is not assigned to this department.",
                status_code=status.HTTP_404_NOT_FOUND,
            )
        prof.department_id = None
        self.db.add(
            StaffAuditLog(
                actor_id=actor.user_id,
                actor_role=actor.role,
                action="admin.department.member_removed",
                resource_type="department",
                resource_id=str(department_id),
                details_json={"staff_user_id": str(staff_id)},
            )
        )
        await self.db.commit()
        return await self.get_department_detail(department_id)

    async def list_permissions_catalog(self) -> list[PermissionCatalogItem]:
        return [
            PermissionCatalogItem(code=code, module=mod, description=desc)
            for code, mod, desc in ALL_PERMISSIONS
        ]

    async def get_workload_overview(self) -> AdminWorkloadOverviewResponse:
        staff_items = await self._build_directory_items()
        assigned_keys = {
            (a.insurance_type, a.claim_id)
            for a in (
                await self.db.execute(
                    select(StaffAssignment).where(
                        StaffAssignment.is_current.is_(True),
                        StaffAssignment.assignment_status.notin_(["completed", "cancelled", "reassigned"]),
                    )
                )
            ).scalars().all()
        }
        unassigned_claims = 0
        for c in (
            await self.db.execute(select(Claim).where(Claim.internal_status != "draft"))
        ).scalars().all():
            if c.internal_status.lower() not in _TERMINAL_CLAIM_STATUSES and ("motor", c.id) not in assigned_keys:
                unassigned_claims += 1
        for hc in (
            await self.db.execute(
                select(HealthInsuranceClaim).where(HealthInsuranceClaim.claim_status != "draft")
            )
        ).scalars().all():
            if hc.claim_status.lower() not in _TERMINAL_CLAIM_STATUSES and ("health", hc.id) not in assigned_keys:
                unassigned_claims += 1
        for lc in (
            await self.db.execute(
                select(LifeInsuranceClaim).where(LifeInsuranceClaim.claim_status != "draft")
            )
        ).scalars().all():
            if lc.claim_status.lower() not in _TERMINAL_CLAIM_STATUSES and ("life", lc.id) not in assigned_keys:
                unassigned_claims += 1

        open_excs = (
            await self.db.execute(
                select(OperationalException).where(
                    OperationalException.exception_status.notin_(["RESOLVED", "CLOSED"])
                )
            )
        ).scalars().all()
        unassigned_excs = sum(1 for e in open_excs if e.assigned_staff_id is None)

        return AdminWorkloadOverviewResponse(
            generated_at=datetime.now(UTC),
            total_staff=len(staff_items),
            active_staff=sum(1 for s in staff_items if s.account_status == "active"),
            available_staff=sum(
                1 for s in staff_items if s.account_status == "active" and s.is_available
            ),
            assigned_claims=len(assigned_keys),
            open_exceptions=len(open_excs),
            pending_tasks=sum(s.pending_tasks for s in staff_items),
            unassigned_claims=unassigned_claims,
            unassigned_exceptions=unassigned_excs,
        )

    async def list_department_workloads(self) -> list[DepartmentWorkloadItem]:
        depts = (await self.db.execute(select(Department).order_by(Department.name.asc()))).scalars().all()
        staff_items = await self._build_directory_items()
        open_excs = (
            await self.db.execute(
                select(OperationalException).where(
                    OperationalException.exception_status.notin_(["RESOLVED", "CLOSED"])
                )
            )
        ).scalars().all()
        out: list[DepartmentWorkloadItem] = []
        for d in depts:
            members = [s for s in staff_items if s.department_id == d.id]
            exc_cnt = sum(1 for e in open_excs if e.assigned_department_id == d.id)
            out.append(
                DepartmentWorkloadItem(
                    department_id=d.id,
                    code=d.code,
                    name=d.name,
                    is_active=d.is_active,
                    staff_count=len(members),
                    active_claims=sum(m.active_claims for m in members),
                    open_exceptions=exc_cnt,
                )
            )
        return out

    async def list_unassigned_work(self) -> list[UnassignedWorkItem]:
        assigned_keys = {
            (a.insurance_type, a.claim_id)
            for a in (
                await self.db.execute(
                    select(StaffAssignment).where(StaffAssignment.is_current.is_(True))
                )
            ).scalars().all()
        }
        now = datetime.now(UTC)
        items: list[UnassignedWorkItem] = []
        for c in (
            await self.db.execute(select(Claim).where(Claim.internal_status != "draft"))
        ).scalars().all():
            if c.internal_status.lower() not in _TERMINAL_CLAIM_STATUSES and ("motor", c.id) not in assigned_keys:
                items.append(
                    UnassignedWorkItem(
                        work_type="claim",
                        id=c.id,
                        reference=c.claim_number,
                        insurance_type="motor",
                        status_or_severity=c.internal_status,
                        created_at=_ensure_utc(c.submitted_at or c.created_at) or now,
                    )
                )
        for ex in (
            await self.db.execute(
                select(OperationalException).where(
                    OperationalException.assigned_staff_id.is_(None),
                    OperationalException.exception_status.notin_(["RESOLVED", "CLOSED"]),
                )
            )
        ).scalars().all():
            items.append(
                UnassignedWorkItem(
                    work_type="exception",
                    id=ex.id,
                    reference=ex.exception_reference,
                    insurance_type=ex.insurance_type,
                    status_or_severity=ex.severity,
                    created_at=_ensure_utc(ex.created_at) or now,
                )
            )
        items.sort(key=lambda i: i.created_at)
        return items
