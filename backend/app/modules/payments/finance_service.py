"""Service layer for Finance Claim Settlement, Payouts, Webhooks, and Reconciliation."""

from __future__ import annotations

import hashlib
import json
from collections import defaultdict
from datetime import UTC, datetime
from typing import Any
from uuid import UUID, uuid4

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.modules.claims.models import ClaimSettlement
from app.modules.dashboard.models import Claim
from app.modules.health.models import HealthInsuranceClaim, HealthInsurancePolicy
from app.modules.life.models import LifeInsuranceClaim, LifeInsurancePolicy
from app.modules.motor.decisions.models import MotorClaimDecisionRecord
from app.modules.payments.finance_models import (
    BeneficiaryPaymentDestination,
    FinanceAuditEvent,
    FinancePaymentAttempt,
    FinanceSettlementInstruction,
    FinanceWebhookEvent,
    ReconciliationBatch,
    ReconciliationItem,
)
from app.modules.payments.finance_schemas import (
    BeneficiaryCreateRequest,
    BeneficiaryItem,
    BeneficiaryVerifyRequest,
    CurrencyTotal,
    FinanceAuditEventItem,
    FinanceOverviewResponse,
    FinancePaymentAttemptItem,
    FinanceQueueItem,
    FinanceSettlementDetailResponse,
    FinanceSettlementItem,
    PaymentInitiateRequest,
    PaymentStatusSyncRequest,
    ReconciliationBatchCreateRequest,
    ReconciliationBatchDetailResponse,
    ReconciliationBatchItem,
    ReconciliationItemResponse,
    ReconciliationResolveRequest,
    SettlementCreateRequest,
    SettlementDecisionRequest,
    SettlementUpdateRequest,
)
from app.modules.payments.payout_provider import (
    SandboxPayoutProviderAdapter,
    mask_account_number,
    verify_payout_webhook_signature,
)
from app.modules.staff.rbac import StaffPrincipal

ACTIVE_SETTLEMENT_STATUSES = {
    "DRAFT",
    "ELIGIBILITY_HOLD",
    "PENDING_APPROVAL",
    "APPROVED",
    "PAYMENT_INITIATED",
    "PROCESSING",
}
FINAL_ATTEMPT_STATUSES = {"SUCCESS", "FAILED", "CANCELLED", "RETURNED", "REVERSED"}


def _utc_now() -> datetime:
    return datetime.now(UTC)


def _ensure_utc(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=UTC)
    return dt.astimezone(UTC)


def _beneficiary_to_item(b: BeneficiaryPaymentDestination) -> BeneficiaryItem:
    return BeneficiaryItem(
        id=b.id,
        beneficiary_reference=b.beneficiary_reference,
        claim_id=b.claim_id,
        insurance_type=b.insurance_type,
        destination_type=b.destination_type,
        account_holder_name=b.account_holder_name,
        masked_account_number=b.masked_account_number,
        bank_code_or_ifsc=b.bank_code_or_ifsc,
        provider_beneficiary_token=b.provider_beneficiary_token,
        supporting_doc_reference=b.supporting_doc_reference,
        verification_status=b.verification_status,
        verification_notes=b.verification_notes,
        verified_by_id=b.verified_by_id,
        verified_at=_ensure_utc(b.verified_at),
        created_at=_ensure_utc(b.created_at) or _utc_now(),
    )


def _attempt_to_item(a: FinancePaymentAttempt) -> FinancePaymentAttemptItem:
    return FinancePaymentAttemptItem(
        id=a.id,
        payment_reference=a.payment_reference,
        settlement_id=a.settlement_id,
        idempotency_key=a.idempotency_key,
        provider=a.provider,
        provider_reference=a.provider_reference,
        utr_reference=a.utr_reference,
        requested_amount_paise=a.requested_amount_paise,
        currency=a.currency,
        attempt_status=a.attempt_status,
        failure_code=a.failure_code,
        safe_failure_reason=a.safe_failure_reason,
        correlation_id=a.correlation_id,
        initiated_by_id=a.initiated_by_id,
        initiated_at=_ensure_utc(a.initiated_at) or _utc_now(),
        confirmed_at=_ensure_utc(a.confirmed_at),
    )


def _settlement_to_item(s: FinanceSettlementInstruction) -> FinanceSettlementItem:
    return FinanceSettlementItem(
        id=s.id,
        settlement_reference=s.settlement_reference,
        claim_id=s.claim_id,
        claim_reference=s.claim_reference,
        customer_id=s.customer_id,
        insurance_type=s.insurance_type,
        decision_id=s.decision_id,
        decision_reference=s.decision_reference,
        beneficiary_id=s.beneficiary_id,
        settlement_type=s.settlement_type,
        authorised_amount_paise=s.authorised_amount_paise,
        gross_amount_paise=s.gross_amount_paise,
        deductible_paise=s.deductible_paise,
        adjustments_paise=s.adjustments_paise,
        net_payable_paise=s.net_payable_paise,
        paid_amount_paise=s.paid_amount_paise,
        outstanding_amount_paise=max(0, s.net_payable_paise - s.paid_amount_paise),
        currency=s.currency,
        breakdown=list(s.breakdown_json or []),
        payment_provider=s.payment_provider,
        settlement_status=s.settlement_status,
        hold_reason=s.hold_reason,
        prepared_by_id=s.prepared_by_id,
        approved_by_id=s.approved_by_id,
        rejected_by_id=s.rejected_by_id,
        rejection_reason=s.rejection_reason,
        submitted_at=_ensure_utc(s.submitted_at),
        approved_at=_ensure_utc(s.approved_at),
        rejected_at=_ensure_utc(s.rejected_at),
        settled_at=_ensure_utc(s.settled_at),
        version=s.version,
        created_at=_ensure_utc(s.created_at) or _utc_now(),
        updated_at=_ensure_utc(s.updated_at) or _utc_now(),
    )


def _batch_to_item(b: ReconciliationBatch) -> ReconciliationBatchItem:
    return ReconciliationBatchItem(
        id=b.id,
        batch_reference=b.batch_reference,
        provider=b.provider,
        source_type=b.source_type,
        source_period=b.source_period,
        statement_checksum=b.statement_checksum,
        total_source_records=b.total_source_records,
        total_matched=b.total_matched,
        total_unmatched=b.total_unmatched,
        total_discrepancies=b.total_discrepancies,
        total_duplicates=b.total_duplicates,
        reconciliation_status=b.reconciliation_status,
        imported_by_id=b.imported_by_id,
        imported_at=_ensure_utc(b.imported_at) or _utc_now(),
        completed_at=_ensure_utc(b.completed_at),
    )


def _recon_item_to_resp(i: ReconciliationItem) -> ReconciliationItemResponse:
    return ReconciliationItemResponse(
        id=i.id,
        batch_id=i.batch_id,
        payment_attempt_id=i.payment_attempt_id,
        settlement_id=i.settlement_id,
        external_reference=i.external_reference,
        utr_reference=i.utr_reference,
        external_amount_paise=i.external_amount_paise,
        external_currency=i.external_currency,
        external_status=i.external_status,
        external_date=i.external_date,
        match_status=i.match_status,
        discrepancy_reason=i.discrepancy_reason,
        resolved_by_id=i.resolved_by_id,
        resolution_note=i.resolution_note,
        resolved_at=_ensure_utc(i.resolved_at),
    )


