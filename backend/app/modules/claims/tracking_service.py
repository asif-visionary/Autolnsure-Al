"""Customer-facing Claim Tracking & Verified Status Timeline Service."""

from __future__ import annotations

from datetime import datetime
from typing import Any
from uuid import UUID

from fastapi import status
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import AppError
from app.core.security import CurrentPrincipal
from app.modules.claims.models import (
    ClaimDecision,
    ClaimEvent,
    ClaimInformationRequest,
    ClaimSettlement,
)
from app.modules.dashboard.models import Claim
from app.modules.dashboard.status_mappings import (
    INTERNAL_TO_CUSTOMER_CLAIM_STATUS,
    get_customer_status_display,
)
from app.modules.motor.decisions.models import InsurerDecisionRecord, MotorClaimDecisionRecord
from app.modules.payments.finance_models import FinanceSettlementInstruction


class CustomerTrackingEventResponse(BaseModel):
    event_id: UUID
    claim_id: UUID
    claim_reference: str
    customer_visible_status: str
    status_label: str
    customer_visible_description: str
    occurred_at: datetime
    verified_at: datetime
    source: str


class CustomerVerifiedDecisionSummary(BaseModel):
    decision_reference: str
    decision_status: str
    status_label: str
    customer_facing_explanation: str | None
    approved_amount_paise: int | None
    currency: str
    decided_at: datetime | None
    insurer_reference: str | None = None
    insurer_status: str | None = None


class CustomerClaimTrackingResponse(BaseModel):
    claim_id: UUID
    claim_reference: str
    insurance_type: str
    submitted_at: datetime | None
    customer_visible_status: str
    status_label: str
    status_description: str
    last_verified_at: datetime
    next_action_required: bool
    next_action_description: str | None
    next_action_route: str | None
    timeline: list[CustomerTrackingEventResponse]
    verified_decision: CustomerVerifiedDecisionSummary | None
    settlement_summary: dict[str, Any] | None


