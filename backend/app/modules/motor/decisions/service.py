"""Service layer for Authorised Motor Claim Decisions, Delegated Authority, Maker-Checker & Append-Only Audit History."""

from __future__ import annotations

from datetime import UTC, datetime
from uuid import UUID, uuid4

from fastapi import status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import AppError
from app.modules.claims.models import ClaimEvent
from app.modules.dashboard.models import Claim, Policy
from app.modules.motor.assessments.models import MotorClaimAssessment
from app.modules.motor.assessments.service import MotorClaimAssessmentService
from app.modules.motor.decisions.models import (
    InsurerDecisionRecord,
    MotorClaimDecisionApproval,
    MotorClaimDecisionEvent,
    MotorClaimDecisionEvidence,
    MotorClaimDecisionRecord,
)
from app.modules.motor.decisions.schemas import (
    DecisionApprovalRequest,
    DecisionApprovalResponse,
    DecisionDashboardMetrics,
    DecisionDraftRequest,
    DecisionEventResponse,
    DecisionQueueItem,
    DecisionQueueResponse,
    DecisionReturnRequest,
    DecisionReviewWorkspaceResponse,
    DecisionSubmitRequest,
    InsurerDecisionResponse,
    InsurerReferralRequest,
    MotorClaimDecisionResponse,
)
from app.modules.staff.models import (
    StaffAuditLog,
    StaffNotification,
    StaffProfile,
)
from app.modules.staff.rbac import StaffPrincipal

MAKER_CHECKER_THRESHOLD_PAISE = 5_000_000  # ₹50,000 requires second authorised approver
EDITABLE_DECISION_STATUSES = frozenset({"DRAFT", "RETURNED_FOR_CLARIFICATION"})
SUPERVISOR_ROLES = frozenset({"operations_supervisor", "admin", "super_admin"})