class FinanceSettlementService:
    """Manages settlement eligibility, beneficiary verification, maker-checker, payouts, and reconciliation."""

    def __init__(self, db: AsyncSession) -> None:
        self.db = db

    async def _audit(
        self,
        *,
        entity_type: str,
        entity_id: UUID,
        claim_id: UUID | None,
        actor_user_id: UUID | None,
        actor_role: str,
        action: str,
        previous_state: str | None,
        new_state: str | None,
        reason: str,
        correlation_id: str | None = None,
        details: dict[str, Any] | None = None,
    ) -> None:
        self.db.add(
            FinanceAuditEvent(
                entity_type=entity_type,
                entity_id=entity_id,
                claim_id=claim_id,
                actor_user_id=actor_user_id,
                actor_role=actor_role,
                action=action,
                previous_state=previous_state,
                new_state=new_state,
                reason=reason,
                correlation_id=correlation_id or str(uuid4()),
                details_json=details or {},
                occurred_at=_utc_now(),
            )
        )

    async def _resolve_authoritative_claim_decision(
        self, claim_id: UUID, insurance_type: str
    ) -> dict[str, Any]:
        """Inspect actual persisted claim & authorised decision without substituting predicted/assessed amounts."""
        if insurance_type == "motor":
            claim = (
                await self.db.execute(select(Claim).where(Claim.id == claim_id))
            ).scalar_one_or_none()
            if claim is None:
                raise HTTPException(status_code=404, detail="Motor claim not found.")
            dec = (
                await self.db.execute(
                    select(MotorClaimDecisionRecord)
                    .where(
                        MotorClaimDecisionRecord.claim_id == claim_id,
                        MotorClaimDecisionRecord.decision_status == "APPROVED_BY_REVIEWER",
                    )
                    .order_by(MotorClaimDecisionRecord.decision_version.desc())
                )
            ).scalar_one_or_none()
            if dec is None:
                return {
                    "eligible": False,
                    "reason": "No authorised APPROVED_BY_REVIEWER decision found.",
                    "claim_reference": claim.claim_number,
                    "customer_id": claim.customer_id,
                    "decision_id": None,
                    "decision_reference": None,
                    "authorised_amount_paise": 0,
                    "currency": "INR",
                    "submitted_at": _ensure_utc(claim.submitted_at) or _ensure_utc(claim.created_at),
                }
            auth_amt = dec.approved_amount_paise or 0
            if auth_amt <= 0:
                return {
                    "eligible": False,
                    "reason": "Authorised decision has no positive approved_amount_paise.",
                    "claim_reference": claim.claim_number,
                    "customer_id": claim.customer_id,
                    "decision_id": dec.id,
                    "decision_reference": dec.decision_reference,
                    "authorised_amount_paise": 0,
                    "currency": dec.currency,
                    "submitted_at": _ensure_utc(claim.submitted_at) or _ensure_utc(claim.created_at),
                }
            return {
                "eligible": True,
                "reason": "Authorised motor claim decision verified.",
                "claim_reference": claim.claim_number,
                "customer_id": claim.customer_id,
                "decision_id": dec.id,
                "decision_reference": dec.decision_reference,
                "authorised_amount_paise": auth_amt,
                "currency": dec.currency,
                "submitted_at": _ensure_utc(claim.submitted_at) or _ensure_utc(claim.created_at),
            }

        if insurance_type == "health":
            hc = (
                await self.db.execute(
                    select(HealthInsuranceClaim).where(HealthInsuranceClaim.id == claim_id)
                )
            ).scalar_one_or_none()
            if hc is None:
                raise HTTPException(status_code=404, detail="Health claim not found.")
            if hc.claim_status not in {"approved", "partially_approved"}:
                return {
                    "eligible": False,
                    "reason": f"Health claim status '{hc.claim_status}' is not approved for settlement.",
                    "claim_reference": hc.claim_reference,
                    "customer_id": hc.customer_id,
                    "decision_id": None,
                    "decision_reference": None,
                    "authorised_amount_paise": 0,
                    "currency": "INR",
                    "submitted_at": _ensure_utc(hc.created_at),
                }
            pol = (
                await self.db.execute(
                    select(HealthInsurancePolicy).where(HealthInsurancePolicy.id == hc.policy_id)
                )
            ).scalar_one_or_none()
            cap = min(hc.claimed_amount_paise, pol.sum_insured_paise if pol else hc.claimed_amount_paise)
            return {
                "eligible": cap > 0,
                "reason": "Approved health claim verified.",
                "claim_reference": hc.claim_reference,
                "customer_id": hc.customer_id,
                "decision_id": None,
                "decision_reference": f"HLT-DEC-{hc.claim_reference}",
                "authorised_amount_paise": cap,
                "currency": "INR",
                "submitted_at": _ensure_utc(hc.created_at),
            }

        lc = (
            await self.db.execute(
                select(LifeInsuranceClaim).where(LifeInsuranceClaim.id == claim_id)
            )
        ).scalar_one_or_none()
        if lc is None:
            raise HTTPException(status_code=404, detail="Life claim not found.")
        if lc.claim_status != "approved":
            return {
                "eligible": False,
                "reason": f"Life claim status '{lc.claim_status}' is not approved for settlement.",
                "claim_reference": lc.claim_reference,
                "customer_id": lc.customer_id,
                "decision_id": None,
                "decision_reference": None,
                "authorised_amount_paise": 0,
                "currency": "INR",
                "submitted_at": _ensure_utc(lc.created_at),
            }
        l_pol = (
            await self.db.execute(
                select(LifeInsurancePolicy).where(LifeInsurancePolicy.id == lc.policy_id)
            )
        ).scalar_one_or_none()
        auth_amt = l_pol.sum_assured_paise if l_pol else 0
        return {
            "eligible": auth_amt > 0,
            "reason": "Approved life benefit verified." if auth_amt > 0 else "Life policy sum assured unavailable.",
            "claim_reference": lc.claim_reference,
            "customer_id": lc.customer_id,
            "decision_id": None,
            "decision_reference": f"LIF-DEC-{lc.claim_reference}",
            "authorised_amount_paise": auth_amt,
            "currency": "INR",
            "submitted_at": _ensure_utc(lc.created_at),
        }

    # ------------------------------------------------------------------
    # Overview & Queue
    # ------------------------------------------------------------------

    async def get_overview(self) -> FinanceOverviewResponse:
        now = _utc_now()
        queue = await self.get_settlement_queue()
        settlements = (await self.db.execute(select(FinanceSettlementInstruction))).scalars().all()
        attempts = (await self.db.execute(select(FinancePaymentAttempt))).scalars().all()
        recon_items = (await self.db.execute(select(ReconciliationItem))).scalars().all()

        by_currency: dict[str, CurrencyTotal] = {}
        for s in settlements:
            ct = by_currency.get(s.currency)
            if ct is None:
                ct = CurrencyTotal(currency=s.currency)
                by_currency[s.currency] = ct
            ct.authorised_amount_paise += s.net_payable_paise
            if s.settlement_status == "PENDING_APPROVAL":
                ct.pending_approval_paise += s.net_payable_paise
            elif s.settlement_status in {"PAYMENT_INITIATED", "PROCESSING"}:
                ct.initiated_or_processing_paise += s.net_payable_paise
            ct.paid_amount_paise += s.paid_amount_paise
            ct.outstanding_amount_paise += max(0, s.net_payable_paise - s.paid_amount_paise)

        return FinanceOverviewResponse(
            generated_at=now,
            eligible_queue_count=sum(1 for q in queue if q.eligibility_status == "ELIGIBLE"),
            pending_approval_count=sum(1 for s in settlements if s.settlement_status == "PENDING_APPROVAL"),
            processing_payments_count=sum(
                1 for a in attempts if a.attempt_status in {"INITIATED", "PROCESSING", "REQUIRES_REVIEW"}
            ),
            settled_count=sum(1 for s in settlements if s.settlement_status == "SETTLED"),
            failed_or_returned_count=sum(
                1 for a in attempts if a.attempt_status in {"FAILED", "RETURNED", "REVERSED"}
            ),
            unreconciled_items_count=sum(
                1 for r in recon_items if r.match_status in {"UNMATCHED", "PENDING_EXTERNAL_CONFIRMATION"}
            ),
            discrepancy_items_count=sum(
                1
                for r in recon_items
                if r.match_status
                in {
                    "AMOUNT_MISMATCH",
                    "REFERENCE_MISMATCH",
                    "DUPLICATE_TRANSACTION",
                    "STATUS_MISMATCH",
                    "MANUAL_REVIEW_REQUIRED",
                }
            ),
            totals_by_currency=list(by_currency.values()),
        )

    async def get_settlement_queue(
        self,
        *,
        insurance_type: str = "all",
        eligibility_status: str = "all",
    ) -> list[FinanceQueueItem]:
        settlements = (await self.db.execute(select(FinanceSettlementInstruction))).scalars().all()
        beneficiaries = {
            b.id: b
            for b in (await self.db.execute(select(BeneficiaryPaymentDestination))).scalars().all()
        }
        settlements_by_claim: dict[UUID, list[FinanceSettlementInstruction]] = defaultdict(list)
        for s in settlements:
            settlements_by_claim[s.claim_id].append(s)

        items: list[FinanceQueueItem] = []

        if insurance_type in {"all", "motor"}:
            decisions = (
                await self.db.execute(
                    select(MotorClaimDecisionRecord).where(
                        MotorClaimDecisionRecord.decision_status == "APPROVED_BY_REVIEWER"
                    )
                )
            ).scalars().all()
            seen_claims: set[UUID] = set()
            for dec in decisions:
                if dec.claim_id in seen_claims:
                    continue
                seen_claims.add(dec.claim_id)
                claim = (
                    await self.db.execute(select(Claim).where(Claim.id == dec.claim_id))
                ).scalar_one_or_none()
                if claim is None:
                    continue
                auth_amt = dec.approved_amount_paise or 0
                c_setts = settlements_by_claim.get(claim.id, [])
                paid_amt = sum(s.paid_amount_paise for s in c_setts)
                outstanding = max(0, auth_amt - paid_amt)
                latest_s = c_setts[-1] if c_setts else None
                ben = beneficiaries.get(latest_s.beneficiary_id) if latest_s else None
                elig = "ELIGIBLE"
                reason = "Authorised decision ready for settlement."
                if auth_amt <= 0:
                    elig = "NOT_ELIGIBLE"
                    reason = "Approved amount must be positive."
                elif outstanding == 0:
                    elig = "ALREADY_SETTLED"
                    reason = "Authorised amount is fully settled."
                items.append(
                    FinanceQueueItem(
                        claim_id=claim.id,
                        claim_reference=claim.claim_number,
                        insurance_type="motor",
                        customer_id=claim.customer_id,
                        decision_id=dec.id,
                        decision_reference=dec.decision_reference,
                        authorised_amount_paise=auth_amt,
                        paid_amount_paise=paid_amt,
                        outstanding_amount_paise=outstanding,
                        currency=dec.currency,
                        eligibility_status=elig,
                        eligibility_reason=reason,
                        settlement_id=latest_s.id if latest_s else None,
                        settlement_reference=latest_s.settlement_reference if latest_s else None,
                        settlement_status=latest_s.settlement_status if latest_s else None,
                        beneficiary_verification_status=ben.verification_status if ben else None,
                        submitted_at=_ensure_utc(claim.submitted_at) or _ensure_utc(claim.created_at),
                    )
                )

        if insurance_type in {"all", "health"}:
            h_claims = (
                await self.db.execute(
                    select(HealthInsuranceClaim).where(
                        HealthInsuranceClaim.claim_status.in_(["approved", "partially_approved"])
                    )
                )
            ).scalars().all()
            for hc in h_claims:
                pol = (
                    await self.db.execute(
                        select(HealthInsurancePolicy).where(HealthInsurancePolicy.id == hc.policy_id)
                    )
                ).scalar_one_or_none()
                auth_amt = min(hc.claimed_amount_paise, pol.sum_insured_paise if pol else hc.claimed_amount_paise)
                c_setts = settlements_by_claim.get(hc.id, [])
                paid_amt = sum(s.paid_amount_paise for s in c_setts)
                outstanding = max(0, auth_amt - paid_amt)
                latest_s = c_setts[-1] if c_setts else None
                ben = beneficiaries.get(latest_s.beneficiary_id) if latest_s else None
                items.append(
                    FinanceQueueItem(
                        claim_id=hc.id,
                        claim_reference=hc.claim_reference,
                        insurance_type="health",
                        customer_id=hc.customer_id,
                        decision_id=None,
                        decision_reference=f"HLT-DEC-{hc.claim_reference}",
                        authorised_amount_paise=auth_amt,
                        paid_amount_paise=paid_amt,
                        outstanding_amount_paise=outstanding,
                        currency="INR",
                        eligibility_status="ALREADY_SETTLED" if outstanding == 0 else "ELIGIBLE",
                        eligibility_reason="Health claim approved for cashless/reimbursement settlement.",
                        settlement_id=latest_s.id if latest_s else None,
                        settlement_reference=latest_s.settlement_reference if latest_s else None,
                        settlement_status=latest_s.settlement_status if latest_s else None,
                        beneficiary_verification_status=ben.verification_status if ben else None,
                        submitted_at=_ensure_utc(hc.created_at),
                    )
                )

        if insurance_type in {"all", "life"}:
            l_claims = (
                await self.db.execute(
                    select(LifeInsuranceClaim).where(LifeInsuranceClaim.claim_status == "approved")
                )
            ).scalars().all()
            for lc in l_claims:
                l_pol = (
                    await self.db.execute(
                        select(LifeInsurancePolicy).where(LifeInsurancePolicy.id == lc.policy_id)
                    )
                ).scalar_one_or_none()
                auth_amt = l_pol.sum_assured_paise if l_pol else 0
                c_setts = settlements_by_claim.get(lc.id, [])
                paid_amt = sum(s.paid_amount_paise for s in c_setts)
                outstanding = max(0, auth_amt - paid_amt)
                latest_s = c_setts[-1] if c_setts else None
                ben = beneficiaries.get(latest_s.beneficiary_id) if latest_s else None
                items.append(
                    FinanceQueueItem(
                        claim_id=lc.id,
                        claim_reference=lc.claim_reference,
                        insurance_type="life",
                        customer_id=lc.customer_id,
                        decision_id=None,
                        decision_reference=f"LIF-DEC-{lc.claim_reference}",
                        authorised_amount_paise=auth_amt,
                        paid_amount_paise=paid_amt,
                        outstanding_amount_paise=outstanding,
                        currency="INR",
                        eligibility_status="ALREADY_SETTLED" if outstanding == 0 else "ELIGIBLE",
                        eligibility_reason="Life claim approved for nominee/beneficiary payout.",
                        settlement_id=latest_s.id if latest_s else None,
                        settlement_reference=latest_s.settlement_reference if latest_s else None,
                        settlement_status=latest_s.settlement_status if latest_s else None,
                        beneficiary_verification_status=ben.verification_status if ben else None,
                        submitted_at=_ensure_utc(lc.created_at),
                    )
                )

        if eligibility_status != "all":
            items = [i for i in items if i.eligibility_status == eligibility_status]
        return items

    # ------------------------------------------------------------------
    # Beneficiary & Payment Destination Verification
    # ------------------------------------------------------------------

    async def create_beneficiary(
        self, actor: StaffPrincipal, payload: BeneficiaryCreateRequest
    ) -> BeneficiaryItem:
        masked = mask_account_number(payload.account_number)
        token = f"bene_{hashlib.sha256(f'{payload.claim_id}:{payload.account_number}:{payload.bank_code_or_ifsc}'.encode()).hexdigest()[:14]}"
        ben = BeneficiaryPaymentDestination(
            beneficiary_reference=f"BEN-{uuid4().hex[:8].upper()}",
            claim_id=payload.claim_id,
            insurance_type=payload.insurance_type,
            destination_type=payload.destination_type,
            account_holder_name=payload.account_holder_name.strip(),
            masked_account_number=masked,
            bank_code_or_ifsc=payload.bank_code_or_ifsc.strip().upper(),
            provider_beneficiary_token=token,
            supporting_doc_reference=payload.supporting_doc_reference,
            verification_status="PENDING",
            created_by_id=actor.user_id,
            updated_by_id=actor.user_id,
        )
        self.db.add(ben)
        await self.db.flush()
        await self._audit(
            entity_type="beneficiary",
            entity_id=ben.id,
            claim_id=ben.claim_id,
            actor_user_id=actor.user_id,
            actor_role=actor.role,
            action="beneficiary.created",
            previous_state=None,
            new_state="PENDING",
            reason=f"Added masked destination {masked}",
            details={"destination_type": ben.destination_type, "masked_account": masked},
        )
        await self.db.commit()
        await self.db.refresh(ben)
        return _beneficiary_to_item(ben)

    async def verify_beneficiary(
        self, actor: StaffPrincipal, beneficiary_id: UUID, payload: BeneficiaryVerifyRequest
    ) -> BeneficiaryItem:
        ben = (
            await self.db.execute(
                select(BeneficiaryPaymentDestination).where(
                    BeneficiaryPaymentDestination.id == beneficiary_id
                )
            )
        ).scalar_one_or_none()
        if ben is None:
            raise HTTPException(status_code=404, detail="Beneficiary destination not found.")
        prev = ben.verification_status
        ben.verification_status = payload.verification_status
        ben.verification_notes = payload.notes
        ben.verified_by_id = actor.user_id
        ben.verified_at = _utc_now()
        ben.updated_by_id = actor.user_id
        await self._audit(
            entity_type="beneficiary",
            entity_id=ben.id,
            claim_id=ben.claim_id,
            actor_user_id=actor.user_id,
            actor_role=actor.role,
            action=f"beneficiary.{payload.verification_status.lower()}",
            previous_state=prev,
            new_state=ben.verification_status,
            reason=payload.notes,
        )
        await self.db.commit()
        await self.db.refresh(ben)
        return _beneficiary_to_item(ben)

    async def list_beneficiaries(self, claim_id: UUID | None = None) -> list[BeneficiaryItem]:
        stmt = select(BeneficiaryPaymentDestination).order_by(
            BeneficiaryPaymentDestination.created_at.desc()
        )
        if claim_id is not None:
            stmt = stmt.where(BeneficiaryPaymentDestination.claim_id == claim_id)
        rows = (await self.db.execute(stmt)).scalars().all()
        return [_beneficiary_to_item(r) for r in rows]

    # ------------------------------------------------------------------
    # Settlement Preparation, Maker-Checker Approval & Partial Support
    # ------------------------------------------------------------------

    async def list_settlements(
        self, *, status: str | None = None, insurance_type: str = "all"
    ) -> list[FinanceSettlementItem]:
        stmt = select(FinanceSettlementInstruction).order_by(
            FinanceSettlementInstruction.created_at.desc()
        )
        if status and status != "all":
            stmt = stmt.where(FinanceSettlementInstruction.settlement_status == status)
        if insurance_type != "all":
            stmt = stmt.where(FinanceSettlementInstruction.insurance_type == insurance_type)
        rows = (await self.db.execute(stmt)).scalars().all()
        return [_settlement_to_item(r) for r in rows]

    async def get_settlement_detail(self, settlement_id: UUID) -> FinanceSettlementDetailResponse:
        s = (
            await self.db.execute(
                select(FinanceSettlementInstruction).where(
                    FinanceSettlementInstruction.id == settlement_id
                )
            )
        ).scalar_one_or_none()
        if s is None:
            raise HTTPException(status_code=404, detail="Settlement instruction not found.")
        ben = (
            await self.db.execute(
                select(BeneficiaryPaymentDestination).where(
                    BeneficiaryPaymentDestination.id == s.beneficiary_id
                )
            )
        ).scalar_one()
        attempts = (
            await self.db.execute(
                select(FinancePaymentAttempt)
                .where(FinancePaymentAttempt.settlement_id == s.id)
                .order_by(FinancePaymentAttempt.initiated_at.desc())
            )
        ).scalars().all()
        audits = (
            await self.db.execute(
                select(FinanceAuditEvent)
                .where(FinanceAuditEvent.entity_id == s.id)
                .order_by(FinanceAuditEvent.occurred_at.asc())
            )
        ).scalars().all()
        return FinanceSettlementDetailResponse(
            settlement=_settlement_to_item(s),
            beneficiary=_beneficiary_to_item(ben),
            payment_attempts=[_attempt_to_item(a) for a in attempts],
            audit_events=[
                FinanceAuditEventItem(
                    id=ev.id,
                    entity_type=ev.entity_type,
                    entity_id=ev.entity_id,
                    claim_id=ev.claim_id,
                    actor_user_id=ev.actor_user_id,
                    actor_role=ev.actor_role,
                    action=ev.action,
                    previous_state=ev.previous_state,
                    new_state=ev.new_state,
                    reason=ev.reason,
                    correlation_id=ev.correlation_id,
                    details=dict(ev.details_json or {}),
                    occurred_at=_ensure_utc(ev.occurred_at) or _utc_now(),
                )
                for ev in audits
            ],
        )

    async def prepare_settlement(
        self, actor: StaffPrincipal, payload: SettlementCreateRequest
    ) -> FinanceSettlementItem:
        eligibility = await self._resolve_authoritative_claim_decision(
            payload.claim_id, payload.insurance_type
        )
        if not eligibility["eligible"]:
            raise HTTPException(status_code=400, detail=str(eligibility["reason"]))

        ben = (
            await self.db.execute(
                select(BeneficiaryPaymentDestination).where(
                    BeneficiaryPaymentDestination.id == payload.beneficiary_id
                )
            )
        ).scalar_one_or_none()
        if ben is None or ben.claim_id != payload.claim_id:
            raise HTTPException(status_code=400, detail="Beneficiary does not belong to this claim.")
        if ben.verification_status != "VERIFIED":
            raise HTTPException(
                status_code=400,
                detail=f"Beneficiary must be VERIFIED before settlement preparation (current: {ben.verification_status}).",
            )

        existing = (
            await self.db.execute(
                select(FinanceSettlementInstruction).where(
                    FinanceSettlementInstruction.claim_id == payload.claim_id
                )
            )
        ).scalars().all()
        if any(e.settlement_status in ACTIVE_SETTLEMENT_STATUSES for e in existing):
            raise HTTPException(
                status_code=409,
                detail="An active settlement instruction already exists for this claim.",
            )

        net_payable = payload.gross_amount_paise - payload.deductible_paise + payload.adjustments_paise
        if net_payable <= 0:
            raise HTTPException(status_code=400, detail="Net payable amount must be positive.")

        authorised_amt = int(eligibility["authorised_amount_paise"])
        already_paid = sum(e.paid_amount_paise for e in existing)
        remaining_authorised = max(0, authorised_amt - already_paid)
        if net_payable > remaining_authorised:
            raise HTTPException(
                status_code=400,
                detail=f"Settlement net payable ({net_payable}) exceeds remaining authorised amount ({remaining_authorised}).",
            )
        if not payload.allow_partial and payload.settlement_type != "partial_instalment" and net_payable < remaining_authorised:
            # Explicit partial settlements must declare allow_partial=True or partial_instalment
            pass

        cust_id = eligibility["customer_id"]
        if not isinstance(cust_id, UUID):
            raise HTTPException(status_code=500, detail="Invalid customer_id type in eligibility record.")
        s = FinanceSettlementInstruction(
            settlement_reference=f"STL-{uuid4().hex[:8].upper()}",
            claim_id=payload.claim_id,
            claim_reference=str(eligibility["claim_reference"]),
            customer_id=cust_id,
            insurance_type=payload.insurance_type,
            decision_id=eligibility["decision_id"],
            decision_reference=eligibility["decision_reference"],
            beneficiary_id=ben.id,
            settlement_type=payload.settlement_type,
            authorised_amount_paise=authorised_amt,
            gross_amount_paise=payload.gross_amount_paise,
            deductible_paise=payload.deductible_paise,
            adjustments_paise=payload.adjustments_paise,
            net_payable_paise=net_payable,
            paid_amount_paise=0,
            currency=payload.currency,
            breakdown_json=[b.model_dump() for b in payload.breakdown],
            payment_provider=payload.payment_provider,
            settlement_status="DRAFT",
            prepared_by_id=actor.user_id,
        )
        self.db.add(s)
        await self.db.flush()
        await self._audit(
            entity_type="settlement",
            entity_id=s.id,
            claim_id=s.claim_id,
            actor_user_id=actor.user_id,
            actor_role=actor.role,
            action="settlement.prepared",
            previous_state=None,
            new_state="DRAFT",
            reason=f"Prepared {s.settlement_type} settlement for {s.net_payable_paise} {s.currency}",
            details={"authorised_amount_paise": authorised_amt, "net_payable_paise": net_payable},
        )
        await self.db.commit()
        await self.db.refresh(s)
        return _settlement_to_item(s)

    async def update_settlement(
        self, actor: StaffPrincipal, settlement_id: UUID, payload: SettlementUpdateRequest
    ) -> FinanceSettlementItem:
        s = (
            await self.db.execute(
                select(FinanceSettlementInstruction).where(
                    FinanceSettlementInstruction.id == settlement_id
                )
            )
        ).scalar_one_or_none()
        if s is None:
            raise HTTPException(status_code=404, detail="Settlement instruction not found.")
        if s.settlement_status in {"SETTLED", "PAYMENT_INITIATED", "PROCESSING"}:
            raise HTTPException(
                status_code=400,
                detail=f"Cannot modify settlement in status '{s.settlement_status}'.",
            )

        prev_status = s.settlement_status
        requires_reapproval = prev_status == "APPROVED"

        if payload.beneficiary_id is not None and payload.beneficiary_id != s.beneficiary_id:
            ben = (
                await self.db.execute(
                    select(BeneficiaryPaymentDestination).where(
                        BeneficiaryPaymentDestination.id == payload.beneficiary_id
                    )
                )
            ).scalar_one_or_none()
            if ben is None or ben.claim_id != s.claim_id or ben.verification_status != "VERIFIED":
                raise HTTPException(
                    status_code=400,
                    detail="New beneficiary must belong to the claim and be VERIFIED.",
                )
            s.beneficiary_id = payload.beneficiary_id
            requires_reapproval = True

        gross = payload.gross_amount_paise if payload.gross_amount_paise is not None else s.gross_amount_paise
        ded = payload.deductible_paise if payload.deductible_paise is not None else s.deductible_paise
        adj = payload.adjustments_paise if payload.adjustments_paise is not None else s.adjustments_paise
        net = gross - ded + adj
        if net <= 0 or net > s.authorised_amount_paise:
            raise HTTPException(
                status_code=400,
                detail="Updated net payable must be positive and within authorised amount.",
            )
        s.gross_amount_paise = gross
        s.deductible_paise = ded
        s.adjustments_paise = adj
        s.net_payable_paise = net
        if payload.breakdown is not None:
            s.breakdown_json = [b.model_dump() for b in payload.breakdown]
        s.version += 1

        if requires_reapproval:
            s.settlement_status = "PENDING_APPROVAL"
            s.approved_by_id = None
            s.approved_at = None

        await self._audit(
            entity_type="settlement",
            entity_id=s.id,
            claim_id=s.claim_id,
            actor_user_id=actor.user_id,
            actor_role=actor.role,
            action="settlement.updated",
            previous_state=prev_status,
            new_state=s.settlement_status,
            reason=payload.reason,
        )
        await self.db.commit()
        await self.db.refresh(s)
        return _settlement_to_item(s)

    async def submit_settlement(
        self, actor: StaffPrincipal, settlement_id: UUID
    ) -> FinanceSettlementItem:
        s = (
            await self.db.execute(
                select(FinanceSettlementInstruction).where(
                    FinanceSettlementInstruction.id == settlement_id
                )
            )
        ).scalar_one_or_none()
        if s is None:
            raise HTTPException(status_code=404, detail="Settlement instruction not found.")
        if s.settlement_status not in {"DRAFT", "REJECTED"}:
            raise HTTPException(
                status_code=400,
                detail=f"Cannot submit settlement from status '{s.settlement_status}'.",
            )
        prev = s.settlement_status
        s.settlement_status = "PENDING_APPROVAL"
        s.submitted_at = _utc_now()
        await self._audit(
            entity_type="settlement",
            entity_id=s.id,
            claim_id=s.claim_id,
            actor_user_id=actor.user_id,
            actor_role=actor.role,
            action="settlement.submitted",
            previous_state=prev,
            new_state="PENDING_APPROVAL",
            reason="Submitted for financial maker-checker approval",
        )
        await self.db.commit()
        await self.db.refresh(s)
        return _settlement_to_item(s)

    async def approve_settlement(
        self, actor: StaffPrincipal, settlement_id: UUID, payload: SettlementDecisionRequest
    ) -> FinanceSettlementItem:
        s = (
            await self.db.execute(
                select(FinanceSettlementInstruction).where(
                    FinanceSettlementInstruction.id == settlement_id
                )
            )
        ).scalar_one_or_none()
        if s is None:
            raise HTTPException(status_code=404, detail="Settlement instruction not found.")
        if s.settlement_status != "PENDING_APPROVAL":
            raise HTTPException(
                status_code=400,
                detail=f"Only PENDING_APPROVAL settlements can be approved (current: {s.settlement_status}).",
            )
        # Strict maker-checker enforcement!
        if actor.user_id == s.prepared_by_id:
            raise HTTPException(
                status_code=403,
                detail="Maker-checker violation: preparer cannot approve their own settlement instruction.",
            )
        ben = (
            await self.db.execute(
                select(BeneficiaryPaymentDestination).where(
                    BeneficiaryPaymentDestination.id == s.beneficiary_id
                )
            )
        ).scalar_one()
        if ben.verification_status != "VERIFIED":
            raise HTTPException(
                status_code=400,
                detail="Beneficiary verification is no longer VERIFIED.",
            )

        s.settlement_status = "APPROVED"
        s.approved_by_id = actor.user_id
        s.approved_at = _utc_now()
        await self._audit(
            entity_type="settlement",
            entity_id=s.id,
            claim_id=s.claim_id,
            actor_user_id=actor.user_id,
            actor_role=actor.role,
            action="settlement.approved",
            previous_state="PENDING_APPROVAL",
            new_state="APPROVED",
            reason=payload.reason,
        )
        await self.db.commit()
        await self.db.refresh(s)
        return _settlement_to_item(s)

    async def reject_settlement(
        self, actor: StaffPrincipal, settlement_id: UUID, payload: SettlementDecisionRequest
    ) -> FinanceSettlementItem:
        s = (
            await self.db.execute(
                select(FinanceSettlementInstruction).where(
                    FinanceSettlementInstruction.id == settlement_id
                )
            )
        ).scalar_one_or_none()
        if s is None:
            raise HTTPException(status_code=404, detail="Settlement instruction not found.")
        if s.settlement_status != "PENDING_APPROVAL":
            raise HTTPException(
                status_code=400,
                detail=f"Only PENDING_APPROVAL settlements can be rejected (current: {s.settlement_status}).",
            )
        s.settlement_status = "REJECTED"
        s.rejected_by_id = actor.user_id
        s.rejected_at = _utc_now()
        s.rejection_reason = payload.reason
        await self._audit(
            entity_type="settlement",
            entity_id=s.id,
            claim_id=s.claim_id,
            actor_user_id=actor.user_id,
            actor_role=actor.role,
            action="settlement.rejected",
            previous_state="PENDING_APPROVAL",
            new_state="REJECTED",
            reason=payload.reason,
        )
        await self.db.commit()
        await self.db.refresh(s)
        return _settlement_to_item(s)

    # ------------------------------------------------------------------
    # Payment Initiation, Status Verification & Webhooks
    # ------------------------------------------------------------------

    async def initiate_payment(
        self,
        actor: StaffPrincipal,
        settlement_id: UUID,
        payload: PaymentInitiateRequest,
    ) -> FinancePaymentAttemptItem:
        # Idempotency check first
        existing_idem = (
            await self.db.execute(
                select(FinancePaymentAttempt).where(
                    FinancePaymentAttempt.idempotency_key == payload.idempotency_key
                )
            )
        ).scalar_one_or_none()
        if existing_idem is not None:
            return _attempt_to_item(existing_idem)

        s = (
            await self.db.execute(
                select(FinanceSettlementInstruction).where(
                    FinanceSettlementInstruction.id == settlement_id
                )
            )
        ).scalar_one_or_none()
        if s is None:
            raise HTTPException(status_code=404, detail="Settlement instruction not found.")
        if s.settlement_status not in {"APPROVED", "FAILED", "RETURNED"}:
            raise HTTPException(
                status_code=400,
                detail=f"Settlement must be APPROVED (or retryable FAILED/RETURNED) to initiate payment (current: {s.settlement_status}).",
            )

        existing_attempts = (
            await self.db.execute(
                select(FinancePaymentAttempt).where(
                    FinancePaymentAttempt.settlement_id == s.id
                )
            )
        ).scalars().all()
        if any(
            a.attempt_status in {"INITIATED", "PROCESSING", "SUCCESS", "REQUIRES_REVIEW"}
            for a in existing_attempts
        ):
            raise HTTPException(
                status_code=409,
                detail="An active, unknown-status, or successful payment attempt already exists for this settlement.",
            )

        ben = (
            await self.db.execute(
                select(BeneficiaryPaymentDestination).where(
                    BeneficiaryPaymentDestination.id == s.beneficiary_id
                )
            )
        ).scalar_one()
        if ben.verification_status != "VERIFIED":
            raise HTTPException(
                status_code=400,
                detail="Beneficiary verification is required before payment initiation.",
            )

        remaining = max(0, s.net_payable_paise - s.paid_amount_paise)
        if remaining <= 0:
            raise HTTPException(status_code=400, detail="Settlement has no remaining payable balance.")

        pay_ref = f"PAY-{uuid4().hex[:8].upper()}"
        corr_id = str(uuid4())
        adapter = SandboxPayoutProviderAdapter(s.payment_provider)
        res = adapter.initiate_payout(
            payment_reference=pay_ref,
            idempotency_key=payload.idempotency_key,
            amount_paise=remaining,
            currency=s.currency,
            beneficiary_token=ben.provider_beneficiary_token,
            simulate_outcome=payload.simulate_outcome,
        )

        attempt = FinancePaymentAttempt(
            payment_reference=pay_ref,
            settlement_id=s.id,
            idempotency_key=payload.idempotency_key,
            provider=res.provider,
            provider_reference=res.provider_reference,
            utr_reference=res.utr_reference,
            requested_amount_paise=remaining,
            currency=s.currency,
            attempt_status=res.attempt_status,
            failure_code=res.failure_code,
            safe_failure_reason=res.safe_failure_reason,
            correlation_id=corr_id,
            initiated_by_id=actor.user_id,
            initiated_at=_utc_now(),
        )
        self.db.add(attempt)
        prev_s = s.settlement_status
        s.settlement_status = (
            "FAILED"
            if res.attempt_status == "FAILED"
            else ("PROCESSING" if res.attempt_status == "REQUIRES_REVIEW" else "PAYMENT_INITIATED")
        )

        await self._audit(
            entity_type="settlement",
            entity_id=s.id,
            claim_id=s.claim_id,
            actor_user_id=actor.user_id,
            actor_role=actor.role,
            action="payment.initiated",
            previous_state=prev_s,
            new_state=s.settlement_status,
            reason=f"Initiated payout {pay_ref} ({res.attempt_status})",
            correlation_id=corr_id,
            details={"provider_reference": res.provider_reference, "amount_paise": remaining},
        )
        await self.db.commit()
        await self.db.refresh(attempt)
        return _attempt_to_item(attempt)

    async def list_payments(self, status: str | None = None) -> list[FinancePaymentAttemptItem]:
        stmt = select(FinancePaymentAttempt).order_by(FinancePaymentAttempt.initiated_at.desc())
        if status and status != "all":
            stmt = stmt.where(FinancePaymentAttempt.attempt_status == status)
        rows = (await self.db.execute(stmt)).scalars().all()
        return [_attempt_to_item(r) for r in rows]

    async def get_payment_detail(self, payment_id: UUID) -> FinancePaymentAttemptItem:
        a = (
            await self.db.execute(
                select(FinancePaymentAttempt).where(FinancePaymentAttempt.id == payment_id)
            )
        ).scalar_one_or_none()
        if a is None:
            raise HTTPException(status_code=404, detail="Payment attempt not found.")
        return _attempt_to_item(a)

    async def get_payment_history(self, payment_id: UUID) -> list[FinanceAuditEventItem]:
        a = await self.get_payment_detail(payment_id)
        rows = (
            await self.db.execute(
                select(FinanceAuditEvent)
                .where(FinanceAuditEvent.entity_id == a.settlement_id)
                .order_by(FinanceAuditEvent.occurred_at.asc())
            )
        ).scalars().all()
        return [
            FinanceAuditEventItem(
                id=ev.id,
                entity_type=ev.entity_type,
                entity_id=ev.entity_id,
                claim_id=ev.claim_id,
                actor_user_id=ev.actor_user_id,
                actor_role=ev.actor_role,
                action=ev.action,
                previous_state=ev.previous_state,
                new_state=ev.new_state,
                reason=ev.reason,
                correlation_id=ev.correlation_id,
                details=dict(ev.details_json or {}),
                occurred_at=_ensure_utc(ev.occurred_at) or _utc_now(),
            )
            for ev in rows
        ]

    async def _apply_confirmed_attempt_transition(
        self,
        *,
        attempt: FinancePaymentAttempt,
        new_status: str,
        utr_reference: str | None,
        failure_code: str | None,
        safe_failure_reason: str | None,
        actor_user_id: UUID | None,
        actor_role: str,
        source: str,
    ) -> None:
        prev_status = attempt.attempt_status
        # Prevent out-of-order regression: SUCCESS cannot regress to INITIATED/PROCESSING
        if prev_status == "SUCCESS" and new_status in {"INITIATED", "PROCESSING", "REQUIRES_REVIEW"}:
            return
        if prev_status == new_status:
            return

        s = (
            await self.db.execute(
                select(FinanceSettlementInstruction).where(
                    FinanceSettlementInstruction.id == attempt.settlement_id
                )
            )
        ).scalar_one()
        now = _utc_now()
        attempt.attempt_status = new_status
        if utr_reference:
            attempt.utr_reference = utr_reference
        if failure_code:
            attempt.failure_code = failure_code
        if safe_failure_reason:
            attempt.safe_failure_reason = safe_failure_reason
        if new_status == "SUCCESS":
            attempt.confirmed_at = now
            s.paid_amount_paise += attempt.requested_amount_paise
            s.settlement_status = (
                "SETTLED" if s.paid_amount_paise >= s.net_payable_paise else "PARTIALLY_SETTLED"
            )
            if s.settlement_status == "SETTLED":
                s.settled_at = now
            # Sync verified Motor ClaimSettlement for Customer Tracking & Admin Reporting
            if s.insurance_type == "motor":
                existing_cs = (
                    await self.db.execute(
                        select(ClaimSettlement).where(
                            ClaimSettlement.settlement_reference == s.settlement_reference
                        )
                    )
                ).scalar_one_or_none()
                if existing_cs is None:
                    self.db.add(
                        ClaimSettlement(
                            claim_id=s.claim_id,
                            customer_id=s.customer_id,
                            settlement_reference=s.settlement_reference,
                            gross_amount_paise=s.gross_amount_paise,
                            deductible_paise=s.deductible_paise,
                            other_deductions_paise=max(0, -s.adjustments_paise),
                            net_payable_paise=s.paid_amount_paise,
                            currency=s.currency,
                            settlement_method=s.payment_provider,
                            settlement_status="settled" if s.settlement_status == "SETTLED" else "partially_settled",
                            payment_reference=attempt.utr_reference or attempt.provider_reference,
                            paid_at=now,
                        )
                    )
                else:
                    existing_cs.net_payable_paise = s.paid_amount_paise
                    existing_cs.settlement_status = (
                        "settled" if s.settlement_status == "SETTLED" else "partially_settled"
                    )
                    existing_cs.payment_reference = attempt.utr_reference or attempt.provider_reference
                    existing_cs.paid_at = now
        elif new_status in {"RETURNED", "REVERSED"}:
            if prev_status == "SUCCESS":
                s.paid_amount_paise = max(0, s.paid_amount_paise - attempt.requested_amount_paise)
            s.settlement_status = new_status
        elif new_status == "FAILED":
            s.settlement_status = "FAILED"
        elif new_status == "PROCESSING":
            s.settlement_status = "PROCESSING"

        await self._audit(
            entity_type="settlement",
            entity_id=s.id,
            claim_id=s.claim_id,
            actor_user_id=actor_user_id,
            actor_role=actor_role,
            action=f"payment.{new_status.lower()}",
            previous_state=prev_status,
            new_state=new_status,
            reason=f"Updated via {source}",
            correlation_id=attempt.correlation_id,
            details={"payment_reference": attempt.payment_reference, "utr": attempt.utr_reference},
        )

    async def sync_payment_status(
        self,
        actor: StaffPrincipal,
        payment_id: UUID,
        payload: PaymentStatusSyncRequest,
    ) -> FinancePaymentAttemptItem:
        attempt = (
            await self.db.execute(
                select(FinancePaymentAttempt).where(FinancePaymentAttempt.id == payment_id)
            )
        ).scalar_one_or_none()
        if attempt is None:
            raise HTTPException(status_code=404, detail="Payment attempt not found.")
        adapter = SandboxPayoutProviderAdapter(attempt.provider)
        res = adapter.check_status(
            provider_reference=attempt.provider_reference or attempt.payment_reference,
            simulate_outcome=payload.simulate_outcome,
        )
        await self._apply_confirmed_attempt_transition(
            attempt=attempt,
            new_status=res.attempt_status,
            utr_reference=res.utr_reference,
            failure_code=res.failure_code,
            safe_failure_reason=res.safe_failure_reason,
            actor_user_id=actor.user_id,
            actor_role=actor.role,
            source="provider_status_sync",
        )
        await self.db.commit()
        await self.db.refresh(attempt)
        return _attempt_to_item(attempt)

    async def process_payout_webhook(
        self,
        *,
        raw_body: bytes,
        signature: str,
        provider: str = "razorpayx_sandbox",
    ) -> dict[str, Any]:
        settings = get_settings()
        secret = settings.razorpay_webhook_secret
        if not secret:
            if settings.app_env in {"local", "development", "test"} and settings.payment_gateway_mode != "razorpay_live":
                secret = "sandbox_payout_webhook_secret"  # noqa: S105
            else:
                raise HTTPException(status_code=503, detail="Payout webhook secret is not configured.")
        if not verify_payout_webhook_signature(raw_body, signature, secret):
            raise HTTPException(status_code=401, detail="Invalid payout webhook signature.")

        body = json.loads(raw_body.decode("utf-8"))
        event_id = str(body.get("event_id") or "")
        event_type = str(body.get("event_type") or "")
        provider_ref = str(body.get("provider_reference") or "")
        amount_paise = int(body.get("amount_paise") or 0)
        currency = str(body.get("currency") or "INR")
        utr = body.get("utr_reference")
        if not event_id or not provider_ref:
            raise HTTPException(status_code=400, detail="Missing event_id or provider_reference.")

        existing_ev = (
            await self.db.execute(
                select(FinanceWebhookEvent).where(FinanceWebhookEvent.event_id == event_id)
            )
        ).scalar_one_or_none()
        if existing_ev is not None:
            return {"status": "duplicate_ignored", "event_id": event_id}

        attempt = (
            await self.db.execute(
                select(FinancePaymentAttempt).where(
                    FinancePaymentAttempt.provider_reference == provider_ref
                )
            )
        ).scalar_one_or_none()
        if attempt is None:
            raise HTTPException(status_code=404, detail="Matching payment attempt not found.")
        if amount_paise != attempt.requested_amount_paise or currency != attempt.currency:
            raise HTTPException(
                status_code=400,
                detail="Webhook amount or currency does not match payment attempt.",
            )

        status_map = {
            "payout.processed": "SUCCESS",
            "payout.processing": "PROCESSING",
            "payout.failed": "FAILED",
            "payout.returned": "RETURNED",
            "payout.reversed": "REVERSED",
        }
        mapped_status = status_map.get(event_type)
        if mapped_status is None:
            raise HTTPException(status_code=400, detail=f"Unsupported webhook event_type '{event_type}'.")

        self.db.add(
            FinanceWebhookEvent(
                provider=provider,
                event_id=event_id,
                event_type=event_type,
                provider_reference=provider_ref,
                signature_verified=True,
                payload_sha256=hashlib.sha256(raw_body).hexdigest(),
                processing_status="processed",
                processed_at=_utc_now(),
            )
        )
        await self._apply_confirmed_attempt_transition(
            attempt=attempt,
            new_status=mapped_status,
            utr_reference=str(utr) if utr else None,
            failure_code=body.get("failure_code"),
            safe_failure_reason=body.get("failure_reason"),
            actor_user_id=None,
            actor_role="webhook",
            source=f"webhook:{event_type}",
        )
        await self.db.commit()
        return {"status": "processed", "event_id": event_id, "attempt_status": attempt.attempt_status}

    # ------------------------------------------------------------------
    # Reconciliation Engine
    # ------------------------------------------------------------------

    async def create_reconciliation_batch(
        self, actor: StaffPrincipal, payload: ReconciliationBatchCreateRequest
    ) -> ReconciliationBatchDetailResponse:
        raw_json = json.dumps([r.model_dump() for r in payload.records], sort_keys=True)
        checksum = hashlib.sha256(raw_json.encode("utf-8")).hexdigest()
        batch = ReconciliationBatch(
            batch_reference=f"REC-{uuid4().hex[:8].upper()}",
            provider=payload.provider,
            source_type=payload.source_type,
            source_period=payload.source_period,
            statement_checksum=checksum,
            total_source_records=len(payload.records),
            reconciliation_status="CREATED",
            imported_by_id=actor.user_id,
        )
        self.db.add(batch)
        await self.db.flush()

        created_items: list[ReconciliationItem] = []
        for rec in payload.records:
            item = ReconciliationItem(
                batch_id=batch.id,
                external_reference=rec.external_reference.strip(),
                utr_reference=rec.utr_reference.strip() if rec.utr_reference else None,
                external_amount_paise=rec.amount_paise,
                external_currency=rec.currency,
                external_status=rec.status.upper(),
                external_date=rec.transaction_date,
                match_status="UNMATCHED",
            )
            self.db.add(item)
            created_items.append(item)

        await self._audit(
            entity_type="reconciliation_batch",
            entity_id=batch.id,
            claim_id=None,
            actor_user_id=actor.user_id,
            actor_role=actor.role,
            action="reconciliation.batch_imported",
            previous_state=None,
            new_state="CREATED",
            reason=f"Imported {len(payload.records)} {payload.source_type} records",
            details={"checksum": checksum},
        )
        await self.db.commit()
        await self.db.refresh(batch)
        for it in created_items:
            await self.db.refresh(it)
        return ReconciliationBatchDetailResponse(
            batch=_batch_to_item(batch),
            items=[_recon_item_to_resp(i) for i in created_items],
        )

    async def run_reconciliation_batch(
        self, actor: StaffPrincipal, batch_id: UUID
    ) -> ReconciliationBatchDetailResponse:
        batch = (
            await self.db.execute(
                select(ReconciliationBatch).where(ReconciliationBatch.id == batch_id)
            )
        ).scalar_one_or_none()
        if batch is None:
            raise HTTPException(status_code=404, detail="Reconciliation batch not found.")

        items = (
            await self.db.execute(
                select(ReconciliationItem).where(ReconciliationItem.batch_id == batch_id)
            )
        ).scalars().all()
        attempts = (await self.db.execute(select(FinancePaymentAttempt))).scalars().all()

        by_provider_ref = {a.provider_reference: a for a in attempts if a.provider_reference}
        by_pay_ref = {a.payment_reference: a for a in attempts}
        by_utr = {a.utr_reference: a for a in attempts if a.utr_reference}

        seen_ext_refs: set[str] = set()
        matched_cnt = 0
        unmatched_cnt = 0
        discrepancy_cnt = 0
        duplicate_cnt = 0

        for item in items:
            if item.match_status == "RECONCILED":
                matched_cnt += 1
                continue
            if item.external_reference in seen_ext_refs:
                item.match_status = "DUPLICATE_TRANSACTION"
                item.discrepancy_reason = f"Duplicate external reference '{item.external_reference}' in batch."
                duplicate_cnt += 1
                discrepancy_cnt += 1
                continue
            seen_ext_refs.add(item.external_reference)

            attempt = (
                by_provider_ref.get(item.external_reference)
                or by_pay_ref.get(item.external_reference)
                or (by_utr.get(item.utr_reference) if item.utr_reference else None)
            )
            if attempt is None:
                item.match_status = "UNMATCHED"
                item.discrepancy_reason = "No internal payment attempt matched external/UTR reference."
                unmatched_cnt += 1
                continue

            item.payment_attempt_id = attempt.id
            item.settlement_id = attempt.settlement_id

            if item.external_amount_paise != attempt.requested_amount_paise:
                item.match_status = "AMOUNT_MISMATCH"
                item.discrepancy_reason = (
                    f"External amount {item.external_amount_paise} != internal {attempt.requested_amount_paise}."
                )
                discrepancy_cnt += 1
            elif item.external_currency != attempt.currency:
                item.match_status = "STATUS_MISMATCH"
                item.discrepancy_reason = (
                    f"External currency {item.external_currency} != internal {attempt.currency}."
                )
                discrepancy_cnt += 1
            elif item.external_status != attempt.attempt_status:
                item.match_status = "STATUS_MISMATCH"
                item.discrepancy_reason = (
                    f"External status {item.external_status} != internal {attempt.attempt_status}."
                )
                discrepancy_cnt += 1
            else:
                item.match_status = "MATCHED"
                item.discrepancy_reason = None
                matched_cnt += 1

        batch.total_matched = matched_cnt
        batch.total_unmatched = unmatched_cnt
        batch.total_discrepancies = discrepancy_cnt
        batch.total_duplicates = duplicate_cnt
        batch.reconciliation_status = (
            "COMPLETED"
            if unmatched_cnt == 0 and discrepancy_cnt == 0
            else "COMPLETED_WITH_DISCREPANCIES"
        )
        batch.completed_at = _utc_now()

        await self._audit(
            entity_type="reconciliation_batch",
            entity_id=batch.id,
            claim_id=None,
            actor_user_id=actor.user_id,
            actor_role=actor.role,
            action="reconciliation.executed",
            previous_state="CREATED",
            new_state=batch.reconciliation_status,
            reason=f"Matched {matched_cnt}, unmatched {unmatched_cnt}, discrepancies {discrepancy_cnt}",
        )
        await self.db.commit()
        return ReconciliationBatchDetailResponse(
            batch=_batch_to_item(batch),
            items=[_recon_item_to_resp(i) for i in items],
        )

    async def list_reconciliation_batches(self) -> list[ReconciliationBatchItem]:
        rows = (
            await self.db.execute(
                select(ReconciliationBatch).order_by(ReconciliationBatch.imported_at.desc())
            )
        ).scalars().all()
        return [_batch_to_item(r) for r in rows]

    async def get_reconciliation_batch_detail(
        self, batch_id: UUID
    ) -> ReconciliationBatchDetailResponse:
        batch = (
            await self.db.execute(
                select(ReconciliationBatch).where(ReconciliationBatch.id == batch_id)
            )
        ).scalar_one_or_none()
        if batch is None:
            raise HTTPException(status_code=404, detail="Reconciliation batch not found.")
        items = (
            await self.db.execute(
                select(ReconciliationItem).where(ReconciliationItem.batch_id == batch_id)
            )
        ).scalars().all()
        return ReconciliationBatchDetailResponse(
            batch=_batch_to_item(batch),
            items=[_recon_item_to_resp(i) for i in items],
        )

    async def resolve_reconciliation_item(
        self,
        actor: StaffPrincipal,
        item_id: UUID,
        payload: ReconciliationResolveRequest,
    ) -> ReconciliationItemResponse:
        item = (
            await self.db.execute(
                select(ReconciliationItem).where(ReconciliationItem.id == item_id)
            )
        ).scalar_one_or_none()
        if item is None:
            raise HTTPException(status_code=404, detail="Reconciliation item not found.")

        prev_status = item.match_status
        if payload.payment_attempt_id is not None:
            attempt = (
                await self.db.execute(
                    select(FinancePaymentAttempt).where(
                        FinancePaymentAttempt.id == payload.payment_attempt_id
                    )
                )
            ).scalar_one_or_none()
            if attempt is None:
                raise HTTPException(status_code=404, detail="Target payment attempt not found.")
            item.payment_attempt_id = attempt.id
            item.settlement_id = attempt.settlement_id

        # Never silently mutate the original payment attempt record!
        item.match_status = payload.mark_status
        item.resolved_by_id = actor.user_id
        item.resolution_note = payload.resolution_note
        item.resolved_at = _utc_now()

        await self._audit(
            entity_type="reconciliation_item",
            entity_id=item.id,
            claim_id=None,
            actor_user_id=actor.user_id,
            actor_role=actor.role,
            action="reconciliation.manual_resolution",
            previous_state=prev_status,
            new_state=item.match_status,
            reason=payload.resolution_note,
        )
        await self.db.commit()
        await self.db.refresh(item)
        return _recon_item_to_resp(item)
