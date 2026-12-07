"""Service layer for Admin SLA Monitoring and Operational Performance Analytics."""

from __future__ import annotations

import math
from collections import defaultdict
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.admin.exceptions_models import OperationalException, OperationalExceptionEvent
from app.modules.admin.sla_models import (
    OperationalBottleneck,
    SLAClockEvent,
    SLAMeasurement,
    SLAPolicy,
)
from app.modules.admin.sla_schemas import (
    BottleneckDetectionRequest,
    DepartmentPerformanceItem,
    DurationStats,
    InsuranceModuleSummary,
    OperationalBottleneckItem,
    PerformanceOverviewResponse,
    ProcessingTimesResponse,
    SLAClockActionRequest,
    SLAClockEventItem,
    SLAEvaluationRunResponse,
    SLAMeasurementDetailResponse,
    SLAMeasurementItem,
    SLAPolicyCreateRequest,
    SLAPolicyItem,
    SLAPolicyUpdateRequest,
    SLASummaryResponse,
    StaffWorkloadAnalyticsItem,
    StagePerformanceItem,
)
from app.modules.claims.models import ClaimSettlement
from app.modules.dashboard.models import Claim
from app.modules.documents.models import Document, DocumentProcessingJob
from app.modules.health.models import HealthInsuranceClaim
from app.modules.identity.models import UserRole
from app.modules.life.models import LifeInsuranceClaim
from app.modules.motor.assessments.models import MotorClaimAssessment
from app.modules.motor.decisions.models import MotorClaimDecisionRecord
from app.modules.motor.ml.models import MotorClaimPrediction, MotorMLProcessingJob
from app.modules.staff.models import (
    Department,
    FraudCase,
    StaffAssignment,
    StaffAuditLog,
    StaffAvailability,
    StaffProfile,
)
from app.modules.staff.rbac import StaffPrincipal

TERMINAL_MOTOR_STATUSES = {"settled", "closed", "rejected", "approved", "completed"}
TERMINAL_HL_STATUSES = {"approved", "rejected", "settled", "closed", "completed"}
PAUSE_MOTOR_STATUSES = {"documents_pending", "awaiting_customer_info", "info_requested", "pending_info"}
PAUSE_HL_STATUSES = {"documents_pending", "awaiting_customer_info", "info_requested", "pending_info"}
OPEN_CLOCK_STATUSES = {"NOT_STARTED", "RUNNING", "PAUSED", "BREACHED", "REOPENED"}

STAGE_LABELS: dict[str, str] = {
    "initial_assignment": "Initial Staff Assignment",
    "staff_acknowledgement": "Staff Acknowledgement",
    "document_verification": "Document Verification",
    "ocr_processing": "OCR Processing",
    "ai_assessment": "AI Claim Assessment",
    "claims_officer_assessment": "Claims Officer Assessment",
    "fraud_investigation": "Fraud Investigation",
    "decision_review": "Authorised Decision Review",
    "settlement_processing": "Settlement Processing",
    "exception_resolution": "Operational Exception Resolution",
    "overall_claim_processing": "Overall Claim Processing",
}


def _utc_now() -> datetime:
    return datetime.now(UTC)


def _ensure_utc(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=UTC)
    return dt.astimezone(UTC)


def _percentile(sorted_vals: list[int], pct: float) -> float:
    if not sorted_vals:
        return 0.0
    if len(sorted_vals) == 1:
        return float(sorted_vals[0])
    rank = (pct / 100.0) * (len(sorted_vals) - 1)
    low = math.floor(rank)
    high = math.ceil(rank)
    if low == high:
        return float(sorted_vals[low])
    weight = rank - low
    return float(sorted_vals[low] * (1.0 - weight) + sorted_vals[high] * weight)


def _compute_duration_stats(
    durations: list[int],
    *,
    availability_note: str | None = None,
) -> DurationStats:
    if not durations:
        return DurationStats(
            sample_count=0,
            availability_note=availability_note or "No completed stage timestamps available",
        )
    ordered = sorted(max(0, int(v)) for v in durations)
    count = len(ordered)
    avg = sum(ordered) / count
    return DurationStats(
        sample_count=count,
        avg_seconds=round(avg, 2),
        median_seconds=round(_percentile(ordered, 50.0), 2),
        p90_seconds=round(_percentile(ordered, 90.0), 2),
        p95_seconds=round(_percentile(ordered, 95.0), 2),
        min_seconds=ordered[0],
        max_seconds=ordered[-1],
        availability_note=availability_note,
    )


def _policy_to_item(policy: SLAPolicy) -> SLAPolicyItem:
    return SLAPolicyItem(
        id=policy.id,
        policy_code=policy.policy_code,
        name=policy.name,
        sla_category=policy.sla_category,
        insurance_type=policy.insurance_type,
        workflow_stage=policy.workflow_stage,
        target_minutes=policy.target_minutes,
        warning_threshold_minutes=policy.warning_threshold_minutes,
        clock_type=policy.clock_type,
        start_event=policy.start_event,
        stop_event=policy.stop_event,
        pause_conditions=list(policy.pause_conditions_json or []),
        policy_version=policy.policy_version,
        is_active=policy.is_active,
        effective_from=_ensure_utc(policy.effective_from) or _utc_now(),
        created_at=_ensure_utc(policy.created_at) or _utc_now(),
        updated_at=_ensure_utc(policy.updated_at) or _utc_now(),
    )


def _measurement_to_item(m: SLAMeasurement) -> SLAMeasurementItem:
    return SLAMeasurementItem(
        id=m.id,
        policy_id=m.policy_id,
        policy_version=m.policy_version,
        target_minutes_snapshot=m.target_minutes_snapshot,
        warning_threshold_minutes_snapshot=m.warning_threshold_minutes_snapshot,
        claim_id=m.claim_id,
        claim_reference=m.claim_reference,
        insurance_type=m.insurance_type,
        sla_category=m.sla_category,
        clock_status=m.clock_status,
        started_at=_ensure_utc(m.started_at),
        paused_at=_ensure_utc(m.paused_at),
        accumulated_pause_seconds=m.accumulated_pause_seconds,
        stopped_at=_ensure_utc(m.stopped_at),
        due_at=_ensure_utc(m.due_at),
        elapsed_seconds=m.elapsed_seconds,
        is_breached=m.is_breached,
        breached_at=_ensure_utc(m.breached_at),
        department_id=m.department_id,
        assigned_staff_id=m.assigned_staff_id,
        attempt_number=m.attempt_number,
        created_at=_ensure_utc(m.created_at) or _utc_now(),
        updated_at=_ensure_utc(m.updated_at) or _utc_now(),
    )