class MotorClaimDecisionService:
    def __init__(self, db: AsyncSession) -> None:
        self.db = db

    async def _publish_customer_event(
        self,
        *,
        claim: Claim,
        new_status: str,
        description: str,
        dedup_key: str,
        event_type: str = "claim_status_changed",
    ) -> None:
        existing = await self.db.scalar(
            select(ClaimEvent).where(
                ClaimEvent.claim_id == claim.id,
                ClaimEvent.dedup_key == dedup_key,
            )
        )
        if existing is not None:
            return
        self.db.add(
            ClaimEvent(
                claim_id=claim.id,
                customer_id=claim.customer_id,
                event_type=event_type,
                previous_status=claim.customer_status,
                new_status=new_status,
                actor_type="staff",
                is_customer_visible=True,
                description=description,
                source="authorised_decision_workflow",
                dedup_key=dedup_key,
            )
        )
        claim.customer_status = new_status

    async def _get_staff_profile(self, user_id: UUID) -> StaffProfile:
        prof = await self.db.scalar(select(StaffProfile).where(StaffProfile.id == user_id))
        if prof is None or prof.employment_status != "active" or prof.account_status != "active":
            raise AppError(
                "STAFF_ACCOUNT_INACTIVE",
                "Active staff profile is required for decision operations.",
                status.HTTP_403_FORBIDDEN,
            )
        return prof

    async def _serialize_decision(self, d: MotorClaimDecisionRecord) -> MotorClaimDecisionResponse:
        events = (
            await self.db.scalars(
                select(MotorClaimDecisionEvent)
                .where(MotorClaimDecisionEvent.decision_id == d.id)
                .order_by(MotorClaimDecisionEvent.created_at.desc())
            )
        ).all()
        approvals = (
            await self.db.scalars(
                select(MotorClaimDecisionApproval)
                .where(MotorClaimDecisionApproval.decision_id == d.id)
                .order_by(MotorClaimDecisionApproval.created_at.desc())
            )
        ).all()
        ins_rec = await self.db.scalar(
            select(InsurerDecisionRecord)
            .where(InsurerDecisionRecord.internal_decision_id == d.id)
            .order_by(InsurerDecisionRecord.created_at.desc())
        )
        return MotorClaimDecisionResponse(
            id=d.id,
            decision_reference=d.decision_reference,
            claim_id=d.claim_id,
            assessment_id=d.assessment_id,
            reviewer_user_id=d.reviewer_user_id,
            reviewer_role=d.reviewer_role,
            decision_type=d.decision_type,
            decision_status=d.decision_status,
            decision_summary=d.decision_summary,
            decision_justification=d.decision_justification,
            rejection_reason_category=d.rejection_reason_category,
            policy_clause_reference=d.policy_clause_reference,
            customer_facing_explanation=d.customer_facing_explanation,
            approved_amount_paise=d.approved_amount_paise,
            deductible_paise=d.deductible_paise,
            currency=d.currency,
            authority_reference=d.authority_reference,
            decision_version=d.decision_version,
            previous_decision_id=d.previous_decision_id,
            submitted_at=d.submitted_at,
            created_at=d.created_at,
            updated_at=d.updated_at,
            events=[
                DecisionEventResponse(
                    id=ev.id,
                    decision_id=ev.decision_id,
                    claim_id=ev.claim_id,
                    actor_user_id=ev.actor_user_id,
                    actor_role=ev.actor_role,
                    event_type=ev.event_type,
                    previous_status=ev.previous_status,
                    new_status=ev.new_status,
                    reason=ev.reason,
                    request_id=ev.request_id,
                    metadata=ev.metadata_json,
                    created_at=ev.created_at,
                )
                for ev in events
            ],
            approvals=[
                DecisionApprovalResponse(
                    id=ap.id,
                    decision_id=ap.decision_id,
                    approver_user_id=ap.approver_user_id,
                    approval_status=ap.approval_status,
                    approval_reason=ap.approval_reason,
                    approved_at=ap.approved_at,
                )
                for ap in approvals
            ],
            insurer_record=InsurerDecisionResponse(
                id=ins_rec.id,
                claim_id=ins_rec.claim_id,
                internal_decision_id=ins_rec.internal_decision_id,
                insurer_reference=ins_rec.insurer_reference,
                insurer_decision_status=ins_rec.insurer_decision_status,
                insurer_response_reference=ins_rec.insurer_response_reference,
                received_at=ins_rec.received_at,
                verified_at=ins_rec.verified_at,
            )
            if ins_rec
            else None,
        )

    async def get_decision_queue(
        self,
        staff: StaffPrincipal,
        *,
        status_filter: str | None = None,
        claim_reference: str | None = None,
    ) -> DecisionQueueResponse:
        await self._get_staff_profile(staff.user_id)
        submitted_assessments = (
            await self.db.scalars(
                select(MotorClaimAssessment)
                .where(MotorClaimAssessment.assessment_status == "SUBMITTED")
                .order_by(MotorClaimAssessment.submitted_at.desc())
                .limit(100)
            )
        ).all()

        claim_ids = list({a.claim_id for a in submitted_assessments})
        claims = (await self.db.scalars(select(Claim).where(Claim.id.in_(claim_ids)))).all() if claim_ids else []
        claim_map = {c.id: c for c in claims}

        pol_ids = list({c.policy_id for c in claims})
        policies = (await self.db.scalars(select(Policy).where(Policy.id.in_(pol_ids)))).all() if pol_ids else []
        pol_map = {p.id: p for p in policies}

        decisions = (
            await self.db.scalars(
                select(MotorClaimDecisionRecord)
                .where(MotorClaimDecisionRecord.claim_id.in_(claim_ids))
                .order_by(MotorClaimDecisionRecord.decision_version.desc())
            )
        ).all() if claim_ids else []
        latest_dec_by_claim: dict[UUID, MotorClaimDecisionRecord] = {}
        for dec in decisions:
            if dec.claim_id not in latest_dec_by_claim:
                latest_dec_by_claim[dec.claim_id] = dec

        items: list[DecisionQueueItem] = []
        for asm in submitted_assessments:
            clm = claim_map.get(asm.claim_id)
            if clm is None:
                continue
            pol = pol_map.get(clm.policy_id)
            dec_opt = latest_dec_by_claim.get(clm.id)
            dec_status = dec_opt.decision_status if dec_opt else "AWAITING_REVIEW"
            items.append(
                DecisionQueueItem(
                    decision_id=dec_opt.id if dec_opt else None,
                    decision_reference=dec_opt.decision_reference if dec_opt else None,
                    claim_id=clm.id,
                    claim_reference=clm.claim_number,
                    assessment_id=asm.id,
                    assessment_reference=asm.assessment_reference,
                    customer_reference=str(clm.customer_id)[:8] + "…",
                    policy_type=pol.policy_type if pol else None,
                    priority="high" if asm.assessment_outcome == "REFER_TO_FRAUD_INVESTIGATION" else "medium",
                    assigned_reviewer_id=dec_opt.reviewer_user_id if dec_opt else None,
                    assessment_submitted_at=asm.submitted_at,
                    decision_status=dec_status,
                )
            )

        metrics = DecisionDashboardMetrics(
            pending_decisions=sum(1 for i in items if i.decision_status in ("AWAITING_REVIEW", "DRAFT", "PENDING_APPROVAL")),
            awaiting_review=sum(1 for i in items if i.decision_status == "AWAITING_REVIEW"),
            returned_for_clarification=sum(1 for i in items if i.decision_status == "RETURNED_FOR_CLARIFICATION"),
            referred_to_insurer=sum(1 for i in items if i.decision_status == "REFERRED_TO_INSURER"),
            decisions_recorded=sum(
                1 for i in items if i.decision_status in ("APPROVED_BY_REVIEWER", "REJECTED_BY_REVIEWER")
            ),
            escalated_decisions=sum(1 for i in items if i.decision_status == "ESCALATED"),
        )

        filtered = items
        if status_filter:
            filtered = [i for i in filtered if i.decision_status == status_filter]
        if claim_reference:
            q = claim_reference.strip().lower()
            filtered = [i for i in filtered if q in i.claim_reference.lower()]

        return DecisionQueueResponse(metrics=metrics, items=filtered)

    async def get_review_workspace(
        self, staff: StaffPrincipal, claim_id: UUID, *, request_id: str | None = None
    ) -> DecisionReviewWorkspaceResponse:
        prof = await self._get_staff_profile(staff.user_id)
        ws = await MotorClaimAssessmentService(self.db).get_workspace(staff, claim_id)

        decisions = (
            await self.db.scalars(
                select(MotorClaimDecisionRecord)
                .where(MotorClaimDecisionRecord.claim_id == claim_id)
                .order_by(MotorClaimDecisionRecord.decision_version.desc())
            )
        ).all()
        serialized = [await self._serialize_decision(d) for d in decisions]

        if serialized:
            self.db.add(
                MotorClaimDecisionEvent(
                    decision_id=serialized[0].id,
                    claim_id=claim_id,
                    actor_user_id=staff.user_id,
                    actor_role=staff.role,
                    event_type="decision_review_opened",
                    previous_status=serialized[0].decision_status,
                    new_status=serialized[0].decision_status,
                    reason="Authorised reviewer opened claim decision workspace",
                    request_id=request_id,
                    metadata_json={},
                )
            )
            await self.db.commit()

        return DecisionReviewWorkspaceResponse(
            claim_overview=ws.claim_overview,
            assessment=ws.current_assessment.model_dump(mode="json") if ws.current_assessment else None,
            policy_info=ws.policy_info,
            ml_assessment=ws.ml_assessment,
            fraud_investigation=ws.fraud_investigation,
            reviewer_authority_limit_paise=prof.claims_authority_limit_paise,
            maker_checker_threshold_paise=MAKER_CHECKER_THRESHOLD_PAISE,
            current_decision=serialized[0] if serialized else None,
            decision_history=serialized,
        )

    async def save_draft(
        self,
        staff: StaffPrincipal,
        claim_id: UUID,
        payload: DecisionDraftRequest,
        *,
        decision_id: UUID | None = None,
        request_id: str | None = None,
    ) -> MotorClaimDecisionResponse:
        await self._get_staff_profile(staff.user_id)
        claim = await self.db.scalar(select(Claim).where(Claim.id == claim_id))
        if claim is None:
            raise AppError("CLAIM_NOT_FOUND", "Motor claim not found.", status.HTTP_404_NOT_FOUND)

        if decision_id is not None:
            dec = await self.db.scalar(
                select(MotorClaimDecisionRecord).where(
                    MotorClaimDecisionRecord.id == decision_id,
                    MotorClaimDecisionRecord.claim_id == claim_id,
                )
            )
            if dec is None:
                raise AppError("DECISION_NOT_FOUND", "Decision record not found.", status.HTTP_404_NOT_FOUND)
            if dec.decision_status not in EDITABLE_DECISION_STATUSES:
                raise AppError(
                    "IMMUTABLE_DECISION",
                    "Submitted decisions cannot be overwritten. Create a new version instead.",
                    status.HTTP_409_CONFLICT,
                )
            event_type = "decision_draft_updated"
        else:
            # Verify a submitted Claims Officer assessment exists
            asm = (
                await self.db.scalar(
                    select(MotorClaimAssessment).where(
                        MotorClaimAssessment.id == payload.assessment_id,
                        MotorClaimAssessment.claim_id == claim_id,
                    )
                )
                if payload.assessment_id
                else await self.db.scalar(
                    select(MotorClaimAssessment)
                    .where(
                        MotorClaimAssessment.claim_id == claim_id,
                        MotorClaimAssessment.assessment_status == "SUBMITTED",
                    )
                    .order_by(MotorClaimAssessment.assessment_version.desc())
                )
            )
            if asm is None or asm.assessment_status != "SUBMITTED":
                raise AppError(
                    "SUBMITTED_ASSESSMENT_REQUIRED",
                    "A submitted Claims Officer assessment is required before recording a decision.",
                    status.HTTP_400_BAD_REQUEST,
                )

            existing_draft = await self.db.scalar(
                select(MotorClaimDecisionRecord)
                .where(
                    MotorClaimDecisionRecord.claim_id == claim_id,
                    MotorClaimDecisionRecord.decision_status.in_(EDITABLE_DECISION_STATUSES),
                )
                .order_by(MotorClaimDecisionRecord.decision_version.desc())
            )
            if existing_draft is not None:
                dec = existing_draft
                event_type = "decision_draft_updated"
            else:
                prev_dec = await self.db.scalar(
                    select(MotorClaimDecisionRecord)
                    .where(MotorClaimDecisionRecord.claim_id == claim_id)
                    .order_by(MotorClaimDecisionRecord.decision_version.desc())
                )
                max_ver = prev_dec.decision_version if prev_dec else 0
                dec = MotorClaimDecisionRecord(
                    decision_reference=f"MTR-DEC-{uuid4().hex[:8].upper()}",
                    claim_id=claim.id,
                    assessment_id=asm.id,
                    reviewer_user_id=staff.user_id,
                    reviewer_role=staff.role,
                    decision_version=max_ver + 1,
                    previous_decision_id=prev_dec.id if prev_dec else None,
                    decision_status="DRAFT",
                )
                self.db.add(dec)
                await self.db.flush()
                event_type = "decision_draft_created"

        dec.decision_type = payload.decision_type
        dec.decision_summary = payload.decision_summary.strip()
        dec.decision_justification = payload.decision_justification.strip()
        dec.rejection_reason_category = payload.rejection_reason_category
        dec.policy_clause_reference = payload.policy_clause_reference
        dec.customer_facing_explanation = payload.customer_facing_explanation
        dec.approved_amount_paise = payload.approved_amount_paise
        dec.deductible_paise = payload.deductible_paise
        dec.authority_reference = payload.authority_reference

        for ev_in in payload.evidence:
            self.db.add(
                MotorClaimDecisionEvidence(
                    decision_id=dec.id,
                    evidence_category=ev_in.evidence_category,
                    document_id=ev_in.document_id,
                    assessment_evidence_id=ev_in.assessment_evidence_id,
                    fraud_investigation_reference=ev_in.fraud_investigation_reference,
                    policy_document_reference=ev_in.policy_document_reference,
                    description=ev_in.description.strip(),
                    added_by=staff.user_id,
                )
            )

        self.db.add(
            MotorClaimDecisionEvent(
                decision_id=dec.id,
                claim_id=claim.id,
                actor_user_id=staff.user_id,
                actor_role=staff.role,
                event_type=event_type,
                previous_status=dec.decision_status,
                new_status=dec.decision_status,
                reason=f"Decision draft ({dec.decision_type})",
                request_id=request_id,
                metadata_json={"version": dec.decision_version},
            )
        )
        if dec.decision_status == "APPROVED_BY_REVIEWER":
            await self._publish_customer_event(
                claim=claim,
                new_status="approved",
                description="An authorised claim approval has been recorded.",
                dedup_key=f"dec:{dec.id}:approved",
            )
        elif dec.decision_status == "REJECTED_BY_REVIEWER":
            await self._publish_customer_event(
                claim=claim,
                new_status="rejected",
                description="An authorised claim decision has been recorded.",
                dedup_key=f"dec:{dec.id}:rejected",
            )
        elif dec.decision_status == "RETURNED_FOR_CLARIFICATION":
            await self._publish_customer_event(
                claim=claim,
                new_status="documents_required",
                description="Additional supporting documents or clarification are required.",
                dedup_key=f"dec:{dec.id}:clarification",
            )
        elif dec.decision_status == "REFERRED_TO_INSURER":
            await self._publish_customer_event(
                claim=claim,
                new_status="under_review",
                description="Your claim has been referred to the insurer for final decision.",
                dedup_key=f"dec:{dec.id}:insurer_ref",
            )
        else:
            await self._publish_customer_event(
                claim=claim,
                new_status="under_review",
                description="Your claim remains under authorised review.",
                dedup_key=f"dec:{dec.id}:review",
            )

        await self.db.commit()
        await self.db.refresh(dec)
        return await self._serialize_decision(dec)

    async def submit_decision(
        self,
        staff: StaffPrincipal,
        decision_id: UUID,
        payload: DecisionSubmitRequest,
        *,
        request_id: str | None = None,
    ) -> MotorClaimDecisionResponse:
        if not payload.confirm_decision:
            raise AppError(
                "CONFIRMATION_REQUIRED",
                "Explicit confirmation is required to submit a claim decision.",
                status.HTTP_400_BAD_REQUEST,
            )

        prof = await self._get_staff_profile(staff.user_id)
        dec = await self.db.scalar(
            select(MotorClaimDecisionRecord).where(MotorClaimDecisionRecord.id == decision_id)
        )
        if dec is None:
            raise AppError("DECISION_NOT_FOUND", "Decision record not found.", status.HTTP_404_NOT_FOUND)
        if dec.decision_status not in EDITABLE_DECISION_STATUSES:
            raise AppError(
                "DECISION_ALREADY_SUBMITTED",
                "This decision has already been submitted.",
                status.HTTP_409_CONFLICT,
            )

        if payload.decision_type is not None:
            dec.decision_type = payload.decision_type
        if payload.decision_summary is not None:
            dec.decision_summary = payload.decision_summary.strip()
        if payload.decision_justification is not None:
            dec.decision_justification = payload.decision_justification.strip()
        if payload.approved_amount_paise is not None:
            dec.approved_amount_paise = payload.approved_amount_paise

        if len(dec.decision_summary) < 10 or len(dec.decision_justification) < 10:
            raise AppError(
                "DECISION_JUSTIFICATION_REQUIRED",
                "Decision summary and detailed justification (min 10 chars each) are required.",
                status.HTTP_422_UNPROCESSABLE_ENTITY,
            )

        claim = await self.db.scalar(select(Claim).where(Claim.id == dec.claim_id))
        if claim is None:
            raise AppError("CLAIM_NOT_FOUND", "Claim not found.", status.HTTP_404_NOT_FOUND)

        # Authority & type validation
        if dec.decision_type == "APPROVE":
            if dec.approved_amount_paise is None or dec.approved_amount_paise <= 0:
                raise AppError(
                    "APPROVED_AMOUNT_REQUIRED",
                    "A positive approved_amount_paise is required for APPROVE decisions.",
                    status.HTTP_422_UNPROCESSABLE_ENTITY,
                )
            if prof.claims_authority_limit_paise <= 0 or dec.approved_amount_paise > prof.claims_authority_limit_paise:
                raise AppError(
                    "AUTHORITY_LIMIT_EXCEEDED",
                    "Approved amount exceeds your delegated claims authority limit. Escalate or refer to insurer.",
                    status.HTTP_403_FORBIDDEN,
                )
        elif dec.decision_type == "REJECT":
            if not dec.rejection_reason_category or not dec.policy_clause_reference:
                raise AppError(
                    "REJECTION_BASIS_REQUIRED",
                    "Rejection reason category and applicable policy clause reference are required for REJECT.",
                    status.HTTP_422_UNPROCESSABLE_ENTITY,
                )

        # Supersede prior submitted decision if creating a newer version
        if dec.previous_decision_id is not None:
            prev_dec = await self.db.scalar(
                select(MotorClaimDecisionRecord).where(MotorClaimDecisionRecord.id == dec.previous_decision_id)
            )
            if prev_dec is not None and prev_dec.decision_status != "SUPERSEDED":
                prev_old = prev_dec.decision_status
                prev_dec.decision_status = "SUPERSEDED"
                self.db.add(
                    MotorClaimDecisionEvent(
                        decision_id=prev_dec.id,
                        claim_id=claim.id,
                        actor_user_id=staff.user_id,
                        actor_role=staff.role,
                        event_type="decision_superseded",
                        previous_status=prev_old,
                        new_status="SUPERSEDED",
                        reason=f"Superseded by version {dec.decision_version}",
                        request_id=request_id,
                        metadata_json={"new_decision_id": str(dec.id)},
                    )
                )

        prev_status = dec.decision_status
        now = datetime.now(UTC)
        dec.submitted_at = now

        if dec.decision_type == "APPROVE":
            if (dec.approved_amount_paise or 0) > MAKER_CHECKER_THRESHOLD_PAISE:
                dec.decision_status = "PENDING_APPROVAL"
                claim.internal_status = "decision_pending"
            else:
                dec.decision_status = "APPROVED_BY_REVIEWER"
                claim.internal_status = "approved"
        elif dec.decision_type == "REJECT":
            dec.decision_status = "REJECTED_BY_REVIEWER"
            claim.internal_status = "rejected"
        elif dec.decision_type == "RETURN_FOR_CLARIFICATION":
            dec.decision_status = "RETURNED_FOR_CLARIFICATION"
            claim.internal_status = "documents_pending"
        elif dec.decision_type == "REFER_TO_INSURER":
            dec.decision_status = "REFERRED_TO_INSURER"
            claim.internal_status = "decision_pending"
            self.db.add(
                InsurerDecisionRecord(
                    claim_id=claim.id,
                    internal_decision_id=dec.id,
                    insurer_reference=f"INS-REF-{uuid4().hex[:8].upper()}",
                    insurer_decision_status="REFERRED_PENDING_RESPONSE",
                )
            )
        elif dec.decision_type == "ESCALATE":
            dec.decision_status = "ESCALATED"
            claim.internal_status = "escalated"
        elif dec.decision_type == "REFER_TO_FRAUD_REVIEW":
            dec.decision_status = "ESCALATED"
            claim.internal_status = "fraud_review_pending"
        else:
            dec.decision_status = "PENDING_APPROVAL"

        self.db.add(
            MotorClaimDecisionEvent(
                decision_id=dec.id,
                claim_id=claim.id,
                actor_user_id=staff.user_id,
                actor_role=staff.role,
                event_type="decision_submitted",
                previous_status=prev_status,
                new_status=dec.decision_status,
                reason=f"{dec.decision_type}: {dec.decision_summary[:120]}",
                request_id=request_id,
                metadata_json={"approved_amount_paise": dec.approved_amount_paise},
            )
        )
        self.db.add(
            StaffAuditLog(
                actor_id=staff.user_id,
                actor_role=staff.role,
                action="motor_claim_decision.submitted",
                resource_type="motor_claim_decision",
                resource_id=str(dec.id),
                details_json={
                    "decision_reference": dec.decision_reference,
                    "decision_type": dec.decision_type,
                    "decision_status": dec.decision_status,
                    "claim_id": str(claim.id),
                },
            )
        )

        if dec.decision_status == "APPROVED_BY_REVIEWER":
            await self._publish_customer_event(
                claim=claim,
                new_status="approved",
                description="An authorised claim approval has been recorded.",
                dedup_key=f"dec:{dec.id}:approved",
            )
        elif dec.decision_status == "REJECTED_BY_REVIEWER":
            await self._publish_customer_event(
                claim=claim,
                new_status="rejected",
                description="An authorised claim decision has been recorded.",
                dedup_key=f"dec:{dec.id}:rejected",
            )
        elif dec.decision_status == "RETURNED_FOR_CLARIFICATION":
            await self._publish_customer_event(
                claim=claim,
                new_status="documents_required",
                description="Additional supporting documents or clarification are required.",
                dedup_key=f"dec:{dec.id}:clarification",
            )
        elif dec.decision_status == "REFERRED_TO_INSURER":
            await self._publish_customer_event(
                claim=claim,
                new_status="under_review",
                description="Your claim has been referred to the insurer for final decision.",
                dedup_key=f"dec:{dec.id}:insurer_ref",
            )
        else:
            await self._publish_customer_event(
                claim=claim,
                new_status="under_review",
                description="Your claim remains under authorised review.",
                dedup_key=f"dec:{dec.id}:review",
            )

        await self.db.commit()
        await self.db.refresh(dec)
        return await self._serialize_decision(dec)

    async def approve_pending_decision(
        self,
        staff: StaffPrincipal,
        decision_id: UUID,
        payload: DecisionApprovalRequest,
        *,
        request_id: str | None = None,
    ) -> MotorClaimDecisionResponse:
        """Maker-checker second approval by a different authorised reviewer."""
        prof = await self._get_staff_profile(staff.user_id)
        dec = await self.db.scalar(
            select(MotorClaimDecisionRecord).where(MotorClaimDecisionRecord.id == decision_id)
        )
        if dec is None:
            raise AppError("DECISION_NOT_FOUND", "Decision record not found.", status.HTTP_404_NOT_FOUND)
        if dec.decision_status != "PENDING_APPROVAL":
            raise AppError(
                "INVALID_APPROVAL_STATE",
                "Only decisions in PENDING_APPROVAL status can receive second approval.",
                status.HTTP_400_BAD_REQUEST,
            )
        if dec.reviewer_user_id == staff.user_id:
            raise AppError(
                "SEPARATION_OF_DUTIES_VIOLATION",
                "Maker-checker policy prohibits approving your own decision.",
                status.HTTP_403_FORBIDDEN,
            )
        if dec.approved_amount_paise and (
            prof.claims_authority_limit_paise <= 0 or dec.approved_amount_paise > prof.claims_authority_limit_paise
        ):
            raise AppError(
                "AUTHORITY_LIMIT_EXCEEDED",
                "Approved amount exceeds second approver's authority limit.",
                status.HTTP_403_FORBIDDEN,
            )

        claim = await self.db.scalar(select(Claim).where(Claim.id == dec.claim_id))
        if claim is None:
            raise AppError("CLAIM_NOT_FOUND", "Claim not found.", status.HTTP_404_NOT_FOUND)

        dec.decision_status = "APPROVED_BY_REVIEWER"
        claim.internal_status = "approved"
        await self._publish_customer_event(
            claim=claim,
            new_status="approved",
            description="An authorised claim approval has been recorded.",
            dedup_key=f"dec:{dec.id}:second_approved",
        )
        self.db.add(
            MotorClaimDecisionApproval(
                decision_id=dec.id,
                approver_user_id=staff.user_id,
                approval_status="APPROVED",
                approval_reason=payload.approval_reason.strip(),
            )
        )
        self.db.add(
            MotorClaimDecisionEvent(
                decision_id=dec.id,
                claim_id=claim.id,
                actor_user_id=staff.user_id,
                actor_role=staff.role,
                event_type="decision_second_approved",
                previous_status="PENDING_APPROVAL",
                new_status="APPROVED_BY_REVIEWER",
                reason=payload.approval_reason.strip(),
                request_id=request_id,
                metadata_json={},
            )
        )
        self.db.add(
            StaffNotification(
                staff_id=dec.reviewer_user_id,
                title="Claim Decision Approved",
                body=f"Decision {dec.decision_reference} received second approval.",
                category="claim",
                severity="info",
                related_entity_type="motor_claim_decision",
                related_entity_id=dec.id,
            )
        )
        await self.db.commit()
        await self.db.refresh(dec)
        return await self._serialize_decision(dec)

    async def return_decision(
        self,
        staff: StaffPrincipal,
        decision_id: UUID,
        payload: DecisionReturnRequest,
        *,
        request_id: str | None = None,
    ) -> MotorClaimDecisionResponse:
        dec = await self.db.scalar(
            select(MotorClaimDecisionRecord).where(MotorClaimDecisionRecord.id == decision_id)
        )
        if dec is None:
            raise AppError("DECISION_NOT_FOUND", "Decision record not found.", status.HTTP_404_NOT_FOUND)
        prev = dec.decision_status
        dec.decision_status = "RETURNED_FOR_CLARIFICATION"

        self.db.add(
            MotorClaimDecisionEvent(
                decision_id=dec.id,
                claim_id=dec.claim_id,
                actor_user_id=staff.user_id,
                actor_role=staff.role,
                event_type="decision_returned",
                previous_status=prev,
                new_status="RETURNED_FOR_CLARIFICATION",
                reason=payload.reason.strip(),
                request_id=request_id,
                metadata_json={},
            )
        )
        self.db.add(
            StaffNotification(
                staff_id=dec.reviewer_user_id,
                title="Decision Returned for Clarification",
                body=f"Decision {dec.decision_reference} returned: {payload.reason}",
                category="claim",
                severity="warning",
                related_entity_type="motor_claim_decision",
                related_entity_id=dec.id,
            )
        )
        await self.db.commit()
        await self.db.refresh(dec)
        return await self._serialize_decision(dec)

    async def refer_to_insurer(
        self,
        staff: StaffPrincipal,
        decision_id: UUID,
        payload: InsurerReferralRequest,
        *,
        request_id: str | None = None,
    ) -> MotorClaimDecisionResponse:
        dec = await self.db.scalar(
            select(MotorClaimDecisionRecord).where(MotorClaimDecisionRecord.id == decision_id)
        )
        if dec is None:
            raise AppError("DECISION_NOT_FOUND", "Decision record not found.", status.HTTP_404_NOT_FOUND)
        prev = dec.decision_status
        dec.decision_type = "REFER_TO_INSURER"
        dec.decision_status = "REFERRED_TO_INSURER"

        ref = payload.insurer_reference or f"INS-REF-{uuid4().hex[:8].upper()}"
        self.db.add(
            InsurerDecisionRecord(
                claim_id=dec.claim_id,
                internal_decision_id=dec.id,
                insurer_reference=ref,
                insurer_decision_status="REFERRED_PENDING_RESPONSE",
            )
        )
        self.db.add(
            MotorClaimDecisionEvent(
                decision_id=dec.id,
                claim_id=dec.claim_id,
                actor_user_id=staff.user_id,
                actor_role=staff.role,
                event_type="decision_referred_to_insurer",
                previous_status=prev,
                new_status="REFERRED_TO_INSURER",
                reason=payload.reason.strip(),
                request_id=request_id,
                metadata_json={"insurer_reference": ref},
            )
        )
        await self.db.commit()
        await self.db.refresh(dec)
        return await self._serialize_decision(dec)

    async def get_history(self, claim_id: UUID) -> list[MotorClaimDecisionResponse]:
        rows = (
            await self.db.scalars(
                select(MotorClaimDecisionRecord)
                .where(MotorClaimDecisionRecord.claim_id == claim_id)
                .order_by(MotorClaimDecisionRecord.decision_version.desc())
            )
        ).all()
        return [await self._serialize_decision(r) for r in rows]

    async def get_decision_detail(self, decision_id: UUID) -> MotorClaimDecisionResponse:
        dec = await self.db.scalar(
            select(MotorClaimDecisionRecord).where(MotorClaimDecisionRecord.id == decision_id)
        )
        if dec is None:
            raise AppError("DECISION_NOT_FOUND", "Decision record not found.", status.HTTP_404_NOT_FOUND)
        return await self._serialize_decision(dec)

    async def get_insurer_decision(self, claim_id: UUID) -> list[InsurerDecisionResponse]:
        rows = (
            await self.db.scalars(
                select(InsurerDecisionRecord)
                .where(InsurerDecisionRecord.claim_id == claim_id)
                .order_by(InsurerDecisionRecord.created_at.desc())
            )
        ).all()
        return [
            InsurerDecisionResponse(
                id=r.id,
                claim_id=r.claim_id,
                internal_decision_id=r.internal_decision_id,
                insurer_reference=r.insurer_reference,
                insurer_decision_status=r.insurer_decision_status,
                insurer_response_reference=r.insurer_response_reference,
                received_at=r.received_at,
                verified_at=r.verified_at,
            )
            for r in rows
        ]
