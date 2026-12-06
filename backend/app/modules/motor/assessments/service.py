"""Service layer for Motor Claims Officer Assessment Workspace, Drafts, Submissions, Amendments & Supervisor Review."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any
from uuid import UUID, uuid4

from fastapi import status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import AppError
from app.modules.claims.models import ClaimDamageDetail
from app.modules.dashboard.models import Claim, Policy, Vehicle
from app.modules.documents.models import Document, DocumentExtractedField, DocumentOCRResult
from app.modules.fraud.models import (
    FraudInvestigationNote,
    FraudInvestigationOutcome,
    MotorFraudInvestigation,
)
from app.modules.identity.models import UserRole
from app.modules.motor.assessments.models import (
    MotorClaimAssessment,
    MotorClaimAssessmentAmendment,
    MotorClaimAssessmentEvent,
    MotorClaimAssessmentEvidence,
    MotorClaimAssessmentReview,
)
from app.modules.motor.assessments.schemas import (
    AdminAssessmentSummaryRow,
    AdminMotorAssessmentsOverviewResponse,
    AssessmentAmendmentCreateRequest,
    AssessmentAmendmentResponse,
    AssessmentDraftCreateRequest,
    AssessmentEventResponse,
    AssessmentEvidenceCreateRequest,
    AssessmentEvidenceResponse,
    AssessmentReviewSectionResponse,
    AssessmentSubmitRequest,
    MotorClaimAssessmentItemResponse,
    MotorClaimAssessmentWorkspaceResponse,
    SupervisorReturnAssessmentRequest,
)
from app.modules.motor.ml.models import (
    MotorClaimPrediction,
    MotorFraudAssessment,
    MotorReserveEstimate,
)
from app.modules.staff.models import (
    StaffAssignment,
    StaffAuditLog,
    StaffNotification,
    StaffProfile,
)
from app.modules.staff.rbac import StaffPrincipal

SUPERVISOR_ROLES = frozenset({"operations_supervisor", "admin", "super_admin"})
EDITABLE_ASSESSMENT_STATUSES = frozenset({"DRAFT", "IN_PROGRESS", "RETURNED_FOR_REVISION"})


class MotorClaimAssessmentService:
    def __init__(self, db: AsyncSession) -> None:
        self.db = db

    def _is_supervisor(self, staff: StaffPrincipal) -> bool:
        return staff.role in SUPERVISOR_ROLES

    async def _require_claim_access(
        self, staff: StaffPrincipal, claim_id: UUID
    ) -> tuple[Claim, StaffAssignment | None]:
        claim = await self.db.scalar(select(Claim).where(Claim.id == claim_id))
        if claim is None:
            raise AppError("CLAIM_NOT_FOUND", "Motor claim not found.", status.HTTP_404_NOT_FOUND)

        assignment = await self.db.scalar(
            select(StaffAssignment).where(
                StaffAssignment.claim_id == claim_id,
                StaffAssignment.is_current.is_(True),
            )
        )
        if self._is_supervisor(staff):
            return claim, assignment

        if assignment is None or assignment.staff_user_id != staff.user_id:
            raise AppError(
                "FORBIDDEN_CLAIM_ASSIGNMENT",
                "You are only authorised to assess motor claims assigned to you.",
                status.HTTP_403_FORBIDDEN,
            )
        return claim, assignment

    async def _serialize_assessment(self, a: MotorClaimAssessment) -> MotorClaimAssessmentItemResponse:
        reviews = (
            await self.db.scalars(
                select(MotorClaimAssessmentReview)
                .where(MotorClaimAssessmentReview.assessment_id == a.id)
                .order_by(MotorClaimAssessmentReview.review_category.asc())
            )
        ).all()
        evidences = (
            await self.db.scalars(
                select(MotorClaimAssessmentEvidence)
                .where(MotorClaimAssessmentEvidence.assessment_id == a.id)
                .order_by(MotorClaimAssessmentEvidence.created_at.desc())
            )
        ).all()
        events = (
            await self.db.scalars(
                select(MotorClaimAssessmentEvent)
                .where(MotorClaimAssessmentEvent.assessment_id == a.id)
                .order_by(MotorClaimAssessmentEvent.created_at.desc())
            )
        ).all()
        amendments = (
            await self.db.scalars(
                select(MotorClaimAssessmentAmendment)
                .where(MotorClaimAssessmentAmendment.assessment_id == a.id)
                .order_by(MotorClaimAssessmentAmendment.created_at.desc())
            )
        ).all()

        return MotorClaimAssessmentItemResponse(
            id=a.id,
            assessment_reference=a.assessment_reference,
            claim_id=a.claim_id,
            author_user_id=a.author_user_id,
            assigned_staff_assignment_id=a.assigned_staff_assignment_id,
            assessment_version=a.assessment_version,
            review_category=a.review_category,
            assessment_status=a.assessment_status,
            assessment_outcome=a.assessment_outcome,
            assessment_summary=a.assessment_summary,
            key_findings=a.key_findings,
            supporting_evidence_summary=a.supporting_evidence_summary,
            unresolved_issues=a.unresolved_issues,
            missing_information=a.missing_information,
            risk_discrepancy_observations=a.risk_discrepancy_observations,
            recommended_next_action=a.recommended_next_action,
            recommended_assessment_paise=a.recommended_assessment_paise,
            recommended_assessment_basis=a.recommended_assessment_basis,
            currency=a.currency,
            submitted_at=a.submitted_at,
            created_at=a.created_at,
            updated_at=a.updated_at,
            reviews=[
                AssessmentReviewSectionResponse(
                    id=r.id,
                    review_category=r.review_category,
                    review_status=r.review_status,
                    findings=r.findings,
                    observations=r.observations,
                    checklist=r.checklist_json,
                    updated_at=r.updated_at,
                )
                for r in reviews
            ],
            evidence=[
                AssessmentEvidenceResponse(
                    id=e.id,
                    assessment_id=e.assessment_id,
                    document_id=e.document_id,
                    ml_result_id=e.ml_result_id,
                    fraud_investigation_id=e.fraud_investigation_id,
                    evidence_category=e.evidence_category,
                    description=e.description,
                    source_reference=e.source_reference,
                    added_by=e.added_by,
                    created_at=e.created_at,
                )
                for e in evidences
            ],
            events=[
                AssessmentEventResponse(
                    id=ev.id,
                    assessment_id=ev.assessment_id,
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
            amendments=[
                AssessmentAmendmentResponse(
                    id=am.id,
                    assessment_id=am.assessment_id,
                    author_user_id=am.author_user_id,
                    amendment_reason=am.amendment_reason,
                    amendment_notes=am.amendment_notes,
                    recommended_outcome=am.recommended_outcome,
                    created_at=am.created_at,
                )
                for am in amendments
            ],
        )

    async def get_workspace(
        self, staff: StaffPrincipal, claim_id: UUID
    ) -> MotorClaimAssessmentWorkspaceResponse:
        claim, assignment = await self._require_claim_access(staff, claim_id)
        vehicle = await self.db.scalar(select(Vehicle).where(Vehicle.id == claim.vehicle_id))
        policy = await self.db.scalar(select(Policy).where(Policy.id == claim.policy_id))
        damages = (
            await self.db.scalars(select(ClaimDamageDetail).where(ClaimDamageDetail.claim_id == claim.id))
        ).all()

        docs = (
            await self.db.scalars(
                select(Document).where(Document.claim_id == claim.id, Document.deleted_at.is_(None))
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
                        "id": str(f.id),
                        "field_name": f.field_name,
                        "extracted_value": f.extracted_value,
                        "confidence": float(f.confidence),
                        "page_number": f.page_number,
                        "validation_status": f.validation_status,
                        "review_status": f.review_status,
                    }
                )

        documents_and_ocr: list[dict[str, Any]] = []
        for d in docs:
            ocr_row = ocr_map.get(d.id)
            mean_conf = ocr_row.mean_confidence if ocr_row is not None else None
            documents_and_ocr.append(
                {
                    "id": str(d.id),
                    "document_type": d.document_type,
                    "original_filename": d.original_filename,
                    "mime_type": d.content_type,
                    "ocr_status": d.processing_status,
                    "verification_status": d.verification_status,
                    "ocr_confidence": float(mean_conf) if mean_conf is not None else None,
                    "raw_ocr_text_redacted": ocr_row.extracted_text_redacted if ocr_row else None,
                    "extracted_fields": fields_map.get(d.id, []),
                }
            )

        pred = await self.db.scalar(
            select(MotorClaimPrediction)
            .where(MotorClaimPrediction.claim_id == claim.id)
            .order_by(MotorClaimPrediction.created_at.desc())
        )
        fraud_ml = await self.db.scalar(
            select(MotorFraudAssessment)
            .where(MotorFraudAssessment.claim_id == claim.id)
            .order_by(MotorFraudAssessment.created_at.desc())
        )
        reserve = await self.db.scalar(
            select(MotorReserveEstimate)
            .where(MotorReserveEstimate.claim_id == claim.id)
            .order_by(MotorReserveEstimate.created_at.desc())
        )

        inv = await self.db.scalar(
            select(MotorFraudInvestigation)
            .where(MotorFraudInvestigation.claim_id == claim.id)
            .order_by(MotorFraudInvestigation.created_at.desc())
        )
        fraud_inv_data: dict[str, Any] | None = None
        if inv is not None:
            submitted_notes = (
                await self.db.scalars(
                    select(FraudInvestigationNote)
                    .where(
                        FraudInvestigationNote.investigation_id == inv.id,
                        FraudInvestigationNote.note_status.in_(("submitted", "addendum")),
                    )
                    .order_by(FraudInvestigationNote.created_at.desc())
                )
            ).all()
            latest_outcome = await self.db.scalar(
                select(FraudInvestigationOutcome)
                .where(FraudInvestigationOutcome.investigation_id == inv.id)
                .order_by(FraudInvestigationOutcome.submitted_at.desc())
            )
            analyst = (
                await self.db.scalar(select(StaffProfile).where(StaffProfile.id == inv.assigned_analyst_id))
                if inv.assigned_analyst_id
                else None
            )
            fraud_inv_data = {
                "id": str(inv.id),
                "investigation_reference": inv.investigation_reference,
                "analyst_name": analyst.full_name if analyst else "Unassigned",
                "investigation_status": inv.investigation_status,
                "is_incomplete": inv.investigation_status not in ("COMPLETED", "CLOSED"),
                "submitted_notes": [
                    {
                        "id": str(n.id),
                        "note_category": n.note_category,
                        "investigation_summary": n.investigation_summary,
                        "recommended_next_action": n.recommended_next_action,
                        "created_at": n.created_at.isoformat(),
                    }
                    for n in submitted_notes
                ],
                "outcome": {
                    "outcome_type": latest_outcome.outcome_type,
                    "outcome_summary": latest_outcome.outcome_summary,
                    "submitted_at": latest_outcome.submitted_at.isoformat(),
                }
                if latest_outcome
                else None,
            }

        assessments = (
            await self.db.scalars(
                select(MotorClaimAssessment)
                .where(MotorClaimAssessment.claim_id == claim.id)
                .order_by(MotorClaimAssessment.assessment_version.desc())
            )
        ).all()
        serialized = [await self._serialize_assessment(a) for a in assessments]

        policy_valid_on_incident = False
        if policy and policy.effective_from and policy.effective_to and claim.accident_at:
            eff_from = (
                policy.effective_from.replace(tzinfo=UTC)
                if policy.effective_from.tzinfo is None
                else policy.effective_from
            )
            eff_to = (
                policy.effective_to.replace(tzinfo=UTC)
                if policy.effective_to.tzinfo is None
                else policy.effective_to
            )
            acc_at = (
                claim.accident_at.replace(tzinfo=UTC)
                if claim.accident_at.tzinfo is None
                else claim.accident_at
            )
            policy_valid_on_incident = eff_from <= acc_at <= eff_to

        return MotorClaimAssessmentWorkspaceResponse(
            claim_overview={
                "claim_id": str(claim.id),
                "claim_reference": claim.claim_number,
                "submitted_at": claim.submitted_at.isoformat() if claim.submitted_at else None,
                "customer_reference": str(claim.customer_id)[:8] + "…",
                "claim_status": claim.internal_status,
                "assignment_status": assignment.assignment_status if assignment else "unassigned",
                "incident_date": claim.accident_at.isoformat() if claim.accident_at else None,
                "incident_category": claim.accident_type,
                "description": claim.accident_description,
            },
            vehicle_info={
                "registration_number": vehicle.registration_number if vehicle else None,
                "make": vehicle.make if vehicle else None,
                "model": vehicle.model if vehicle else None,
                "vehicle_category": vehicle.vehicle_category if vehicle else None,
                "manufacturing_year": vehicle.manufacturing_year if vehicle else None,
                "fuel_type": vehicle.fuel_type if vehicle else None,
                "vin_masked": vehicle.vin_masked if vehicle else None,
            },
            policy_info={
                "policy_number_masked": f"****{policy.policy_number[-4:]}"
                if policy and len(policy.policy_number) >= 4
                else None,
                "insurer_name": policy.insurer_name if policy else None,
                "policy_type": policy.policy_type if policy else None,
                "status": policy.status if policy else None,
                "effective_from": policy.effective_from.isoformat() if policy and policy.effective_from else None,
                "effective_to": policy.effective_to.isoformat() if policy and policy.effective_to else None,
                "valid_on_incident_date": policy_valid_on_incident,
                "idv_paise": policy.idv_paise if policy else None,
                "compulsory_deductible_paise": policy.compulsory_deductible_paise if policy else None,
                "voluntary_deductible_paise": policy.voluntary_deductible_paise if policy else None,
            },
            incident_details={
                "accident_at": claim.accident_at.isoformat() if claim.accident_at else None,
                "location": claim.accident_location_address,
                "category": claim.accident_type,
                "customer_description": claim.accident_description,
                "damages": [
                    {
                        "damage_category": dm.damage_category,
                        "damage_location": dm.damage_location,
                        "description": dm.description,
                    }
                    for dm in damages
                ],
                "third_party_details": claim.third_party_details_json or {},
                "circumstances": claim.circumstances_json or {},
            },
            documents_and_ocr=documents_and_ocr,
            ml_assessment={
                "advisory_label": "AI-generated assessment — human review required.",
                "prediction": {
                    "id": str(pred.id),
                    "predicted_claim_amount_paise": pred.predicted_claim_amount_paise,
                    "lower_estimate_paise": pred.lower_estimate_paise,
                    "upper_estimate_paise": pred.upper_estimate_paise,
                    "model_version": pred.model_version,
                    "execution_status": pred.execution_status,
                }
                if pred
                else None,
                "fraud_risk": {
                    "id": str(fraud_ml.id),
                    "score_type": fraud_ml.score_type,
                    "risk_score": fraud_ml.risk_score,
                    "risk_category": fraud_ml.risk_category,
                    "risk_indicators": fraud_ml.risk_indicators_json,
                    "model_version": fraud_ml.model_version,
                    "execution_status": fraud_ml.execution_status,
                }
                if fraud_ml
                else None,
                "reserve_estimate": {
                    "id": str(reserve.id),
                    "estimated_reserve_paise": reserve.estimated_reserve_paise,
                    "estimation_method": reserve.estimation_method,
                    "methodology_version": reserve.methodology_version,
                    "execution_status": reserve.execution_status,
                }
                if reserve
                else None,
            },
            fraud_investigation=fraud_inv_data,
            financial_summary={
                "customer_estimated_amount_paise": claim.customer_estimated_amount_paise,
                "predicted_claim_amount_paise": pred.predicted_claim_amount_paise if pred else None,
                "estimated_reserve_paise": reserve.estimated_reserve_paise if reserve else None,
                "policy_idv_paise": policy.idv_paise if policy else None,
                "compulsory_deductible_paise": policy.compulsory_deductible_paise if policy else None,
                "notice": "Estimates are non-binding; not an approved settlement.",
            },
            current_assessment=serialized[0] if serialized else None,
            assessment_history=serialized,
        )

    async def get_history(
        self, staff: StaffPrincipal, claim_id: UUID
    ) -> list[MotorClaimAssessmentItemResponse]:
        await self._require_claim_access(staff, claim_id)
        rows = (
            await self.db.scalars(
                select(MotorClaimAssessment)
                .where(MotorClaimAssessment.claim_id == claim_id)
                .order_by(MotorClaimAssessment.assessment_version.desc())
            )
        ).all()
        return [await self._serialize_assessment(r) for r in rows]

    async def create_or_update_draft(
        self,
        staff: StaffPrincipal,
        claim_id: UUID,
        payload: AssessmentDraftCreateRequest,
        *,
        assessment_id: UUID | None = None,
    ) -> MotorClaimAssessmentItemResponse:
        claim, assignment = await self._require_claim_access(staff, claim_id)

        if assessment_id is not None:
            assess = await self.db.scalar(
                select(MotorClaimAssessment).where(
                    MotorClaimAssessment.id == assessment_id,
                    MotorClaimAssessment.claim_id == claim.id,
                )
            )
            if assess is None:
                raise AppError("ASSESSMENT_NOT_FOUND", "Assessment not found.", status.HTTP_404_NOT_FOUND)
            if assess.assessment_status not in EDITABLE_ASSESSMENT_STATUSES:
                raise AppError(
                    "IMMUTABLE_ASSESSMENT",
                    "Submitted assessments cannot be silently edited. Create an amendment instead.",
                    status.HTTP_409_CONFLICT,
                )
            if assess.author_user_id != staff.user_id and not self._is_supervisor(staff):
                raise AppError(
                    "FORBIDDEN_ASSESSMENT_EDIT",
                    "Only the assessment author may edit this draft.",
                    status.HTTP_403_FORBIDDEN,
                )
        else:
            existing_draft = await self.db.scalar(
                select(MotorClaimAssessment)
                .where(
                    MotorClaimAssessment.claim_id == claim.id,
                    MotorClaimAssessment.assessment_status.in_(EDITABLE_ASSESSMENT_STATUSES),
                )
                .order_by(MotorClaimAssessment.assessment_version.desc())
            )
            if existing_draft is not None:
                assess = existing_draft
            else:
                max_ver = int(
                    await self.db.scalar(
                        select(func.max(MotorClaimAssessment.assessment_version)).where(
                            MotorClaimAssessment.claim_id == claim.id
                        )
                    )
                    or 0
                )
                assess = MotorClaimAssessment(
                    assessment_reference=f"MTR-ASM-{uuid4().hex[:8].upper()}",
                    claim_id=claim.id,
                    author_user_id=staff.user_id,
                    assigned_staff_assignment_id=assignment.id if assignment else None,
                    assessment_version=max_ver + 1,
                    assessment_status="DRAFT",
                )
                self.db.add(assess)
                await self.db.flush()
                self.db.add(
                    MotorClaimAssessmentEvent(
                        assessment_id=assess.id,
                        actor_user_id=staff.user_id,
                        event_type="draft_created",
                        previous_status=None,
                        new_status="DRAFT",
                        reason="Claims Officer initialized assessment draft",
                        metadata_json={"version": assess.assessment_version},
                    )
                )

        assess.review_category = payload.review_category
        assess.assessment_outcome = payload.assessment_outcome
        assess.assessment_summary = payload.assessment_summary.strip()
        assess.key_findings = payload.key_findings.strip()
        assess.supporting_evidence_summary = payload.supporting_evidence_summary.strip()
        assess.unresolved_issues = payload.unresolved_issues.strip()
        assess.missing_information = payload.missing_information.strip()
        assess.risk_discrepancy_observations = payload.risk_discrepancy_observations.strip()
        assess.recommended_next_action = payload.recommended_next_action.strip()
        assess.recommended_assessment_paise = payload.recommended_assessment_paise
        assess.recommended_assessment_basis = payload.recommended_assessment_basis

        for rev_in in payload.reviews:
            existing_rev = await self.db.scalar(
                select(MotorClaimAssessmentReview).where(
                    MotorClaimAssessmentReview.assessment_id == assess.id,
                    MotorClaimAssessmentReview.review_category == rev_in.review_category,
                )
            )
            if existing_rev is None:
                self.db.add(
                    MotorClaimAssessmentReview(
                        assessment_id=assess.id,
                        review_category=rev_in.review_category,
                        review_status=rev_in.review_status,
                        findings=rev_in.findings.strip(),
                        observations=rev_in.observations.strip(),
                        checklist_json=rev_in.checklist,
                    )
                )
            else:
                existing_rev.review_status = rev_in.review_status
                existing_rev.findings = rev_in.findings.strip()
                existing_rev.observations = rev_in.observations.strip()
                existing_rev.checklist_json = rev_in.checklist

        await self.db.commit()
        await self.db.refresh(assess)
        return await self._serialize_assessment(assess)

    async def submit_assessment(
        self,
        staff: StaffPrincipal,
        assessment_id: UUID,
        payload: AssessmentSubmitRequest,
    ) -> MotorClaimAssessmentItemResponse:
        if not payload.confirm_submission:
            raise AppError(
                "CONFIRMATION_REQUIRED",
                "Explicit submission confirmation is required.",
                status.HTTP_400_BAD_REQUEST,
            )

        assess = await self.db.scalar(
            select(MotorClaimAssessment).where(MotorClaimAssessment.id == assessment_id)
        )
        if assess is None:
            raise AppError("ASSESSMENT_NOT_FOUND", "Assessment not found.", status.HTTP_404_NOT_FOUND)
        claim, _ = await self._require_claim_access(staff, assess.claim_id)

        if assess.assessment_status not in EDITABLE_ASSESSMENT_STATUSES:
            raise AppError(
                "ASSESSMENT_ALREADY_SUBMITTED",
                "This assessment has already been submitted.",
                status.HTTP_409_CONFLICT,
            )

        if payload.assessment_outcome is not None:
            assess.assessment_outcome = payload.assessment_outcome
        if payload.assessment_summary is not None:
            assess.assessment_summary = payload.assessment_summary.strip()
        if payload.key_findings is not None:
            assess.key_findings = payload.key_findings.strip()
        if payload.recommended_next_action is not None:
            assess.recommended_next_action = payload.recommended_next_action.strip()

        if len(assess.assessment_summary) < 10 or len(assess.key_findings) < 5:
            raise AppError(
                "ASSESSMENT_INCOMPLETE_FIELDS",
                "Assessment summary (min 10 chars) and key findings (min 5 chars) are required before submission.",
                status.HTTP_422_UNPROCESSABLE_ENTITY,
            )

        prev_status = assess.assessment_status
        assess.assessment_status = "SUBMITTED"
        assess.submitted_at = datetime.now(UTC)

        self.db.add(
            MotorClaimAssessmentEvent(
                assessment_id=assess.id,
                actor_user_id=staff.user_id,
                event_type="assessment_submitted",
                previous_status=prev_status,
                new_status="SUBMITTED",
                reason=f"Outcome: {assess.assessment_outcome}",
                metadata_json={"claim_reference": claim.claim_number},
            )
        )
        self.db.add(
            StaffAuditLog(
                actor_id=staff.user_id,
                actor_role=staff.role,
                action="motor_claim_assessment.submitted",
                resource_type="motor_claim_assessment",
                resource_id=str(assess.id),
                details_json={
                    "assessment_reference": assess.assessment_reference,
                    "claim_id": str(claim.id),
                    "outcome": assess.assessment_outcome,
                },
            )
        )

        # Notify supervisors / authorised reviewers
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
                    title="Motor Claim Assessment Submitted",
                    body=f"Assessment {assess.assessment_reference} for {claim.claim_number} ({assess.assessment_outcome}) is ready for review.",
                    category="claim",
                    severity="info",
                    related_entity_type="motor_claim_assessment",
                    related_entity_id=assess.id,
                )
            )

        await self.db.commit()
        await self.db.refresh(assess)
        return await self._serialize_assessment(assess)

    async def add_amendment(
        self,
        staff: StaffPrincipal,
        assessment_id: UUID,
        payload: AssessmentAmendmentCreateRequest,
    ) -> AssessmentAmendmentResponse:
        assess = await self.db.scalar(
            select(MotorClaimAssessment).where(MotorClaimAssessment.id == assessment_id)
        )
        if assess is None:
            raise AppError("ASSESSMENT_NOT_FOUND", "Assessment not found.", status.HTTP_404_NOT_FOUND)
        await self._require_claim_access(staff, assess.claim_id)

        amend = MotorClaimAssessmentAmendment(
            assessment_id=assess.id,
            author_user_id=staff.user_id,
            amendment_reason=payload.amendment_reason.strip(),
            amendment_notes=payload.amendment_notes.strip(),
            recommended_outcome=payload.recommended_outcome,
        )
        self.db.add(amend)
        self.db.add(
            MotorClaimAssessmentEvent(
                assessment_id=assess.id,
                actor_user_id=staff.user_id,
                event_type="amendment_recorded",
                previous_status=assess.assessment_status,
                new_status=assess.assessment_status,
                reason=payload.amendment_reason.strip(),
                metadata_json={},
            )
        )
        await self.db.commit()
        await self.db.refresh(amend)
        return AssessmentAmendmentResponse(
            id=amend.id,
            assessment_id=amend.assessment_id,
            author_user_id=amend.author_user_id,
            amendment_reason=amend.amendment_reason,
            amendment_notes=amend.amendment_notes,
            recommended_outcome=amend.recommended_outcome,
            created_at=amend.created_at,
        )

    async def add_evidence(
        self,
        staff: StaffPrincipal,
        assessment_id: UUID,
        payload: AssessmentEvidenceCreateRequest,
    ) -> AssessmentEvidenceResponse:
        assess = await self.db.scalar(
            select(MotorClaimAssessment).where(MotorClaimAssessment.id == assessment_id)
        )
        if assess is None:
            raise AppError("ASSESSMENT_NOT_FOUND", "Assessment not found.", status.HTTP_404_NOT_FOUND)
        await self._require_claim_access(staff, assess.claim_id)

        if payload.document_id is not None:
            doc = await self.db.scalar(
                select(Document).where(Document.id == payload.document_id, Document.claim_id == assess.claim_id)
            )
            if doc is None:
                raise AppError(
                    "INVALID_DOCUMENT_REFERENCE",
                    "Referenced document does not belong to this claim.",
                    status.HTTP_400_BAD_REQUEST,
                )

        ev = MotorClaimAssessmentEvidence(
            assessment_id=assess.id,
            document_id=payload.document_id,
            ml_result_id=payload.ml_result_id,
            fraud_investigation_id=payload.fraud_investigation_id,
            evidence_category=payload.evidence_category,
            description=payload.description.strip(),
            source_reference=payload.source_reference.strip(),
            added_by=staff.user_id,
        )
        self.db.add(ev)
        await self.db.commit()
        await self.db.refresh(ev)
        return AssessmentEvidenceResponse(
            id=ev.id,
            assessment_id=ev.assessment_id,
            document_id=ev.document_id,
            ml_result_id=ev.ml_result_id,
            fraud_investigation_id=ev.fraud_investigation_id,
            evidence_category=ev.evidence_category,
            description=ev.description,
            source_reference=ev.source_reference,
            added_by=ev.added_by,
            created_at=ev.created_at,
        )

    async def admin_list_assessments(
        self, *, status_filter: str | None = None
    ) -> AdminMotorAssessmentsOverviewResponse:
        rows = (
            await self.db.scalars(
                select(MotorClaimAssessment).order_by(MotorClaimAssessment.updated_at.desc()).limit(100)
            )
        ).all()
        claim_ids = list({r.claim_id for r in rows})
        author_ids = list({r.author_user_id for r in rows})
        claims = (await self.db.scalars(select(Claim).where(Claim.id.in_(claim_ids)))).all() if claim_ids else []
        authors = (await self.db.scalars(select(StaffProfile).where(StaffProfile.id.in_(author_ids)))).all() if author_ids else []
        claim_map = {c.id: c for c in claims}
        author_map = {a.id: a for a in authors}

        metrics = {
            "draft": sum(1 for r in rows if r.assessment_status in ("DRAFT", "IN_PROGRESS")),
            "submitted": sum(1 for r in rows if r.assessment_status == "SUBMITTED"),
            "returned": sum(1 for r in rows if r.assessment_status == "RETURNED_FOR_REVISION"),
            "completed": sum(1 for r in rows if r.assessment_status == "COMPLETED"),
        }

        filtered = [r for r in rows if not status_filter or r.assessment_status == status_filter]
        return AdminMotorAssessmentsOverviewResponse(
            metrics=metrics,
            assessments=[
                AdminAssessmentSummaryRow(
                    id=r.id,
                    assessment_reference=r.assessment_reference,
                    claim_id=r.claim_id,
                    claim_reference=claim_map[r.claim_id].claim_number if r.claim_id in claim_map else str(r.claim_id),
                    author_user_id=r.author_user_id,
                    author_name=author_map[r.author_user_id].full_name if r.author_user_id in author_map else None,
                    assessment_version=r.assessment_version,
                    assessment_status=r.assessment_status,
                    assessment_outcome=r.assessment_outcome,
                    submitted_at=r.submitted_at,
                    updated_at=r.updated_at,
                )
                for r in filtered
            ],
        )

    async def admin_get_assessment(self, assessment_id: UUID) -> MotorClaimAssessmentItemResponse:
        assess = await self.db.scalar(
            select(MotorClaimAssessment).where(MotorClaimAssessment.id == assessment_id)
        )
        if assess is None:
            raise AppError("ASSESSMENT_NOT_FOUND", "Assessment not found.", status.HTTP_404_NOT_FOUND)
        return await self._serialize_assessment(assess)

    async def admin_return_assessment(
        self,
        staff: StaffPrincipal,
        assessment_id: UUID,
        payload: SupervisorReturnAssessmentRequest,
    ) -> MotorClaimAssessmentItemResponse:
        assess = await self.db.scalar(
            select(MotorClaimAssessment).where(MotorClaimAssessment.id == assessment_id)
        )
        if assess is None:
            raise AppError("ASSESSMENT_NOT_FOUND", "Assessment not found.", status.HTTP_404_NOT_FOUND)
        if assess.assessment_status != "SUBMITTED":
            raise AppError(
                "INVALID_ASSESSMENT_RETURN",
                "Only submitted assessments can be returned for revision.",
                status.HTTP_400_BAD_REQUEST,
            )

        prev = assess.assessment_status
        assess.assessment_status = "RETURNED_FOR_REVISION"
        self.db.add(
            MotorClaimAssessmentEvent(
                assessment_id=assess.id,
                actor_user_id=staff.user_id,
                event_type="returned_for_revision",
                previous_status=prev,
                new_status="RETURNED_FOR_REVISION",
                reason=payload.reason.strip(),
                metadata_json={},
            )
        )
        self.db.add(
            StaffNotification(
                staff_id=assess.author_user_id,
                title="Assessment Returned for Revision",
                body=f"Assessment {assess.assessment_reference} was returned by supervisor: {payload.reason}",
                category="claim",
                severity="warning",
                related_entity_type="motor_claim_assessment",
                related_entity_id=assess.id,
            )
        )
        self.db.add(
            StaffAuditLog(
                actor_id=staff.user_id,
                actor_role=staff.role,
                action="motor_claim_assessment.returned",
                resource_type="motor_claim_assessment",
                resource_id=str(assess.id),
                details_json={"reason": payload.reason.strip()},
            )
        )
        await self.db.commit()
        await self.db.refresh(assess)
        return await self._serialize_assessment(assess)