class SLAPerformanceService:
    """Computes genuine workflow stage timings, SLA compliance, and bottlenecks."""

    def __init__(self, db: AsyncSession) -> None:
        self.db = db

    async def _log_audit(
        self,
        actor: StaffPrincipal,
        action: str,
        resource_type: str,
        resource_id: UUID | None,
        details: dict[str, object],
    ) -> None:
        self.db.add(
            StaffAuditLog(
                actor_id=actor.user_id,
                actor_role=actor.role,
                action=action,
                resource_type=resource_type,
                resource_id=str(resource_id) if resource_id else None,
                details_json=details,
            )
        )

    # ------------------------------------------------------------------
    # SLA Policy CRUD & Versioning
    # ------------------------------------------------------------------

    async def list_policies(self, active_only: bool = False) -> list[SLAPolicyItem]:
        stmt = select(SLAPolicy).order_by(SLAPolicy.workflow_stage, SLAPolicy.policy_code)
        if active_only:
            stmt = stmt.where(SLAPolicy.is_active.is_(True))
        rows = (await self.db.execute(stmt)).scalars().all()
        return [_policy_to_item(row) for row in rows]

    async def create_policy(
        self, actor: StaffPrincipal, payload: SLAPolicyCreateRequest
    ) -> SLAPolicyItem:
        existing = (
            await self.db.execute(
                select(SLAPolicy).where(SLAPolicy.policy_code == payload.policy_code)
            )
        ).scalar_one_or_none()
        if existing is not None:
            raise HTTPException(
                status_code=409,
                detail=f"SLA policy with code '{payload.policy_code}' already exists.",
            )
        policy = SLAPolicy(
            policy_code=payload.policy_code,
            name=payload.name,
            sla_category=payload.sla_category,
            insurance_type=payload.insurance_type,
            workflow_stage=payload.workflow_stage,
            target_minutes=payload.target_minutes,
            warning_threshold_minutes=payload.warning_threshold_minutes,
            clock_type=payload.clock_type,
            start_event=payload.start_event,
            stop_event=payload.stop_event,
            pause_conditions_json=list(payload.pause_conditions),
            policy_version=1,
            is_active=payload.is_active,
            effective_from=_utc_now(),
            created_by_id=actor.user_id,
        )
        self.db.add(policy)
        await self.db.flush()
        await self._log_audit(
            actor,
            "sla_policy.created",
            "sla_policy",
            policy.id,
            {
                "policy_code": policy.policy_code,
                "target_minutes": policy.target_minutes,
                "policy_version": policy.policy_version,
            },
        )
        await self.db.commit()
        await self.db.refresh(policy)
        return _policy_to_item(policy)

    async def update_policy(
        self, actor: StaffPrincipal, policy_id: UUID, payload: SLAPolicyUpdateRequest
    ) -> SLAPolicyItem:
        policy = (
            await self.db.execute(select(SLAPolicy).where(SLAPolicy.id == policy_id))
        ).scalar_one_or_none()
        if policy is None:
            raise HTTPException(status_code=404, detail="SLA policy not found.")

        new_target = payload.target_minutes if payload.target_minutes is not None else policy.target_minutes
        new_warning = (
            payload.warning_threshold_minutes
            if payload.warning_threshold_minutes is not None
            else policy.warning_threshold_minutes
        )
        if new_warning > new_target:
            raise HTTPException(
                status_code=400,
                detail="warning_threshold_minutes must be <= target_minutes.",
            )

        previous_version = policy.policy_version
        previous_target = policy.target_minutes
        if payload.name is not None:
            policy.name = payload.name
        if payload.target_minutes is not None:
            policy.target_minutes = payload.target_minutes
        if payload.warning_threshold_minutes is not None:
            policy.warning_threshold_minutes = payload.warning_threshold_minutes
        if payload.clock_type is not None:
            policy.clock_type = payload.clock_type
        if payload.pause_conditions is not None:
            policy.pause_conditions_json = list(payload.pause_conditions)
        if payload.is_active is not None:
            policy.is_active = payload.is_active

        policy.policy_version = previous_version + 1
        policy.effective_from = _utc_now()

        await self._log_audit(
            actor,
            "sla_policy.updated",
            "sla_policy",
            policy.id,
            {
                "policy_code": policy.policy_code,
                "previous_version": previous_version,
                "new_version": policy.policy_version,
                "previous_target_minutes": previous_target,
                "new_target_minutes": policy.target_minutes,
                "reason": payload.reason,
            },
        )
        await self.db.commit()
        await self.db.refresh(policy)
        return _policy_to_item(policy)

    # ------------------------------------------------------------------
    # Manual Clock State Transitions (Pause / Resume / Stop / Reopen)
    # ------------------------------------------------------------------

    async def get_measurement_detail(self, measurement_id: UUID) -> SLAMeasurementDetailResponse:
        measurement = (
            await self.db.execute(
                select(SLAMeasurement).where(SLAMeasurement.id == measurement_id)
            )
        ).scalar_one_or_none()
        if measurement is None:
            raise HTTPException(status_code=404, detail="SLA measurement not found.")
        events = (
            await self.db.execute(
                select(SLAClockEvent)
                .where(SLAClockEvent.measurement_id == measurement_id)
                .order_by(SLAClockEvent.occurred_at.asc())
            )
        ).scalars().all()
        return SLAMeasurementDetailResponse(
            measurement=_measurement_to_item(measurement),
            events=[
                SLAClockEventItem(
                    id=e.id,
                    event_type=e.event_type,
                    reason=e.reason,
                    actor_user_id=e.actor_user_id,
                    metadata=dict(e.metadata_json or {}),
                    occurred_at=_ensure_utc(e.occurred_at) or _utc_now(),
                )
                for e in events
            ],
        )

    async def pause_measurement(
        self, actor: StaffPrincipal, measurement_id: UUID, payload: SLAClockActionRequest
    ) -> SLAMeasurementDetailResponse:
        m = (
            await self.db.execute(select(SLAMeasurement).where(SLAMeasurement.id == measurement_id))
        ).scalar_one_or_none()
        if m is None:
            raise HTTPException(status_code=404, detail="SLA measurement not found.")
        if m.clock_status not in {"RUNNING", "REOPENED", "BREACHED"}:
            raise HTTPException(
                status_code=400,
                detail=f"Cannot pause SLA clock in status '{m.clock_status}'.",
            )
        now = _utc_now()
        started = _ensure_utc(m.started_at) or now
        m.elapsed_seconds = max(
            0, int((now - started).total_seconds()) - m.accumulated_pause_seconds
        )
        m.paused_at = now
        m.clock_status = "PAUSED"
        self.db.add(
            SLAClockEvent(
                measurement_id=m.id,
                event_type="PAUSED",
                reason=payload.reason,
                actor_user_id=actor.user_id,
                metadata_json={"elapsed_seconds": m.elapsed_seconds},
                occurred_at=now,
            )
        )
        await self.db.commit()
        return await self.get_measurement_detail(m.id)

    async def resume_measurement(
        self, actor: StaffPrincipal, measurement_id: UUID, payload: SLAClockActionRequest
    ) -> SLAMeasurementDetailResponse:
        m = (
            await self.db.execute(select(SLAMeasurement).where(SLAMeasurement.id == measurement_id))
        ).scalar_one_or_none()
        if m is None:
            raise HTTPException(status_code=404, detail="SLA measurement not found.")
        if m.clock_status != "PAUSED":
            raise HTTPException(
                status_code=400,
                detail=f"Cannot resume SLA clock in status '{m.clock_status}'.",
            )
        now = _utc_now()
        paused_at = _ensure_utc(m.paused_at) or now
        pause_delta = max(0, int((now - paused_at).total_seconds()))
        m.accumulated_pause_seconds += pause_delta
        m.paused_at = None
        if m.due_at is not None:
            m.due_at = (_ensure_utc(m.due_at) or now) + timedelta(seconds=pause_delta)
        started = _ensure_utc(m.started_at) or now
        m.elapsed_seconds = max(
            0, int((now - started).total_seconds()) - m.accumulated_pause_seconds
        )
        m.is_breached = m.elapsed_seconds > m.target_minutes_snapshot * 60
        m.clock_status = "BREACHED" if m.is_breached else "RUNNING"
        self.db.add(
            SLAClockEvent(
                measurement_id=m.id,
                event_type="RESUMED",
                reason=payload.reason,
                actor_user_id=actor.user_id,
                metadata_json={
                    "pause_delta_seconds": pause_delta,
                    "accumulated_pause_seconds": m.accumulated_pause_seconds,
                },
                occurred_at=now,
            )
        )
        await self.db.commit()
        return await self.get_measurement_detail(m.id)

    async def stop_measurement(
        self, actor: StaffPrincipal, measurement_id: UUID, payload: SLAClockActionRequest
    ) -> SLAMeasurementDetailResponse:
        m = (
            await self.db.execute(select(SLAMeasurement).where(SLAMeasurement.id == measurement_id))
        ).scalar_one_or_none()
        if m is None:
            raise HTTPException(status_code=404, detail="SLA measurement not found.")
        if m.clock_status in {"COMPLETED", "STOPPED", "CANCELLED"}:
            raise HTTPException(
                status_code=400,
                detail=f"SLA clock is already '{m.clock_status}'.",
            )
        now = _utc_now()
        if m.clock_status == "PAUSED" and m.paused_at is not None:
            pause_delta = max(0, int((now - (_ensure_utc(m.paused_at) or now)).total_seconds()))
            m.accumulated_pause_seconds += pause_delta
            m.paused_at = None
        started = _ensure_utc(m.started_at) or now
        m.stopped_at = now
        m.elapsed_seconds = max(
            0, int((now - started).total_seconds()) - m.accumulated_pause_seconds
        )
        m.is_breached = m.elapsed_seconds > m.target_minutes_snapshot * 60
        m.clock_status = "COMPLETED"
        self.db.add(
            SLAClockEvent(
                measurement_id=m.id,
                event_type="STOPPED",
                reason=payload.reason,
                actor_user_id=actor.user_id,
                metadata_json={
                    "elapsed_seconds": m.elapsed_seconds,
                    "is_breached": m.is_breached,
                },
                occurred_at=now,
            )
        )
        await self.db.commit()
        return await self.get_measurement_detail(m.id)

    async def reopen_measurement(
        self, actor: StaffPrincipal, measurement_id: UUID, payload: SLAClockActionRequest
    ) -> SLAMeasurementDetailResponse:
        m = (
            await self.db.execute(select(SLAMeasurement).where(SLAMeasurement.id == measurement_id))
        ).scalar_one_or_none()
        if m is None:
            raise HTTPException(status_code=404, detail="SLA measurement not found.")
        if m.clock_status not in {"COMPLETED", "STOPPED", "CANCELLED"}:
            raise HTTPException(
                status_code=400,
                detail=f"Cannot reopen SLA clock in status '{m.clock_status}'.",
            )
        now = _utc_now()
        if m.stopped_at is not None:
            downtime = max(0, int((now - (_ensure_utc(m.stopped_at) or now)).total_seconds()))
            m.accumulated_pause_seconds += downtime
        m.stopped_at = None
        m.attempt_number += 1
        m.clock_status = "REOPENED"
        self.db.add(
            SLAClockEvent(
                measurement_id=m.id,
                event_type="REOPENED",
                reason=payload.reason,
                actor_user_id=actor.user_id,
                metadata_json={"attempt_number": m.attempt_number},
                occurred_at=now,
            )
        )
        await self.db.commit()
        return await self.get_measurement_detail(m.id)

    # ------------------------------------------------------------------
    # SLA Evaluation Engine (Idempotent, Snapshot-Preserving)
    # ------------------------------------------------------------------

    async def evaluate_sla_clocks(
        self, actor: StaffPrincipal, *, raise_exceptions: bool = True
    ) -> SLAEvaluationRunResponse:
        now = _utc_now()
        policies = (
            await self.db.execute(select(SLAPolicy).where(SLAPolicy.is_active.is_(True)))
        ).scalars().all()
        if not policies:
            return SLAEvaluationRunResponse(
                evaluated_at=now,
                policies_evaluated=0,
                measurements_created=0,
                measurements_updated=0,
                breaches_detected=0,
                exceptions_created=0,
            )

        motor_claims = (await self.db.execute(select(Claim))).scalars().all()
        health_claims = (await self.db.execute(select(HealthInsuranceClaim))).scalars().all()
        life_claims = (await self.db.execute(select(LifeInsuranceClaim))).scalars().all()
        assignments = (await self.db.execute(select(StaffAssignment))).scalars().all()
        settlements = (await self.db.execute(select(ClaimSettlement))).scalars().all()
        decisions = (await self.db.execute(select(MotorClaimDecisionRecord))).scalars().all()
        assessments = (await self.db.execute(select(MotorClaimAssessment))).scalars().all()
        staff_profiles = (await self.db.execute(select(StaffProfile))).scalars().all()

        staff_dept: dict[UUID, UUID | None] = {sp.id: sp.department_id for sp in staff_profiles}
        assignments_by_claim: dict[UUID, list[StaffAssignment]] = defaultdict(list)
        for a in assignments:
            assignments_by_claim[a.claim_id].append(a)
        for lst in assignments_by_claim.values():
            lst.sort(key=lambda item: _ensure_utc(item.assigned_at) or now)

        settlement_by_claim: dict[UUID, ClaimSettlement] = {s.claim_id: s for s in settlements}
        decision_by_claim: dict[UUID, MotorClaimDecisionRecord] = {d.claim_id: d for d in decisions}
        assessment_by_claim: dict[UUID, MotorClaimAssessment] = {a.claim_id: a for a in assessments}

        existing_measurements = {
            m.idempotency_key: m
            for m in (await self.db.execute(select(SLAMeasurement))).scalars().all()
        }
        existing_sla_exceptions = {
            ex.claim_id
            for ex in (
                await self.db.execute(
                    select(OperationalException).where(
                        OperationalException.exception_code == "SLA_BREACH",
                        OperationalException.exception_status.notin_(["CLOSED", "closed"]),
                    )
                )
            ).scalars().all()
            if ex.claim_id is not None
        }

        created_count = 0
        updated_count = 0
        breaches_detected = 0
        exceptions_created = 0

        # Unified claim descriptors
        claim_records: list[dict[str, object]] = []
        for mc in motor_claims:
            claim_records.append(
                {
                    "id": mc.id,
                    "ref": mc.claim_number,
                    "type": "motor",
                    "status": mc.internal_status,
                    "submitted_at": _ensure_utc(mc.submitted_at) or _ensure_utc(mc.created_at),
                    "updated_at": _ensure_utc(mc.updated_at),
                }
            )
        for hc in health_claims:
            claim_records.append(
                {
                    "id": hc.id,
                    "ref": hc.claim_reference,
                    "type": "health",
                    "status": hc.claim_status,
                    "submitted_at": _ensure_utc(hc.created_at),
                    "updated_at": _ensure_utc(hc.updated_at),
                }
            )
        for lc in life_claims:
            claim_records.append(
                {
                    "id": lc.id,
                    "ref": lc.claim_reference,
                    "type": "life",
                    "status": lc.claim_status,
                    "submitted_at": _ensure_utc(lc.created_at),
                    "updated_at": _ensure_utc(lc.updated_at),
                }
            )

        for policy in policies:
            for rec in claim_records:
                ins_type = str(rec["type"])
                if policy.insurance_type not in {"all", ins_type}:
                    continue
                cid = rec["id"]
                if not isinstance(cid, UUID):
                    raise TypeError("Expected UUID for claim id")
                c_ref = str(rec["ref"])
                c_status = str(rec["status"])
                submitted_at = rec["submitted_at"]
                if not isinstance(submitted_at, datetime):
                    raise TypeError("Expected datetime for submitted_at")
                c_updated = rec["updated_at"]
                if not isinstance(c_updated, datetime):
                    raise TypeError("Expected datetime for updated_at")

                claim_assigns = assignments_by_claim.get(cid, [])
                current_assign = next((a for a in claim_assigns if a.is_current), claim_assigns[-1] if claim_assigns else None)
                assigned_staff_id = current_assign.staff_user_id if current_assign else None
                dept_id = staff_dept.get(assigned_staff_id) if assigned_staff_id is not None else None

                started_at: datetime | None = None
                stopped_at: datetime | None = None
                is_paused = False

                cat = policy.sla_category
                if cat == "initial_assignment":
                    started_at = submitted_at
                    if claim_assigns:
                        stopped_at = _ensure_utc(claim_assigns[0].assigned_at)
                elif cat == "staff_acknowledgement":
                    if current_assign is not None:
                        started_at = _ensure_utc(current_assign.assigned_at)
                        stopped_at = _ensure_utc(current_assign.accepted_at)
                elif cat == "claims_officer_assessment":
                    if ins_type == "motor":
                        assess = assessment_by_claim.get(cid)
                        started_at = (
                            _ensure_utc(current_assign.accepted_at)
                            if current_assign and current_assign.accepted_at
                            else (_ensure_utc(assess.created_at) if assess else None)
                        )
                        if assess and assess.submitted_at:
                            stopped_at = _ensure_utc(assess.submitted_at)
                elif cat == "decision_review":
                    if ins_type == "motor":
                        assess = assessment_by_claim.get(cid)
                        dec = decision_by_claim.get(cid)
                        started_at = (
                            _ensure_utc(assess.submitted_at)
                            if assess and assess.submitted_at
                            else (_ensure_utc(dec.created_at) if dec else None)
                        )
                        if dec and dec.submitted_at:
                            stopped_at = _ensure_utc(dec.submitted_at)
                elif cat == "settlement_processing":
                    if ins_type == "motor":
                        sett = settlement_by_claim.get(cid)
                        if sett is not None:
                            started_at = _ensure_utc(sett.created_at)
                            if sett.settlement_status == "settled" and sett.paid_at:
                                stopped_at = _ensure_utc(sett.paid_at)
                elif cat == "overall_claim_processing":
                    started_at = submitted_at
                    if ins_type == "motor":
                        sett = settlement_by_claim.get(cid)
                        dec = decision_by_claim.get(cid)
                        if sett and sett.settlement_status == "settled" and sett.paid_at:
                            stopped_at = _ensure_utc(sett.paid_at)
                        elif c_status in TERMINAL_MOTOR_STATUSES:
                            stopped_at = (
                                _ensure_utc(dec.submitted_at)
                                if dec and dec.submitted_at
                                else c_updated
                            )
                        elif c_status in PAUSE_MOTOR_STATUSES:
                            is_paused = True
                    else:
                        if c_status in TERMINAL_HL_STATUSES:
                            stopped_at = c_updated
                        elif c_status in PAUSE_HL_STATUSES:
                            is_paused = True

                if started_at is None:
                    continue

                idem_key = f"{policy.policy_code}:{cid}:v1"
                measurement = existing_measurements.get(idem_key)
                if measurement is None:
                    due_at = started_at + timedelta(minutes=policy.target_minutes)
                    end_ref = stopped_at or now
                    elapsed = max(0, int((end_ref - started_at).total_seconds()))
                    breached = elapsed > policy.target_minutes * 60
                    clock_status = (
                        "COMPLETED"
                        if stopped_at is not None
                        else ("PAUSED" if is_paused else ("BREACHED" if breached else "RUNNING"))
                    )
                    measurement = SLAMeasurement(
                        policy_id=policy.id,
                        policy_version=policy.policy_version,
                        target_minutes_snapshot=policy.target_minutes,
                        warning_threshold_minutes_snapshot=policy.warning_threshold_minutes,
                        claim_id=cid,
                        claim_reference=c_ref,
                        insurance_type=ins_type,
                        sla_category=cat,
                        clock_status=clock_status,
                        started_at=started_at,
                        paused_at=now if is_paused and stopped_at is None else None,
                        accumulated_pause_seconds=0,
                        stopped_at=stopped_at,
                        due_at=due_at,
                        elapsed_seconds=elapsed,
                        is_breached=breached,
                        breached_at=due_at if breached else None,
                        department_id=dept_id,
                        assigned_staff_id=assigned_staff_id,
                        attempt_number=1,
                        idempotency_key=idem_key,
                    )
                    self.db.add(measurement)
                    await self.db.flush()
                    self.db.add(
                        SLAClockEvent(
                            measurement_id=measurement.id,
                            event_type="STARTED",
                            reason=f"Evaluated against {policy.policy_code} v{policy.policy_version}",
                            actor_user_id=actor.user_id,
                            metadata_json={"target_minutes": policy.target_minutes},
                            occurred_at=started_at,
                        )
                    )
                    if breached:
                        breaches_detected += 1
                        self.db.add(
                            SLAClockEvent(
                                measurement_id=measurement.id,
                                event_type="BREACHED",
                                reason="Elapsed duration exceeded SLA target",
                                actor_user_id=actor.user_id,
                                metadata_json={"elapsed_seconds": elapsed},
                                occurred_at=due_at,
                            )
                        )
                    existing_measurements[idem_key] = measurement
                    created_count += 1
                else:
                    # Preserve historical snapshot target_minutes_snapshot & policy_version!
                    measurement.department_id = dept_id or measurement.department_id
                    measurement.assigned_staff_id = assigned_staff_id or measurement.assigned_staff_id
                    if measurement.clock_status not in {"COMPLETED", "STOPPED", "CANCELLED"}:
                        if stopped_at is not None:
                            measurement.stopped_at = stopped_at
                            measurement.paused_at = None
                            measurement.clock_status = "COMPLETED"
                        end_ref = measurement.stopped_at or now
                        measurement.elapsed_seconds = max(
                            0,
                            int((end_ref - (_ensure_utc(measurement.started_at) or end_ref)).total_seconds())
                            - measurement.accumulated_pause_seconds,
                        )
                        was_breached = measurement.is_breached
                        measurement.is_breached = (
                            measurement.elapsed_seconds > measurement.target_minutes_snapshot * 60
                        )
                        if measurement.is_breached and not was_breached:
                            measurement.breached_at = now
                            breaches_detected += 1
                            self.db.add(
                                SLAClockEvent(
                                    measurement_id=measurement.id,
                                    event_type="BREACHED",
                                    reason="Elapsed duration exceeded SLA target",
                                    actor_user_id=actor.user_id,
                                    metadata_json={"elapsed_seconds": measurement.elapsed_seconds},
                                    occurred_at=now,
                                )
                            )
                        if measurement.stopped_at is None:
                            measurement.clock_status = (
                                "PAUSED"
                                if is_paused
                                else ("BREACHED" if measurement.is_breached else "RUNNING")
                            )
                    updated_count += 1

                if (
                    raise_exceptions
                    and measurement.is_breached
                    and measurement.stopped_at is None
                    and cid not in existing_sla_exceptions
                ):
                    ex_ref = f"EXC-SLA-{str(cid)[:8].upper()}"
                    exc = OperationalException(
                        exception_reference=ex_ref,
                        idempotency_key=f"sla_breach:{cid}:{cat}",
                        exception_category="workflow_delay",
                        exception_code="SLA_BREACH",
                        severity="high",
                        title=f"SLA Breach: {STAGE_LABELS.get(cat, cat)} on {c_ref}",
                        description=(
                            f"Claim {c_ref} ({ins_type}) exceeded {measurement.target_minutes_snapshot}m "
                            f"SLA target for {cat}."
                        ),
                        insurance_type=ins_type,
                        claim_id=cid,
                        claim_reference=c_ref,
                        exception_status="OPEN",
                        assigned_department_id=dept_id,
                        assigned_staff_id=assigned_staff_id,
                        due_at=now + timedelta(hours=4),
                        detected_at=now,
                        source_record_id=str(measurement.id),
                    )
                    self.db.add(exc)
                    await self.db.flush()
                    self.db.add(
                        OperationalExceptionEvent(
                            exception_id=exc.id,
                            claim_id=cid,
                            actor_user_id=actor.user_id,
                            actor_role=actor.role,
                            action="detected",
                            new_state="detected",
                            reason=f"Auto-detected from SLA measurement {measurement.id}",
                            correlation_id=str(uuid4()),
                            details_json={"measurement_id": str(measurement.id)},
                        )
                    )
                    existing_sla_exceptions.add(cid)
                    exceptions_created += 1

        await self.db.commit()
        return SLAEvaluationRunResponse(
            evaluated_at=now,
            policies_evaluated=len(policies),
            measurements_created=created_count,
            measurements_updated=updated_count,
            breaches_detected=breaches_detected,
            exceptions_created=exceptions_created,
        )

    # ------------------------------------------------------------------
    # Processing Times, Stage Metrics, Overview & SLA Summary
    # ------------------------------------------------------------------

    async def _collect_stage_and_overall_metrics(
        self, insurance_type: str = "all"
    ) -> tuple[list[InsuranceModuleSummary], list[StagePerformanceItem]]:
        now = _utc_now()
        types = ["motor", "health", "life"] if insurance_type == "all" else [insurance_type]

        motor_claims = (await self.db.execute(select(Claim))).scalars().all() if "motor" in types else []
        health_claims = (
            (await self.db.execute(select(HealthInsuranceClaim))).scalars().all()
            if "health" in types
            else []
        )
        life_claims = (
            (await self.db.execute(select(LifeInsuranceClaim))).scalars().all()
            if "life" in types
            else []
        )
        assignments = (await self.db.execute(select(StaffAssignment))).scalars().all()
        docs = (await self.db.execute(select(Document))).scalars().all()
        ocr_jobs = (await self.db.execute(select(DocumentProcessingJob))).scalars().all()
        ml_jobs = (await self.db.execute(select(MotorMLProcessingJob))).scalars().all()
        predictions = (await self.db.execute(select(MotorClaimPrediction))).scalars().all()
        assessments = (await self.db.execute(select(MotorClaimAssessment))).scalars().all()
        decisions = (await self.db.execute(select(MotorClaimDecisionRecord))).scalars().all()
        settlements = (await self.db.execute(select(ClaimSettlement))).scalars().all()
        fraud_cases = (await self.db.execute(select(FraudCase))).scalars().all()
        exceptions = (await self.db.execute(select(OperationalException))).scalars().all()
        measurements = (await self.db.execute(select(SLAMeasurement))).scalars().all()

        assigns_by_claim: dict[UUID, list[StaffAssignment]] = defaultdict(list)
        for a in assignments:
            assigns_by_claim[a.claim_id].append(a)
        for lst in assigns_by_claim.values():
            lst.sort(key=lambda x: _ensure_utc(x.assigned_at) or now)

        settlement_by_claim = {s.claim_id: s for s in settlements}
        decision_by_claim = {d.claim_id: d for d in decisions}
        assessment_by_claim = {a.claim_id: a for a in assessments}

        meas_by_cat_type: dict[tuple[str, str], list[SLAMeasurement]] = defaultdict(list)
        meas_by_type: dict[str, list[SLAMeasurement]] = defaultdict(list)
        for m in measurements:
            meas_by_cat_type[(m.sla_category, m.insurance_type)].append(m)
            meas_by_type[m.insurance_type].append(m)

        # Build module summaries
        module_summaries: list[InsuranceModuleSummary] = []
        for mod in types:
            completed_durations: list[int] = []
            pending_ages: list[int] = []
            total = 0
            completed = 0
            pending = 0
            if mod == "motor":
                total = len(motor_claims)
                for mc in motor_claims:
                    start = _ensure_utc(mc.submitted_at) or _ensure_utc(mc.created_at) or now
                    sett = settlement_by_claim.get(mc.id)
                    dec = decision_by_claim.get(mc.id)
                    if sett and sett.settlement_status == "settled" and sett.paid_at:
                        completed += 1
                        completed_durations.append(
                            max(0, int(((_ensure_utc(sett.paid_at) or now) - start).total_seconds()))
                        )
                    elif mc.internal_status in TERMINAL_MOTOR_STATUSES:
                        completed += 1
                        end_dt = (
                            (_ensure_utc(dec.submitted_at) or now)
                            if dec and dec.submitted_at
                            else (_ensure_utc(mc.updated_at) or now)
                        )
                        completed_durations.append(max(0, int((end_dt - start).total_seconds())))
                    else:
                        pending += 1
                        pending_ages.append(max(0, int((now - start).total_seconds())))
            elif mod == "health":
                total = len(health_claims)
                for hc in health_claims:
                    start = _ensure_utc(hc.created_at) or now
                    if hc.claim_status in TERMINAL_HL_STATUSES:
                        completed += 1
                        end_dt = _ensure_utc(hc.updated_at) or now
                        completed_durations.append(max(0, int((end_dt - start).total_seconds())))
                    else:
                        pending += 1
                        pending_ages.append(max(0, int((now - start).total_seconds())))
            else:
                total = len(life_claims)
                for lc in life_claims:
                    start = _ensure_utc(lc.created_at) or now
                    if lc.claim_status in TERMINAL_HL_STATUSES:
                        completed += 1
                        end_dt = _ensure_utc(lc.updated_at) or now
                        completed_durations.append(max(0, int((end_dt - start).total_seconds())))
                    else:
                        pending += 1
                        pending_ages.append(max(0, int((now - start).total_seconds())))

            mod_meas = meas_by_type.get(mod, [])
            eval_cnt = len(mod_meas)
            breach_cnt = sum(1 for m in mod_meas if m.is_breached)
            comp_cnt = eval_cnt - breach_cnt
            no_pol_cnt = max(0, total - len({m.claim_id for m in mod_meas}))
            comp_pct = round((comp_cnt / eval_cnt) * 100.0, 2) if eval_cnt > 0 else None

            module_summaries.append(
                InsuranceModuleSummary(
                    insurance_type=mod,
                    total_claims=total,
                    completed_claims=completed,
                    pending_claims=pending,
                    overall_processing_stats=_compute_duration_stats(completed_durations),
                    pending_age_stats=_compute_duration_stats(pending_ages),
                    sla_evaluated_count=eval_cnt,
                    sla_compliant_count=comp_cnt,
                    sla_breached_count=breach_cnt,
                    sla_no_policy_count=no_pol_cnt,
                    sla_compliance_pct=comp_pct,
                )
            )

        # Stage-level durations across filtered types
        stage_durations: dict[str, list[int]] = defaultdict(list)
        stage_backlogs: dict[str, int] = defaultdict(int)

        # 1. Initial Assignment
        for mc in motor_claims:
            mc_start = _ensure_utc(mc.submitted_at) or _ensure_utc(mc.created_at)
            lst = assigns_by_claim.get(mc.id, [])
            if mc_start is not None and lst:
                stage_durations["initial_assignment"].append(
                    max(0, int(((_ensure_utc(lst[0].assigned_at) or mc_start) - mc_start).total_seconds()))
                )
            elif mc.internal_status not in TERMINAL_MOTOR_STATUSES:
                stage_backlogs["initial_assignment"] += 1
        for hc in health_claims:
            hc_start = _ensure_utc(hc.created_at)
            lst = assigns_by_claim.get(hc.id, [])
            if hc_start is not None and lst:
                stage_durations["initial_assignment"].append(
                    max(0, int(((_ensure_utc(lst[0].assigned_at) or hc_start) - hc_start).total_seconds()))
                )
            elif hc.claim_status not in TERMINAL_HL_STATUSES:
                stage_backlogs["initial_assignment"] += 1
        for lc in life_claims:
            lc_start = _ensure_utc(lc.created_at)
            lst = assigns_by_claim.get(lc.id, [])
            if lc_start is not None and lst:
                stage_durations["initial_assignment"].append(
                    max(0, int(((_ensure_utc(lst[0].assigned_at) or lc_start) - lc_start).total_seconds()))
                )
            elif lc.claim_status not in TERMINAL_HL_STATUSES:
                stage_backlogs["initial_assignment"] += 1

        # 2. Staff Acknowledgement
        for a in assignments:
            if insurance_type != "all" and a.insurance_type != insurance_type:
                continue
            if a.assigned_at and a.accepted_at:
                stage_durations["staff_acknowledgement"].append(
                    max(
                        0,
                        int(
                            (
                                (_ensure_utc(a.accepted_at) or now)
                                - (_ensure_utc(a.assigned_at) or now)
                            ).total_seconds()
                        ),
                    )
                )
            elif a.is_current and a.accepted_at is None and a.assignment_status not in {"completed", "cancelled"}:
                stage_backlogs["staff_acknowledgement"] += 1

        # 3. Document Verification
        for d in docs:
            doc_start = _ensure_utc(d.uploaded_at) or _ensure_utc(d.created_at)
            if d.verification_status in {"verified", "rejected"} and doc_start is not None and d.updated_at:
                stage_durations["document_verification"].append(
                    max(0, int(((_ensure_utc(d.updated_at) or doc_start) - doc_start).total_seconds()))
                )
            elif d.verification_status == "pending":
                stage_backlogs["document_verification"] += 1

        # 4. OCR Processing
        for job in ocr_jobs:
            ocr_start = _ensure_utc(job.started_at) or _ensure_utc(job.queued_at)
            if job.completed_at and ocr_start is not None:
                stage_durations["ocr_processing"].append(
                    max(0, int(((_ensure_utc(job.completed_at) or ocr_start) - ocr_start).total_seconds()))
                )
            elif job.processing_status in {"queued", "processing"}:
                stage_backlogs["ocr_processing"] += 1

        # 5. AI Assessment (Motor)
        if "motor" in types:
            pred_by_claim = {p.claim_id: p for p in predictions}
            for mj in ml_jobs:
                pred = pred_by_claim.get(mj.claim_id)
                if pred is not None:
                    ml_start = _ensure_utc(mj.started_at) or _ensure_utc(mj.requested_at) or _ensure_utc(mj.created_at) or now
                    ml_end = _ensure_utc(mj.completed_at) or _ensure_utc(pred.created_at) or now
                    stage_durations["ai_assessment"].append(
                        max(0, int((ml_end - ml_start).total_seconds()))
                    )
                elif mj.job_status in {"PENDING", "PROCESSING"}:
                    stage_backlogs["ai_assessment"] += 1

        # 6. Claims Officer Assessment (Motor)
        if "motor" in types:
            for assess in assessments:
                if assess.submitted_at:
                    assigns = assigns_by_claim.get(assess.claim_id, [])
                    assess_start = (
                        _ensure_utc(assigns[0].accepted_at)
                        if assigns and assigns[0].accepted_at
                        else _ensure_utc(assess.created_at)
                    )
                    if assess_start is not None:
                        stage_durations["claims_officer_assessment"].append(
                            max(
                                0,
                                int(((_ensure_utc(assess.submitted_at) or assess_start) - assess_start).total_seconds()),
                            )
                        )
                else:
                    stage_backlogs["claims_officer_assessment"] += 1

        # 7. Fraud Investigation
        for fc in fraud_cases:
            if insurance_type != "all" and fc.insurance_type != insurance_type:
                continue
            if fc.status in {"closed", "no_concern_identified"}:
                stage_durations["fraud_investigation"].append(
                    max(
                        0,
                        int(
                            (
                                (_ensure_utc(fc.updated_at) or now)
                                - (_ensure_utc(fc.created_at) or now)
                            ).total_seconds()
                        ),
                    )
                )
            else:
                stage_backlogs["fraud_investigation"] += 1

        # 8. Decision Review (Motor)
        if "motor" in types:
            for dec in decisions:
                if dec.submitted_at:
                    assess_rec = assessment_by_claim.get(dec.claim_id)
                    dec_start = (
                        _ensure_utc(assess_rec.submitted_at)
                        if assess_rec is not None and assess_rec.submitted_at
                        else _ensure_utc(dec.created_at)
                    )
                    if dec_start is not None:
                        stage_durations["decision_review"].append(
                            max(
                                0,
                                int(((_ensure_utc(dec.submitted_at) or dec_start) - dec_start).total_seconds()),
                            )
                        )
                else:
                    stage_backlogs["decision_review"] += 1

        # 9. Settlement Processing (Motor)
        if "motor" in types:
            for sett in settlements:
                if sett.settlement_status == "settled" and sett.paid_at:
                    stage_durations["settlement_processing"].append(
                        max(
                            0,
                            int(
                                (
                                    (_ensure_utc(sett.paid_at) or now)
                                    - (_ensure_utc(sett.created_at) or now)
                                ).total_seconds()
                            ),
                        )
                    )
                elif sett.settlement_status in {"settlement_pending", "settlement_initiated"}:
                    stage_backlogs["settlement_processing"] += 1

        # 10. Exception Resolution
        for exc in exceptions:
            if insurance_type != "all" and exc.insurance_type != insurance_type:
                continue
            if exc.resolved_at:
                stage_durations["exception_resolution"].append(
                    max(
                        0,
                        int(
                            (
                                (_ensure_utc(exc.resolved_at) or now)
                                - (_ensure_utc(exc.detected_at) or now)
                            ).total_seconds()
                        ),
                    )
                )
            elif exc.exception_status not in {"CLOSED", "closed"}:
                stage_backlogs["exception_resolution"] += 1

        stage_items: list[StagePerformanceItem] = []
        for stage_key, label in STAGE_LABELS.items():
            if stage_key == "overall_claim_processing":
                continue
            relevant_meas = [
                m
                for m in measurements
                if m.sla_category == stage_key and (insurance_type == "all" or m.insurance_type == insurance_type)
            ]
            eval_cnt = len(relevant_meas)
            breach_cnt = sum(1 for m in relevant_meas if m.is_breached)
            comp_cnt = eval_cnt - breach_cnt
            comp_pct = round((comp_cnt / eval_cnt) * 100.0, 2) if eval_cnt > 0 else None
            durations = stage_durations.get(stage_key, [])
            note = None
            if not durations:
                note = "No completed stage timestamps recorded for selected scope"
            stage_items.append(
                StagePerformanceItem(
                    stage_key=stage_key,
                    stage_label=label,
                    insurance_type=insurance_type,
                    stats=_compute_duration_stats(durations, availability_note=note),
                    backlog_count=stage_backlogs.get(stage_key, 0),
                    sla_evaluated_count=eval_cnt,
                    sla_compliant_count=comp_cnt,
                    sla_breached_count=breach_cnt,
                    sla_no_policy_count=0 if eval_cnt > 0 else stage_backlogs.get(stage_key, 0),
                    sla_compliance_pct=comp_pct,
                )
            )

        return module_summaries, stage_items

    async def get_performance_overview(
        self, insurance_type: str = "all"
    ) -> PerformanceOverviewResponse:
        now = _utc_now()
        modules, _ = await self._collect_stage_and_overall_metrics(insurance_type)
        measurements = (await self.db.execute(select(SLAMeasurement))).scalars().all()
        if insurance_type != "all":
            measurements = [m for m in measurements if m.insurance_type == insurance_type]

        active_bottlenecks = (
            await self.db.execute(
                select(OperationalBottleneck).where(OperationalBottleneck.status == "ACTIVE")
            )
        ).scalars().all()

        total_claims = sum(m.total_claims for m in modules)
        completed_claims = sum(m.completed_claims for m in modules)
        pending_claims = sum(m.pending_claims for m in modules)

        eval_cnt = len(measurements)
        breached_cnt = sum(1 for m in measurements if m.is_breached)
        compliant_cnt = eval_cnt - breached_cnt
        paused_cnt = sum(1 for m in measurements if m.clock_status == "PAUSED")
        at_risk_cnt = sum(
            1
            for m in measurements
            if not m.is_breached
            and m.clock_status in {"RUNNING", "REOPENED"}
            and m.elapsed_seconds >= m.warning_threshold_minutes_snapshot * 60
        )
        no_policy_cnt = sum(m.sla_no_policy_count for m in modules)
        compliance_pct = round((compliant_cnt / eval_cnt) * 100.0, 2) if eval_cnt > 0 else None

        # Combine module-level averages/percentiles cleanly from raw measurements?
        # Recompute exact overall stats from modules by collecting durations when available.
        avg_pool = [
            int(m.overall_processing_stats.median_seconds)
            for m in modules
            if m.overall_processing_stats.median_seconds is not None
        ]
        # Better: compute exact combined stats from raw claim timestamps for accuracy
        overall_durations, pending_ages = await self._get_raw_overall_durations(insurance_type)

        return PerformanceOverviewResponse(
            generated_at=now,
            insurance_type_filter=insurance_type,
            total_claims=total_claims,
            completed_claims=completed_claims,
            pending_claims=pending_claims,
            overall_processing_stats=_compute_duration_stats(
                overall_durations,
                availability_note=None if overall_durations else (
                    f"Median across {len(avg_pool)} modules unavailable" if not avg_pool else None
                ),
            ),
            pending_age_stats=_compute_duration_stats(pending_ages),
            sla_evaluated_count=eval_cnt,
            sla_compliant_count=compliant_cnt,
            sla_breached_count=breached_cnt,
            sla_at_risk_count=at_risk_cnt,
            sla_paused_count=paused_cnt,
            sla_no_policy_count=no_policy_cnt,
            sla_compliance_pct=compliance_pct,
            active_bottlenecks_count=len(active_bottlenecks),
            modules=modules,
        )

    async def _get_raw_overall_durations(
        self, insurance_type: str = "all"
    ) -> tuple[list[int], list[int]]:
        now = _utc_now()
        types = ["motor", "health", "life"] if insurance_type == "all" else [insurance_type]
        completed_durations: list[int] = []
        pending_ages: list[int] = []

        if "motor" in types:
            motor_claims = (await self.db.execute(select(Claim))).scalars().all()
            settlements = {
                s.claim_id: s for s in (await self.db.execute(select(ClaimSettlement))).scalars().all()
            }
            decisions = {
                d.claim_id: d
                for d in (await self.db.execute(select(MotorClaimDecisionRecord))).scalars().all()
            }
            for mc in motor_claims:
                start = _ensure_utc(mc.submitted_at) or _ensure_utc(mc.created_at) or now
                sett = settlements.get(mc.id)
                dec = decisions.get(mc.id)
                if sett and sett.settlement_status == "settled" and sett.paid_at:
                    completed_durations.append(
                        max(0, int(((_ensure_utc(sett.paid_at) or now) - start).total_seconds()))
                    )
                elif mc.internal_status in TERMINAL_MOTOR_STATUSES:
                    end_dt = (
                        (_ensure_utc(dec.submitted_at) or now)
                        if dec and dec.submitted_at
                        else (_ensure_utc(mc.updated_at) or now)
                    )
                    completed_durations.append(max(0, int((end_dt - start).total_seconds())))
                else:
                    pending_ages.append(max(0, int((now - start).total_seconds())))

        if "health" in types:
            for hc in (await self.db.execute(select(HealthInsuranceClaim))).scalars().all():
                start = _ensure_utc(hc.created_at) or now
                if hc.claim_status in TERMINAL_HL_STATUSES:
                    completed_durations.append(
                        max(0, int(((_ensure_utc(hc.updated_at) or now) - start).total_seconds()))
                    )
                else:
                    pending_ages.append(max(0, int((now - start).total_seconds())))

        if "life" in types:
            for lc in (await self.db.execute(select(LifeInsuranceClaim))).scalars().all():
                start = _ensure_utc(lc.created_at) or now
                if lc.claim_status in TERMINAL_HL_STATUSES:
                    completed_durations.append(
                        max(0, int(((_ensure_utc(lc.updated_at) or now) - start).total_seconds()))
                    )
                else:
                    pending_ages.append(max(0, int((now - start).total_seconds())))

        return completed_durations, pending_ages

    async def get_sla_summary(
        self,
        *,
        insurance_type: str = "all",
        clock_status: str | None = None,
        limit: int = 100,
    ) -> SLASummaryResponse:
        now = _utc_now()
        stmt = select(SLAMeasurement).order_by(SLAMeasurement.is_breached.desc(), SLAMeasurement.elapsed_seconds.desc())
        if insurance_type != "all":
            stmt = stmt.where(SLAMeasurement.insurance_type == insurance_type)
        if clock_status:
            stmt = stmt.where(SLAMeasurement.clock_status == clock_status)
        rows = (await self.db.execute(stmt)).scalars().all()

        eval_cnt = len(rows)
        breached_cnt = sum(1 for m in rows if m.is_breached)
        compliant_cnt = eval_cnt - breached_cnt
        paused_cnt = sum(1 for m in rows if m.clock_status == "PAUSED")
        running_cnt = sum(1 for m in rows if m.clock_status in {"RUNNING", "REOPENED"})
        at_risk_cnt = sum(
            1
            for m in rows
            if not m.is_breached
            and m.clock_status in {"RUNNING", "REOPENED"}
            and m.elapsed_seconds >= m.warning_threshold_minutes_snapshot * 60
        )
        comp_pct = round((compliant_cnt / eval_cnt) * 100.0, 2) if eval_cnt > 0 else None

        return SLASummaryResponse(
            generated_at=now,
            total_measurements=eval_cnt,
            evaluated_for_compliance=eval_cnt,
            compliant_count=compliant_cnt,
            breached_count=breached_cnt,
            at_risk_count=at_risk_cnt,
            paused_count=paused_cnt,
            running_count=running_cnt,
            compliance_pct=comp_pct,
            denominator_note=(
                "Compliance % excludes claims/tasks without an active SLA policy."
                if eval_cnt > 0
                else "No SLA measurements evaluated yet; compliance % is unavailable."
            ),
            measurements=[_measurement_to_item(m) for m in rows[:limit]],
        )

    async def get_processing_times(self, insurance_type: str = "all") -> ProcessingTimesResponse:
        now = _utc_now()
        modules, _ = await self._collect_stage_and_overall_metrics(insurance_type)
        overall_durations, pending_ages = await self._get_raw_overall_durations(insurance_type)
        return ProcessingTimesResponse(
            generated_at=now,
            insurance_type_filter=insurance_type,
            overall=_compute_duration_stats(overall_durations),
            pending_age=_compute_duration_stats(pending_ages),
            by_module=modules,
        )

    async def get_stage_metrics(self, insurance_type: str = "all") -> list[StagePerformanceItem]:
        _, stages = await self._collect_stage_and_overall_metrics(insurance_type)
        return stages

    # ------------------------------------------------------------------
    # Department & Staff Workload Analytics
    # ------------------------------------------------------------------

    async def get_department_performance(self) -> list[DepartmentPerformanceItem]:
        now = _utc_now()
        depts = (await self.db.execute(select(Department).order_by(Department.name))).scalars().all()
        staff_profiles = (await self.db.execute(select(StaffProfile))).scalars().all()
        assignments = (await self.db.execute(select(StaffAssignment))).scalars().all()
        measurements = (await self.db.execute(select(SLAMeasurement))).scalars().all()

        staff_dept: dict[UUID, UUID | None] = {sp.id: sp.department_id for sp in staff_profiles}
        dept_staff_count: dict[UUID, int] = defaultdict(int)
        for sp in staff_profiles:
            if sp.department_id and sp.account_status == "active":
                dept_staff_count[sp.department_id] += 1

        dept_active: dict[UUID, int] = defaultdict(int)
        dept_completed: dict[UUID, int] = defaultdict(int)
        dept_durations: dict[UUID, list[int]] = defaultdict(list)

        for a in assignments:
            did = staff_dept.get(a.staff_user_id) if a.staff_user_id is not None else None
            if did is None:
                continue
            if a.completed_at is not None or a.assignment_status == "completed":
                dept_completed[did] += 1
                start = _ensure_utc(a.assigned_at)
                end = _ensure_utc(a.completed_at)
                if start and end:
                    dept_durations[did].append(max(0, int((end - start).total_seconds())))
            elif a.is_current and a.assignment_status not in {"cancelled", "reassigned"}:
                dept_active[did] += 1

        dept_meas: dict[UUID, list[SLAMeasurement]] = defaultdict(list)
        for m in measurements:
            if m.department_id:
                dept_meas[m.department_id].append(m)

        items: list[DepartmentPerformanceItem] = []
        for dept in depts:
            m_list = dept_meas.get(dept.id, [])
            eval_cnt = len(m_list)
            breached_cnt = sum(1 for m in m_list if m.is_breached)
            comp_pct = round(((eval_cnt - breached_cnt) / eval_cnt) * 100.0, 2) if eval_cnt > 0 else None
            durations = dept_durations.get(dept.id, [])
            items.append(
                DepartmentPerformanceItem(
                    department_id=dept.id,
                    department_name=dept.name,
                    staff_count=dept_staff_count.get(dept.id, 0),
                    active_assignments=dept_active.get(dept.id, 0),
                    completed_assignments=dept_completed.get(dept.id, 0),
                    turnaround_stats=_compute_duration_stats(
                        durations,
                        availability_note=None if durations else f"Snapshot at {now.strftime('%H:%M UTC')}: no completed assignments",
                    ),
                    sla_evaluated_count=eval_cnt,
                    sla_breached_count=breached_cnt,
                    sla_compliance_pct=comp_pct,
                )
            )
        return items

    async def get_staff_workload_analytics(self) -> list[StaffWorkloadAnalyticsItem]:
        now = _utc_now()
        staff_profiles = (
            await self.db.execute(select(StaffProfile).order_by(StaffProfile.full_name))
        ).scalars().all()
        depts = {d.id: d.name for d in (await self.db.execute(select(Department))).scalars().all()}
        roles = {r.user_id: r.role for r in (await self.db.execute(select(UserRole))).scalars().all()}
        avails = {
            av.staff_user_id: av
            for av in (await self.db.execute(select(StaffAvailability))).scalars().all()
        }
        assignments = (await self.db.execute(select(StaffAssignment))).scalars().all()
        measurements = (await self.db.execute(select(SLAMeasurement))).scalars().all()

        active_by_staff: dict[UUID, int] = defaultdict(int)
        completed_by_staff: dict[UUID, int] = defaultdict(int)
        ack_by_staff: dict[UUID, list[int]] = defaultdict(list)
        turn_by_staff: dict[UUID, list[int]] = defaultdict(list)
        breached_by_staff: dict[UUID, int] = defaultdict(int)

        for a in assignments:
            sid = a.staff_user_id
            if sid is None:
                continue
            if a.completed_at is not None or a.assignment_status == "completed":
                completed_by_staff[sid] += 1
                if a.assigned_at and a.completed_at:
                    turn_by_staff[sid].append(
                        max(
                            0,
                            int(
                                (
                                    (_ensure_utc(a.completed_at) or now)
                                    - (_ensure_utc(a.assigned_at) or now)
                                ).total_seconds()
                            ),
                        )
                    )
            elif a.is_current and a.assignment_status not in {"cancelled", "reassigned"}:
                active_by_staff[sid] += 1
            if a.assigned_at and a.accepted_at:
                ack_by_staff[sid].append(
                    max(
                        0,
                        int(
                            (
                                (_ensure_utc(a.accepted_at) or now)
                                - (_ensure_utc(a.assigned_at) or now)
                            ).total_seconds()
                        ),
                    )
                )

        for m in measurements:
            if m.assigned_staff_id and m.is_breached:
                breached_by_staff[m.assigned_staff_id] += 1

        results: list[StaffWorkloadAnalyticsItem] = []
        for sp in staff_profiles:
            av = avails.get(sp.id)
            max_cap = av.maximum_active_assignments if av else 10
            active_cnt = active_by_staff.get(sp.id, 0)
            util = round((active_cnt / max_cap) * 100.0, 2) if max_cap > 0 else None
            acks = ack_by_staff.get(sp.id, [])
            turns = turn_by_staff.get(sp.id, [])
            results.append(
                StaffWorkloadAnalyticsItem(
                    staff_user_id=sp.id,
                    full_name=sp.full_name,
                    role=roles.get(sp.id, "staff"),
                    department_name=depts.get(sp.department_id) if sp.department_id else None,
                    availability_status=av.availability_status if av else "available",
                    active_assignments=active_cnt,
                    maximum_active_assignments=max_cap,
                    utilization_pct=util,
                    completed_assignments=completed_by_staff.get(sp.id, 0),
                    avg_acknowledgement_seconds=round(sum(acks) / len(acks), 2) if acks else None,
                    avg_turnaround_seconds=round(sum(turns) / len(turns), 2) if turns else None,
                    breached_sla_count=breached_by_staff.get(sp.id, 0),
                )
            )
        return results

    # ------------------------------------------------------------------
    # Operational Bottleneck Detection
    # ------------------------------------------------------------------

    async def detect_and_list_bottlenecks(
        self,
        *,
        run_detection: bool = False,
        config: BottleneckDetectionRequest | None = None,
    ) -> list[OperationalBottleneckItem]:
        now = _utc_now()
        depts = {d.id: d.name for d in (await self.db.execute(select(Department))).scalars().all()}

        if run_detection:
            cfg = config or BottleneckDetectionRequest()
            measurements = (await self.db.execute(select(SLAMeasurement))).scalars().all()
            grouped: dict[tuple[str, str, UUID | None], list[SLAMeasurement]] = defaultdict(list)
            for m in measurements:
                grouped[(m.sla_category, m.insurance_type, m.department_id)].append(m)

            existing = {
                b.idempotency_key: b
                for b in (await self.db.execute(select(OperationalBottleneck))).scalars().all()
            }
            for (stage, ins_type, dept_id), items in grouped.items():
                sample_count = len(items)
                if sample_count < cfg.min_sample_size:
                    continue
                waits = sorted(max(0, int(m.elapsed_seconds)) for m in items)
                median_wait = int(_percentile(waits, 50.0))
                p90_wait = int(_percentile(waits, 90.0))
                breached_cnt = sum(1 for m in items if m.is_breached)
                breach_rate = round((breached_cnt / sample_count) * 100.0, 2)
                open_backlog = sum(1 for m in items if m.clock_status in OPEN_CLOCK_STATUSES)

                triggered = (
                    breach_rate >= cfg.breach_rate_threshold_pct
                    or p90_wait >= cfg.p90_wait_threshold_seconds
                    or open_backlog >= cfg.min_sample_size * 2
                )
                idem_key = f"bottleneck:{stage}:{ins_type}:{dept_id or 'all'}"
                rec = existing.get(idem_key)
                if triggered:
                    recommendation = (
                        f"Stage '{STAGE_LABELS.get(stage, stage)}' ({ins_type}) has {sample_count} samples, "
                        f"{breach_rate}% breach rate, and P90 wait {round(p90_wait / 60.0, 1)}m. "
                        "Consider rebalancing workload or reviewing staffing capacity."
                    )
                    if rec is None:
                        ref = f"BNK-{stage[:4].upper()}-{ins_type[:2].upper()}-{len(existing) + 1:03d}"
                        rec = OperationalBottleneck(
                            bottleneck_reference=ref,
                            idempotency_key=idem_key,
                            workflow_stage=stage,
                            department_id=dept_id,
                            insurance_type=ins_type,
                            affected_count=sample_count,
                            median_wait_seconds=median_wait,
                            p90_wait_seconds=p90_wait,
                            breach_rate_pct=breach_rate,
                            rule_version="bottleneck-v1",
                            recommendation=recommendation,
                            status="ACTIVE",
                            detected_at=now,
                        )
                        self.db.add(rec)
                        existing[idem_key] = rec
                    else:
                        rec.affected_count = sample_count
                        rec.median_wait_seconds = median_wait
                        rec.p90_wait_seconds = p90_wait
                        rec.breach_rate_pct = breach_rate
                        rec.recommendation = recommendation
                        rec.status = "ACTIVE"
                        rec.resolved_at = None
                elif rec is not None and rec.status == "ACTIVE":
                    rec.status = "RESOLVED"
                    rec.resolved_at = now
            await self.db.commit()

        rows = (
            await self.db.execute(
                select(OperationalBottleneck).order_by(
                    OperationalBottleneck.status.asc(),
                    OperationalBottleneck.breach_rate_pct.desc(),
                    OperationalBottleneck.p90_wait_seconds.desc(),
                )
            )
        ).scalars().all()
        return [
            OperationalBottleneckItem(
                id=b.id,
                bottleneck_reference=b.bottleneck_reference,
                workflow_stage=b.workflow_stage,
                department_id=b.department_id,
                department_name=depts.get(b.department_id) if b.department_id else None,
                insurance_type=b.insurance_type,
                affected_count=b.affected_count,
                median_wait_seconds=b.median_wait_seconds,
                p90_wait_seconds=b.p90_wait_seconds,
                breach_rate_pct=b.breach_rate_pct,
                rule_version=b.rule_version,
                recommendation=b.recommendation,
                status=b.status,
                detected_at=_ensure_utc(b.detected_at) or now,
                resolved_at=_ensure_utc(b.resolved_at),
            )
            for b in rows
        ]