class CustomerClaimTrackingService:
    def __init__(self, db: AsyncSession) -> None:
        self.db = db

    async def _get_owned_claim(self, principal: CurrentPrincipal, claim_id: UUID) -> Claim:
        claim = await self.db.scalar(
            select(Claim).where(
                Claim.id == claim_id,
                Claim.customer_id == principal.user_id,
            )
        )
        if claim is None:
            raise AppError("CLAIM_NOT_FOUND", "Claim not found.", status.HTTP_404_NOT_FOUND)
        return claim

    def _to_event_dto(self, ev: ClaimEvent, claim_ref: str) -> CustomerTrackingEventResponse:
        cust_status = INTERNAL_TO_CUSTOMER_CLAIM_STATUS.get(
            ev.new_status or "", ev.new_status or "under_review"
        )
        disp = get_customer_status_display(cust_status)
        return CustomerTrackingEventResponse(
            event_id=ev.id,
            claim_id=ev.claim_id,
            claim_reference=claim_ref,
            customer_visible_status=cust_status,
            status_label=disp["label"],
            customer_visible_description=ev.description,
            occurred_at=ev.created_at,
            verified_at=ev.created_at,
            source=ev.source,
        )

    async def get_tracking_history(
        self, principal: CurrentPrincipal, claim_id: UUID
    ) -> list[CustomerTrackingEventResponse]:
        claim = await self._get_owned_claim(principal, claim_id)
        events = (
            await self.db.scalars(
                select(ClaimEvent)
                .where(
                    ClaimEvent.claim_id == claim.id,
                    ClaimEvent.customer_id == principal.user_id,
                    ClaimEvent.is_customer_visible.is_(True),
                )
                .order_by(ClaimEvent.created_at.asc())
            )
        ).all()
        return [self._to_event_dto(ev, claim.claim_number) for ev in events]

    async def get_tracking_detail(
        self, principal: CurrentPrincipal, claim_id: UUID
    ) -> CustomerClaimTrackingResponse:
        claim = await self._get_owned_claim(principal, claim_id)
        timeline = await self.get_tracking_history(principal, claim_id)

        # Derive authoritative customer status from latest verified event or mapped internal status
        mapped_status = INTERNAL_TO_CUSTOMER_CLAIM_STATUS.get(claim.internal_status, "under_review")
        if timeline:
            latest_ev = timeline[-1]
            # Never show approved/rejected/settled unless corresponding authoritative record exists
            latest_status = latest_ev.customer_visible_status
            last_verified_at = latest_ev.verified_at
        else:
            latest_status = mapped_status
            last_verified_at = claim.submitted_at or claim.updated_at

        # Verify authoritative decision & settlement before projecting terminal decision statuses
        verified_dec: CustomerVerifiedDecisionSummary | None = None
        auth_dec = await self.db.scalar(
            select(MotorClaimDecisionRecord)
            .where(
                MotorClaimDecisionRecord.claim_id == claim.id,
                MotorClaimDecisionRecord.decision_status.in_(
                    ("APPROVED_BY_REVIEWER", "REJECTED_BY_REVIEWER", "REFERRED_TO_INSURER")
                ),
            )
            .order_by(MotorClaimDecisionRecord.decision_version.desc())
        )
        legacy_dec = await self.db.scalar(
            select(ClaimDecision)
            .where(
                ClaimDecision.claim_id == claim.id,
                ClaimDecision.decision_type.in_(("approved", "partially_approved", "rejected")),
            )
            .order_by(ClaimDecision.decision_date.desc())
        )

        if auth_dec is not None:
            ins_rec = await self.db.scalar(
                select(InsurerDecisionRecord)
                .where(InsurerDecisionRecord.internal_decision_id == auth_dec.id)
                .order_by(InsurerDecisionRecord.created_at.desc())
            )
            if auth_dec.decision_status == "APPROVED_BY_REVIEWER":
                dec_label = "Claim Approved"
                latest_status = "approved"
            elif auth_dec.decision_status == "REJECTED_BY_REVIEWER":
                dec_label = "Claim Rejected"
                latest_status = "rejected"
            else:
                dec_label = "Decision Pending (Referred to Insurer)"
                if latest_status in ("approved", "rejected"):
                    latest_status = "under_review"
            verified_dec = CustomerVerifiedDecisionSummary(
                decision_reference=auth_dec.decision_reference,
                decision_status=auth_dec.decision_status,
                status_label=dec_label,
                customer_facing_explanation=auth_dec.customer_facing_explanation,
                approved_amount_paise=auth_dec.approved_amount_paise
                if auth_dec.decision_status == "APPROVED_BY_REVIEWER"
                else None,
                currency=auth_dec.currency,
                decided_at=auth_dec.submitted_at,
                insurer_reference=ins_rec.insurer_reference if ins_rec else None,
                insurer_status=ins_rec.insurer_decision_status if ins_rec else None,
            )
        elif legacy_dec is not None:
            latest_status = legacy_dec.decision_type
            verified_dec = CustomerVerifiedDecisionSummary(
                decision_reference=legacy_dec.decision_reference or str(legacy_dec.id)[:8].upper(),
                decision_status=legacy_dec.decision_type.upper(),
                status_label=get_customer_status_display(legacy_dec.decision_type)["label"],
                customer_facing_explanation=legacy_dec.customer_visible_reason,
                approved_amount_paise=legacy_dec.approved_amount_paise,
                currency=legacy_dec.currency,
                decided_at=legacy_dec.decision_date,
            )
        elif latest_status in ("approved", "partially_approved", "rejected"):
            # Safety guard: never display approval/rejection without verified decision record
            latest_status = "under_review"

        settlement = await self.db.scalar(
            select(ClaimSettlement)
            .where(ClaimSettlement.claim_id == claim.id)
            .order_by(ClaimSettlement.created_at.desc())
        )
        settlement_summary: dict[str, Any] | None = None
        if settlement is not None:
            settlement_summary = {
                "settlement_reference": settlement.settlement_reference,
                "settlement_status": settlement.settlement_status,
                "settled_amount_paise": settlement.net_payable_paise if settlement.settlement_status in {"settled", "partially_settled"} else 0,
                "currency": settlement.currency,
                "settled_at": settlement.paid_at.isoformat() if settlement.paid_at else None,
            }
            if settlement.settlement_status == "settled":
                latest_status = "settled"
        else:
            fin_inst = await self.db.scalar(
                select(FinanceSettlementInstruction)
                .where(FinanceSettlementInstruction.claim_id == claim.id)
                .order_by(FinanceSettlementInstruction.created_at.desc())
            )
            if fin_inst is not None and fin_inst.settlement_status in {
                "PAYMENT_INITIATED",
                "PROCESSING",
                "FAILED",
                "RETURNED",
                "REVERSED",
                "PARTIALLY_SETTLED",
                "SETTLED",
            }:
                cust_status_map = {
                    "PAYMENT_INITIATED": "settlement_processing",
                    "PROCESSING": "settlement_processing",
                    "FAILED": "payment_failed",
                    "RETURNED": "payment_failed",
                    "REVERSED": "payment_failed",
                    "PARTIALLY_SETTLED": "partially_settled",
                    "SETTLED": "settled",
                }
                settlement_summary = {
                    "settlement_reference": fin_inst.settlement_reference,
                    "settlement_status": cust_status_map.get(fin_inst.settlement_status, "settlement_pending"),
                    "settled_amount_paise": fin_inst.paid_amount_paise if fin_inst.settlement_status in {"SETTLED", "PARTIALLY_SETTLED"} else 0,
                    "currency": fin_inst.currency,
                    "settled_at": fin_inst.settled_at.isoformat() if fin_inst.settled_at else None,
                }
        if settlement is None and latest_status in ("settled", "settlement_in_progress", "partially_settled"):
            latest_status = "approved" if verified_dec and verified_dec.decision_status == "APPROVED_BY_REVIEWER" else "under_review"

        open_info_req = await self.db.scalar(
            select(ClaimInformationRequest)
            .where(
                ClaimInformationRequest.claim_id == claim.id,
                ClaimInformationRequest.status == "open",
            )
            .order_by(ClaimInformationRequest.created_at.desc())
        )
        next_action_required = latest_status in ("documents_required", "additional_info_requested") or (
            open_info_req is not None
        )
        next_action_desc = None
        next_action_route = None
        if open_info_req is not None:
            next_action_desc = open_info_req.request_description
            next_action_route = f"/claims/{claim.id}"
        elif latest_status in ("documents_required", "additional_info_requested"):
            next_action_desc = "Please upload the requested supporting documents or respond to the clarification request."
            next_action_route = f"/claims/{claim.id}"

        disp = get_customer_status_display(latest_status)
        return CustomerClaimTrackingResponse(
            claim_id=claim.id,
            claim_reference=claim.claim_number,
            insurance_type="motor",
            submitted_at=claim.submitted_at,
            customer_visible_status=latest_status,
            status_label=disp["label"],
            status_description=disp["description"],
            last_verified_at=last_verified_at,
            next_action_required=next_action_required,
            next_action_description=next_action_desc,
            next_action_route=next_action_route,
            timeline=timeline,
            verified_decision=verified_dec,
            settlement_summary=settlement_summary,
        )
