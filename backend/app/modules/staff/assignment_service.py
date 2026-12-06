"""Automatic & Manual Staff Claim Assignment Service (Least-Loaded, Availability-Aware, Idempotent)."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any, Literal
from uuid import UUID

from fastapi import status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import AppError
from app.modules.dashboard.models import Claim, Vehicle
from app.modules.identity.models import CustomerProfile, UserRole
from app.modules.staff.models import (
    StaffAssignment,
    StaffAssignmentEvent,
    StaffAuditLog,
    StaffAvailability,
    StaffNotification,
    StaffProfile,
)
from app.modules.staff.rbac import StaffPrincipal

ACTIVE_ASSIGNMENT_STATUSES = {"assigned", "accepted", "in_progress", "waiting_for_information"}
ELIGIBLE_MOTOR_ROLES = {"claims_officer", "operations_supervisor"}
ALLOWED_TRANSITIONS: dict[str, tuple[str, str]] = {
    "accept": ("assigned", "accepted"),
    "start": ("accepted", "in_progress"),
    "complete": ("in_progress", "completed"),
    "escalate": ("in_progress", "waiting_for_information"),
}


class StaffAssignmentService:
    def __init__(self, db: AsyncSession) -> None:
        self.db = db

    async def _get_active_loads(self) -> dict[UUID, int]:
        rows = (
            await self.db.execute(
                select(StaffAssignment.staff_user_id, func.count(StaffAssignment.id))
                .where(
                    StaffAssignment.is_current.is_(True),
                    StaffAssignment.staff_user_id.is_not(None),
                    StaffAssignment.assignment_status.in_(ACTIVE_ASSIGNMENT_STATUSES),
                )
                .group_by(StaffAssignment.staff_user_id)
            )
        ).all()
        return {uid: int(cnt) for uid, cnt in rows if uid is not None}

    async def _find_eligible_motor_staff(self) -> list[tuple[StaffProfile, UserRole, int, int]]:
        """Return [(StaffProfile, UserRole, active_load, max_load)] sorted by least load."""
        profiles = (
            await self.db.scalars(
                select(StaffProfile).where(
                    StaffProfile.account_status == "active",
                    StaffProfile.employment_status == "active",
                    StaffProfile.insurance_scope.in_(["motor", "all"]),
                )
            )
        ).all()
        if not profiles:
            return []

        ids = [p.id for p in profiles]
        roles = {
            r.user_id: r
            for r in (
                await self.db.scalars(select(UserRole).where(UserRole.user_id.in_(ids)))
            ).all()
        }
        cust_profiles = {
            c.id: c
            for c in (
                await self.db.scalars(select(CustomerProfile).where(CustomerProfile.id.in_(ids)))
            ).all()
        }
        avails = {
            a.staff_user_id: a
            for a in (
                await self.db.scalars(
                    select(StaffAvailability).where(StaffAvailability.staff_user_id.in_(ids))
                )
            ).all()
        }
        loads = await self._get_active_loads()

        eligible: list[tuple[StaffProfile, UserRole, int, int]] = []
        for sp in profiles:
            ur = roles.get(sp.id)
            cp = cust_profiles.get(sp.id)
            if ur is None or ur.role not in ELIGIBLE_MOTOR_ROLES:
                continue
            if cp is not None and cp.account_status != "active":
                continue
            av = avails.get(sp.id)
            max_load = 10
            if av is not None:
                if not av.is_available or av.availability_status != "available":
                    continue
                max_load = av.maximum_active_assignments
            current_load = loads.get(sp.id, 0)
            if current_load >= max_load:
                continue
            eligible.append((sp, ur, current_load, max_load))

        eligible.sort(key=lambda item: (item[2], item[0].employee_code, str(item[0].id)))
        return eligible

    async def _notify_supervisors_unassigned(self, claim: Claim) -> None:
        sup_roles = (
            await self.db.scalars(
                select(UserRole).where(UserRole.role.in_(["operations_supervisor", "admin"]))
            )
        ).all()
        for ur in sup_roles:
            self.db.add(
                StaffNotification(
                    staff_id=ur.user_id,
                    category="unassigned_claim",
                    title="Motor Claim Requires Manual Assignment",
                    body=f"Claim {claim.claim_number} was placed in the unassigned queue because no eligible Motor Claims Officer was available.",
                    severity="warning",
                    related_entity_type="claim",
                    related_entity_id=claim.id,
                )
            )

    async def assign_motor_claim(
        self,
        *,
        claim_id: UUID,
        priority: str = "medium",
        actor_id: UUID | None = None,
    ) -> StaffAssignment:
        """Idempotently assign a committed motor claim using availability-aware least-loaded selection."""
        existing = await self.db.scalar(
            select(StaffAssignment).where(
                StaffAssignment.claim_id == claim_id,
                StaffAssignment.insurance_type == "motor",
                StaffAssignment.is_current.is_(True),
            )
        )
        if existing is not None:
            return existing

        claim = await self.db.scalar(select(Claim).where(Claim.id == claim_id))
        if claim is None:
            raise AppError("CLAIM_NOT_FOUND", "Claim not found.", status.HTTP_404_NOT_FOUND)

        now = datetime.now(UTC)
        eligible = await self._find_eligible_motor_staff()

        if eligible:
            selected_sp, selected_role, load_cnt, max_load = eligible[0]
            assignment = StaffAssignment(
                claim_id=claim.id,
                claim_reference=claim.claim_number,
                staff_user_id=selected_sp.id,
                assigned_by=actor_id,
                insurance_type="motor",
                assignment_status="assigned",
                assignment_strategy="automatic",
                assignment_reason=f"Auto-assigned via least-loaded strategy (active={load_cnt}/{max_load}).",
                priority=priority,
                is_current=True,
                assigned_at=now,
            )
            self.db.add(assignment)
            await self.db.flush()
            self.db.add(
                StaffAssignmentEvent(
                    assignment_id=assignment.id,
                    actor_user_id=actor_id,
                    action="auto_assigned",
                    previous_staff_user_id=None,
                    new_staff_user_id=selected_sp.id,
                    reason=assignment.assignment_reason,
                    metadata_json={"role": selected_role.role, "active_load": load_cnt},
                )
            )
            self.db.add(
                StaffNotification(
                    staff_id=selected_sp.id,
                    category="claim_assignment",
                    title="New Motor Claim Assigned",
                    body=f"A new motor insurance claim ({claim.claim_number}) has been assigned to you.",
                    severity="info",
                    related_entity_type="claim",
                    related_entity_id=claim.id,
                )
            )
            self.db.add(
                StaffAuditLog(
                    actor_id=actor_id or selected_sp.id,
                    actor_role="system" if actor_id is None else selected_role.role,
                    action="claim.auto_assigned",
                    resource_type="staff_assignment",
                    resource_id=str(assignment.id),
                    outcome="success",
                    details_json={"claim_number": claim.claim_number, "staff_user_id": str(selected_sp.id)},
                )
            )
        else:
            assignment = StaffAssignment(
                claim_id=claim.id,
                claim_reference=claim.claim_number,
                staff_user_id=None,
                assigned_by=actor_id,
                insurance_type="motor",
                assignment_status="unassigned",
                assignment_strategy="automatic",
                assignment_reason="No eligible or available Motor Claims Officer met workload criteria.",
                priority=priority,
                is_current=True,
                assigned_at=None,
            )
            self.db.add(assignment)
            await self.db.flush()
            self.db.add(
                StaffAssignmentEvent(
                    assignment_id=assignment.id,
                    actor_user_id=actor_id,
                    action="moved_to_unassigned_queue",
                    previous_staff_user_id=None,
                    new_staff_user_id=None,
                    reason=assignment.assignment_reason,
                    metadata_json={},
                )
            )
            await self._notify_supervisors_unassigned(claim)
            if actor_id:
                self.db.add(
                    StaffAuditLog(
                        actor_id=actor_id,
                        actor_role="system",
                        action="claim.unassigned_fallback",
                        resource_type="staff_assignment",
                        resource_id=str(assignment.id),
                        outcome="success",
                        details_json={"claim_number": claim.claim_number},
                    )
                )

        await self.db.commit()
        await self.db.refresh(assignment)
        return assignment

    async def _serialize_assignment(self, a: StaffAssignment) -> dict[str, Any]:
        claim = await self.db.scalar(select(Claim).where(Claim.id == a.claim_id))
        veh = (
            await self.db.scalar(select(Vehicle).where(Vehicle.id == claim.vehicle_id))
            if claim
            else None
        )
        sp = (
            await self.db.scalar(select(StaffProfile).where(StaffProfile.id == a.staff_user_id))
            if a.staff_user_id
            else None
        )
        return {
            "id": str(a.id),
            "claim_id": str(a.claim_id),
            "claim_reference": a.claim_reference,
            "staff_user_id": str(a.staff_user_id) if a.staff_user_id else None,
            "assigned_staff_name": sp.full_name if sp else None,
            "insurance_type": a.insurance_type,
            "assignment_status": a.assignment_status,
            "assignment_strategy": a.assignment_strategy,
            "assignment_reason": a.assignment_reason,
            "priority": a.priority,
            "is_current": a.is_current,
            "vehicle_registration": (veh.display_registration_number or veh.registration_number) if veh else None,
            "incident_date": claim.accident_at.isoformat() if claim and claim.accident_at else None,
            "claim_status": claim.customer_status if claim else None,
            "customer_id": str(claim.customer_id) if claim else None,
            "assigned_at": a.assigned_at.isoformat() if a.assigned_at else None,
            "accepted_at": a.accepted_at.isoformat() if a.accepted_at else None,
            "started_at": a.started_at.isoformat() if a.started_at else None,
            "completed_at": a.completed_at.isoformat() if a.completed_at else None,
            "created_at": a.created_at.isoformat(),
        }

    async def list_staff_assignments(
        self,
        staff: StaffPrincipal,
        *,
        status_filter: str | None = None,
        search: str | None = None,
        limit: int = 50,
    ) -> list[dict[str, Any]]:
        stmt = select(StaffAssignment).where(
            StaffAssignment.staff_user_id == staff.user_id,
            StaffAssignment.is_current.is_(True),
        )
        if status_filter:
            stmt = stmt.where(StaffAssignment.assignment_status == status_filter)
        if search and search.strip():
            stmt = stmt.where(StaffAssignment.claim_reference.ilike(f"%{search.strip()}%"))
        rows = (
            await self.db.scalars(stmt.order_by(StaffAssignment.created_at.desc()).limit(limit))
        ).all()
        return [await self._serialize_assignment(r) for r in rows]

    async def get_staff_assignment_detail(
        self, staff: StaffPrincipal, assignment_id: UUID
    ) -> dict[str, Any]:
        a = await self.db.scalar(select(StaffAssignment).where(StaffAssignment.id == assignment_id))
        if a is None:
            raise AppError("ASSIGNMENT_NOT_FOUND", "Assignment not found.", status.HTTP_404_NOT_FOUND)
        if a.staff_user_id != staff.user_id and not staff.has_permission("tasks.assign.team"):
            raise AppError(
                "FORBIDDEN_ASSIGNMENT_ACCESS",
                "You can only access claims assigned to you.",
                status.HTTP_403_FORBIDDEN,
            )
        events = (
            await self.db.scalars(
                select(StaffAssignmentEvent)
                .where(StaffAssignmentEvent.assignment_id == a.id)
                .order_by(StaffAssignmentEvent.created_at.desc())
            )
        ).all()
        data = await self._serialize_assignment(a)
        data["events"] = [
            {
                "id": str(e.id),
                "action": e.action,
                "reason": e.reason,
                "created_at": e.created_at.isoformat(),
            }
            for e in events
        ]
        return data

    async def transition_assignment(
        self,
        staff: StaffPrincipal,
        assignment_id: UUID,
        action: Literal["accept", "start", "complete", "escalate"],
        reason: str = "",
    ) -> dict[str, Any]:
        a = await self.db.scalar(select(StaffAssignment).where(StaffAssignment.id == assignment_id))
        if a is None:
            raise AppError("ASSIGNMENT_NOT_FOUND", "Assignment not found.", status.HTTP_404_NOT_FOUND)
        if a.staff_user_id != staff.user_id:
            raise AppError(
                "FORBIDDEN_ASSIGNMENT_ACCESS",
                "You can only update assignments owned by you.",
                status.HTTP_403_FORBIDDEN,
            )

        now = datetime.now(UTC)
        if action == "accept":
            if a.assignment_status != "assigned":
                raise AppError("INVALID_TRANSITION", "Assignment must be 'assigned' to accept.", status.HTTP_409_CONFLICT)
            a.assignment_status = "accepted"
            a.accepted_at = now
        elif action == "start":
            if a.assignment_status not in {"assigned", "accepted", "waiting_for_information"}:
                raise AppError("INVALID_TRANSITION", "Cannot start work from current status.", status.HTTP_409_CONFLICT)
            a.assignment_status = "in_progress"
            if a.accepted_at is None:
                a.accepted_at = now
            a.started_at = now
        elif action == "complete":
            if a.assignment_status not in {"accepted", "in_progress"}:
                raise AppError("INVALID_TRANSITION", "Assignment must be active to complete.", status.HTTP_409_CONFLICT)
            a.assignment_status = "completed"
            a.completed_at = now
        elif action == "escalate":
            a.assignment_status = "waiting_for_information"

        self.db.add(
            StaffAssignmentEvent(
                assignment_id=a.id,
                actor_user_id=staff.user_id,
                action=f"assignment_{action}",
                previous_staff_user_id=a.staff_user_id,
                new_staff_user_id=a.staff_user_id,
                reason=reason or f"Staff executed {action}",
                metadata_json={"new_status": a.assignment_status},
            )
        )
        self.db.add(
            StaffAuditLog(
                actor_id=staff.user_id,
                actor_role=staff.role,
                action=f"assignment.{action}",
                resource_type="staff_assignment",
                resource_id=str(a.id),
                outcome="success",
                details_json={"claim_reference": a.claim_reference, "status": a.assignment_status},
            )
        )
        await self.db.commit()
        await self.db.refresh(a)
        return await self._serialize_assignment(a)

    # -----------------------------------------------------------------------
    # Admin & Supervisor Assignment Management
    # -----------------------------------------------------------------------

    async def list_admin_assignments(self, *, unassigned_only: bool = False, limit: int = 100) -> list[dict[str, Any]]:
        stmt = select(StaffAssignment).where(StaffAssignment.is_current.is_(True))
        if unassigned_only:
            stmt = stmt.where(StaffAssignment.assignment_status == "unassigned")
        rows = (await self.db.scalars(stmt.order_by(StaffAssignment.created_at.desc()).limit(limit))).all()
        return [await self._serialize_assignment(r) for r in rows]

    async def _validate_target_staff(self, target_staff_id: UUID) -> StaffProfile:
        sp = await self.db.scalar(select(StaffProfile).where(StaffProfile.id == target_staff_id))
        if sp is None or sp.account_status != "active" or sp.employment_status != "active":
            raise AppError("STAFF_NOT_ELIGIBLE", "Target employee is not active.", status.HTTP_400_BAD_REQUEST)
        if sp.insurance_scope not in {"motor", "all"}:
            raise AppError("INCOMPATIBLE_DEPARTMENT", "Employee is not authorized for Motor Insurance.", status.HTTP_400_BAD_REQUEST)
        ur = await self.db.scalar(select(UserRole).where(UserRole.user_id == target_staff_id))
        if ur is None or ur.role not in ELIGIBLE_MOTOR_ROLES:
            raise AppError("INCOMPATIBLE_ROLE", "Employee role is not eligible for Motor claim assignment.", status.HTTP_400_BAD_REQUEST)
        return sp

    async def manual_assign_claim(
        self,
        staff: StaffPrincipal,
        *,
        claim_id: UUID,
        target_staff_id: UUID,
        reason: str,
        priority: str = "medium",
    ) -> dict[str, Any]:
        sp = await self._validate_target_staff(target_staff_id)
        claim = await self.db.scalar(select(Claim).where(Claim.id == claim_id))
        if claim is None:
            raise AppError("CLAIM_NOT_FOUND", "Claim not found.", status.HTTP_404_NOT_FOUND)

        now = datetime.now(UTC)
        current = await self.db.scalar(
            select(StaffAssignment).where(
                StaffAssignment.claim_id == claim_id,
                StaffAssignment.insurance_type == "motor",
                StaffAssignment.is_current.is_(True),
            )
        )
        prev_staff_id: UUID | None = None
        if current is not None:
            prev_staff_id = current.staff_user_id
            current.is_current = False
            current.assignment_status = "reassigned"
            current.reassigned_at = now

        new_a = StaffAssignment(
            claim_id=claim.id,
            claim_reference=claim.claim_number,
            staff_user_id=sp.id,
            assigned_by=staff.user_id,
            insurance_type="motor",
            assignment_status="assigned",
            assignment_strategy="manual",
            assignment_reason=reason,
            priority=priority,
            is_current=True,
            assigned_at=now,
        )
        self.db.add(new_a)
        await self.db.flush()
        self.db.add(
            StaffAssignmentEvent(
                assignment_id=new_a.id,
                actor_user_id=staff.user_id,
                action="manual_assigned",
                previous_staff_user_id=prev_staff_id,
                new_staff_user_id=sp.id,
                reason=reason,
                metadata_json={"priority": priority},
            )
        )
        self.db.add(
            StaffNotification(
                staff_id=sp.id,
                category="claim_assignment",
                title="New Motor Claim Assigned",
                body=f"Claim {claim.claim_number} has been manually assigned to you.",
                severity="info",
                related_entity_type="claim",
                related_entity_id=claim.id,
            )
        )
        self.db.add(
            StaffAuditLog(
                actor_id=staff.user_id,
                actor_role=staff.role,
                action="admin.claim_manually_assigned",
                resource_type="staff_assignment",
                resource_id=str(new_a.id),
                outcome="success",
                details_json={"claim_number": claim.claim_number, "target_staff_id": str(sp.id)},
            )
        )
        await self.db.commit()
        await self.db.refresh(new_a)
        return await self._serialize_assignment(new_a)

    async def reassign_assignment(
        self,
        staff: StaffPrincipal,
        *,
        assignment_id: UUID,
        target_staff_id: UUID,
        reason: str,
    ) -> dict[str, Any]:
        old = await self.db.scalar(select(StaffAssignment).where(StaffAssignment.id == assignment_id))
        if old is None:
            raise AppError("ASSIGNMENT_NOT_FOUND", "Assignment not found.", status.HTTP_404_NOT_FOUND)
        return await self.manual_assign_claim(
            staff,
            claim_id=old.claim_id,
            target_staff_id=target_staff_id,
            reason=reason,
            priority=old.priority,
        )

    async def get_staff_workload(self) -> list[dict[str, Any]]:
        profiles = (
            await self.db.scalars(
                select(StaffProfile).where(StaffProfile.account_status == "active")
            )
        ).all()
        loads = await self._get_active_loads()
        avails = {
            a.staff_user_id: a
            for a in (await self.db.scalars(select(StaffAvailability))).all()
        }
        roles = {r.user_id: r.role for r in (await self.db.scalars(select(UserRole))).all()}
        return [
            {
                "staff_user_id": str(sp.id),
                "employee_code": sp.employee_code,
                "full_name": sp.full_name,
                "role": roles.get(sp.id, "staff"),
                "insurance_scope": sp.insurance_scope,
                "active_assignments": loads.get(sp.id, 0),
                "maximum_active_assignments": avails[sp.id].maximum_active_assignments if sp.id in avails else 10,
                "is_available": avails[sp.id].is_available if sp.id in avails else True,
                "availability_status": avails[sp.id].availability_status if sp.id in avails else "available",
            }
            for sp in profiles
        ]
