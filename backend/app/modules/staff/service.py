"""Service logic for the AutoInsure AI Staff Portal (RBAC, Tasks, Claims, Underwriting, OCR, Fraud, Support, Finance, Supervisor, Admin)."""

from __future__ import annotations

import hashlib
import secrets
from datetime import UTC, datetime, timedelta
from typing import Any, Literal
from uuid import UUID, uuid4

from fastapi import status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import AppError
from app.core.security import CurrentPrincipal
from app.modules.claims.models import ClaimDecision, ClaimEvent
from app.modules.dashboard.models import Claim, Policy
from app.modules.documents.models import (
    Document,
    DocumentCorrectionRequest,
    DocumentExtractedField,
    DocumentOCRResult,
)
from app.modules.health.models import (
    HealthClaimDocument,
    HealthInsuranceClaim,
    HealthInsurancePolicy,
)
from app.modules.identity.models import CustomerProfile, UserRole
from app.modules.intelligence.models import ClaimModelVersion, ClaimPrediction
from app.modules.life.models import (
    LifeClaimDocument,
    LifeInsuranceApplication,
    LifeInsuranceClaim,
    LifeInsuranceNominee,
)
from app.modules.payments.models import Payment, Refund
from app.modules.services.models import SupportTicket
from app.modules.staff.models import (
    Department,
    FraudCase,
    StaffAuditLog,
    StaffCopilotRun,
    StaffInternalNote,
    StaffInvitation,
    StaffNotification,
    StaffProfile,
    StaffTask,
    StaffTaskEvent,
    UnderwritingDecision,
)
from app.modules.staff.rbac import (
    PRIVILEGED_MFA_ROLES,
    ROLE_DISPLAY_NAMES,
    StaffPrincipal,
)
from app.modules.staff.schemas import (
    AdminOverviewResponse,
    FinanceReserveOverviewResponse,
    FraudCaseItem,
    FraudCaseUpdateRequest,
    FraudRiskAssessmentItem,
    IndividualReserveItem,
    StaffActivityItem,
    StaffApplicationDetailResponse,
    StaffApplicationSummary,
    StaffClaimDecisionRequest,
    StaffClaimDecisionResponse,
    StaffClaimDetailResponse,
    StaffClaimQueueItem,
    StaffCustomerSearchItem,
    StaffDashboardDeadlineItem,
    StaffDashboardKpis,
    StaffDashboardOverviewResponse,
    StaffDocumentCorrectionRequest,
    StaffDocumentDetailResponse,
    StaffDocumentFieldReviewRequest,
    StaffDocumentFieldReviewResponse,
    StaffDocumentQueueItem,
    StaffDocumentReviewFieldItem,
    StaffDocumentReviewResponse,
    StaffDocumentVerifyRequest,
    StaffEscalateRequest,
    StaffInternalNoteCreateRequest,
    StaffInternalNoteItem,
    StaffInvitationResponse,
    StaffInviteCreateRequest,
    StaffMemberItem,
    StaffMemberStatusUpdateRequest,
    StaffNotificationItem,
    StaffProfileResponse,
    StaffRefundApproveRequest,
    StaffRefundItem,
    StaffSupportTicketItem,
    StaffSupportTicketUpdateRequest,
    StaffTaskCreateRequest,
    StaffTaskDetailResponse,
    StaffTaskEventItem,
    StaffTaskItem,
    StaffTaskStatusUpdateRequest,
    StaffTransactionItem,
    SupervisorOverviewResponse,
    TeamWorkloadItem,
    UnderwritingDecisionRequest,
    UnderwritingDecisionResponse,
)

TERMINAL_CLAIM_STATUSES = {"settled", "rejected", "withdrawn", "closed"}
OPEN_TASK_STATUSES = {"new", "assigned", "in_progress", "waiting_for_documents", "escalated"}


