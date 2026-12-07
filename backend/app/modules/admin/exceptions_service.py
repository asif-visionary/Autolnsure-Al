from __future__ import annotations

from collections import defaultdict
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID, uuid4

from fastapi import status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import AppError
from app.modules.admin.exceptions_models import (
    OperationalException,
    OperationalExceptionAssignment,
    OperationalExceptionEscalation,
    OperationalExceptionEvent,
    OperationalExceptionRule,
)
from app.modules.dashboard.models import Claim
from app.modules.documents.models import Document
from app.modules.health.models import HealthInsuranceClaim
from app.modules.identity.models import UserRole
from app.modules.life.models import LifeInsuranceClaim
from app.modules.motor.ml.models import MotorClaimPrediction
from app.modules.staff.models import (
    Department,
    StaffAssignment,
    StaffAuditLog,
    StaffNotification,
    StaffProfile,
)
from app.modules.staff.rbac import StaffPrincipal

from .exceptions_schemas import (
    EligibleAssigneeItem,
    ExceptionAssignmentHistoryItem,
    ExceptionAssignRequest,
    ExceptionAuditEventItem,
    ExceptionCreateRequest,
    ExceptionDetectionRunResponse,
    ExceptionEscalateRequest,
    ExceptionEscalationItem,
    ExceptionMetricBucket,
    ExceptionReopenRequest,
    ExceptionResolveRequest,
    ExceptionRuleCreateRequest,
    ExceptionRuleItem,
    ExceptionRuleUpdateRequest,
    ExceptionStatusUpdateRequest,
    OperationalExceptionDetailResponse,
    OperationalExceptionItem,
    OperationalExceptionListResponse,
    OperationalExceptionsOverviewResponse,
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
_PAUSED_CUSTOMER_STATUSES = {
    "documents_pending",
    "awaiting_documents",
    "additional_information_required",
    "awaiting_customer_info",
    "info_requested",
}
_VALID_TRANSITIONS: dict[str, set[str]] = {
    "OPEN": {"ACKNOWLEDGED", "ASSIGNED", "IN_PROGRESS", "ESCALATED", "PENDING_EXTERNAL_ACTION", "RESOLVED"},
    "ASSIGNED": {"ACKNOWLEDGED", "IN_PROGRESS", "ESCALATED", "PENDING_EXTERNAL_ACTION", "RESOLVED"},
    "ACKNOWLEDGED": {"IN_PROGRESS", "ESCALATED", "PENDING_EXTERNAL_ACTION", "RESOLVED"},
    "IN_PROGRESS": {"ESCALATED", "PENDING_EXTERNAL_ACTION", "RESOLVED"},
    "PENDING_EXTERNAL_ACTION": {"IN_PROGRESS", "ESCALATED", "RESOLVED"},
    "ESCALATED": {"ACKNOWLEDGED", "ASSIGNED", "IN_PROGRESS", "RESOLVED"},
    "RESOLVED": {"CLOSED", "REOPENED"},
    "CLOSED": {"REOPENED"},
    "REOPENED": {"ACKNOWLEDGED", "ASSIGNED", "IN_PROGRESS", "ESCALATED", "RESOLVED"},
}
_DEFAULT_RULES: tuple[dict[str, Any], ...] = (
    {
        "rule_code": "UNASSIGNED_CLAIM",
        "name": "Unassigned Submitted Claim Threshold",
        "exception_category": "assignment",
        "insurance_type": "all",
        "severity": "high",
        "threshold_minutes": 60,
        "escalation_delay_minutes": 120,
        "description": "Triggers when a submitted claim has no active staff assignment past threshold.",
    },
    {
        "rule_code": "WORKFLOW_STALLED",
        "name": "Stalled Active Workflow Stage",
        "exception_category": "workflow_delay",
        "insurance_type": "all",
        "severity": "medium",
        "threshold_minutes": 240,
        "escalation_delay_minutes": 360,
        "description": "Triggers when an active internal review stage has no update beyond threshold (excludes paused customer-action claims).",
    },
    {
        "rule_code": "DOCUMENT_OCR_FAILURE",
        "name": "Document / OCR Processing Failure",
        "exception_category": "document",
        "insurance_type": "motor",
        "severity": "medium",
        "threshold_minutes": 30,
        "escalation_delay_minutes": 120,
        "description": "Triggers when uploaded claim document OCR or verification processing fails.",
    },
    {
        "rule_code": "AI_PROCESSING_FAILURE",
        "name": "AI Claim Assessment / Prediction Failure",
        "exception_category": "ai_processing",
        "insurance_type": "motor",
        "severity": "medium",
        "threshold_minutes": 30,
        "escalation_delay_minutes": 120,
        "description": "Triggers when ML prediction/assessment fails (never alters claim decision).",
    },
)


def _ensure_utc(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    return dt.replace(tzinfo=UTC) if dt.tzinfo is None else dt.astimezone(UTC)


def _gen_ref(prefix: str = "EXC") -> str:
    return f"{prefix}-{uuid4().hex[:8].upper()}"


class OperationalExceptionsService:
    def __init__(self, db: AsyncSession) -> None:
        self.db = db

    async def _ensure_default_rules(self) -> list[OperationalExceptionRule]:
        rules = (await self.db.execute(select(OperationalExceptionRule))).scalars().all()
        if rules:
            return list(rules)
        created: list[OperationalExceptionRule] = []
        for r in _DEFAULT_RULES:
            row = OperationalExceptionRule(id=uuid4(), **r)
            self.db.add(row)
            created.append(row)
        await self.db.commit()
        for row in created:
            await self.db.refresh(row)
        return created

    async def _staff_name_map(self) -> dict[UUID, str]:
        rows = (await self.db.execute(select(StaffProfile.id, StaffProfile.full_name))).all()
        return {r[0]: r[1] for r in rows}

    async def _dept_name_map(self) -> dict[UUID, str]:
        rows = (await self.db.execute(select(Department.id, Department.name))).all()
        return {r[0]: r[1] for r in rows}

    def _to_item(
        self,
        exc: OperationalException,
        staff_names: dict[UUID, str],
        dept_names: dict[UUID, str],
        now: datetime,
    ) -> OperationalExceptionItem:
        due = _ensure_utc(exc.due_at)
        is_overdue = bool(
            due is not None
            and due < now
            and exc.exception_status not in {"RESOLVED", "CLOSED", "PENDING_EXTERNAL_ACTION"}
        )
        return OperationalExceptionItem(
            id=exc.id,
            exception_reference=exc.exception_reference,
            claim_id=exc.claim_id,
            claim_reference=exc.claim_reference,
            insurance_type=exc.insurance_type,
            exception_category=exc.exception_category,
            exception_code=exc.exception_code,
            title=exc.title,
            description=exc.description,
            severity=exc.severity,
            exception_status=exc.exception_status,
            assigned_staff_id=exc.assigned_staff_id,
            assigned_staff_name=staff_names.get(exc.assigned_staff_id)
            if exc.assigned_staff_id
            else None,
            assigned_department_id=exc.assigned_department_id,
            assigned_department_name=dept_names.get(exc.assigned_department_id)
            if exc.assigned_department_id
            else None,
            due_at=due,
            is_overdue=is_overdue,
            detected_at=_ensure_utc(exc.detected_at) or now,
            acknowledged_at=_ensure_utc(exc.acknowledged_at),
            escalated_at=_ensure_utc(exc.escalated_at),
            resolved_at=_ensure_utc(exc.resolved_at),
            closed_at=_ensure_utc(exc.closed_at),
            current_escalation_level=exc.current_escalation_level,
            detection_rule_version=exc.detection_rule_version,
            resolution_summary=exc.resolution_summary,
            version=exc.version,
            created_at=_ensure_utc(exc.created_at) or now,
            updated_at=_ensure_utc(exc.updated_at) or now,
        )

    def _record_event(
        self,
        *,
        exception_id: UUID,
        claim_id: UUID | None,
        actor_user_id: UUID | None,
        actor_role: str,
        action: str,
        previous_state: str | None,
        new_state: str | None,
        reason: str = "",
        source: str = "platform",
        details: dict[str, Any] | None = None,
    ) -> None:
        self.db.add(
            OperationalExceptionEvent(
                id=uuid4(),
                exception_id=exception_id,
                claim_id=claim_id,
                actor_user_id=actor_user_id,
                actor_role=actor_role,
                action=action,
                previous_state=previous_state,
                new_state=new_state,
                reason=reason,
                source=source,
                correlation_id=uuid4().hex[:16],
                details_json=details or {},
            )
        )
        if actor_user_id is not None:
            self.db.add(
                StaffAuditLog(
                    actor_id=actor_user_id,
                    actor_role=actor_role,
                    action=action,
                    resource_type="operational_exception",
                    resource_id=str(exception_id),
                    details_json={
                        "previous_state": previous_state,
                        "new_state": new_state,
                        "reason": reason[:200],
                        **(details or {}),
                    },
                )
            )

    async def _create_detected_if_new(
        self,
        *,
        idempotency_key: str,
        claim_id: UUID | None,
        claim_reference: str | None,
        insurance_type: str,
        rule: OperationalExceptionRule,
        title: str,
        description: str,
        source_record_id: str | None = None,
    ) -> bool:
        existing = await self.db.scalar(
            select(OperationalException).where(
                OperationalException.idempotency_key == idempotency_key
            )
        )
        if existing is not None:
            return False

        now = datetime.now(UTC)
        exc = OperationalException(
            id=uuid4(),
            exception_reference=_gen_ref("EXC"),
            idempotency_key=idempotency_key,
            claim_id=claim_id,
            claim_reference=claim_reference,
            insurance_type=insurance_type,
            exception_category=rule.exception_category,
            exception_code=rule.rule_code,
            title=title,
            description=description,
            severity=rule.severity,
            exception_status="OPEN",
            due_at=now + timedelta(minutes=rule.escalation_delay_minutes),
            detected_at=now,
            source_record_id=source_record_id,
            detection_rule_version=rule.rule_version,
        )
        self.db.add(exc)
        await self.db.flush()
        self._record_event(
            exception_id=exc.id,
            claim_id=claim_id,
            actor_user_id=None,
            actor_role="detection_engine",
            action="exception.detected",
            previous_state=None,
            new_state="OPEN",
            reason=f"Rule {rule.rule_code} v{rule.rule_version} triggered.",
            source="detection_engine",
            details={"rule_code": rule.rule_code, "rule_version": rule.rule_version},
        )
        return True

    async def run_detection(self) -> ExceptionDetectionRunResponse:
        rules = await self._ensure_default_rules()
        rules_by_code = {r.rule_code: r for r in rules if r.is_enabled}
        now = datetime.now(UTC)

        # Active assignments keyed by (insurance_type, claim_id)
        assigns = (
            await self.db.execute(
                select(StaffAssignment).where(StaffAssignment.is_current.is_(True))
            )
        ).scalars().all()
        assigned_keys = {(a.insurance_type, a.claim_id) for a in assigns}

        created_count = 0
        evaluated = 0

        # Collect active claims across Motor, Health, Life
        unified: list[tuple[UUID, str, str, str, datetime]] = []
        for c in (
            await self.db.execute(select(Claim).where(Claim.internal_status != "draft"))
        ).scalars().all():
            unified.append(
                (
                    c.id,
                    c.claim_number,
                    "motor",
                    c.internal_status,
                    _ensure_utc(c.updated_at or c.submitted_at or c.created_at) or now,
                )
            )
        for hc in (
            await self.db.execute(
                select(HealthInsuranceClaim).where(HealthInsuranceClaim.claim_status != "draft")
            )
        ).scalars().all():
            unified.append(
                (
                    hc.id,
                    hc.claim_reference,
                    "health",
                    hc.claim_status,
                    _ensure_utc(hc.updated_at or hc.created_at) or now,
                )
            )
        for lc in (
            await self.db.execute(
                select(LifeInsuranceClaim).where(LifeInsuranceClaim.claim_status != "draft")
            )
        ).scalars().all():
            unified.append(
                (
                    lc.id,
                    lc.claim_reference,
                    "life",
                    lc.claim_status,
                    _ensure_utc(lc.updated_at or lc.created_at) or now,
                )
            )

        for cid, cref, itype, cstatus, updated_at in unified:
            evaluated += 1
            norm_status = cstatus.lower()
            if norm_status in _TERMINAL_CLAIM_STATUSES:
                continue

            # 1. Unassigned claim detection
            if "UNASSIGNED_CLAIM" in rules_by_code and (itype, cid) not in assigned_keys:
                rule = rules_by_code["UNASSIGNED_CLAIM"]
                if (now - updated_at) >= timedelta(minutes=rule.threshold_minutes):
                    if await self._create_detected_if_new(
                        idempotency_key=f"UNASSIGNED_CLAIM:{itype}:{cid}",
                        claim_id=cid,
                        claim_reference=cref,
                        insurance_type=itype,
                        rule=rule,
                        title=f"Unassigned {itype.upper()} claim {cref}",
                        description="Claim has no active staff assignment past configured threshold.",
                        source_record_id=str(cid),
                    ):
                        created_count += 1

            # 2. Stalled active workflow detection (skip paused customer-info claims!)
            if (
                "WORKFLOW_STALLED" in rules_by_code
                and norm_status not in _PAUSED_CUSTOMER_STATUSES
                and (now - updated_at) >= timedelta(minutes=rules_by_code["WORKFLOW_STALLED"].threshold_minutes)
            ):
                rule = rules_by_code["WORKFLOW_STALLED"]
                if await self._create_detected_if_new(
                    idempotency_key=f"WORKFLOW_STALLED:{itype}:{cid}:{norm_status}",
                    claim_id=cid,
                    claim_reference=cref,
                    insurance_type=itype,
                    rule=rule,
                    title=f"Workflow stalled in {norm_status} for {cref}",
                    description="Active internal claim stage has exceeded configured SLA threshold without progress.",
                    source_record_id=str(cid),
                ):
                    created_count += 1

        # 3. Document OCR / verification failures (Motor)
        if "DOCUMENT_OCR_FAILURE" in rules_by_code:
            rule = rules_by_code["DOCUMENT_OCR_FAILURE"]
            failed_docs = (
                await self.db.execute(
                    select(Document).where(
                        Document.verification_status.in_(["ocr_failed", "failed", "rejected"])
                    )
                )
            ).scalars().all()
            for doc in failed_docs:
                if await self._create_detected_if_new(
                    idempotency_key=f"DOCUMENT_OCR_FAILURE:motor:{doc.id}",
                    claim_id=doc.claim_id,
                    claim_reference=None,
                    insurance_type="motor",
                    rule=rule,
                    title=f"Document processing issue ({doc.document_type})",
                    description=f"Document {doc.original_filename} is in status '{doc.verification_status}'.",
                    source_record_id=str(doc.id),
                ):
                    created_count += 1

        # 4. AI prediction failures (Motor — operational only, never alters claim decision)
        if "AI_PROCESSING_FAILURE" in rules_by_code:
            rule = rules_by_code["AI_PROCESSING_FAILURE"]
            failed_preds = (
                await self.db.execute(
                    select(MotorClaimPrediction).where(
                        MotorClaimPrediction.execution_status.in_(["FAILED", "ERROR", "failed", "error"])
                    )
                )
            ).scalars().all()
            for pred in failed_preds:
                if await self._create_detected_if_new(
                    idempotency_key=f"AI_PROCESSING_FAILURE:motor:{pred.id}",
                    claim_id=pred.claim_id,
                    claim_reference=None,
                    insurance_type="motor",
                    rule=rule,
                    title="AI claim amount prediction processing failure",
                    description="ML prediction job failed and requires operational review (claim decision unaffected).",
                    source_record_id=str(pred.id),
                ):
                    created_count += 1

        await self.db.commit()
        return ExceptionDetectionRunResponse(
            detected_created=created_count,
            evaluated_claims=evaluated,
            rules_applied=len(rules_by_code),
            ran_at=now,
        )

    async def get_overview(self) -> OperationalExceptionsOverviewResponse:
        await self._ensure_default_rules()
        rows = (await self.db.execute(select(OperationalException))).scalars().all()
        now = datetime.now(UTC)

        sev_counts: dict[str, int] = defaultdict(int)
        cat_counts: dict[str, int] = defaultdict(int)
        type_counts: dict[str, int] = defaultdict(int)

        open_c = unassigned_c = in_prog_c = overdue_c = high_c = esc_c = res_c = closed_c = 0

        for r in rows:
            sev_counts[r.severity] += 1
            cat_counts[r.exception_category] += 1
            type_counts[r.insurance_type] += 1

            st = r.exception_status
            if st in {"OPEN", "REOPENED"}:
                open_c += 1
            if r.assigned_staff_id is None and st not in {"RESOLVED", "CLOSED"}:
                unassigned_c += 1
            if st in {"ASSIGNED", "ACKNOWLEDGED", "IN_PROGRESS"}:
                in_prog_c += 1
            if st == "ESCALATED":
                esc_c += 1
            if st == "RESOLVED":
                res_c += 1
            if st == "CLOSED":
                closed_c += 1
            if r.severity in {"critical", "high"} and st not in {"RESOLVED", "CLOSED"}:
                high_c += 1
            due = _ensure_utc(r.due_at)
            if due is not None and due < now and st not in {"RESOLVED", "CLOSED", "PENDING_EXTERNAL_ACTION"}:
                overdue_c += 1

        return OperationalExceptionsOverviewResponse(
            generated_at=now,
            total_exceptions=len(rows),
            open_count=open_c,
            unassigned_count=unassigned_c,
            in_progress_count=in_prog_c,
            overdue_count=overdue_c,
            high_priority_count=high_c,
            escalated_count=esc_c,
            resolved_count=res_c,
            closed_count=closed_c,
            by_severity=[
                ExceptionMetricBucket(key=k, label=k.title(), count=sev_counts[k])
                for k in ("critical", "high", "medium", "low", "informational")
            ],
            by_category=[
                ExceptionMetricBucket(
                    key=k, label=k.replace("_", " ").title(), count=v
                )
                for k, v in sorted(cat_counts.items())
            ],
            by_insurance_type=[
                ExceptionMetricBucket(key=k, label=k.upper(), count=type_counts[k])
                for k in ("motor", "health", "life")
            ],
        )

    async def list_exceptions(
        self,
        *,
        search: str | None = None,
        exception_category: str | None = None,
        severity: str | None = None,
        exception_status: str | None = None,
        insurance_type: str | None = None,
        assigned_staff_id: UUID | None = None,
        unassigned_only: bool = False,
        overdue_only: bool = False,
        page: int = 1,
        page_size: int = 25,
    ) -> OperationalExceptionListResponse:
        rows = (
            await self.db.execute(
                select(OperationalException).order_by(OperationalException.created_at.desc())
            )
        ).scalars().all()
        staff_names = await self._staff_name_map()
        dept_names = await self._dept_name_map()
        now = datetime.now(UTC)
        q = search.strip().lower() if search else None

        items: list[OperationalExceptionItem] = []
        for r in rows:
            item = self._to_item(r, staff_names, dept_names, now)
            if exception_category and exception_category != "all" and item.exception_category != exception_category:
                continue
            if severity and severity != "all" and item.severity != severity:
                continue
            if exception_status and exception_status != "all" and item.exception_status != exception_status:
                continue
            if insurance_type and insurance_type != "all" and item.insurance_type != insurance_type:
                continue
            if assigned_staff_id is not None and item.assigned_staff_id != assigned_staff_id:
                continue
            if unassigned_only and (item.assigned_staff_id is not None or item.exception_status in {"RESOLVED", "CLOSED"}):
                continue
            if overdue_only and not item.is_overdue:
                continue
            if q:
                hay = f"{item.exception_reference} {item.claim_reference or ''} {item.title} {item.exception_category} {item.assigned_staff_name or ''}".lower()
                if q not in hay:
                    continue
            items.append(item)

        total = len(items)
        start = (page - 1) * page_size
        return OperationalExceptionListResponse(
            generated_at=now,
            total=total,
            page=page,
            page_size=page_size,
            items=items[start : start + page_size],
        )

    async def get_exception_detail(self, exception_id: UUID) -> OperationalExceptionDetailResponse:
        exc = await self.db.scalar(
            select(OperationalException).where(OperationalException.id == exception_id)
        )
        if exc is None:
            raise AppError(
                code="EXCEPTION_NOT_FOUND",
                message="Operational exception not found.",
                status_code=status.HTTP_404_NOT_FOUND,
            )
        staff_names = await self._staff_name_map()
        dept_names = await self._dept_name_map()
        now = datetime.now(UTC)

        assigns = (
            await self.db.execute(
                select(OperationalExceptionAssignment)
                .where(OperationalExceptionAssignment.exception_id == exception_id)
                .order_by(OperationalExceptionAssignment.assigned_at.desc())
            )
        ).scalars().all()
        escs = (
            await self.db.execute(
                select(OperationalExceptionEscalation)
                .where(OperationalExceptionEscalation.exception_id == exception_id)
                .order_by(OperationalExceptionEscalation.created_at.desc())
            )
        ).scalars().all()
        events = (
            await self.db.execute(
                select(OperationalExceptionEvent)
                .where(OperationalExceptionEvent.exception_id == exception_id)
                .order_by(OperationalExceptionEvent.occurred_at.asc())
            )
        ).scalars().all()

        return OperationalExceptionDetailResponse(
            exception=self._to_item(exc, staff_names, dept_names, now),
            assignments=[
                ExceptionAssignmentHistoryItem(
                    id=a.id,
                    previous_staff_id=a.previous_staff_id,
                    previous_staff_name=staff_names.get(a.previous_staff_id)
                    if a.previous_staff_id
                    else None,
                    staff_user_id=a.staff_user_id,
                    staff_name=staff_names.get(a.staff_user_id, "Staff"),
                    department_id=a.department_id,
                    assigned_by_id=a.assigned_by_id,
                    assigned_by_name=staff_names.get(a.assigned_by_id, "Admin"),
                    assignment_type=a.assignment_type,
                    reason=a.reason,
                    is_current=a.is_current,
                    assigned_at=_ensure_utc(a.assigned_at) or now,
                )
                for a in assigns
            ],
            escalations=[
                ExceptionEscalationItem(
                    id=e.id,
                    escalation_level=e.escalation_level,
                    escalated_by_id=e.escalated_by_id,
                    escalated_by_name=staff_names.get(e.escalated_by_id, "Staff"),
                    target_staff_id=e.target_staff_id,
                    target_staff_name=staff_names.get(e.target_staff_id)
                    if e.target_staff_id
                    else None,
                    target_role=e.target_role,
                    reason=e.reason,
                    status=e.status,
                    acknowledged_at=_ensure_utc(e.acknowledged_at),
                    resolved_at=_ensure_utc(e.resolved_at),
                    created_at=_ensure_utc(e.created_at) or now,
                )
                for e in escs
            ],
            events=[
                ExceptionAuditEventItem(
                    id=ev.id,
                    exception_id=ev.exception_id,
                    claim_id=ev.claim_id,
                    actor_user_id=ev.actor_user_id,
                    actor_role=ev.actor_role,
                    action=ev.action,
                    previous_state=ev.previous_state,
                    new_state=ev.new_state,
                    reason=ev.reason,
                    source=ev.source,
                    correlation_id=ev.correlation_id,
                    details_json=ev.details_json,
                    occurred_at=_ensure_utc(ev.occurred_at) or now,
                )
                for ev in events
            ],
        )

    async def create_manual_exception(
        self, staff: StaffPrincipal, payload: ExceptionCreateRequest
    ) -> OperationalExceptionDetailResponse:
        now = datetime.now(UTC)
        exc = OperationalException(
            id=uuid4(),
            exception_reference=_gen_ref("EXC"),
            idempotency_key=f"MANUAL:{uuid4().hex}",
            claim_id=payload.claim_id,
            claim_reference=payload.claim_reference,
            insurance_type=payload.insurance_type,
            exception_category=payload.exception_category,
            exception_code=payload.exception_code,
            title=payload.title,
            description=payload.description,
            severity=payload.severity,
            exception_status="OPEN",
            due_at=payload.due_at,
            detected_at=now,
            detection_rule_version=1,
        )
        self.db.add(exc)
        await self.db.flush()
        self._record_event(
            exception_id=exc.id,
            claim_id=exc.claim_id,
            actor_user_id=staff.user_id,
            actor_role=staff.role,
            action="exception.created_manual",
            previous_state=None,
            new_state="OPEN",
            reason=payload.title,
            source="admin_manual",
        )
        await self.db.commit()
        return await self.get_exception_detail(exc.id)

    async def list_eligible_assignees(self) -> list[EligibleAssigneeItem]:
        profiles = (
            await self.db.execute(
                select(StaffProfile).where(
                    StaffProfile.account_status == "active",
                    StaffProfile.employment_status == "active",
                )
            )
        ).scalars().all()
        role_rows = (await self.db.execute(select(UserRole))).scalars().all()
        roles_by_uid = {r.user_id: r.role for r in role_rows}
        dept_names = await self._dept_name_map()

        active_claim_counts: dict[UUID, int] = defaultdict(int)
        for a in (
            await self.db.execute(
                select(StaffAssignment).where(StaffAssignment.is_current.is_(True))
            )
        ).scalars().all():
            if a.staff_user_id is not None:
                active_claim_counts[a.staff_user_id] += 1

        open_exc_counts: dict[UUID, int] = defaultdict(int)
        for ex in (
            await self.db.execute(
                select(OperationalException).where(
                    OperationalException.exception_status.notin_(["RESOLVED", "CLOSED"])
                )
            )
        ).scalars().all():
            if ex.assigned_staff_id:
                open_exc_counts[ex.assigned_staff_id] += 1

        items: list[EligibleAssigneeItem] = []
        for p in profiles:
            role = roles_by_uid.get(p.id, "")
            if not role or role == "customer":
                continue
            items.append(
                EligibleAssigneeItem(
                    staff_user_id=p.id,
                    full_name=p.full_name,
                    role=role,
                    department_id=p.department_id,
                    department_name=dept_names.get(p.department_id) if p.department_id else None,
                    active_claim_assignments=active_claim_counts[p.id],
                    open_exceptions=open_exc_counts[p.id],
                    is_active=True,
                )
            )
        items.sort(key=lambda i: (i.open_exceptions + i.active_claim_assignments, i.full_name))
        return items

    async def _assign_internal(
        self,
        staff: StaffPrincipal,
        exception_id: UUID,
        payload: ExceptionAssignRequest,
        *,
        is_reassign: bool,
    ) -> OperationalExceptionDetailResponse:
        exc = await self.db.scalar(
            select(OperationalException).where(OperationalException.id == exception_id)
        )
        if exc is None:
            raise AppError(
                code="EXCEPTION_NOT_FOUND",
                message="Operational exception not found.",
                status_code=status.HTTP_404_NOT_FOUND,
            )
        if exc.exception_status == "CLOSED":
            raise AppError(
                code="EXCEPTION_CLOSED",
                message="Closed exceptions cannot be reassigned without reopening first.",
                status_code=status.HTTP_409_CONFLICT,
            )
        if payload.expected_version is not None and exc.version != payload.expected_version:
            raise AppError(
                code="CONCURRENT_MODIFICATION",
                message="Exception was updated concurrently. Refresh and retry.",
                status_code=status.HTTP_409_CONFLICT,
            )

        target = await self.db.scalar(
            select(StaffProfile).where(StaffProfile.id == payload.staff_user_id)
        )
        target_role_row = await self.db.scalar(
            select(UserRole).where(UserRole.user_id == payload.staff_user_id)
        )
        if (
            target is None
            or target.account_status != "active"
            or target.employment_status != "active"
            or target_role_row is None
            or target_role_row.role == "customer"
        ):
            raise AppError(
                code="INELIGIBLE_ASSIGNEE",
                message="Selected staff member is inactive or ineligible for exception assignment.",
                status_code=status.HTTP_400_BAD_REQUEST,
            )

        prev_staff_id = exc.assigned_staff_id
        prev_status = exc.exception_status

        # Mark prior current assignments non-current (preserve history!)
        prior_assigns = (
            await self.db.execute(
                select(OperationalExceptionAssignment).where(
                    OperationalExceptionAssignment.exception_id == exc.id,
                    OperationalExceptionAssignment.is_current.is_(True),
                )
            )
        ).scalars().all()
        for pa in prior_assigns:
            pa.is_current = False

        self.db.add(
            OperationalExceptionAssignment(
                id=uuid4(),
                exception_id=exc.id,
                previous_staff_id=prev_staff_id,
                staff_user_id=target.id,
                department_id=payload.department_id or target.department_id,
                assigned_by_id=staff.user_id,
                assignment_type="reassign" if is_reassign else "assign",
                reason=payload.reason,
                is_current=True,
            )
        )

        exc.assigned_staff_id = target.id
        exc.assigned_department_id = payload.department_id or target.department_id
        if exc.exception_status in {"OPEN", "REOPENED", "ESCALATED"}:
            exc.exception_status = "ASSIGNED"
        exc.version += 1

        self._record_event(
            exception_id=exc.id,
            claim_id=exc.claim_id,
            actor_user_id=staff.user_id,
            actor_role=staff.role,
            action="exception.reassigned" if is_reassign else "exception.assigned",
            previous_state=prev_status,
            new_state=exc.exception_status,
            reason=payload.reason,
            details={
                "previous_staff_id": str(prev_staff_id) if prev_staff_id else None,
                "new_staff_id": str(target.id),
            },
        )
        self.db.add(
            StaffNotification(
                staff_id=target.id,
                category="operational_exception",
                title=f"Exception Assigned: {exc.exception_reference}",
                body=f"{exc.title} ({exc.severity.upper()}) has been assigned to you.",
                severity="warning" if exc.severity in {"critical", "high"} else "info",
                related_entity_type="operational_exception",
                related_entity_id=exc.id,
            )
        )
        await self.db.commit()
        return await self.get_exception_detail(exc.id)

    async def assign_exception(
        self, staff: StaffPrincipal, exception_id: UUID, payload: ExceptionAssignRequest
    ) -> OperationalExceptionDetailResponse:
        return await self._assign_internal(staff, exception_id, payload, is_reassign=False)

    async def reassign_exception(
        self, staff: StaffPrincipal, exception_id: UUID, payload: ExceptionAssignRequest
    ) -> OperationalExceptionDetailResponse:
        return await self._assign_internal(staff, exception_id, payload, is_reassign=True)

    async def escalate_exception(
        self, staff: StaffPrincipal, exception_id: UUID, payload: ExceptionEscalateRequest
    ) -> OperationalExceptionDetailResponse:
        exc = await self.db.scalar(
            select(OperationalException).where(OperationalException.id == exception_id)
        )
        if exc is None:
            raise AppError(
                code="EXCEPTION_NOT_FOUND",
                message="Operational exception not found.",
                status_code=status.HTTP_404_NOT_FOUND,
            )
        if exc.exception_status in {"RESOLVED", "CLOSED"}:
            raise AppError(
                code="INVALID_ESCALATION_STATE",
                message="Resolved or closed exceptions cannot be escalated.",
                status_code=status.HTTP_409_CONFLICT,
            )
        if payload.target_role == "super_admin" and exc.exception_category != "integration_system":
            raise AppError(
                code="INVALID_ESCALATION_TARGET",
                message="Only platform/integration system exceptions may escalate to Super Admin.",
                status_code=status.HTTP_400_BAD_REQUEST,
            )

        target_id = payload.target_staff_id
        if target_id is not None:
            target = await self.db.scalar(
                select(StaffProfile).where(StaffProfile.id == target_id)
            )
            if target is None or target.account_status != "active" or target.employment_status != "active":
                raise AppError(
                    code="INELIGIBLE_ESCALATION_TARGET",
                    message="Escalation target staff account is not active.",
                    status_code=status.HTTP_400_BAD_REQUEST,
                )

        now = datetime.now(UTC)
        prev_state = exc.exception_status
        exc.exception_status = "ESCALATED"
        exc.current_escalation_level = max(exc.current_escalation_level, payload.escalation_level)
        exc.escalated_at = now
        exc.version += 1

        self.db.add(
            OperationalExceptionEscalation(
                id=uuid4(),
                exception_id=exc.id,
                escalation_level=payload.escalation_level,
                escalated_by_id=staff.user_id,
                target_staff_id=target_id,
                target_role=payload.target_role,
                reason=payload.reason,
                status="PENDING",
            )
        )
        self._record_event(
            exception_id=exc.id,
            claim_id=exc.claim_id,
            actor_user_id=staff.user_id,
            actor_role=staff.role,
            action="exception.escalated",
            previous_state=prev_state,
            new_state="ESCALATED",
            reason=payload.reason,
            details={
                "escalation_level": payload.escalation_level,
                "target_role": payload.target_role,
                "target_staff_id": str(target_id) if target_id else None,
            },
        )
        if target_id is not None:
            self.db.add(
                StaffNotification(
                    staff_id=target_id,
                    category="operational_exception_escalation",
                    title=f"Escalated Exception L{payload.escalation_level}: {exc.exception_reference}",
                    body=f"{exc.title} escalated: {payload.reason[:180]}",
                    severity="critical" if exc.severity == "critical" else "warning",
                    related_entity_type="operational_exception",
                    related_entity_id=exc.id,
                )
            )
        await self.db.commit()
        return await self.get_exception_detail(exc.id)

    async def update_status(
        self,
        staff: StaffPrincipal,
        exception_id: UUID,
        payload: ExceptionStatusUpdateRequest,
    ) -> OperationalExceptionDetailResponse:
        exc = await self.db.scalar(
            select(OperationalException).where(OperationalException.id == exception_id)
        )
        if exc is None:
            raise AppError(
                code="EXCEPTION_NOT_FOUND",
                message="Operational exception not found.",
                status_code=status.HTTP_404_NOT_FOUND,
            )
        target_status = payload.new_status.strip().upper()
        allowed = _VALID_TRANSITIONS.get(exc.exception_status, set())
        if target_status not in allowed:
            raise AppError(
                code="INVALID_EXCEPTION_TRANSITION",
                message=f"Transition from {exc.exception_status} to {target_status} is not permitted.",
                status_code=status.HTTP_409_CONFLICT,
            )
        if target_status == "CLOSED" and not staff.has_permission("exceptions.close"):
            raise AppError(
                code="FORBIDDEN",
                message="You lack exceptions.close permission.",
                status_code=status.HTTP_403_FORBIDDEN,
            )

        now = datetime.now(UTC)
        prev_state = exc.exception_status
        exc.exception_status = target_status
        if target_status == "ACKNOWLEDGED":
            exc.acknowledged_at = now
        elif target_status == "CLOSED":
            exc.closed_at = now
        exc.version += 1

        self._record_event(
            exception_id=exc.id,
            claim_id=exc.claim_id,
            actor_user_id=staff.user_id,
            actor_role=staff.role,
            action="exception.status_updated",
            previous_state=prev_state,
            new_state=target_status,
            reason=payload.reason or f"Status updated to {target_status}",
        )
        await self.db.commit()
        return await self.get_exception_detail(exc.id)

    async def resolve_exception(
        self,
        staff: StaffPrincipal,
        exception_id: UUID,
        payload: ExceptionResolveRequest,
    ) -> OperationalExceptionDetailResponse:
        exc = await self.db.scalar(
            select(OperationalException).where(OperationalException.id == exception_id)
        )
        if exc is None:
            raise AppError(
                code="EXCEPTION_NOT_FOUND",
                message="Operational exception not found.",
                status_code=status.HTTP_404_NOT_FOUND,
            )
        if "RESOLVED" not in _VALID_TRANSITIONS.get(exc.exception_status, set()):
            raise AppError(
                code="INVALID_EXCEPTION_TRANSITION",
                message=f"Cannot resolve exception in status {exc.exception_status}.",
                status_code=status.HTTP_409_CONFLICT,
            )
        now = datetime.now(UTC)
        prev_state = exc.exception_status
        exc.exception_status = "RESOLVED"
        exc.resolution_summary = payload.resolution_summary
        exc.resolved_at = now
        exc.version += 1

        self._record_event(
            exception_id=exc.id,
            claim_id=exc.claim_id,
            actor_user_id=staff.user_id,
            actor_role=staff.role,
            action="exception.resolved",
            previous_state=prev_state,
            new_state="RESOLVED",
            reason=payload.resolution_summary,
        )
        await self.db.commit()
        return await self.get_exception_detail(exc.id)

    async def close_exception(
        self,
        staff: StaffPrincipal,
        exception_id: UUID,
        reason: str = "Verified and closed by authorised reviewer.",
    ) -> OperationalExceptionDetailResponse:
        return await self.update_status(
            staff,
            exception_id,
            ExceptionStatusUpdateRequest(new_status="CLOSED", reason=reason),
        )

    async def reopen_exception(
        self,
        staff: StaffPrincipal,
        exception_id: UUID,
        payload: ExceptionReopenRequest,
    ) -> OperationalExceptionDetailResponse:
        return await self.update_status(
            staff,
            exception_id,
            ExceptionStatusUpdateRequest(new_status="REOPENED", reason=payload.reason),
        )

    async def list_rules(self) -> list[ExceptionRuleItem]:
        rules = await self._ensure_default_rules()
        now = datetime.now(UTC)
        return [
            ExceptionRuleItem(
                id=r.id,
                rule_code=r.rule_code,
                name=r.name,
                exception_category=r.exception_category,
                insurance_type=r.insurance_type,
                severity=r.severity,
                threshold_minutes=r.threshold_minutes,
                escalation_delay_minutes=r.escalation_delay_minutes,
                is_enabled=r.is_enabled,
                rule_version=r.rule_version,
                description=r.description,
                updated_at=_ensure_utc(r.updated_at) or now,
            )
            for r in rules
        ]

    async def create_rule(
        self, staff: StaffPrincipal, payload: ExceptionRuleCreateRequest
    ) -> ExceptionRuleItem:
        existing = await self.db.scalar(
            select(OperationalExceptionRule).where(
                OperationalExceptionRule.rule_code == payload.rule_code
            )
        )
        if existing is not None:
            raise AppError(
                code="RULE_EXISTS",
                message="An exception rule with this code already exists.",
                status_code=status.HTTP_409_CONFLICT,
            )
        row = OperationalExceptionRule(
            id=uuid4(),
            rule_code=payload.rule_code,
            name=payload.name,
            exception_category=payload.exception_category,
            insurance_type=payload.insurance_type,
            severity=payload.severity,
            threshold_minutes=payload.threshold_minutes,
            escalation_delay_minutes=payload.escalation_delay_minutes,
            is_enabled=payload.is_enabled,
            rule_version=1,
            description=payload.description,
        )
        self.db.add(row)
        self.db.add(
            StaffAuditLog(
                actor_id=staff.user_id,
                actor_role=staff.role,
                action="admin.exception_rule.created",
                resource_type="operational_exception_rule",
                resource_id=str(row.id),
                details_json={"rule_code": row.rule_code, "threshold_minutes": row.threshold_minutes},
            )
        )
        await self.db.commit()
        await self.db.refresh(row)
        return ExceptionRuleItem(
            id=row.id,
            rule_code=row.rule_code,
            name=row.name,
            exception_category=row.exception_category,
            insurance_type=row.insurance_type,
            severity=row.severity,
            threshold_minutes=row.threshold_minutes,
            escalation_delay_minutes=row.escalation_delay_minutes,
            is_enabled=row.is_enabled,
            rule_version=row.rule_version,
            description=row.description,
            updated_at=_ensure_utc(row.updated_at) or datetime.now(UTC),
        )

    async def update_rule(
        self, staff: StaffPrincipal, rule_id: UUID, payload: ExceptionRuleUpdateRequest
    ) -> ExceptionRuleItem:
        row = await self.db.scalar(
            select(OperationalExceptionRule).where(OperationalExceptionRule.id == rule_id)
        )
        if row is None:
            raise AppError(
                code="RULE_NOT_FOUND",
                message="Exception rule not found.",
                status_code=status.HTTP_404_NOT_FOUND,
            )
        if payload.severity is not None:
            row.severity = payload.severity
        if payload.threshold_minutes is not None:
            row.threshold_minutes = payload.threshold_minutes
        if payload.escalation_delay_minutes is not None:
            row.escalation_delay_minutes = payload.escalation_delay_minutes
        if payload.is_enabled is not None:
            row.is_enabled = payload.is_enabled
        if payload.description is not None:
            row.description = payload.description
        row.rule_version += 1

        self.db.add(
            StaffAuditLog(
                actor_id=staff.user_id,
                actor_role=staff.role,
                action="admin.exception_rule.updated",
                resource_type="operational_exception_rule",
                resource_id=str(row.id),
                details_json={
                    "rule_code": row.rule_code,
                    "rule_version": row.rule_version,
                    "threshold_minutes": row.threshold_minutes,
                    "is_enabled": row.is_enabled,
                },
            )
        )
        await self.db.commit()
        await self.db.refresh(row)
        return ExceptionRuleItem(
            id=row.id,
            rule_code=row.rule_code,
            name=row.name,
            exception_category=row.exception_category,
            insurance_type=row.insurance_type,
            severity=row.severity,
            threshold_minutes=row.threshold_minutes,
            escalation_delay_minutes=row.escalation_delay_minutes,
            is_enabled=row.is_enabled,
            rule_version=row.rule_version,
            description=row.description,
            updated_at=_ensure_utc(row.updated_at) or datetime.now(UTC),
        )
