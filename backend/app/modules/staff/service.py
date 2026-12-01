"""Service logic for Claims Officer, Fraud Investigator, Finance Manager, and Admin portals."""

from datetime import UTC, datetime
from uuid import UUID

from fastapi import status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import AppError
from app.core.security import CurrentPrincipal
from app.modules.claims.models import ClaimDecision, ClaimEvent
from app.modules.dashboard.models import Claim, Policy
from app.modules.identity.models import UserRole
from app.modules.intelligence.models import ClaimModelVersion, ClaimPrediction
from app.modules.payments.models import Payment, Refund
from app.modules.staff.schemas import (
    AdminOverviewResponse,
    FinanceReserveOverviewResponse,
    FraudRiskAssessmentItem,
    IndividualReserveItem,
    StaffClaimDecisionRequest,
    StaffClaimDecisionResponse,
    StaffClaimQueueItem,
)

TERMINAL_CLAIM_STATUSES = {"settled", "rejected", "withdrawn", "closed"}


class StaffPortalService:
    def __init__(self, db: AsyncSession) -> None:
        self.db = db

    async def list_claims_queue(self, limit: int = 50) -> list[StaffClaimQueueItem]:
        claims = (
            await self.db.scalars(
                select(Claim).order_by(Claim.created_at.desc()).limit(limit)
            )
        ).all()
        if not claims:
            return []

        claim_ids = [c.id for c in claims]
        preds = (
            await self.db.scalars(
                select(ClaimPrediction)
                .where(ClaimPrediction.claim_id.in_(claim_ids))
                .order_by(ClaimPrediction.created_at.desc())
            )
        ).all()
        latest_pred_by_claim: dict[UUID, int] = {}
        for p in preds:
            if p.claim_id not in latest_pred_by_claim and p.predicted_amount_paise is not None:
                latest_pred_by_claim[p.claim_id] = p.predicted_amount_paise

        return [
            StaffClaimQueueItem(
                id=c.id,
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

    async def record_claim_decision(
        self,
        claim_id: UUID,
        payload: StaffClaimDecisionRequest,
        principal: CurrentPrincipal,
    ) -> StaffClaimDecisionResponse:
        claim = await self.db.scalar(select(Claim).where(Claim.id == claim_id))
        if claim is None:
            raise AppError("CLAIM_NOT_FOUND", "Claim not found.", status.HTTP_404_NOT_FOUND)
        if claim.internal_status in TERMINAL_CLAIM_STATUSES:
            raise AppError(
                "CLAIM_ALREADY_FINALIZED",
                f"Claim is already in terminal status '{claim.internal_status}'.",
                status.HTTP_409_CONFLICT,
            )

        now = datetime.now(UTC)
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
        await self.db.commit()

        return StaffClaimDecisionResponse(
            claim_id=claim.id,
            decision=payload.decision,
            internal_status=new_internal,
            customer_status=new_customer,
            decided_by=principal.user_id,
            decided_at=now,
        )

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
            claim_counts_by_customer[c.customer_id] = (
                claim_counts_by_customer.get(c.customer_id, 0) + 1
            )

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
                eff = (
                    pol.effective_from.replace(tzinfo=UTC)
                    if pol.effective_from.tzinfo is None
                    else pol.effective_from
                )
                acc = (
                    c.accident_at.replace(tzinfo=UTC)
                    if c.accident_at.tzinfo is None
                    else c.accident_at
                )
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
                    risk_score=combined,
                    risk_category=category,
                    scoring_method=scoring_method,
                    detected_anomalies=anomalies,
                    recommended_investigation_steps=steps,
                    disclaimer="Advisory risk indicator only — never proof of fraud or an automatic rejection.",
                )
            )
        return results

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
                est = 2_500_000  # ₹25,000 baseline placeholder reserve for unassessed claims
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
            await self.db.scalars(
                select(Payment).where(Payment.payment_status == "payment_captured")
            )
        ).all()
        refunds_count = int(
            await self.db.scalar(select(func.count()).select_from(Refund)) or 0
        )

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