class StaffPortalService:
    def __init__(self, db: AsyncSession) -> None:
        self.db = db

    async def _audit(
        self,
        *,
        actor_id: UUID,
        actor_role: str,
        action: str,
        resource_type: str,
        resource_id: str,
        outcome: str = "success",
        details: dict[str, Any] | None = None,
    ) -> None:
        self.db.add(
            StaffAuditLog(
                actor_id=actor_id,
                actor_role=actor_role,
                action=action,
                resource_type=resource_type,
                resource_id=resource_id,
                outcome=outcome,
                details_json=details or {},
            )
        )

    def _allowed_modules_for_permissions(self, perms: frozenset[str]) -> list[str]:
        modules = ["overview", "tasks", "notifications", "profile"]
        if "applications.read" in perms:
            modules.append("applications")
        if "claims.read" in perms:
            modules.append("claims")
        if "documents.read" in perms:
            modules.append("documents")
        if "fraud.read" in perms:
            modules.append("fraud")
        if "copilot.use" in perms:
            modules.append("copilot")
        if "customers.search" in perms or "support.read" in perms:
            modules.append("customers")
            modules.append("communications")
        if "finance.read" in perms:
            modules.append("finance")
        if "supervisor.read" in perms or "reports.read" in perms:
            modules.append("reports")
        if "admin.staff.manage" in perms:
            modules.append("admin")
        return modules

    # -----------------------------------------------------------------------
    # 1. Profile & Notifications
    # -----------------------------------------------------------------------

    async def get_staff_profile(self, staff: StaffPrincipal) -> StaffProfileResponse:
        sp = staff.staff_profile
        return StaffProfileResponse(
            user_id=staff.user_id,
            employee_code=sp.employee_code if sp else f"STF-{str(staff.user_id)[:8].upper()}",
            full_name=sp.full_name if sp else (staff.principal.email or "Staff Member"),
            work_email=sp.work_email if sp else staff.principal.email,
            role=staff.role,
            role_display_name=ROLE_DISPLAY_NAMES.get(staff.role, staff.role.replace("_", " ").title()),
            department_id=staff.department_id,
            department_name=staff.department_name,
            designation_title=staff.designation_title,
            insurance_scope=staff.insurance_scope,
            employment_status=sp.employment_status if sp else "active",
            account_status=sp.account_status if sp else staff.principal.account_status,
            underwriting_authority_limit_paise=sp.underwriting_authority_limit_paise if sp else 0,
            claims_authority_limit_paise=sp.claims_authority_limit_paise if sp else 0,
            mfa_required=sp.mfa_required if sp else (staff.role in PRIVILEGED_MFA_ROLES),
            mfa_enrolled=staff.principal.mfa_enrolled,
            aal=staff.principal.aal,
            permissions=sorted(staff.permissions),
            allowed_modules=self._allowed_modules_for_permissions(staff.permissions),
            last_login_at=sp.last_login_at if sp else None,
        )

    async def list_notifications(self, staff: StaffPrincipal, limit: int = 30) -> list[StaffNotificationItem]:
        rows = (
            await self.db.scalars(
                select(StaffNotification)
                .where(StaffNotification.staff_id == staff.user_id)
                .order_by(StaffNotification.created_at.desc())
                .limit(limit)
            )
        ).all()
        return [
            StaffNotificationItem(
                id=n.id,
                category=n.category,
                title=n.title,
                body=n.body,
                severity=n.severity,
                related_entity_type=n.related_entity_type,
                related_entity_id=n.related_entity_id,
                is_read=n.is_read,
                created_at=n.created_at,
            )
            for n in rows
        ]

    async def mark_notification_read(self, staff: StaffPrincipal, notification_id: UUID) -> StaffNotificationItem:
        n = await self.db.scalar(
            select(StaffNotification).where(
                StaffNotification.id == notification_id,
                StaffNotification.staff_id == staff.user_id,
            )
        )
        if n is None:
            raise AppError("NOTIFICATION_NOT_FOUND", "Notification not found.", status.HTTP_404_NOT_FOUND)
        n.is_read = True
        n.read_at = datetime.now(UTC)
        await self.db.commit()
        return StaffNotificationItem(
            id=n.id,
            category=n.category,
            title=n.title,
            body=n.body,
            severity=n.severity,
            related_entity_type=n.related_entity_type,
            related_entity_id=n.related_entity_id,
            is_read=n.is_read,
            created_at=n.created_at,
        )

    # -----------------------------------------------------------------------
    # 2. Dashboard Overview (Real DB Queries, Permission-Filtered)
    # -----------------------------------------------------------------------

    async def get_dashboard_overview(self, staff: StaffPrincipal) -> StaffDashboardOverviewResponse:
        now = datetime.now(UTC)
        today_start = now.replace(hour=0, minute=0, second=0, microsecond=0)

        my_tasks = (
            await self.db.scalars(
                select(StaffTask)
                .where(StaffTask.assigned_to_id == staff.user_id)
                .order_by(StaffTask.created_at.desc())
                .limit(20)
            )
        ).all()

        assigned_count = sum(1 for t in my_tasks if t.status in OPEN_TASK_STATUSES)
        escalated_count = sum(1 for t in my_tasks if t.status == "escalated")
        completed_today = sum(
            1
            for t in my_tasks
            if t.status == "completed" and t.completed_at and t.completed_at.replace(tzinfo=UTC) >= today_start
        )

        recent_claims: list[StaffClaimQueueItem] = []
        if staff.has_permission("claims.read"):
            recent_claims = await self.list_claims_queue(limit=5)

        pending_apps: list[StaffApplicationSummary] = []
        if staff.has_permission("applications.read"):
            pending_apps = await self.list_applications(limit=5)

        doc_queue: list[StaffDocumentQueueItem] = []
        if staff.has_permission("documents.read"):
            doc_queue = await self.list_document_queue(limit=5)

        fraud_alerts: list[FraudRiskAssessmentItem] = []
        if staff.has_permission("fraud.read"):
            fraud_alerts = await self.list_fraud_assessments(limit=5)

        pending_reviews = len(recent_claims) + len(pending_apps) + len(doc_queue)

        activity_rows = (
            await self.db.scalars(
                select(StaffAuditLog)
                .where(StaffAuditLog.actor_id == staff.user_id)
                .order_by(StaffAuditLog.created_at.desc())
                .limit(10)
            )
        ).all()

        task_items = [self._to_task_item(t) for t in my_tasks]
        urgent_cases = [t for t in task_items if t.priority in {"urgent", "high"} or t.status == "escalated"][:5]
        deadlines = [
            StaffDashboardDeadlineItem(
                task_id=t.id,
                task_reference=t.task_reference,
                title=t.title,
                insurance_type=t.insurance_type,
                priority=t.priority,
                status=t.status,
                due_at=t.due_at,
            )
            for t in my_tasks
            if t.due_at is not None and t.status in OPEN_TASK_STATUSES
        ][:5]

        return StaffDashboardOverviewResponse(
            kpis=StaffDashboardKpis(
                assigned_tasks=assigned_count,
                pending_reviews=pending_reviews,
                escalated_cases=escalated_count,
                completed_today=completed_today,
            ),
            assigned_tasks=task_items[:8],
            pending_applications=pending_apps,
            recent_claims=recent_claims,
            urgent_cases=urgent_cases,
            document_queue=doc_queue,
            fraud_alerts=fraud_alerts,
            recent_activity=[
                StaffActivityItem(
                    id=a.id,
                    actor_id=a.actor_id,
                    actor_role=a.actor_role,
                    action=a.action,
                    resource_type=a.resource_type,
                    resource_id=a.resource_id,
                    outcome=a.outcome,
                    created_at=a.created_at,
                )
                for a in activity_rows
            ],
            upcoming_deadlines=deadlines,
        )

    # -----------------------------------------------------------------------
    # 3. Staff Task Management
    # -----------------------------------------------------------------------

    def _to_task_item(self, t: StaffTask, assigned_name: str | None = None) -> StaffTaskItem:
        return StaffTaskItem(
            id=t.id,
            task_reference=t.task_reference,
            assigned_to_id=t.assigned_to_id,
            assigned_to_name=assigned_name,
            supervisor_id=t.supervisor_id,
            insurance_type=t.insurance_type,
            task_category=t.task_category,
            related_entity_type=t.related_entity_type,
            related_entity_id=t.related_entity_id,
            related_reference=t.related_reference,
            priority=t.priority,
            title=t.title,
            description=t.description,
            status=t.status,
            assigned_at=t.assigned_at,
            due_at=t.due_at,
            completed_at=t.completed_at,
            created_at=t.created_at,
            updated_at=t.updated_at,
        )

    async def list_tasks(
        self,
        staff: StaffPrincipal,
        *,
        insurance_type: str | None = None,
        status_filter: str | None = None,
        priority: str | None = None,
        search: str | None = None,
        scope: str = "mine",
        limit: int = 50,
    ) -> list[StaffTaskItem]:
        stmt = select(StaffTask)
        if scope == "team" and staff.has_permission("tasks.assign.team"):
            if staff.department_id and staff.role not in {"admin", "super_admin"}:
                stmt = stmt.where(StaffTask.department_id == staff.department_id)
        else:
            stmt = stmt.where(StaffTask.assigned_to_id == staff.user_id)

        if insurance_type:
            stmt = stmt.where(StaffTask.insurance_type == insurance_type)
        if status_filter:
            stmt = stmt.where(StaffTask.status == status_filter)
        if priority:
            stmt = stmt.where(StaffTask.priority == priority)
        if search:
            like = f"%{search.strip()}%"
            stmt = stmt.where(
                (StaffTask.task_reference.ilike(like))
                | (StaffTask.related_reference.ilike(like))
                | (StaffTask.title.ilike(like))
            )

        rows = (await self.db.scalars(stmt.order_by(StaffTask.created_at.desc()).limit(limit))).all()
        return [self._to_task_item(t) for t in rows]

    async def create_task(self, staff: StaffPrincipal, payload: StaffTaskCreateRequest) -> StaffTaskItem:
        now = datetime.now(UTC)
        assignee = payload.assigned_to_id or staff.user_id
        if assignee != staff.user_id and not staff.has_permission("tasks.assign.team"):
            raise AppError(
                "FORBIDDEN_TASK_ASSIGN",
                "You do not have permission to assign tasks to other employees.",
                status.HTTP_403_FORBIDDEN,
            )

        task = StaffTask(
            task_reference=f"TSK-{now.year}-{uuid4().hex[:6].upper()}",
            assigned_to_id=assignee,
            supervisor_id=payload.supervisor_id or (staff.staff_profile.supervisor_id if staff.staff_profile else None),
            department_id=staff.department_id,
            insurance_type=payload.insurance_type,
            task_category=payload.task_category,
            related_entity_type=payload.related_entity_type,
            related_entity_id=payload.related_entity_id,
            related_reference=payload.related_reference,
            priority=payload.priority,
            title=payload.title,
            description=payload.description,
            status="assigned" if assignee else "new",
            assigned_at=now if assignee else None,
            due_at=payload.due_at,
            created_by=staff.user_id,
        )
        self.db.add(task)
        await self.db.flush()
        self.db.add(
            StaffTaskEvent(
                task_id=task.id,
                actor_id=staff.user_id,
                event_type="task_created",
                from_status=None,
                to_status=task.status,
                note="Task created.",
                metadata_json={"priority": task.priority},
            )
        )
        await self._audit(
            actor_id=staff.user_id,
            actor_role=staff.role,
            action="task.create",
            resource_type="staff_task",
            resource_id=str(task.id),
            details={"task_reference": task.task_reference},
        )
        await self.db.commit()
        await self.db.refresh(task)
        return self._to_task_item(task)

    async def _get_authorized_task(self, staff: StaffPrincipal, task_id: UUID) -> StaffTask:
        task = await self.db.scalar(select(StaffTask).where(StaffTask.id == task_id))
        if task is None:
            raise AppError("TASK_NOT_FOUND", "Task not found.", status.HTTP_404_NOT_FOUND)
        if task.assigned_to_id != staff.user_id and not staff.has_permission("tasks.assign.team"):
            raise AppError(
                "FORBIDDEN_TASK_ACCESS",
                "You can only access or modify tasks assigned to you.",
                status.HTTP_403_FORBIDDEN,
            )
        return task

    async def get_task_detail(self, staff: StaffPrincipal, task_id: UUID) -> StaffTaskDetailResponse:
        task = await self._get_authorized_task(staff, task_id)
        events = (
            await self.db.scalars(
                select(StaffTaskEvent)
                .where(StaffTaskEvent.task_id == task.id)
                .order_by(StaffTaskEvent.created_at.desc())
            )
        ).all()
        notes = (
            await self.db.scalars(
                select(StaffInternalNote)
                .where(
                    StaffInternalNote.entity_type == "task",
                    StaffInternalNote.entity_id == task.id,
                )
                .order_by(StaffInternalNote.created_at.desc())
            )
        ).all()
        return StaffTaskDetailResponse(
            task=self._to_task_item(task),
            events=[
                StaffTaskEventItem(
                    id=e.id,
                    actor_id=e.actor_id,
                    event_type=e.event_type,
                    from_status=e.from_status,
                    to_status=e.to_status,
                    note=e.note,
                    created_at=e.created_at,
                )
                for e in events
            ],
            notes=[
                StaffInternalNoteItem(
                    id=n.id,
                    entity_type=n.entity_type,
                    entity_id=n.entity_id,
                    author_id=n.author_id,
                    visibility=n.visibility,
                    note_text=n.note_text,
                    created_at=n.created_at,
                )
                for n in notes
            ],
        )

    async def update_task_status(
        self,
        staff: StaffPrincipal,
        task_id: UUID,
        payload: StaffTaskStatusUpdateRequest,
    ) -> StaffTaskItem:
        task = await self._get_authorized_task(staff, task_id)
        prev = task.status
        task.status = payload.status
        if payload.status == "completed":
            task.completed_at = datetime.now(UTC)

        self.db.add(
            StaffTaskEvent(
                task_id=task.id,
                actor_id=staff.user_id,
                event_type="status_changed",
                from_status=prev,
                to_status=payload.status,
                note=payload.note or f"Status updated from {prev} to {payload.status}.",
                metadata_json={},
            )
        )
        await self._audit(
            actor_id=staff.user_id,
            actor_role=staff.role,
            action="task.status_update",
            resource_type="staff_task",
            resource_id=str(task.id),
            details={"from": prev, "to": payload.status},
        )
        await self.db.commit()
        await self.db.refresh(task)
        return self._to_task_item(task)

    async def add_internal_note(
        self,
        staff: StaffPrincipal,
        *,
        entity_type: str,
        entity_id: UUID,
        payload: StaffInternalNoteCreateRequest,
    ) -> StaffInternalNoteItem:
        if entity_type == "task":
            await self._get_authorized_task(staff, entity_id)

        note = StaffInternalNote(
            entity_type=entity_type,
            entity_id=entity_id,
            author_id=staff.user_id,
            visibility=payload.visibility,
            note_text=payload.note_text,
        )
        self.db.add(note)
        await self._audit(
            actor_id=staff.user_id,
            actor_role=staff.role,
            action="note.create",
            resource_type=entity_type,
            resource_id=str(entity_id),
        )
        await self.db.commit()
        await self.db.refresh(note)
        return StaffInternalNoteItem(
            id=note.id,
            entity_type=note.entity_type,
            entity_id=note.entity_id,
            author_id=note.author_id,
            visibility=note.visibility,
            note_text=note.note_text,
            created_at=note.created_at,
        )

    async def escalate_task(
        self,
        staff: StaffPrincipal,
        task_id: UUID,
        payload: StaffEscalateRequest,
    ) -> StaffTaskItem:
        task = await self._get_authorized_task(staff, task_id)
        prev = task.status
        task.status = "escalated"
        if payload.supervisor_id:
            task.supervisor_id = payload.supervisor_id
        self.db.add(
            StaffTaskEvent(
                task_id=task.id,
                actor_id=staff.user_id,
                event_type="supervisor_assistance_requested",
                from_status=prev,
                to_status="escalated",
                note=payload.reason,
                metadata_json={"supervisor_id": str(task.supervisor_id) if task.supervisor_id else None},
            )
        )
        if task.supervisor_id:
            self.db.add(
                StaffNotification(
                    staff_id=task.supervisor_id,
                    category="escalation",
                    title=f"Escalated Task {task.task_reference}",
                    body=payload.reason,
                    severity="urgent",
                    related_entity_type="staff_task",
                    related_entity_id=task.id,
                )
            )
        await self._audit(
            actor_id=staff.user_id,
            actor_role=staff.role,
            action="task.escalate",
            resource_type="staff_task",
            resource_id=str(task.id),
            details={"reason": payload.reason},
        )
        await self.db.commit()
        await self.db.refresh(task)
        return self._to_task_item(task)

    # -----------------------------------------------------------------------
    # 4. Claims Management (Motor, Health, Life)
    # -----------------------------------------------------------------------

    async def list_claims_queue(
        self,
        limit: int = 50,
        insurance_type: str | None = None,
        status_filter: str | None = None,
        search: str | None = None,
    ) -> list[StaffClaimQueueItem]:
        results: list[StaffClaimQueueItem] = []

        if insurance_type in {None, "motor"}:
            stmt = select(Claim).order_by(Claim.created_at.desc()).limit(limit)
            if status_filter:
                stmt = stmt.where(Claim.internal_status == status_filter)
            if search:
                stmt = stmt.where(Claim.claim_number.ilike(f"%{search.strip()}%"))
            claims = (await self.db.scalars(stmt)).all()
            claim_ids = [c.id for c in claims]
            latest_pred_by_claim: dict[UUID, int] = {}
            if claim_ids:
                preds = (
                    await self.db.scalars(
                        select(ClaimPrediction)
                        .where(ClaimPrediction.claim_id.in_(claim_ids))
                        .order_by(ClaimPrediction.created_at.desc())
                    )
                ).all()
                for p in preds:
                    if p.claim_id not in latest_pred_by_claim and p.predicted_amount_paise is not None:
                        latest_pred_by_claim[p.claim_id] = p.predicted_amount_paise
            results.extend(
                [
                    StaffClaimQueueItem(
                        id=c.id,
                        insurance_type="motor",
                        claim_reference=c.claim_number,
                        customer_id=c.customer_id,
                        policy_id=c.policy_id,
                        accident_type=c.accident_type,
                        internal_status=c.internal_status,
                        customer_status=c.customer_status,
                        customer_estimated_amount_paise=c.customer_estimated_amount_paise,
                        latest_prediction_paise=latest_pred_by_claim.get(c.id),
                        fraud_review_flagged=c.fraud_review_flagged,
                        submitted_at=c.submitted_at,
                        created_at=c.created_at,
                    )
                    for c in claims
                ]
            )

        if insurance_type == "health":
            h_stmt = select(HealthInsuranceClaim).order_by(HealthInsuranceClaim.created_at.desc()).limit(limit)
            if status_filter:
                h_stmt = h_stmt.where(HealthInsuranceClaim.claim_status == status_filter)
            if search:
                h_stmt = h_stmt.where(HealthInsuranceClaim.claim_reference.ilike(f"%{search.strip()}%"))
            h_claims = (await self.db.scalars(h_stmt)).all()
            results.extend(
                [
                    StaffClaimQueueItem(
                        id=hc.id,
                        insurance_type="health",
                        claim_reference=hc.claim_reference,
                        customer_id=hc.customer_id,
                        policy_id=hc.policy_id,
                        accident_type=hc.claim_type,
                        internal_status=hc.claim_status,
                        customer_status=hc.claim_status,
                        customer_estimated_amount_paise=hc.claimed_amount_paise,
                        latest_prediction_paise=None,
                        fraud_review_flagged=False,
                        submitted_at=hc.created_at,
                        created_at=hc.created_at,
                    )
                    for hc in h_claims
                ]
            )

        if insurance_type == "life":
            l_stmt = select(LifeInsuranceClaim).order_by(LifeInsuranceClaim.created_at.desc()).limit(limit)
            if status_filter:
                l_stmt = l_stmt.where(LifeInsuranceClaim.claim_status == status_filter)
            if search:
                l_stmt = l_stmt.where(LifeInsuranceClaim.claim_reference.ilike(f"%{search.strip()}%"))
            l_claims = (await self.db.scalars(l_stmt)).all()
            results.extend(
                [
                    StaffClaimQueueItem(
                        id=lc.id,
                        insurance_type="life",
                        claim_reference=lc.claim_reference,
                        customer_id=lc.customer_id,
                        policy_id=lc.policy_id,
                        accident_type="life_claim",
                        internal_status=lc.claim_status,
                        customer_status=lc.claim_status,
                        customer_estimated_amount_paise=None,
                        latest_prediction_paise=None,
                        fraud_review_flagged=False,
                        submitted_at=lc.created_at,
                        created_at=lc.created_at,
                    )
                    for lc in l_claims
                ]
            )

        return results[:limit]

    async def get_claim_detail(
        self,
        staff: StaffPrincipal,
        claim_id: UUID,
        insurance_type: Literal["motor", "health", "life"] = "motor",
    ) -> StaffClaimDetailResponse:
        notes = (
            await self.db.scalars(
                select(StaffInternalNote)
                .where(
                    StaffInternalNote.entity_type == "claim",
                    StaffInternalNote.entity_id == claim_id,
                )
                .order_by(StaffInternalNote.created_at.desc())
            )
        ).all()
        audit_rows = (
            await self.db.scalars(
                select(StaffAuditLog)
                .where(StaffAuditLog.resource_id == str(claim_id))
                .order_by(StaffAuditLog.created_at.desc())
                .limit(20)
            )
        ).all()

        note_items = [
            StaffInternalNoteItem(
                id=n.id,
                entity_type=n.entity_type,
                entity_id=n.entity_id,
                author_id=n.author_id,
                visibility=n.visibility,
                note_text=n.note_text,
                created_at=n.created_at,
            )
            for n in notes
        ]
        audit_items = [
            StaffActivityItem(
                id=a.id,
                actor_id=a.actor_id,
                actor_role=a.actor_role,
                action=a.action,
                resource_type=a.resource_type,
                resource_id=a.resource_id,
                outcome=a.outcome,
                created_at=a.created_at,
            )
            for a in audit_rows
        ]

        if insurance_type == "motor":
            claim = await self.db.scalar(select(Claim).where(Claim.id == claim_id))
            if claim is None:
                raise AppError("CLAIM_NOT_FOUND", "Claim not found.", status.HTTP_404_NOT_FOUND)
            cust = await self.db.scalar(select(CustomerProfile).where(CustomerProfile.id == claim.customer_id))
            pol = await self.db.scalar(select(Policy).where(Policy.id == claim.policy_id))
            pred = await self.db.scalar(
                select(ClaimPrediction)
                .where(ClaimPrediction.claim_id == claim.id)
                .order_by(ClaimPrediction.created_at.desc())
            )
            docs = (
                await self.db.scalars(select(Document).where(Document.claim_id == claim.id))
            ).all()
            events = (
                await self.db.scalars(
                    select(ClaimEvent)
                    .where(ClaimEvent.claim_id == claim.id)
                    .order_by(ClaimEvent.created_at.desc())
                )
            ).all()
            return StaffClaimDetailResponse(
                id=claim.id,
                insurance_type="motor",
                claim_reference=claim.claim_number,
                customer_id=claim.customer_id,
                customer_name=cust.display_name if cust else None,
                policy_id=claim.policy_id,
                policy_number_masked=pol.policy_number_masked if pol else None,
                internal_status=claim.internal_status,
                customer_status=claim.customer_status,
                summary_details={
                    "accident_type": claim.accident_type,
                    "accident_at": claim.accident_at.isoformat() if claim.accident_at else None,
                    "accident_location": claim.accident_location_address,
                    "description": claim.accident_description,
                },
                financial_details={
                    "customer_estimated_amount_paise": claim.customer_estimated_amount_paise,
                    "reserve_estimate_paise": pred.predicted_amount_paise if pred else (claim.customer_estimated_amount_paise or 2_500_000),
                },
                advisory_ai_estimate=(
                    {
                        "predicted_amount_paise": pred.predicted_amount_paise,
                        "lower_bound_paise": pred.lower_estimate_paise,
                        "upper_bound_paise": pred.upper_estimate_paise,
                        "disclaimer": "Advisory AI estimate only.",
                    }
                    if pred
                    else None
                ),
                fraud_indicator=(
                    {"fraud_review_flagged": claim.fraud_review_flagged}
                    if staff.has_permission("fraud.read") or claim.fraud_review_flagged
                    else None
                ),
                documents=[
                    {
                        "id": str(d.id),
                        "document_type": d.document_type,
                        "filename": d.original_filename,
                        "verification_status": d.verification_status,
                        "processing_status": d.processing_status,
                    }
                    for d in docs
                ],
                timeline=[
                    {
                        "event_type": e.event_type,
                        "previous_status": e.previous_status,
                        "new_status": e.new_status,
                        "description": e.description,
                        "created_at": e.created_at.isoformat(),
                    }
                    for e in events
                ],
                notes=note_items,
                audit_trail=audit_items,
            )

        if insurance_type == "health":
            hc = await self.db.scalar(select(HealthInsuranceClaim).where(HealthInsuranceClaim.id == claim_id))
            if hc is None:
                raise AppError("CLAIM_NOT_FOUND", "Health claim not found.", status.HTTP_404_NOT_FOUND)
            h_docs = (
                await self.db.scalars(
                    select(HealthClaimDocument).where(HealthClaimDocument.claim_id == hc.id)
                )
            ).all()
            return StaffClaimDetailResponse(
                id=hc.id,
                insurance_type="health",
                claim_reference=hc.claim_reference,
                customer_id=hc.customer_id,
                policy_id=hc.policy_id,
                internal_status=hc.claim_status,
                customer_status=hc.claim_status,
                summary_details={
                    "patient_name": hc.insured_member_name,
                    "hospital_name": hc.hospital_name,
                    "admission_date": hc.admission_date,
                    "discharge_date": hc.discharge_date,
                    "diagnosis_summary": hc.provider_diagnosis,
                },
                financial_details={
                    "claimed_amount_paise": hc.claimed_amount_paise,
                },
                documents=[
                    {
                        "id": str(d.id),
                        "document_type": d.document_category,
                        "filename": d.original_filename,
                        "ocr_status": d.ocr_status,
                    }
                    for d in h_docs
                ],
                timeline=[{"event_type": "claim_status", "new_status": hc.claim_status, "created_at": hc.updated_at.isoformat()}],
                notes=note_items,
                audit_trail=audit_items,
            )

        lc = await self.db.scalar(select(LifeInsuranceClaim).where(LifeInsuranceClaim.id == claim_id))
        if lc is None:
            raise AppError("CLAIM_NOT_FOUND", "Life claim not found.", status.HTTP_404_NOT_FOUND)
        l_docs = (
            await self.db.scalars(
                select(LifeClaimDocument).where(LifeClaimDocument.claim_id == lc.id)
            )
        ).all()
        nominees = (
            await self.db.scalars(
                select(LifeInsuranceNominee).where(LifeInsuranceNominee.policy_id == lc.policy_id)
            )
        ).all()
        return StaffClaimDetailResponse(
            id=lc.id,
            insurance_type="life",
            claim_reference=lc.claim_reference,
            customer_id=lc.customer_id,
            policy_id=lc.policy_id,
            internal_status=lc.claim_status,
            customer_status=lc.claim_status,
            summary_details={
                "life_assured_name": lc.life_assured_name,
                "claimant_name": lc.claimant_name,
                "claimant_relationship": lc.claimant_relationship,
                "date_of_death": lc.date_of_death,
                "nominees_count": len(nominees),
            },
            financial_details={},
            documents=[
                {
                    "id": str(d.id),
                    "document_type": d.document_category,
                    "filename": d.original_filename,
                    "ocr_status": d.ocr_status,
                }
                for d in l_docs
            ],
            timeline=[{"event_type": "claim_status", "new_status": lc.claim_status, "created_at": lc.updated_at.isoformat()}],
            notes=note_items,
            audit_trail=audit_items,
        )

    async def record_claim_decision(
        self,
        claim_id: UUID,
        payload: StaffClaimDecisionRequest,
        principal: CurrentPrincipal,
    ) -> StaffClaimDecisionResponse:
        now = datetime.now(UTC)
        if payload.insurance_type == "health":
            hc = await self.db.scalar(select(HealthInsuranceClaim).where(HealthInsuranceClaim.id == claim_id))
            if hc is None:
                raise AppError("CLAIM_NOT_FOUND", "Health claim not found.", status.HTTP_404_NOT_FOUND)
            if hc.claim_status in TERMINAL_CLAIM_STATUSES:
                raise AppError("CLAIM_ALREADY_FINALIZED", "Claim is already finalized.", status.HTTP_409_CONFLICT)
            hc.claim_status = payload.decision
            await self._audit(
                actor_id=principal.user_id,
                actor_role=principal.role,
                action=f"health_claim.{payload.decision}",
                resource_type="health_claim",
                resource_id=str(hc.id),
                details={"reason": payload.reason, "approved_amount_paise": payload.approved_amount_paise},
            )
            await self.db.commit()
            return StaffClaimDecisionResponse(
                claim_id=hc.id,
                insurance_type="health",
                decision=payload.decision,
                internal_status=hc.claim_status,
                customer_status=hc.claim_status,
                decided_by=principal.user_id,
                decided_at=now,
            )

        if payload.insurance_type == "life":
            lc = await self.db.scalar(select(LifeInsuranceClaim).where(LifeInsuranceClaim.id == claim_id))
            if lc is None:
                raise AppError("CLAIM_NOT_FOUND", "Life claim not found.", status.HTTP_404_NOT_FOUND)
            if lc.claim_status in TERMINAL_CLAIM_STATUSES:
                raise AppError("CLAIM_ALREADY_FINALIZED", "Claim is already finalized.", status.HTTP_409_CONFLICT)
            lc.claim_status = payload.decision
            await self._audit(
                actor_id=principal.user_id,
                actor_role=principal.role,
                action=f"life_claim.{payload.decision}",
                resource_type="life_claim",
                resource_id=str(lc.id),
                details={"reason": payload.reason},
            )
            await self.db.commit()
            return StaffClaimDecisionResponse(
                claim_id=lc.id,
                insurance_type="life",
                decision=payload.decision,
                internal_status=lc.claim_status,
                customer_status=lc.claim_status,
                decided_by=principal.user_id,
                decided_at=now,
            )

        claim = await self.db.scalar(select(Claim).where(Claim.id == claim_id))
        if claim is None:
            raise AppError("CLAIM_NOT_FOUND", "Claim not found.", status.HTTP_404_NOT_FOUND)
        if claim.internal_status in TERMINAL_CLAIM_STATUSES:
            raise AppError(
                "CLAIM_ALREADY_FINALIZED",
                f"Claim is already in terminal status '{claim.internal_status}'.",
                status.HTTP_409_CONFLICT,
            )

        status_map = {
            "approved": ("approved", "approved"),
            "rejected": ("rejected", "rejected"),
            "additional_info_required": ("additional_info_required", "additional_info_required"),
        }
        new_internal, new_customer = status_map[payload.decision]
        previous_status = claim.internal_status
        claim.internal_status = new_internal
        claim.customer_status = new_customer

        decision = ClaimDecision(
            claim_id=claim.id,
            customer_id=claim.customer_id,
            decision_type=payload.decision,
            decided_by_type="claims_officer",
            authorized_source=f"staff:{principal.user_id}",
            customer_visible_reason=payload.reason,
            approved_amount_paise=payload.approved_amount_paise,
            decision_reference=f"DEC-{claim.claim_number}",
            decision_date=now,
        )
        self.db.add(decision)
        self.db.add(
            ClaimEvent(
                claim_id=claim.id,
                customer_id=claim.customer_id,
                event_type=f"claim_{payload.decision}",
                previous_status=previous_status,
                new_status=new_internal,
                actor_type="claims_officer",
                actor_id=principal.user_id,
                description=f"Claims Officer recorded decision: {payload.decision}.",
                is_customer_visible=True,
            )
        )
        await self._audit(
            actor_id=principal.user_id,
            actor_role=principal.role,
            action=f"motor_claim.{payload.decision}",
            resource_type="claim",
            resource_id=str(claim.id),
            details={"reason": payload.reason, "approved_amount_paise": payload.approved_amount_paise},
        )
        await self.db.commit()

        return StaffClaimDecisionResponse(
            claim_id=claim.id,
            insurance_type="motor",
            decision=payload.decision,
            internal_status=new_internal,
            customer_status=new_customer,
            decided_by=principal.user_id,
            decided_at=now,
        )

    # -----------------------------------------------------------------------
    # 5. Applications & Underwriting
    # -----------------------------------------------------------------------

    async def list_applications(
        self,
        insurance_type: str | None = None,
        limit: int = 50,
    ) -> list[StaffApplicationSummary]:
        items: list[StaffApplicationSummary] = []

        if insurance_type in {None, "life"}:
            l_apps = (
                await self.db.scalars(
                    select(LifeInsuranceApplication)
                    .order_by(LifeInsuranceApplication.created_at.desc())
                    .limit(limit)
                )
            ).all()
            items.extend(
                [
                    StaffApplicationSummary(
                        id=a.id,
                        application_reference=a.application_reference,
                        customer_id=a.customer_id,
                        customer_name=a.applicant_name,
                        insurance_type="life",
                        product_name="Life Protection Plan",
                        coverage_amount_paise=a.sum_assured_paise,
                        application_date=a.created_at,
                        status=a.application_status,
                    )
                    for a in l_apps
                ]
            )

        if insurance_type in {None, "health"}:
            h_pols = (
                await self.db.scalars(
                    select(HealthInsurancePolicy)
                    .order_by(HealthInsurancePolicy.created_at.desc())
                    .limit(limit)
                )
            ).all()
            items.extend(
                [
                    StaffApplicationSummary(
                        id=hp.id,
                        application_reference=hp.policy_reference,
                        customer_id=hp.customer_id,
                        customer_name=None,
                        insurance_type="health",
                        product_name=hp.plan_name,
                        coverage_amount_paise=hp.sum_insured_paise,
                        application_date=hp.created_at,
                        status=hp.policy_status,
                    )
                    for hp in h_pols
                ]
            )

        if insurance_type in {None, "motor"}:
            m_pols = (
                await self.db.scalars(
                    select(Policy).order_by(Policy.created_at.desc()).limit(limit)
                )
            ).all()
            items.extend(
                [
                    StaffApplicationSummary(
                        id=mp.id,
                        application_reference=mp.policy_number_masked or f"POL-{str(mp.id)[:8].upper()}",
                        customer_id=mp.customer_id,
                        customer_name=None,
                        insurance_type="motor",
                        product_name=mp.product_name or mp.policy_type,
                        coverage_amount_paise=mp.idv_paise,
                        application_date=mp.created_at,
                        status=mp.status,
                    )
                    for mp in m_pols
                ]
            )

        return items[:limit]

    async def get_application_detail(
        self,
        insurance_type: Literal["motor", "health", "life"],
        application_id: UUID,
    ) -> StaffApplicationDetailResponse:
        declared: dict[str, Any] = {}
        summary: StaffApplicationSummary | None = None

        if insurance_type == "life":
            app_row = await self.db.scalar(
                select(LifeInsuranceApplication).where(LifeInsuranceApplication.id == application_id)
            )
            if app_row is None:
                raise AppError("APPLICATION_NOT_FOUND", "Life application not found.", status.HTTP_404_NOT_FOUND)
            summary = StaffApplicationSummary(
                id=app_row.id,
                application_reference=app_row.application_reference,
                customer_id=app_row.customer_id,
                customer_name=app_row.applicant_name,
                insurance_type="life",
                product_name="Life Insurance Application",
                coverage_amount_paise=app_row.sum_assured_paise,
                application_date=app_row.created_at,
                status=app_row.application_status,
            )
            declared = {
                "applicant_name": app_row.applicant_name,
                "applicant_age": app_row.applicant_age,
                "tobacco_user": app_row.tobacco_user,
                "occupation": app_row.occupation,
                "annual_income_paise": app_row.annual_income_paise,
                "sum_assured_paise": app_row.sum_assured_paise,
            }
        elif insurance_type == "health":
            hp = await self.db.scalar(select(HealthInsurancePolicy).where(HealthInsurancePolicy.id == application_id))
            if hp is None:
                raise AppError("APPLICATION_NOT_FOUND", "Health policy application not found.", status.HTTP_404_NOT_FOUND)
            summary = StaffApplicationSummary(
                id=hp.id,
                application_reference=hp.policy_reference,
                customer_id=hp.customer_id,
                insurance_type="health",
                product_name=hp.plan_name,
                coverage_amount_paise=hp.sum_insured_paise,
                application_date=hp.created_at,
                status=hp.policy_status,
            )
            declared = {"plan_name": hp.plan_name, "sum_insured_paise": hp.sum_insured_paise, "status": hp.policy_status}
        else:
            mp = await self.db.scalar(select(Policy).where(Policy.id == application_id))
            if mp is None:
                raise AppError("APPLICATION_NOT_FOUND", "Motor policy application not found.", status.HTTP_404_NOT_FOUND)
            summary = StaffApplicationSummary(
                id=mp.id,
                application_reference=mp.policy_number_masked or f"POL-{str(mp.id)[:8].upper()}",
                customer_id=mp.customer_id,
                insurance_type="motor",
                product_name=mp.product_name or mp.policy_type,
                coverage_amount_paise=mp.idv_paise,
                application_date=mp.created_at,
                status=mp.status,
            )
            declared = {
                "insurer_name": mp.insurer_name,
                "policy_type": mp.policy_type,
                "idv_paise": mp.idv_paise,
                "ncb_percentage": mp.ncb_percentage,
            }

        history = (
            await self.db.scalars(
                select(UnderwritingDecision)
                .where(
                    UnderwritingDecision.insurance_type == insurance_type,
                    UnderwritingDecision.application_id == application_id,
                )
                .order_by(UnderwritingDecision.created_at.desc())
            )
        ).all()
        notes = (
            await self.db.scalars(
                select(StaffInternalNote)
                .where(
                    StaffInternalNote.entity_type == "application",
                    StaffInternalNote.entity_id == application_id,
                )
                .order_by(StaffInternalNote.created_at.desc())
            )
        ).all()

        return StaffApplicationDetailResponse(
            application=summary,
            declared_details=declared,
            documents=[],
            underwriting_history=[
                {
                    "id": str(h.id),
                    "decision": h.decision,
                    "risk_rating": h.risk_rating,
                    "observations": h.observations,
                    "recommendation": h.recommendation,
                    "within_delegated_authority": h.within_delegated_authority,
                    "created_at": h.created_at.isoformat(),
                }
                for h in history
            ],
            notes=[
                StaffInternalNoteItem(
                    id=n.id,
                    entity_type=n.entity_type,
                    entity_id=n.entity_id,
                    author_id=n.author_id,
                    visibility=n.visibility,
                    note_text=n.note_text,
                    created_at=n.created_at,
                )
                for n in notes
            ],
        )

    async def record_underwriting_decision(
        self,
        staff: StaffPrincipal,
        insurance_type: Literal["motor", "health", "life"],
        application_id: UUID,
        payload: UnderwritingDecisionRequest,
    ) -> UnderwritingDecisionResponse:
        detail = await self.get_application_detail(insurance_type, application_id)
        coverage = detail.application.coverage_amount_paise
        limit = staff.staff_profile.underwriting_authority_limit_paise if staff.staff_profile else 0
        within_limit = limit == 0 or coverage <= limit or staff.role in {"admin", "super_admin", "operations_supervisor"}

        if payload.decision in {"approved", "rejected"} and not within_limit:
            raise AppError(
                "AUTHORITY_LIMIT_EXCEEDED",
                "Coverage exceeds your delegated underwriting authority limit. Escalate or recommend instead.",
                status.HTTP_403_FORBIDDEN,
            )

        uw = UnderwritingDecision(
            application_reference=detail.application.application_reference,
            insurance_type=insurance_type,
            application_id=application_id,
            customer_id=detail.application.customer_id,
            underwriter_id=staff.user_id,
            decision=payload.decision,
            risk_rating=payload.risk_rating,
            observations=payload.observations,
            recommendation=payload.recommendation,
            conditions_json=payload.conditions,
            coverage_amount_paise=coverage,
            within_delegated_authority=within_limit,
        )
        self.db.add(uw)
        if insurance_type == "life":
            app_row = await self.db.scalar(
                select(LifeInsuranceApplication).where(LifeInsuranceApplication.id == application_id)
            )
            if app_row and payload.decision in {"approved", "rejected"}:
                app_row.application_status = payload.decision

        await self._audit(
            actor_id=staff.user_id,
            actor_role=staff.role,
            action=f"underwriting.{payload.decision}",
            resource_type="application",
            resource_id=str(application_id),
            details={"insurance_type": insurance_type, "risk_rating": payload.risk_rating},
        )
        await self.db.commit()
        await self.db.refresh(uw)
        return UnderwritingDecisionResponse(
            id=uw.id,
            application_id=uw.application_id,
            insurance_type=uw.insurance_type,
            decision=uw.decision,
            risk_rating=uw.risk_rating,
            within_delegated_authority=uw.within_delegated_authority,
            underwriter_id=uw.underwriter_id,
            created_at=uw.created_at,
        )

    # -----------------------------------------------------------------------
    # 6. Document Verification & PaddleOCR
    # -----------------------------------------------------------------------

    async def list_document_queue(
        self,
        verification_status: str | None = None,
        limit: int = 50,
    ) -> list[StaffDocumentQueueItem]:
        stmt = select(Document).order_by(Document.created_at.desc()).limit(limit)
        if verification_status:
            stmt = stmt.where(Document.verification_status == verification_status)
        docs = (await self.db.scalars(stmt)).all()
        if not docs:
            return []

        doc_ids = [d.id for d in docs]
        ocr_results = (
            await self.db.scalars(
                select(DocumentOCRResult).where(DocumentOCRResult.document_id.in_(doc_ids))
            )
        ).all()
        ocr_map = {r.document_id: r for r in ocr_results}

        checksum_counts: dict[str, int] = {}
        for d in docs:
            if d.file_hash:
                checksum_counts[d.file_hash] = checksum_counts.get(d.file_hash, 0) + 1

        items: list[StaffDocumentQueueItem] = []
        for d in docs:
            ocr = ocr_map.get(d.id)
            conf = float(ocr.mean_confidence) if ocr and ocr.mean_confidence is not None else None
            dup = bool(d.file_hash and checksum_counts.get(d.file_hash, 0) > 1)
            inconsistent = bool(conf is not None and conf < 0.7)
            items.append(
                StaffDocumentQueueItem(
                    id=d.id,
                    customer_id=d.customer_id,
                    claim_id=d.claim_id,
                    policy_id=d.policy_id,
                    document_type=d.document_type,
                    original_filename=d.original_filename,
                    mime_type=d.content_type,
                    verification_status=d.verification_status,
                    ocr_status=ocr.processing_status if ocr else d.processing_status,
                    ocr_confidence=conf,
                    duplicate_alert=dup,
                    inconsistency_alert=inconsistent,
                    created_at=d.created_at,
                )
            )
        return items

    async def get_document_detail(self, document_id: UUID) -> StaffDocumentDetailResponse:
        doc = await self.db.scalar(select(Document).where(Document.id == document_id))
        if doc is None:
            raise AppError("DOCUMENT_NOT_FOUND", "Document not found.", status.HTTP_404_NOT_FOUND)
        ocr = await self.db.scalar(
            select(DocumentOCRResult)
            .where(DocumentOCRResult.document_id == doc.id)
            .order_by(DocumentOCRResult.created_at.desc())
        )
        ext_fields = (
            await self.db.scalars(
                select(DocumentExtractedField).where(DocumentExtractedField.document_id == doc.id)
            )
        ).all()
        corrections = (
            await self.db.scalars(
                select(DocumentCorrectionRequest)
                .where(DocumentCorrectionRequest.document_id == doc.id)
                .order_by(DocumentCorrectionRequest.created_at.desc())
            )
        ).all()
        notes = (
            await self.db.scalars(
                select(StaffInternalNote)
                .where(
                    StaffInternalNote.entity_type == "document",
                    StaffInternalNote.entity_id == doc.id,
                )
                .order_by(StaffInternalNote.created_at.desc())
            )
        ).all()

        extracted_fields: dict[str, Any] = {f.field_name: f.extracted_value for f in ext_fields}
        missing_fields = [f.field_name for f in ext_fields if f.validation_status == "missing" or not f.extracted_value]
        conf = float(ocr.mean_confidence) if ocr and ocr.mean_confidence is not None else None
        inconsistency_reasons: list[str] = []
        if conf is not None and conf < 0.7:
            inconsistency_reasons.append(f"Low OCR confidence ({conf:.0%}). Manual check required.")

        return StaffDocumentDetailResponse(
            document=StaffDocumentQueueItem(
                id=doc.id,
                customer_id=doc.customer_id,
                claim_id=doc.claim_id,
                policy_id=doc.policy_id,
                document_type=doc.document_type,
                original_filename=doc.original_filename,
                mime_type=doc.content_type,
                verification_status=doc.verification_status,
                ocr_status=ocr.processing_status if ocr else doc.processing_status,
                ocr_confidence=conf,
                duplicate_alert=False,
                inconsistency_alert=bool(inconsistency_reasons),
                created_at=doc.created_at,
            ),
            extracted_fields=extracted_fields,
            missing_fields=missing_fields,
            inconsistency_reasons=inconsistency_reasons,
            corrections=[
                {
                    "id": str(c.id),
                    "requested_document_type": c.requested_document_type,
                    "notes": c.notes,
                    "status": c.status,
                    "created_at": c.created_at.isoformat(),
                }
                for c in corrections
            ],
            notes=[
                StaffInternalNoteItem(
                    id=n.id,
                    entity_type=n.entity_type,
                    entity_id=n.entity_id,
                    author_id=n.author_id,
                    visibility=n.visibility,
                    note_text=n.note_text,
                    created_at=n.created_at,
                )
                for n in notes
            ],
        )

    async def verify_document(
        self,
        staff: StaffPrincipal,
        document_id: UUID,
        payload: StaffDocumentVerifyRequest,
    ) -> StaffDocumentQueueItem:
        doc = await self.db.scalar(select(Document).where(Document.id == document_id))
        if doc is None:
            raise AppError("DOCUMENT_NOT_FOUND", "Document not found.", status.HTTP_404_NOT_FOUND)
        status_map = {
            "under_review": "review_required",
            "verified": "verified_by_authorized_reviewer",
            "rejected": "rejected",
            "additional_information_required": "source_verification_pending",
        }
        doc.verification_status = status_map[payload.status]
        self.db.add(
            StaffInternalNote(
                entity_type="document",
                entity_id=doc.id,
                author_id=staff.user_id,
                visibility="staff_only",
                note_text=f"Verification status -> {payload.status}: {payload.note}",
            )
        )
        await self._audit(
            actor_id=staff.user_id,
            actor_role=staff.role,
            action="document.verify",
            resource_type="document",
            resource_id=str(doc.id),
            details={"status": doc.verification_status},
        )
        await self.db.commit()
        await self.db.refresh(doc)
        return StaffDocumentQueueItem(
            id=doc.id,
            customer_id=doc.customer_id,
            claim_id=doc.claim_id,
            policy_id=doc.policy_id,
            document_type=doc.document_type,
            original_filename=doc.original_filename,
            mime_type=doc.content_type,
            verification_status=doc.verification_status,
            ocr_status=doc.processing_status,
            created_at=doc.created_at,
        )

    async def add_document_correction(
        self,
        staff: StaffPrincipal,
        document_id: UUID,
        payload: StaffDocumentCorrectionRequest,
    ) -> dict[str, Any]:
        """Record a human correction without silently altering the original document or OCR extraction."""
        doc = await self.db.scalar(select(Document).where(Document.id == document_id))
        if doc is None:
            raise AppError("DOCUMENT_NOT_FOUND", "Document not found.", status.HTTP_404_NOT_FOUND)
        ext_field = await self.db.scalar(
            select(DocumentExtractedField).where(
                DocumentExtractedField.document_id == doc.id,
                DocumentExtractedField.field_name == payload.field_name,
            )
        )
        orig_val = ext_field.extracted_value if ext_field else None

        correction = DocumentCorrectionRequest(
            document_id=doc.id,
            customer_id=doc.customer_id,
            requested_document_type=doc.document_type,
            notes=f"[{payload.field_name}] orig={orig_val} -> corrected={payload.corrected_value} | reason: {payload.reason}",
            status="submitted",
        )
        self.db.add(correction)
        await self._audit(
            actor_id=staff.user_id,
            actor_role=staff.role,
            action="document.correction_recorded",
            resource_type="document",
            resource_id=str(doc.id),
            details={"field_name": payload.field_name, "original_value": orig_val, "corrected_value": payload.corrected_value},
        )
        await self.db.commit()
        await self.db.refresh(correction)
        return {
            "id": str(correction.id),
            "document_id": str(doc.id),
            "field_name": payload.field_name,
            "original_value": orig_val,
            "corrected_value": payload.corrected_value,
            "reason": payload.reason,
            "created_at": correction.created_at.isoformat(),
        }

    async def get_document_review_detail(self, document_id: UUID) -> StaffDocumentReviewResponse:
        """Return redacted OCR text, structured extracted fields, and review metadata for staff verification."""
        doc = await self.db.scalar(select(Document).where(Document.id == document_id))
        if doc is None:
            raise AppError("DOCUMENT_NOT_FOUND", "Document not found.", status.HTTP_404_NOT_FOUND)
        ocr = await self.db.scalar(
            select(DocumentOCRResult)
            .where(DocumentOCRResult.document_id == doc.id)
            .order_by(DocumentOCRResult.created_at.desc())
        )
        ext_fields = (
            await self.db.scalars(
                select(DocumentExtractedField)
                .where(DocumentExtractedField.document_id == doc.id)
                .order_by(DocumentExtractedField.page_number.asc(), DocumentExtractedField.field_name.asc())
            )
        ).all()
        corrections = (
            await self.db.scalars(
                select(DocumentCorrectionRequest)
                .where(DocumentCorrectionRequest.document_id == doc.id)
                .order_by(DocumentCorrectionRequest.created_at.desc())
            )
        ).all()
        notes = (
            await self.db.scalars(
                select(StaffInternalNote)
                .where(
                    StaffInternalNote.entity_type == "document",
                    StaffInternalNote.entity_id == doc.id,
                )
                .order_by(StaffInternalNote.created_at.desc())
            )
        ).all()

        missing_fields = [f.field_name for f in ext_fields if f.validation_status == "missing" or not f.extracted_value]
        conf = float(ocr.mean_confidence) if ocr and ocr.mean_confidence is not None else None
        inconsistency_reasons: list[str] = []
        if conf is not None and conf < 0.7:
            inconsistency_reasons.append(f"Low OCR confidence ({conf:.0%}). Manual check required.")
        if any(f.validation_status == "invalid" for f in ext_fields):
            inconsistency_reasons.append("One or more extracted fields failed format validation.")

        return StaffDocumentReviewResponse(
            document=StaffDocumentQueueItem(
                id=doc.id,
                customer_id=doc.customer_id,
                claim_id=doc.claim_id,
                policy_id=doc.policy_id,
                document_type=doc.document_type,
                original_filename=doc.original_filename,
                mime_type=doc.content_type,
                verification_status=doc.verification_status,
                ocr_status=ocr.processing_status if ocr else doc.processing_status,
                ocr_confidence=conf,
                duplicate_alert=False,
                inconsistency_alert=bool(inconsistency_reasons),
                created_at=doc.created_at,
            ),
            raw_ocr_text_redacted=ocr.extracted_text_redacted if ocr else None,
            ocr_provider=ocr.ocr_provider if ocr else None,
            ocr_model_version=ocr.model_version if ocr else None,
            page_count=ocr.page_count if ocr else None,
            processing_duration_ms=ocr.processing_duration_ms if ocr else None,
            fields=[
                StaffDocumentReviewFieldItem(
                    id=f.id,
                    field_name=f.field_name,
                    extracted_value=f.extracted_value,
                    data_type=f.data_type,
                    confidence=float(f.confidence),
                    page_number=f.page_number,
                    extraction_method=f.extraction_method,
                    validation_status=f.validation_status,
                    review_status=f.review_status,
                )
                for f in ext_fields
            ],
            missing_fields=missing_fields,
            inconsistency_reasons=inconsistency_reasons,
            corrections=[
                {
                    "id": str(c.id),
                    "requested_document_type": c.requested_document_type,
                    "notes": c.notes,
                    "status": c.status,
                    "created_at": c.created_at.isoformat(),
                }
                for c in corrections
            ],
            notes=[
                StaffInternalNoteItem(
                    id=n.id,
                    entity_type=n.entity_type,
                    entity_id=n.entity_id,
                    author_id=n.author_id,
                    visibility=n.visibility,
                    note_text=n.note_text,
                    created_at=n.created_at,
                )
                for n in notes
            ],
        )

    async def review_extracted_field(
        self,
        staff: StaffPrincipal,
        document_id: UUID,
        field_id: UUID,
        payload: StaffDocumentFieldReviewRequest,
    ) -> StaffDocumentFieldReviewResponse:
        """Accept, reject, or record a correction for a single extracted OCR field without overwriting raw OCR output."""
        doc = await self.db.scalar(select(Document).where(Document.id == document_id))
        if doc is None:
            raise AppError("DOCUMENT_NOT_FOUND", "Document not found.", status.HTTP_404_NOT_FOUND)
        ext_field = await self.db.scalar(
            select(DocumentExtractedField).where(
                DocumentExtractedField.id == field_id,
                DocumentExtractedField.document_id == doc.id,
            )
        )
        if ext_field is None:
            raise AppError("EXTRACTED_FIELD_NOT_FOUND", "Extracted field not found.", status.HTTP_404_NOT_FOUND)

        if payload.review_status == "corrected" and not (payload.corrected_value and payload.corrected_value.strip()):
            raise AppError(
                "CORRECTED_VALUE_REQUIRED",
                "A non-empty corrected_value is required when review_status is 'corrected'.",
                status.HTTP_422_UNPROCESSABLE_ENTITY,
            )

        ext_field.review_status = payload.review_status
        correction_recorded = False
        if payload.review_status == "corrected" and payload.corrected_value:
            self.db.add(
                DocumentCorrectionRequest(
                    document_id=doc.id,
                    customer_id=doc.customer_id,
                    requested_document_type=doc.document_type,
                    notes=(
                        f"[{ext_field.field_name}] orig={ext_field.extracted_value} "
                        f"-> corrected={payload.corrected_value.strip()} | reason: {payload.reason}"
                    ),
                    status="submitted",
                )
            )
            correction_recorded = True

        await self._audit(
            actor_id=staff.user_id,
            actor_role=staff.role,
            action="document.field_reviewed",
            resource_type="document",
            resource_id=str(doc.id),
            details={
                "field_id": str(ext_field.id),
                "field_name": ext_field.field_name,
                "review_status": payload.review_status,
                "corrected_value": payload.corrected_value.strip() if payload.corrected_value else None,
            },
        )
        await self.db.commit()
        await self.db.refresh(ext_field)

        return StaffDocumentFieldReviewResponse(
            field=StaffDocumentReviewFieldItem(
                id=ext_field.id,
                field_name=ext_field.field_name,
                extracted_value=ext_field.extracted_value,
                data_type=ext_field.data_type,
                confidence=float(ext_field.confidence),
                page_number=ext_field.page_number,
                extraction_method=ext_field.extraction_method,
                validation_status=ext_field.validation_status,
                review_status=ext_field.review_status,
            ),
            correction_recorded=correction_recorded,
            message=f"Field '{ext_field.field_name}' marked as {ext_field.review_status}.",
        )

    # -----------------------------------------------------------------------
    # 7. Fraud & Risk Workspace
    # -----------------------------------------------------------------------

    async def list_fraud_assessments(self, limit: int = 50) -> list[FraudRiskAssessmentItem]:
        claims = (
            await self.db.scalars(select(Claim).order_by(Claim.created_at.desc()).limit(limit))
        ).all()
        if not claims:
            return []

        policy_ids = list({c.policy_id for c in claims})
        policies = (await self.db.scalars(select(Policy).where(Policy.id.in_(policy_ids)))).all()
        policy_map = {p.id: p for p in policies}

        claim_counts_by_customer: dict[UUID, int] = {}
        for c in claims:
            claim_counts_by_customer[c.customer_id] = claim_counts_by_customer.get(c.customer_id, 0) + 1

        feature_rows: list[list[float]] = []
        raw_details: list[tuple[Claim, list[str], float]] = []

        for c in claims:
            pol = policy_map.get(c.policy_id)
            est = float(c.customer_estimated_amount_paise or 0)
            idv = float(pol.idv_paise if pol and pol.idv_paise > 0 else 500_000_00)
            ratio = est / max(idv, 1.0)
            cust_freq = float(claim_counts_by_customer.get(c.customer_id, 1))
            days_from_start = 30.0
            if pol and pol.effective_from and c.accident_at:
                eff = pol.effective_from.replace(tzinfo=UTC) if pol.effective_from.tzinfo is None else pol.effective_from
                acc = c.accident_at.replace(tzinfo=UTC) if c.accident_at.tzinfo is None else c.accident_at
                days_from_start = max(0.0, (acc - eff).total_seconds() / 86400.0)

            anomalies: list[str] = []
            rule_score = 0.1
            if ratio >= 0.7:
                anomalies.append(f"High claim-to-IDV ratio ({ratio:.0%})")
                rule_score += 0.35
            if days_from_start <= 14:
                anomalies.append(f"Incident occurred within {int(days_from_start)} days of policy inception")
                rule_score += 0.25
            if cust_freq >= 3:
                anomalies.append(f"Multiple claims ({int(cust_freq)}) recorded for policyholder")
                rule_score += 0.2
            if c.fraud_review_flagged:
                anomalies.append("Flagged for manual investigator review")
                rule_score += 0.2

            feature_rows.append([ratio, days_from_start, cust_freq, est / 100.0])
            raw_details.append((c, anomalies, min(0.95, rule_score)))

        scoring_method = "rule_based_anomaly_scoring"
        iso_scores: list[float] | None = None
        if len(feature_rows) >= 4:
            try:
                from sklearn.ensemble import IsolationForest

                model = IsolationForest(contamination=0.2, random_state=42)
                model.fit(feature_rows)
                raw_dec = model.decision_function(feature_rows)
                iso_scores = [max(0.0, min(1.0, float(0.5 - s))) for s in raw_dec]
                scoring_method = "isolation_forest_plus_rules"
            except Exception:
                iso_scores = None

        results: list[FraudRiskAssessmentItem] = []
        for idx, (c, anomalies, rule_score) in enumerate(raw_details):
            combined = (
                round(min(0.99, (rule_score * 0.65) + (iso_scores[idx] * 0.35)), 2)
                if iso_scores is not None
                else round(rule_score, 2)
            )
            category = "elevated" if combined >= 0.6 else "medium" if combined >= 0.35 else "low"
            steps = (
                [
                    "Verify original repair estimate and garage GST invoice",
                    "Cross-check accident timestamp against policy inception and RC history",
                    "Contact policyholder for clarifying statement before any decision",
                ]
                if anomalies
                else ["Standard document verification checklist"]
            )
            results.append(
                FraudRiskAssessmentItem(
                    claim_id=c.id,
                    claim_reference=c.claim_number,
                    insurance_type="motor",
                    risk_score=combined,
                    risk_category=category,
                    model_version="iforest-rules-v1",
                    scoring_method=scoring_method,
                    detected_anomalies=anomalies,
                    recommended_investigation_steps=steps,
                    disclaimer="Advisory risk indicator only — never proof of fraud or an automatic rejection.",
                )
            )
        return results

    async def list_fraud_cases(self, limit: int = 50) -> list[FraudCaseItem]:
        rows = (
            await self.db.scalars(select(FraudCase).order_by(FraudCase.created_at.desc()).limit(limit))
        ).all()
        return [
            FraudCaseItem(
                id=fc.id,
                case_reference=fc.case_reference,
                claim_id=fc.claim_id,
                insurance_type=fc.insurance_type,
                claim_reference=fc.claim_reference,
                risk_score=fc.risk_score,
                risk_category=fc.risk_category,
                model_version=fc.model_version,
                scoring_method=fc.scoring_method,
                indicators=fc.indicators_json,
                explanation_summary=fc.explanation_summary,
                status=fc.status,
                assigned_investigator_id=fc.assigned_investigator_id,
                outcome_summary=fc.outcome_summary,
                created_at=fc.created_at,
                updated_at=fc.updated_at,
            )
            for fc in rows
        ]

    async def update_fraud_case(
        self,
        staff: StaffPrincipal,
        case_id: UUID,
        payload: FraudCaseUpdateRequest,
    ) -> FraudCaseItem:
        fc = await self.db.scalar(select(FraudCase).where(FraudCase.id == case_id))
        if fc is None:
            raise AppError("FRAUD_CASE_NOT_FOUND", "Fraud case not found.", status.HTTP_404_NOT_FOUND)
        fc.status = payload.status
        fc.outcome_summary = payload.outcome_summary
        if fc.assigned_investigator_id is None:
            fc.assigned_investigator_id = staff.user_id
        await self._audit(
            actor_id=staff.user_id,
            actor_role=staff.role,
            action="fraud_case.update",
            resource_type="fraud_case",
            resource_id=str(fc.id),
            details={"status": payload.status},
        )
        await self.db.commit()
        await self.db.refresh(fc)
        return FraudCaseItem(
            id=fc.id,
            case_reference=fc.case_reference,
            claim_id=fc.claim_id,
            insurance_type=fc.insurance_type,
            claim_reference=fc.claim_reference,
            risk_score=fc.risk_score,
            risk_category=fc.risk_category,
            model_version=fc.model_version,
            scoring_method=fc.scoring_method,
            indicators=fc.indicators_json,
            explanation_summary=fc.explanation_summary,
            status=fc.status,
            assigned_investigator_id=fc.assigned_investigator_id,
            outcome_summary=fc.outcome_summary,
            created_at=fc.created_at,
            updated_at=fc.updated_at,
        )

    # -----------------------------------------------------------------------
    # 8. Copilot History & Human Approval
    # -----------------------------------------------------------------------

    async def list_copilot_history(self, staff: StaffPrincipal, limit: int = 20) -> list[dict[str, Any]]:
        rows = (
            await self.db.scalars(
                select(StaffCopilotRun)
                .where(StaffCopilotRun.staff_id == staff.user_id)
                .order_by(StaffCopilotRun.created_at.desc())
                .limit(limit)
            )
        ).all()
        return [
            {
                "id": str(r.id),
                "assistant_domain": r.assistant_domain,
                "model_name": r.model_name,
                "comparison_model_name": r.comparison_model_name,
                "user_prompt_redacted": r.user_prompt_redacted,
                "response_summary": r.response_summary,
                "human_approval_status": r.human_approval_status,
                "latency_ms": r.latency_ms,
                "created_at": r.created_at.isoformat(),
            }
            for r in rows
        ]

    async def approve_copilot_run(
        self,
        staff: StaffPrincipal,
        run_id: UUID,
        decision: str,
        note: str,
    ) -> dict[str, Any]:
        run = await self.db.scalar(
            select(StaffCopilotRun).where(
                StaffCopilotRun.id == run_id,
                StaffCopilotRun.staff_id == staff.user_id,
            )
        )
        if run is None:
            raise AppError("COPILOT_RUN_NOT_FOUND", "Copilot run not found.", status.HTTP_404_NOT_FOUND)
        run.human_approval_status = decision
        run.approved_by = staff.user_id
        run.approved_at = datetime.now(UTC)
        await self._audit(
            actor_id=staff.user_id,
            actor_role=staff.role,
            action=f"copilot.{decision}",
            resource_type="staff_copilot_run",
            resource_id=str(run.id),
            details={"note": note},
        )
        await self.db.commit()
        await self.db.refresh(run)
        return {"run_id": str(run.id), "human_approval_status": run.human_approval_status}

    # -----------------------------------------------------------------------
    # 9. Customers & Support Workspace
    # -----------------------------------------------------------------------

    async def search_customers_scoped(self, query: str = "", limit: int = 25) -> list[StaffCustomerSearchItem]:
        stmt = select(CustomerProfile).order_by(CustomerProfile.created_at.desc()).limit(limit)
        if query.strip():
            like = f"%{query.strip()}%"
            stmt = stmt.where(
                (CustomerProfile.display_name.ilike(like))
                | (CustomerProfile.city.ilike(like))
                | (CustomerProfile.state.ilike(like))
            )
        profiles = (await self.db.scalars(stmt)).all()
        items: list[StaffCustomerSearchItem] = []
        for p in profiles:
            pol_count = int(
                await self.db.scalar(
                    select(func.count()).select_from(Policy).where(Policy.customer_id == p.id)
                )
                or 0
            )
            tkt_count = int(
                await self.db.scalar(
                    select(func.count())
                    .select_from(SupportTicket)
                    .where(SupportTicket.customer_id == p.id, SupportTicket.status != "closed")
                )
                or 0
            )
            items.append(
                StaffCustomerSearchItem(
                    id=p.id,
                    display_name=p.display_name,
                    city=p.city,
                    state=p.state,
                    preferred_language=p.preferred_language,
                    account_status=p.account_status,
                    policies_count=pol_count,
                    open_tickets_count=tkt_count,
                )
            )
        return items

    async def list_support_tickets(self, limit: int = 50) -> list[StaffSupportTicketItem]:
        rows = (
            await self.db.scalars(
                select(SupportTicket).order_by(SupportTicket.created_at.desc()).limit(limit)
            )
        ).all()
        return [
            StaffSupportTicketItem(
                id=t.id,
                ticket_reference=t.ticket_reference,
                customer_id=t.customer_id,
                category=t.category,
                subject=t.subject,
                status=t.status,
                priority=t.priority,
                assigned_to_id=None,
                created_at=t.created_at,
                updated_at=t.updated_at,
            )
            for t in rows
        ]

    async def update_support_ticket(
        self,
        staff: StaffPrincipal,
        ticket_id: UUID,
        payload: StaffSupportTicketUpdateRequest,
    ) -> StaffSupportTicketItem:
        ticket = await self.db.scalar(select(SupportTicket).where(SupportTicket.id == ticket_id))
        if ticket is None:
            raise AppError("TICKET_NOT_FOUND", "Support ticket not found.", status.HTTP_404_NOT_FOUND)
        ticket.status = payload.status
        self.db.add(
            StaffInternalNote(
                entity_type="support_ticket",
                entity_id=ticket.id,
                author_id=staff.user_id,
                visibility="staff_only",
                note_text=f"Status -> {payload.status}: {payload.resolution_note}",
            )
        )
        await self._audit(
            actor_id=staff.user_id,
            actor_role=staff.role,
            action="support_ticket.update",
            resource_type="support_ticket",
            resource_id=str(ticket.id),
            details={"status": payload.status},
        )
        await self.db.commit()
        await self.db.refresh(ticket)
        return StaffSupportTicketItem(
            id=ticket.id,
            ticket_reference=ticket.ticket_reference,
            customer_id=ticket.customer_id,
            category=ticket.category,
            subject=ticket.subject,
            status=ticket.status,
            priority=ticket.priority,
            assigned_to_id=None,
            created_at=ticket.created_at,
            updated_at=ticket.updated_at,
        )

    # -----------------------------------------------------------------------
    # 10. Finance Workspace (Maker-Checker & Reserves)
    # -----------------------------------------------------------------------

    async def get_finance_reserves(self) -> FinanceReserveOverviewResponse:
        open_claims = (
            await self.db.scalars(
                select(Claim)
                .where(Claim.internal_status.notin_(TERMINAL_CLAIM_STATUSES))
                .order_by(Claim.created_at.desc())
                .limit(100)
            )
        ).all()

        claim_ids = [c.id for c in open_claims]
        pred_map: dict[UUID, int] = {}
        if claim_ids:
            preds = (
                await self.db.scalars(
                    select(ClaimPrediction)
                    .where(ClaimPrediction.claim_id.in_(claim_ids))
                    .order_by(ClaimPrediction.created_at.desc())
                )
            ).all()
            for p in preds:
                if p.claim_id not in pred_map and p.predicted_amount_paise is not None:
                    pred_map[p.claim_id] = p.predicted_amount_paise

        items: list[IndividualReserveItem] = []
        total_reserve = 0
        for c in open_claims:
            if c.id in pred_map:
                est = pred_map[c.id]
                basis = "ml_claim_prediction"
            elif c.customer_estimated_amount_paise:
                est = c.customer_estimated_amount_paise
                basis = "customer_repair_estimate"
            else:
                est = 2_500_000
                basis = "baseline_unassessed_reserve"
            total_reserve += est
            items.append(
                IndividualReserveItem(
                    claim_id=c.id,
                    claim_reference=c.claim_number,
                    internal_status=c.internal_status,
                    estimated_reserve_paise=est,
                    lower_bound_paise=int(est * 0.8),
                    upper_bound_paise=int(est * 1.2),
                    basis=basis,
                )
            )

        captured_payments = (
            await self.db.scalars(select(Payment).where(Payment.payment_status == "payment_captured"))
        ).all()
        refunds_count = int(await self.db.scalar(select(func.count()).select_from(Refund)) or 0)

        return FinanceReserveOverviewResponse(
            open_claims_count=len(open_claims),
            portfolio_reserve_paise=total_reserve,
            portfolio_lower_bound_paise=int(total_reserve * 0.8),
            portfolio_upper_bound_paise=int(total_reserve * 1.2),
            captured_payments_count=len(captured_payments),
            captured_payments_total_paise=sum(p.amount_paise for p in captured_payments),
            refunds_count=refunds_count,
            items=items,
            assumptions=[
                "Uses ML predicted claim amount where available, falling back to customer repair estimate or ₹25,000 unassessed baseline.",
                "Applies a ±20% uncertainty band across open non-terminal claims.",
                "Razorpay captured payment totals reflect actual verified gateway records.",
            ],
            disclaimer="Decision-support reserve estimate only — not a certified actuarial valuation.",
        )

    async def list_transactions(self, limit: int = 50) -> list[StaffTransactionItem]:
        rows = (
            await self.db.scalars(select(Payment).order_by(Payment.created_at.desc()).limit(limit))
        ).all()
        return [
            StaffTransactionItem(
                id=p.id,
                customer_id=p.customer_id,
                payment_status=p.payment_status,
                amount_paise=p.amount_paise,
                currency=p.currency,
                gateway_payment_id=p.gateway_payment_id,
                method=p.payment_method_category,
                created_at=p.created_at,
            )
            for p in rows
        ]

    async def list_refunds(self, limit: int = 50) -> list[StaffRefundItem]:
        rows = (
            await self.db.scalars(select(Refund).order_by(Refund.created_at.desc()).limit(limit))
        ).all()
        return [
            StaffRefundItem(
                id=r.id,
                payment_id=r.payment_id,
                customer_id=r.customer_id,
                refund_amount_paise=r.requested_amount_paise,
                refund_status=r.refund_status,
                reason=r.reason,
                authorized_by=r.authorized_by,
                created_at=r.created_at,
            )
            for r in rows
        ]

    async def approve_or_reject_refund(
        self,
        staff: StaffPrincipal,
        refund_id: UUID,
        payload: StaffRefundApproveRequest,
    ) -> StaffRefundItem:
        ref = await self.db.scalar(select(Refund).where(Refund.id == refund_id))
        if ref is None:
            raise AppError("REFUND_NOT_FOUND", "Refund request not found.", status.HTTP_404_NOT_FOUND)
        if ref.authorized_by is not None and ref.authorized_by == str(staff.user_id):
            raise AppError(
                "MAKER_CHECKER_VIOLATION",
                "Maker-checker policy prohibits approving your own refund request.",
                status.HTTP_403_FORBIDDEN,
            )
        if ref.refund_status not in {"requested", "pending"}:
            raise AppError("REFUND_ALREADY_PROCESSED", "Refund is already processed.", status.HTTP_409_CONFLICT)

        ref.refund_status = "approved" if payload.decision == "approved" else "rejected"
        ref.authorized_by = str(staff.user_id)
        await self._audit(
            actor_id=staff.user_id,
            actor_role=staff.role,
            action=f"finance.refund_{payload.decision}",
            resource_type="refund",
            resource_id=str(ref.id),
            details={"note": payload.note, "amount_paise": ref.requested_amount_paise},
        )
        await self.db.commit()
        await self.db.refresh(ref)
        return StaffRefundItem(
            id=ref.id,
            payment_id=ref.payment_id,
            customer_id=ref.customer_id,
            refund_amount_paise=ref.requested_amount_paise,
            refund_status=ref.refund_status,
            reason=ref.reason,
            authorized_by=ref.authorized_by,
            created_at=ref.created_at,
        )

    # -----------------------------------------------------------------------
    # 11. Operations Supervisor Dashboard
    # -----------------------------------------------------------------------

    async def get_supervisor_overview(self, staff: StaffPrincipal) -> SupervisorOverviewResponse:
        now = datetime.now(UTC)
        today_start = now.replace(hour=0, minute=0, second=0, microsecond=0)

        staff_stmt = select(StaffProfile).where(StaffProfile.account_status == "active")
        task_stmt = select(StaffTask)
        if staff.department_id and staff.role not in {"admin", "super_admin"}:
            staff_stmt = staff_stmt.where(StaffProfile.department_id == staff.department_id)
            task_stmt = task_stmt.where(StaffTask.department_id == staff.department_id)

        team = (await self.db.scalars(staff_stmt)).all()
        tasks = (await self.db.scalars(task_stmt)).all()

        role_rows = (await self.db.scalars(select(UserRole))).all()
        role_map = {r.user_id: r.role for r in role_rows}

        status_breakdown: dict[str, int] = {}
        for t in tasks:
            status_breakdown[t.status] = status_breakdown.get(t.status, 0) + 1

        workload: list[TeamWorkloadItem] = []
        for member in team:
            m_tasks = [t for t in tasks if t.assigned_to_id == member.id]
            open_cnt = sum(1 for t in m_tasks if t.status in OPEN_TASK_STATUSES)
            esc_cnt = sum(1 for t in m_tasks if t.status == "escalated")
            over_cnt = sum(
                1
                for t in m_tasks
                if t.status in OPEN_TASK_STATUSES
                and t.due_at is not None
                and (t.due_at.replace(tzinfo=UTC) if t.due_at.tzinfo is None else t.due_at) < now
            )
            comp_today = sum(
                1
                for t in m_tasks
                if t.status == "completed"
                and t.completed_at is not None
                and (t.completed_at.replace(tzinfo=UTC) if t.completed_at.tzinfo is None else t.completed_at) >= today_start
            )
            workload.append(
                TeamWorkloadItem(
                    staff_id=member.id,
                    full_name=member.full_name,
                    role=role_map.get(member.id, "staff"),
                    department_name=staff.department_name,
                    open_tasks=open_cnt,
                    escalated_tasks=esc_cnt,
                    overdue_tasks=over_cnt,
                    completed_today=comp_today,
                )
            )

        return SupervisorOverviewResponse(
            department_name=staff.department_name,
            total_team_members=len(team),
            total_open_tasks=sum(w.open_tasks for w in workload),
            total_escalated_tasks=sum(w.escalated_tasks for w in workload),
            total_overdue_tasks=sum(w.overdue_tasks for w in workload),
            team_workload=workload,
            status_breakdown=status_breakdown,
        )

    # -----------------------------------------------------------------------
    # 12. Admin Provisioning, Invitations & Audit
    # -----------------------------------------------------------------------

    async def get_admin_overview(self) -> AdminOverviewResponse:
        roles = (await self.db.scalars(select(UserRole))).all()
        users_by_role: dict[str, int] = {}
        for r in roles:
            users_by_role[r.role] = users_by_role.get(r.role, 0) + 1

        total_policies = int(await self.db.scalar(select(func.count()).select_from(Policy)) or 0)
        total_claims = int(await self.db.scalar(select(func.count()).select_from(Claim)) or 0)
        versions = (
            await self.db.scalars(
                select(ClaimModelVersion).order_by(ClaimModelVersion.created_at.desc()).limit(10)
            )
        ).all()

        return AdminOverviewResponse(
            users_by_role=users_by_role,
            total_policies=total_policies,
            total_claims=total_claims,
            model_versions=[
                {
                    "model_name": v.model_name,
                    "version": v.version,
                    "algorithm": v.algorithm,
                    "deployment_status": v.deployment_status,
                }
                for v in versions
            ],
        )

    async def create_staff_invitation(
        self,
        staff: StaffPrincipal,
        payload: StaffInviteCreateRequest,
    ) -> StaffInvitationResponse:
        if payload.role_code == "super_admin" and staff.role != "super_admin":
            raise AppError(
                "SUPER_ADMIN_PRIVILEGE_REQUIRED",
                "Only Super Administrators may invite Super Admin accounts.",
                status.HTTP_403_FORBIDDEN,
            )
        now = datetime.now(UTC)
        raw_token = f"inv_{secrets.token_urlsafe(24)}"
        token_hash = hashlib.sha256(raw_token.encode()).hexdigest()

        dept_id: UUID | None = None
        if payload.department_code:
            dept = await self.db.scalar(select(Department).where(Department.code == payload.department_code))
            dept_id = dept.id if dept else None

        inv = StaffInvitation(
            email=payload.email.lower(),
            full_name=payload.full_name,
            role_code=payload.role_code,
            department_id=dept_id,
            insurance_scope=payload.insurance_scope,
            invite_token_hash=token_hash,
            status="pending",
            invited_by=staff.user_id,
            expires_at=now + timedelta(days=7),
        )
        self.db.add(inv)
        await self._audit(
            actor_id=staff.user_id,
            actor_role=staff.role,
            action="admin.staff_invited",
            resource_type="staff_invitation",
            resource_id=str(inv.id),
            details={"role_code": payload.role_code, "insurance_scope": payload.insurance_scope},
        )
        await self.db.commit()
        await self.db.refresh(inv)
        return StaffInvitationResponse(
            id=inv.id,
            email=inv.email,
            full_name=inv.full_name,
            role_code=inv.role_code,
            insurance_scope=inv.insurance_scope,
            status=inv.status,
            expires_at=inv.expires_at,
            created_at=inv.created_at,
            invite_token_preview=f"{raw_token[:10]}...",
        )

    async def list_staff_invitations(self, limit: int = 50) -> list[StaffInvitationResponse]:
        rows = (
            await self.db.scalars(select(StaffInvitation).order_by(StaffInvitation.created_at.desc()).limit(limit))
        ).all()
        return [
            StaffInvitationResponse(
                id=inv.id,
                email=inv.email,
                full_name=inv.full_name,
                role_code=inv.role_code,
                insurance_scope=inv.insurance_scope,
                status=inv.status,
                expires_at=inv.expires_at,
                created_at=inv.created_at,
            )
            for inv in rows
        ]

    async def list_staff_members(self, limit: int = 100) -> list[StaffMemberItem]:
        profiles = (
            await self.db.scalars(select(StaffProfile).order_by(StaffProfile.created_at.desc()).limit(limit))
        ).all()
        role_rows = (await self.db.scalars(select(UserRole))).all()
        role_map = {r.user_id: r.role for r in role_rows}
        depts = (await self.db.scalars(select(Department))).all()
        dept_map = {d.id: d.name for d in depts}

        return [
            StaffMemberItem(
                id=sp.id,
                employee_code=sp.employee_code,
                full_name=sp.full_name,
                work_email=sp.work_email,
                role=role_map.get(sp.id, "staff"),
                department_name=dept_map.get(sp.department_id) if sp.department_id else None,
                insurance_scope=sp.insurance_scope,
                employment_status=sp.employment_status,
                account_status=sp.account_status,
                mfa_required=sp.mfa_required,
                last_login_at=sp.last_login_at,
            )
            for sp in profiles
        ]

    async def update_staff_member_status(
        self,
        staff: StaffPrincipal,
        target_staff_id: UUID,
        payload: StaffMemberStatusUpdateRequest,
    ) -> StaffMemberItem:
        sp = await self.db.scalar(select(StaffProfile).where(StaffProfile.id == target_staff_id))
        if sp is None:
            raise AppError("STAFF_NOT_FOUND", "Staff member not found.", status.HTTP_404_NOT_FOUND)
        if payload.employment_status:
            sp.employment_status = payload.employment_status
        if payload.account_status:
            sp.account_status = payload.account_status
            if payload.account_status in {"suspended", "deactivated"}:
                sp.deactivated_at = datetime.now(UTC)
                cust = await self.db.scalar(select(CustomerProfile).where(CustomerProfile.id == target_staff_id))
                if cust:
                    cust.sessions_revoked_after = datetime.now(UTC)
                    if payload.account_status == "suspended":
                        cust.account_status = "suspended"
                    else:
                        cust.account_status = "disabled"

        await self._audit(
            actor_id=staff.user_id,
            actor_role=staff.role,
            action="admin.staff_status_updated",
            resource_type="staff_profile",
            resource_id=str(sp.id),
            details={"employment_status": sp.employment_status, "account_status": sp.account_status, "reason": payload.reason},
        )
        await self.db.commit()
        await self.db.refresh(sp)
        role_row = await self.db.scalar(select(UserRole).where(UserRole.user_id == sp.id))
        return StaffMemberItem(
            id=sp.id,
            employee_code=sp.employee_code,
            full_name=sp.full_name,
            work_email=sp.work_email,
            role=role_row.role if role_row else "staff",
            department_name=None,
            insurance_scope=sp.insurance_scope,
            employment_status=sp.employment_status,
            account_status=sp.account_status,
            mfa_required=sp.mfa_required,
            last_login_at=sp.last_login_at,
        )

    async def list_audit_logs(self, limit: int = 100) -> list[StaffActivityItem]:
        rows = (
            await self.db.scalars(select(StaffAuditLog).order_by(StaffAuditLog.created_at.desc()).limit(limit))
        ).all()
        return [
            StaffActivityItem(
                id=a.id,
                actor_id=a.actor_id,
                actor_role=a.actor_role,
                action=a.action,
                resource_type=a.resource_type,
                resource_id=a.resource_id,
                outcome=a.outcome,
                created_at=a.created_at,
            )
            for a in rows
        ]
