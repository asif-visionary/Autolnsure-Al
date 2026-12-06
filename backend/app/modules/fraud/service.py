"""Service layer for Fraud Analyst Investigation Creation, Assignment, Notes, Evidence, Status & Oversight."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any
from uuid import UUID, uuid4

from fastapi import status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import AppError
from app.modules.dashboard.models import Claim, Policy, Vehicle
from app.modules.documents.models import Document, DocumentExtractedField, DocumentOCRResult
from app.modules.fraud.assistant import generate_investigation_draft_assistance
from app.modules.fraud.models import (
    FraudInvestigationEvent,
    FraudInvestigationEvidence,
    FraudInvestigationNote,
    FraudInvestigationOutcome,
    MotorFraudInvestigation,
)
from app.modules.fraud.schemas import (
    AdminFraudAssignRequest,
    FraudAssistantDraftResponse,
    FraudCompleteRequest,
    FraudDraftUpdateRequest,
    FraudEscalateRequest,
    FraudEventResponse,
    FraudEvidenceCreateRequest,
    FraudEvidenceResponse,
    FraudInvestigationDashboardResponse,
    FraudInvestigationDetailResponse,
    FraudInvestigationMetrics,
    FraudInvestigationSummaryItem,
    FraudNoteCreateRequest,
    FraudNoteResponse,
    FraudOutcomeResponse,
    FraudStatusUpdateRequest,
)
from app.modules.identity.models import UserRole
from app.modules.motor.ml.models import (
    MotorClaimPrediction,
    MotorFraudAssessment,
    MotorReserveEstimate,
)
from app.modules.staff.models import (
    StaffAuditLog,
    StaffAvailability,
    StaffNotification,
    StaffProfile,
)
from app.modules.staff.rbac import StaffPrincipal

SUPERVISOR_ROLES = frozenset({"operations_supervisor", "admin", "super_admin"})

ALLOWED_STATUS_TRANSITIONS: dict[str, frozenset[str]] = {
    "NEW": frozenset({"ASSIGNED", "UNDER_INVESTIGATION", "ESCALATED"}),
    "ASSIGNED": frozenset({"UNDER_INVESTIGATION", "ADDITIONAL_EVIDENCE_REQUIRED", "ESCALATED"}),
    "UNDER_INVESTIGATION": frozenset(
        {"ADDITIONAL_EVIDENCE_REQUIRED", "ESCALATED", "AWAITING_SUPERVISOR_REVIEW", "COMPLETED"}
    ),
    "ADDITIONAL_EVIDENCE_REQUIRED": frozenset({"UNDER_INVESTIGATION", "ESCALATED", "COMPLETED"}),
    "ESCALATED": frozenset({"AWAITING_SUPERVISOR_REVIEW", "UNDER_INVESTIGATION"}),
    "AWAITING_SUPERVISOR_REVIEW": frozenset({"UNDER_INVESTIGATION", "COMPLETED", "CLOSED"}),
    "COMPLETED": frozenset({"CLOSED"}),
    "CLOSED": frozenset(),
}

SUPERVISOR_ONLY_TRANSITIONS = frozenset({"AWAITING_SUPERVISOR_REVIEW", "CLOSED"})


class FraudInvestigationService:
    def __init__(self, db: AsyncSession) -> None:
        self.db = db

    def _is_supervisor(self, staff: StaffPrincipal) -> bool:
        return staff.role in SUPERVISOR_ROLES

    async def _find_eligible_fraud_analyst(self) -> StaffProfile | None:
        """Select least-loaded active, available Fraud Analyst within workload limits."""
        analysts = (
            await self.db.scalars(
                select(StaffProfile)
                .join(UserRole, UserRole.user_id == StaffProfile.id)
                .where(
                    UserRole.role == "fraud_investigator",
                    StaffProfile.employment_status == "active",
                    StaffProfile.account_status == "active",
                )
            )
        ).all()
        if not analysts:
            return None

        best: tuple[int, StaffProfile] | None = None
        for analyst in analysts:
            avail = await self.db.scalar(
                select(StaffAvailability).where(StaffAvailability.staff_user_id == analyst.id)
            )
            if avail is not None and (not avail.is_available or avail.availability_status != "available"):
                continue
            max_load = avail.maximum_active_assignments if avail else 10
            active_count = int(
                await self.db.scalar(
                    select(func.count())
                    .select_from(MotorFraudInvestigation)
                    .where(
                        MotorFraudInvestigation.assigned_analyst_id == analyst.id,
                        MotorFraudInvestigation.investigation_status.notin_(("COMPLETED", "CLOSED")),
                    )
                )
                or 0
            )
            if active_count >= max_load:
                continue
            if best is None or active_count < best[0]:
                best = (active_count, analyst)

        return best[1] if best else None

    async def _notify_supervisors(self, *, title: str, message: str, entity_id: UUID) -> None:
        sups = (
            await self.db.scalars(
                select(StaffProfile)
                .join(UserRole, UserRole.user_id == StaffProfile.id)
                .where(
                    UserRole.role.in_(("operations_supervisor", "admin")),
                    StaffProfile.employment_status == "active",
                    StaffProfile.account_status == "active",
                )
            )
        ).all()
        for sup in sups:
            self.db.add(
                StaffNotification(
                    staff_id=sup.id,
                    title=title,
                    body=message,
                    category="fraud",
                    severity="warning",
                    related_entity_type="fraud_investigation",
                    related_entity_id=entity_id,
                )
            )

    async def create_investigation_if_triggered(
        self,
        *,
        claim_id: UUID,
        fraud_assessment_id: UUID | None,
        trigger_type: str,
        risk_category: str,
        actor_user_id: UUID,
    ) -> MotorFraudInvestigation:
        """Create an investigation case if no open investigation exists for this claim, and assign an eligible analyst."""
        existing = await self.db.scalar(
            select(MotorFraudInvestigation)
            .where(
                MotorFraudInvestigation.claim_id == claim_id,
                MotorFraudInvestigation.investigation_status.notin_(("COMPLETED", "CLOSED")),
            )
            .order_by(MotorFraudInvestigation.created_at.desc())
        )
        if existing is not None:
            # Associate newer assessment without overwriting previous investigation history
            if fraud_assessment_id is not None and existing.fraud_assessment_id != fraud_assessment_id:
                existing.fraud_assessment_id = fraud_assessment_id
                self.db.add(
                    FraudInvestigationEvent(
                        investigation_id=existing.id,
                        actor_user_id=actor_user_id,
                        event_type="assessment_linked",
                        previous_status=existing.investigation_status,
                        new_status=existing.investigation_status,
                        reason=f"Linked new fraud assessment ({trigger_type})",
                        metadata_json={"fraud_assessment_id": str(fraud_assessment_id)},
                    )
                )
                await self.db.commit()
                await self.db.refresh(existing)
            return existing

        analyst = await self._find_eligible_fraud_analyst()
        priority = "critical" if risk_category == "CRITICAL" else ("high" if risk_category == "HIGH" else "medium")
        inv_status = "ASSIGNED" if analyst is not None else "NEW"
        asg_status = "ASSIGNED" if analyst is not None else "UNASSIGNED"

        inv = MotorFraudInvestigation(
            investigation_reference=f"FRD-INV-{uuid4().hex[:8].upper()}",
            claim_id=claim_id,
            fraud_assessment_id=fraud_assessment_id,
            assigned_analyst_id=analyst.id if analyst else None,
            investigation_priority=priority,
            investigation_status=inv_status,
            assignment_status=asg_status,
            trigger_type=trigger_type,
        )
        self.db.add(inv)
        await self.db.flush()

        self.db.add(
            FraudInvestigationEvent(
                investigation_id=inv.id,
                actor_user_id=actor_user_id,
                event_type="investigation_created",
                previous_status=None,
                new_status=inv_status,
                reason=f"Triggered by {trigger_type} (risk_category={risk_category})",
                metadata_json={
                    "assigned_analyst_id": str(analyst.id) if analyst else None,
                    "assignment_status": asg_status,
                },
            )
        )

        if analyst is not None:
            self.db.add(
                StaffNotification(
                    staff_id=analyst.id,
                    title="New Fraud Investigation Assigned",
                    body=f"Investigation {inv.investigation_reference} has been assigned for review.",
                    category="fraud",
                    severity="warning",
                    related_entity_type="fraud_investigation",
                    related_entity_id=inv.id,
                )
            )
        else:
            await self._notify_supervisors(
                title="Unassigned Fraud Investigation",
                message=f"No eligible Fraud Analyst available for {inv.investigation_reference}. Manual assignment required.",
                entity_id=inv.id,
            )

        self.db.add(
            StaffAuditLog(
                actor_id=actor_user_id,
                actor_role="system",
                action="fraud_investigation.created",
                resource_type="fraud_investigation",
                resource_id=str(inv.id),
                details_json={"trigger_type": trigger_type, "assignment_status": asg_status},
            )
        )
        await self.db.commit()
        await self.db.refresh(inv)
        return inv

    async def _require_investigation_access(
        self, staff: StaffPrincipal, investigation_id: UUID
    ) -> MotorFraudInvestigation:
        inv = await self.db.scalar(
            select(MotorFraudInvestigation).where(MotorFraudInvestigation.id == investigation_id)
        )
        if inv is None:
            raise AppError("INVESTIGATION_NOT_FOUND", "Fraud investigation not found.", status.HTTP_404_NOT_FOUND)
        if self._is_supervisor(staff):
            return inv
        if inv.assigned_analyst_id != staff.user_id:
            raise AppError(
                "FORBIDDEN_INVESTIGATION_ACCESS",
                "You are only authorised to access investigations assigned to you.",
                status.HTTP_403_FORBIDDEN,
            )
        return inv

    async def _to_summary_items(
        self, rows: list[MotorFraudInvestigation]
    ) -> list[FraudInvestigationSummaryItem]:
        if not rows:
            return []
        claim_ids = list({r.claim_id for r in rows})
        claims = (await self.db.scalars(select(Claim).where(Claim.id.in_(claim_ids)))).all()
        claim_map = {c.id: c for c in claims}

        fa_ids = [r.fraud_assessment_id for r in rows if r.fraud_assessment_id is not None]
        fa_map: dict[UUID, MotorFraudAssessment] = {}
        if fa_ids:
            fas = (await self.db.scalars(select(MotorFraudAssessment).where(MotorFraudAssessment.id.in_(fa_ids)))).all()
            fa_map = {f.id: f for f in fas}

        analyst_ids = [r.assigned_analyst_id for r in rows if r.assigned_analyst_id is not None]
        analyst_map: dict[UUID, StaffProfile] = {}
        if analyst_ids:
            profs = (await self.db.scalars(select(StaffProfile).where(StaffProfile.id.in_(analyst_ids)))).all()
            analyst_map = {p.id: p for p in profs}

        items: list[FraudInvestigationSummaryItem] = []
        for r in rows:
            clm = claim_map.get(r.claim_id)
            fa = fa_map.get(r.fraud_assessment_id) if r.fraud_assessment_id else None
            an = analyst_map.get(r.assigned_analyst_id) if r.assigned_analyst_id else None
            items.append(
                FraudInvestigationSummaryItem(
                    id=r.id,
                    investigation_reference=r.investigation_reference,
                    claim_id=r.claim_id,
                    claim_reference=clm.claim_number if clm else str(r.claim_id),
                    fraud_assessment_id=r.fraud_assessment_id,
                    assigned_analyst_id=r.assigned_analyst_id,
                    assigned_analyst_name=an.full_name if an else None,
                    risk_category=fa.risk_category if fa else "HIGH",
                    score_type=fa.score_type if fa else "rule_based_indicator",
                    risk_score=fa.risk_score if fa else None,
                    model_version=fa.model_version if fa else "manual_referral",
                    investigation_priority=r.investigation_priority,
                    investigation_status=r.investigation_status,
                    assignment_status=r.assignment_status,
                    trigger_type=r.trigger_type,
                    created_at=r.created_at,
                    updated_at=r.updated_at,
                    completed_at=r.completed_at,
                )
            )
        return items

    async def get_dashboard(
        self,
        staff: StaffPrincipal,
        *,
        status_filter: str | None = None,
        risk_category: str | None = None,
        priority: str | None = None,
        claim_reference: str | None = None,
        unassigned_only: bool = False,
        admin_all: bool = False,
    ) -> FraudInvestigationDashboardResponse:
        stmt = select(MotorFraudInvestigation).order_by(MotorFraudInvestigation.created_at.desc())
        if not (admin_all and self._is_supervisor(staff)):
            if not self._is_supervisor(staff):
                stmt = stmt.where(MotorFraudInvestigation.assigned_analyst_id == staff.user_id)

        all_rows = list((await self.db.scalars(stmt)).all())
        items = await self._to_summary_items(all_rows)

        metrics = FraudInvestigationMetrics(
            my_active=sum(
                1
                for i in items
                if i.assigned_analyst_id == staff.user_id and i.investigation_status not in ("COMPLETED", "CLOSED")
            ),
            new_count=sum(1 for i in items if i.investigation_status in ("NEW", "ASSIGNED")),
            under_investigation=sum(1 for i in items if i.investigation_status == "UNDER_INVESTIGATION"),
            additional_evidence_required=sum(
                1 for i in items if i.investigation_status == "ADDITIONAL_EVIDENCE_REQUIRED"
            ),
            escalated=sum(
                1 for i in items if i.investigation_status in ("ESCALATED", "AWAITING_SUPERVISOR_REVIEW")
            ),
            completed=sum(1 for i in items if i.investigation_status in ("COMPLETED", "CLOSED")),
            unassigned=sum(1 for i in items if i.assignment_status == "UNASSIGNED"),
        )

        filtered = items
        if unassigned_only:
            filtered = [i for i in filtered if i.assignment_status == "UNASSIGNED"]
        if status_filter:
            filtered = [i for i in filtered if i.investigation_status == status_filter]
        if risk_category:
            filtered = [i for i in filtered if i.risk_category == risk_category]
        if priority:
            filtered = [i for i in filtered if i.investigation_priority == priority]
        if claim_reference:
            q = claim_reference.strip().lower()
            filtered = [i for i in filtered if q in i.claim_reference.lower()]

        return FraudInvestigationDashboardResponse(metrics=metrics, investigations=filtered)

    async def get_detail(
        self, staff: StaffPrincipal, investigation_id: UUID
    ) -> FraudInvestigationDetailResponse:
        inv = await self._require_investigation_access(staff, investigation_id)
        summary = (await self._to_summary_items([inv]))[0]

        claim = await self.db.scalar(select(Claim).where(Claim.id == inv.claim_id))
        vehicle = await self.db.scalar(select(Vehicle).where(Vehicle.id == claim.vehicle_id)) if claim else None
        policy = await self.db.scalar(select(Policy).where(Policy.id == claim.policy_id)) if claim else None

        fa = (
            await self.db.scalar(
                select(MotorFraudAssessment).where(MotorFraudAssessment.id == inv.fraud_assessment_id)
            )
            if inv.fraud_assessment_id
            else await self.db.scalar(
                select(MotorFraudAssessment)
                .where(MotorFraudAssessment.claim_id == inv.claim_id)
                .order_by(MotorFraudAssessment.created_at.desc())
            )
        )
        pred = await self.db.scalar(
            select(MotorClaimPrediction)
            .where(MotorClaimPrediction.claim_id == inv.claim_id)
            .order_by(MotorClaimPrediction.created_at.desc())
        )
        res = await self.db.scalar(
            select(MotorReserveEstimate)
            .where(MotorReserveEstimate.claim_id == inv.claim_id)
            .order_by(MotorReserveEstimate.created_at.desc())
        )

        docs = (
            await self.db.scalars(
                select(Document).where(Document.claim_id == inv.claim_id, Document.deleted_at.is_(None))
            )
        ).all()
        doc_ids = [d.id for d in docs]
        ocr_map: dict[UUID, DocumentOCRResult] = {}
        fields_map: dict[UUID, list[dict[str, Any]]] = {}
        if doc_ids:
            ocrs = (
                await self.db.scalars(
                    select(DocumentOCRResult).where(DocumentOCRResult.document_id.in_(doc_ids))
                )
            ).all()
            ocr_map = {o.document_id: o for o in ocrs}
            fields = (
                await self.db.scalars(
                    select(DocumentExtractedField).where(DocumentExtractedField.document_id.in_(doc_ids))
                )
            ).all()
            for f in fields:
                fields_map.setdefault(f.document_id, []).append(
                    {
                        "field_name": f.field_name,
                        "extracted_value": f.extracted_value,
                        "confidence": float(f.confidence) if f.confidence is not None else 0.0,
                        "validation_status": f.validation_status,
                        "review_status": f.review_status,
                    }
                )

        supporting_docs: list[dict[str, Any]] = []
        for d in docs:
            ocr_row = ocr_map.get(d.id)
            mean_conf = ocr_row.mean_confidence if ocr_row is not None else None
            supporting_docs.append(
                {
                    "id": str(d.id),
                    "document_type": d.document_type,
                    "original_filename": d.original_filename,
                    "verification_status": d.verification_status,
                    "ocr_status": d.processing_status,
                    "ocr_confidence": float(mean_conf) if mean_conf is not None else None,
                    "raw_ocr_text_redacted": ocr_row.extracted_text_redacted if ocr_row is not None else None,
                    "extracted_fields": fields_map.get(d.id, []),
                }
            )

        notes = (
            await self.db.scalars(
                select(FraudInvestigationNote)
                .where(FraudInvestigationNote.investigation_id == inv.id)
                .order_by(FraudInvestigationNote.created_at.desc())
            )
        ).all()
        evidences = (
            await self.db.scalars(
                select(FraudInvestigationEvidence)
                .where(FraudInvestigationEvidence.investigation_id == inv.id)
                .order_by(FraudInvestigationEvidence.created_at.desc())
            )
        ).all()
        events = (
            await self.db.scalars(
                select(FraudInvestigationEvent)
                .where(FraudInvestigationEvent.investigation_id == inv.id)
                .order_by(FraudInvestigationEvent.created_at.desc())
            )
        ).all()
        outcomes = (
            await self.db.scalars(
                select(FraudInvestigationOutcome)
                .where(FraudInvestigationOutcome.investigation_id == inv.id)
                .order_by(FraudInvestigationOutcome.submitted_at.desc())
            )
        ).all()

        claim_info: dict[str, Any] = {
            "claim_reference": claim.claim_number if claim else None,
            "customer_reference": str(claim.customer_id)[:8] + "…" if claim else None,
            "vehicle_registration": vehicle.registration_number if vehicle else None,
            "vehicle_make_model": f"{vehicle.make} {vehicle.model} ({vehicle.manufacturing_year})"
            if vehicle
            else None,
            "policy_reference": f"****{policy.policy_number[-4:]}" if policy and len(policy.policy_number) >= 4 else None,
            "incident_date": claim.accident_at.isoformat() if claim and claim.accident_at else None,
            "incident_location": claim.accident_location_address if claim else None,
            "incident_description": claim.accident_description if claim else None,
            "submitted_at": claim.submitted_at.isoformat() if claim and claim.submitted_at else None,
            "claim_status": claim.internal_status if claim else None,
        }

        ml_fraud = (
            {
                "id": str(fa.id),
                "score_type": fa.score_type,
                "risk_score": fa.risk_score,
                "risk_category": fa.risk_category,
                "model_name": "motor_fraud_anomaly_detector",
                "model_version": fa.model_version,
                "assessment_timestamp": fa.assessment_timestamp.isoformat() if fa.assessment_timestamp else None,
                "indicators": fa.risk_indicators_json,
                "explanation_metadata": fa.explanation_metadata_json,
                "execution_status": fa.execution_status,
            }
            if fa
            else None
        )

        pred_reserve = {
            "predicted_claim_amount_paise": pred.predicted_claim_amount_paise if pred else None,
            "prediction_model_version": pred.model_version if pred else None,
            "prediction_status": pred.execution_status if pred else None,
            "estimated_reserve_paise": res.estimated_reserve_paise if res else None,
            "reserve_methodology_version": res.methodology_version if res else None,
            "reserve_status": res.execution_status if res else None,
            "notice": "Indicative ML predictions and operational reserves only — distinct from approved settlements.",
        }

        claim_ref = claim.claim_number if claim else str(inv.claim_id)
        return FraudInvestigationDetailResponse(
            investigation=summary,
            claim_info=claim_info,
            ml_fraud_assessment=ml_fraud,
            prediction_and_reserve=pred_reserve,
            supporting_documents=supporting_docs,
            evidence=[
                FraudEvidenceResponse(
                    id=e.id,
                    investigation_id=e.investigation_id,
                    claim_id=e.claim_id,
                    document_id=e.document_id,
                    evidence_category=e.evidence_category,
                    description=e.description,
                    source_type=e.source_type,
                    source_reference=e.source_reference,
                    added_by=e.added_by,
                    created_at=e.created_at,
                )
                for e in evidences
            ],
            notes=[self._note_to_dto(n, claim_ref) for n in notes],
            events=[
                FraudEventResponse(
                    id=ev.id,
                    investigation_id=ev.investigation_id,
                    actor_user_id=ev.actor_user_id,
                    event_type=ev.event_type,
                    previous_status=ev.previous_status,
                    new_status=ev.new_status,
                    reason=ev.reason,
                    metadata=ev.metadata_json,
                    created_at=ev.created_at,
                )
                for ev in events
            ],
            outcomes=[
                FraudOutcomeResponse(
                    id=o.id,
                    investigation_id=o.investigation_id,
                    analyst_user_id=o.analyst_user_id,
                    outcome_type=o.outcome_type,
                    outcome_summary=o.outcome_summary,
                    final_note_id=o.final_note_id,
                    submitted_at=o.submitted_at,
                )
                for o in outcomes
            ],
        )

    def _note_to_dto(self, n: FraudInvestigationNote, claim_ref: str) -> FraudNoteResponse:
        return FraudNoteResponse(
            id=n.id,
            investigation_id=n.investigation_id,
            claim_reference=claim_ref,
            author_user_id=n.author_user_id,
            note_category=n.note_category,
            investigation_summary=n.investigation_summary,
            observations=n.observations,
            evidence_reviewed=n.evidence_reviewed,
            identified_inconsistencies=n.identified_inconsistencies,
            potential_risk_indicators=n.potential_risk_indicators,
            supporting_document_refs=list(n.supporting_document_refs_json or []),
            additional_evidence_required=n.additional_evidence_required,
            recommended_next_action=n.recommended_next_action,
            note_status=n.note_status,
            parent_note_id=n.parent_note_id,
            is_ai_assisted_draft=n.is_ai_assisted_draft,
            save_status="persisted",
            created_at=n.created_at,
            updated_at=n.updated_at,
        )

    async def create_note(
        self,
        staff: StaffPrincipal,
        investigation_id: UUID,
        payload: FraudNoteCreateRequest,
    ) -> FraudNoteResponse:
        inv = await self._require_investigation_access(staff, investigation_id)
        claim = await self.db.scalar(select(Claim).where(Claim.id == inv.claim_id))
        claim_ref = claim.claim_number if claim else str(inv.claim_id)

        if payload.supporting_document_refs:
            valid_docs = (
                await self.db.scalars(
                    select(Document.id).where(
                        Document.claim_id == inv.claim_id,
                        Document.id.in_(payload.supporting_document_refs),
                    )
                )
            ).all()
            if len(valid_docs) != len(set(payload.supporting_document_refs)):
                raise AppError(
                    "INVALID_DOCUMENT_REFERENCE",
                    "One or more referenced documents do not belong to this claim.",
                    status.HTTP_400_BAD_REQUEST,
                )

        if payload.parent_note_id is not None:
            parent = await self.db.scalar(
                select(FraudInvestigationNote).where(
                    FraudInvestigationNote.id == payload.parent_note_id,
                    FraudInvestigationNote.investigation_id == inv.id,
                )
            )
            if parent is None:
                raise AppError("PARENT_NOTE_NOT_FOUND", "Parent investigation note not found.", status.HTTP_404_NOT_FOUND)

        note = FraudInvestigationNote(
            investigation_id=inv.id,
            author_user_id=staff.user_id,
            note_category=payload.note_category,
            investigation_summary=payload.investigation_summary.strip(),
            observations=payload.observations.strip(),
            evidence_reviewed=payload.evidence_reviewed.strip(),
            identified_inconsistencies=payload.identified_inconsistencies.strip(),
            potential_risk_indicators=payload.potential_risk_indicators.strip(),
            supporting_document_refs_json=[str(d) for d in payload.supporting_document_refs],
            additional_evidence_required=payload.additional_evidence_required.strip(),
            recommended_next_action=payload.recommended_next_action.strip(),
            note_status=payload.note_status,
            parent_note_id=payload.parent_note_id,
            is_ai_assisted_draft=payload.is_ai_assisted_draft,
        )
        self.db.add(note)
        await self.db.flush()

        self.db.add(
            FraudInvestigationEvent(
                investigation_id=inv.id,
                actor_user_id=staff.user_id,
                event_type=f"note_{payload.note_status}",
                previous_status=inv.investigation_status,
                new_status=inv.investigation_status,
                reason=f"{payload.note_category}: {payload.investigation_summary[:120]}",
                metadata_json={"note_id": str(note.id), "note_status": payload.note_status},
            )
        )
        self.db.add(
            StaffAuditLog(
                actor_id=staff.user_id,
                actor_role=staff.role,
                action=f"fraud_investigation.note_{payload.note_status}",
                resource_type="fraud_investigation_note",
                resource_id=str(note.id),
                details_json={"investigation_id": str(inv.id), "category": payload.note_category},
            )
        )
        await self.db.commit()
        await self.db.refresh(note)
        return self._note_to_dto(note, claim_ref)

    async def update_draft_note(
        self,
        staff: StaffPrincipal,
        draft_id: UUID,
        payload: FraudDraftUpdateRequest,
    ) -> FraudNoteResponse:
        note = await self.db.scalar(
            select(FraudInvestigationNote).where(FraudInvestigationNote.id == draft_id)
        )
        if note is None:
            raise AppError("NOTE_NOT_FOUND", "Investigation note not found.", status.HTTP_404_NOT_FOUND)
        await self._require_investigation_access(staff, note.investigation_id)

        if note.note_status != "draft":
            raise AppError(
                "IMMUTABLE_INVESTIGATION_NOTE",
                "Submitted investigation notes are immutable. Record an addendum instead.",
                status.HTTP_409_CONFLICT,
            )
        if note.author_user_id != staff.user_id:
            raise AppError(
                "FORBIDDEN_DRAFT_EDIT",
                "Only the draft author may edit an unsubmitted draft note.",
                status.HTTP_403_FORBIDDEN,
            )

        if payload.note_category is not None:
            note.note_category = payload.note_category
        note.investigation_summary = payload.investigation_summary.strip()
        note.observations = payload.observations.strip()
        note.evidence_reviewed = payload.evidence_reviewed.strip()
        note.identified_inconsistencies = payload.identified_inconsistencies.strip()
        note.potential_risk_indicators = payload.potential_risk_indicators.strip()
        note.supporting_document_refs_json = [str(d) for d in payload.supporting_document_refs]
        note.additional_evidence_required = payload.additional_evidence_required.strip()
        note.recommended_next_action = payload.recommended_next_action.strip()
        if payload.submit:
            note.note_status = "submitted"

        await self.db.commit()
        await self.db.refresh(note)
        inv = await self.db.scalar(
            select(MotorFraudInvestigation).where(MotorFraudInvestigation.id == note.investigation_id)
        )
        claim = await self.db.scalar(select(Claim).where(Claim.id == inv.claim_id)) if inv else None
        return self._note_to_dto(note, claim.claim_number if claim else str(note.investigation_id))

    async def list_notes(
        self, staff: StaffPrincipal, investigation_id: UUID
    ) -> list[FraudNoteResponse]:
        inv = await self._require_investigation_access(staff, investigation_id)
        claim = await self.db.scalar(select(Claim).where(Claim.id == inv.claim_id))
        claim_ref = claim.claim_number if claim else str(inv.claim_id)
        notes = (
            await self.db.scalars(
                select(FraudInvestigationNote)
                .where(FraudInvestigationNote.investigation_id == inv.id)
                .order_by(FraudInvestigationNote.created_at.desc())
            )
        ).all()
        return [self._note_to_dto(n, claim_ref) for n in notes]

    async def get_note(self, staff: StaffPrincipal, note_id: UUID) -> FraudNoteResponse:
        note = await self.db.scalar(
            select(FraudInvestigationNote).where(FraudInvestigationNote.id == note_id)
        )
        if note is None:
            raise AppError("NOTE_NOT_FOUND", "Investigation note not found.", status.HTTP_404_NOT_FOUND)
        inv = await self._require_investigation_access(staff, note.investigation_id)
        claim = await self.db.scalar(select(Claim).where(Claim.id == inv.claim_id))
        return self._note_to_dto(note, claim.claim_number if claim else str(inv.claim_id))

    async def add_evidence(
        self,
        staff: StaffPrincipal,
        investigation_id: UUID,
        payload: FraudEvidenceCreateRequest,
    ) -> FraudEvidenceResponse:
        inv = await self._require_investigation_access(staff, investigation_id)
        if payload.document_id is not None:
            doc = await self.db.scalar(
                select(Document).where(Document.id == payload.document_id, Document.claim_id == inv.claim_id)
            )
            if doc is None:
                raise AppError(
                    "INVALID_DOCUMENT_REFERENCE",
                    "Referenced document does not belong to this claim.",
                    status.HTTP_400_BAD_REQUEST,
                )

        ev = FraudInvestigationEvidence(
            investigation_id=inv.id,
            claim_id=inv.claim_id,
            document_id=payload.document_id,
            evidence_category=payload.evidence_category,
            description=payload.description.strip(),
            source_type=payload.source_type,
            source_reference=payload.source_reference.strip(),
            added_by=staff.user_id,
        )
        self.db.add(ev)
        self.db.add(
            FraudInvestigationEvent(
                investigation_id=inv.id,
                actor_user_id=staff.user_id,
                event_type="evidence_added",
                previous_status=inv.investigation_status,
                new_status=inv.investigation_status,
                reason=f"Added {payload.evidence_category} ({payload.source_type})",
                metadata_json={"document_id": str(payload.document_id) if payload.document_id else None},
            )
        )
        await self.db.commit()
        await self.db.refresh(ev)
        return FraudEvidenceResponse(
            id=ev.id,
            investigation_id=ev.investigation_id,
            claim_id=ev.claim_id,
            document_id=ev.document_id,
            evidence_category=ev.evidence_category,
            description=ev.description,
            source_type=ev.source_type,
            source_reference=ev.source_reference,
            added_by=ev.added_by,
            created_at=ev.created_at,
        )

    async def update_status(
        self,
        staff: StaffPrincipal,
        investigation_id: UUID,
        payload: FraudStatusUpdateRequest,
    ) -> FraudInvestigationSummaryItem:
        inv = await self._require_investigation_access(staff, investigation_id)
        allowed = ALLOWED_STATUS_TRANSITIONS.get(inv.investigation_status, frozenset())
        if payload.new_status not in allowed:
            raise AppError(
                "INVALID_INVESTIGATION_TRANSITION",
                f"Transition from {inv.investigation_status} to {payload.new_status} is not allowed.",
                status.HTTP_400_BAD_REQUEST,
            )
        if payload.new_status in SUPERVISOR_ONLY_TRANSITIONS and not self._is_supervisor(staff):
            raise AppError(
                "FORBIDDEN_SUPERVISOR_TRANSITION",
                "Only supervisors or administrators may perform this status transition.",
                status.HTTP_403_FORBIDDEN,
            )

        prev = inv.investigation_status
        inv.investigation_status = payload.new_status
        if payload.new_status in ("COMPLETED", "CLOSED"):
            inv.completed_at = datetime.now(UTC)

        self.db.add(
            FraudInvestigationEvent(
                investigation_id=inv.id,
                actor_user_id=staff.user_id,
                event_type="status_changed",
                previous_status=prev,
                new_status=payload.new_status,
                reason=payload.reason.strip(),
                metadata_json={},
            )
        )
        self.db.add(
            StaffAuditLog(
                actor_id=staff.user_id,
                actor_role=staff.role,
                action="fraud_investigation.status_updated",
                resource_type="fraud_investigation",
                resource_id=str(inv.id),
                details_json={"from": prev, "to": payload.new_status},
            )
        )
        await self.db.commit()
        await self.db.refresh(inv)
        return (await self._to_summary_items([inv]))[0]

    async def complete_investigation(
        self,
        staff: StaffPrincipal,
        investigation_id: UUID,
        payload: FraudCompleteRequest,
    ) -> FraudOutcomeResponse:
        inv = await self._require_investigation_access(staff, investigation_id)
        prev = inv.investigation_status
        inv.investigation_status = "COMPLETED"
        inv.completed_at = datetime.now(UTC)

        outcome = FraudInvestigationOutcome(
            investigation_id=inv.id,
            analyst_user_id=staff.user_id,
            outcome_type=payload.outcome_type,
            outcome_summary=payload.outcome_summary.strip(),
            final_note_id=payload.final_note_id,
        )
        self.db.add(outcome)
        self.db.add(
            FraudInvestigationEvent(
                investigation_id=inv.id,
                actor_user_id=staff.user_id,
                event_type="investigation_completed",
                previous_status=prev,
                new_status="COMPLETED",
                reason=f"Outcome: {payload.outcome_type}",
                metadata_json={"outcome_type": payload.outcome_type},
            )
        )
        await self._notify_supervisors(
            title="Fraud Investigation Completed",
            message=f"{inv.investigation_reference} completed with finding {payload.outcome_type}.",
            entity_id=inv.id,
        )
        await self.db.commit()
        await self.db.refresh(outcome)
        return FraudOutcomeResponse(
            id=outcome.id,
            investigation_id=outcome.investigation_id,
            analyst_user_id=outcome.analyst_user_id,
            outcome_type=outcome.outcome_type,
            outcome_summary=outcome.outcome_summary,
            final_note_id=outcome.final_note_id,
            submitted_at=outcome.submitted_at,
        )

    async def escalate_investigation(
        self,
        staff: StaffPrincipal,
        investigation_id: UUID,
        payload: FraudEscalateRequest,
    ) -> FraudInvestigationSummaryItem:
        inv = await self._require_investigation_access(staff, investigation_id)
        prev = inv.investigation_status
        inv.investigation_status = "ESCALATED"
        self.db.add(
            FraudInvestigationEvent(
                investigation_id=inv.id,
                actor_user_id=staff.user_id,
                event_type="investigation_escalated",
                previous_status=prev,
                new_status="ESCALATED",
                reason=payload.reason.strip(),
                metadata_json={},
            )
        )
        await self._notify_supervisors(
            title="Fraud Investigation Escalated",
            message=f"{inv.investigation_reference} escalated for supervisory review: {payload.reason[:120]}",
            entity_id=inv.id,
        )
        await self.db.commit()
        await self.db.refresh(inv)
        return (await self._to_summary_items([inv]))[0]

    async def admin_assign(
        self,
        staff: StaffPrincipal,
        investigation_id: UUID,
        payload: AdminFraudAssignRequest,
        *,
        is_reassignment: bool = False,
    ) -> FraudInvestigationSummaryItem:
        inv = await self.db.scalar(
            select(MotorFraudInvestigation).where(MotorFraudInvestigation.id == investigation_id)
        )
        if inv is None:
            raise AppError("INVESTIGATION_NOT_FOUND", "Fraud investigation not found.", status.HTTP_404_NOT_FOUND)

        analyst = await self.db.scalar(
            select(StaffProfile)
            .join(UserRole, UserRole.user_id == StaffProfile.id)
            .where(
                StaffProfile.id == payload.analyst_user_id,
                UserRole.role == "fraud_investigator",
                StaffProfile.employment_status == "active",
                StaffProfile.account_status == "active",
            )
        )
        if analyst is None:
            raise AppError(
                "INVALID_FRAUD_ANALYST",
                "Target user must be an active Fraud Analyst.",
                status.HTTP_400_BAD_REQUEST,
            )

        prev_status = inv.investigation_status
        inv.assigned_analyst_id = analyst.id
        inv.assignment_status = "REASSIGNED" if is_reassignment else "ASSIGNED"
        if inv.investigation_status == "NEW":
            inv.investigation_status = "ASSIGNED"

        self.db.add(
            FraudInvestigationEvent(
                investigation_id=inv.id,
                actor_user_id=staff.user_id,
                event_type="analyst_reassigned" if is_reassignment else "analyst_assigned",
                previous_status=prev_status,
                new_status=inv.investigation_status,
                reason=payload.reason.strip(),
                metadata_json={"analyst_user_id": str(analyst.id)},
            )
        )
        self.db.add(
            StaffNotification(
                staff_id=analyst.id,
                title="Fraud Investigation Reassigned" if is_reassignment else "Fraud Investigation Assigned",
                body=f"{inv.investigation_reference} has been assigned to you. Reason: {payload.reason}",
                category="fraud",
                severity="warning",
                related_entity_type="fraud_investigation",
                related_entity_id=inv.id,
            )
        )
        await self.db.commit()
        await self.db.refresh(inv)
        return (await self._to_summary_items([inv]))[0]

    async def get_assistant_draft(
        self, staff: StaffPrincipal, investigation_id: UUID
    ) -> FraudAssistantDraftResponse:
        detail = await self.get_detail(staff, investigation_id)
        fa = detail.ml_fraud_assessment or {}
        return generate_investigation_draft_assistance(
            investigation_id=investigation_id,
            claim_reference=detail.investigation.claim_reference,
            risk_category=str(fa.get("risk_category", detail.investigation.risk_category)),
            risk_score=fa.get("risk_score"),
            indicators=list(fa.get("indicators", [])),
            documents=detail.supporting_documents,
        )
