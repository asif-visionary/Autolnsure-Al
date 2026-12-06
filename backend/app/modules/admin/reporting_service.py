from __future__ import annotations

import csv
import io
from collections import defaultdict
from datetime import UTC, datetime, time
from typing import Any
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.claims.models import ClaimDecision, ClaimSettlement
from app.modules.dashboard.models import Claim, Policy
from app.modules.health.models import HealthInsuranceClaim, HealthInsurancePolicy
from app.modules.identity.models import CustomerProfile
from app.modules.life.models import LifeInsuranceClaim, LifeInsurancePolicy
from app.modules.motor.assessments.models import MotorClaimAssessment
from app.modules.motor.decisions.models import MotorClaimDecisionRecord
from app.modules.staff.models import StaffAssignment, StaffAuditLog, StaffProfile
from app.modules.staff.rbac import StaffPrincipal

from .reporting_schemas import (
    AdminCategoryBreakdownItem,
    AdminClaimReportItem,
    AdminClaimsReportListResponse,
    AdminDecisionReportItem,
    AdminDecisionsReportResponse,
    AdminOperationalAttentionItem,
    AdminReportMetricBucket,
    AdminReportsOverviewResponse,
    AdminSettlementReportItem,
    AdminSettlementsReportResponse,
    AdminStatusDistributionResponse,
    AdminSubmissionTrendPoint,
    AdminSubmissionTrendsResponse,
)

_CANONICAL_STATUS_META: dict[str, tuple[str, str]] = {
    "submitted": ("submitted", "New / Submitted"),
    "intake_received": ("submitted", "New / Submitted"),
    "documents_pending": ("awaiting_documents", "Awaiting Documents"),
    "awaiting_documents": ("awaiting_documents", "Awaiting Documents"),
    "additional_information_required": ("awaiting_documents", "Awaiting Documents"),
    "awaiting_customer_info": ("awaiting_documents", "Awaiting Documents"),
    "info_requested": ("awaiting_documents", "Awaiting Documents"),
    "under_review": ("in_progress", "In Progress / Under Review"),
    "ocr_processing": ("in_progress", "In Progress / Under Review"),
    "ocr_completed": ("in_progress", "In Progress / Under Review"),
    "ml_processing": ("in_progress", "In Progress / Under Review"),
    "ml_assessed": ("in_progress", "In Progress / Under Review"),
    "investigating": ("in_progress", "In Progress / Under Review"),
    "fraud_investigation": ("in_progress", "In Progress / Under Review"),
    "investigation_in_progress": ("in_progress", "In Progress / Under Review"),
    "forwarded_to_insurer": ("in_progress", "In Progress / Under Review"),
    "assessment_pending": ("awaiting_assessment", "Awaiting Assessment"),
    "awaiting_assessment": ("awaiting_assessment", "Awaiting Assessment"),
    "assessment_completed": ("decision_pending", "Decision Pending"),
    "decision_pending": ("decision_pending", "Decision Pending"),
    "awaiting_decision": ("decision_pending", "Decision Pending"),
    "approved": ("approved", "Approved"),
    "partially_approved": ("approved", "Approved"),
    "rejected": ("rejected", "Rejected"),
    "closed_rejected": ("rejected", "Rejected"),
    "settlement_processing": ("settlement_processing", "Settlement Processing"),
    "payment_processing": ("settlement_processing", "Settlement Processing"),
    "settled": ("settled", "Settled"),
    "paid": ("settled", "Settled"),
    "closed_settled": ("settled", "Settled"),
    "closed": ("settled", "Settled"),
}

_STATUS_BUCKET_ORDER: list[tuple[str, str]] = [
    ("submitted", "New / Submitted"),
    ("awaiting_documents", "Awaiting Documents"),
    ("in_progress", "In Progress / Under Review"),
    ("awaiting_assessment", "Awaiting Assessment"),
    ("decision_pending", "Decision Pending"),
    ("approved", "Approved"),
    ("rejected", "Rejected"),
    ("settlement_processing", "Settlement Processing"),
    ("settled", "Settled"),
]

_TERMINAL_CANONICAL_STATUSES = {"approved", "rejected", "settled"}
_CATEGORY_LABELS = {
    "motor": "Motor Insurance",
    "health": "Health Insurance",
    "life": "Life Insurance",
}


def _ensure_utc(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=UTC)
    return dt.astimezone(UTC)


def _normalize_status(raw_status: str) -> tuple[str, str]:
    key = (raw_status or "").strip().lower()
    return _CANONICAL_STATUS_META.get(key, ("in_progress", raw_status.replace("_", " ").title()))


def _sanitize_csv_cell(value: Any) -> str:
    text = "" if value is None else str(value)
    if text and text[0] in ("=", "+", "-", "@", "\t", "\r"):
        return "'" + text
    return text


def _parse_date_bounds(
    date_from: datetime | None,
    date_to: datetime | None,
) -> tuple[datetime | None, datetime | None]:
    start = _ensure_utc(date_from)
    end = _ensure_utc(date_to)
    if start is not None and start.time() == time(0, 0, 0):
        start = start.replace(hour=0, minute=0, second=0, microsecond=0)
    if end is not None and end.time() == time(0, 0, 0):
        end = end.replace(hour=23, minute=59, second=59, microsecond=999999)
    return start, end


class AdminReportingService:
    def __init__(self, db: AsyncSession) -> None:
        self.db = db

    async def _load_unified_claims(
        self,
        *,
        insurance_type: str | None = None,
        claim_status: str | None = None,
        assignment_status: str | None = None,
        search: str | None = None,
        date_from: datetime | None = None,
        date_to: datetime | None = None,
    ) -> list[AdminClaimReportItem]:
        normalized_type = insurance_type.strip().lower() if insurance_type else None
        if normalized_type == "all":
            normalized_type = None

        start_dt, end_dt = _parse_date_bounds(date_from, date_to)

        # Load supporting lookup maps (keyed by claim_id / user_id so claims are never duplicated)
        customers_rows = (
            await self.db.execute(
                select(
                    CustomerProfile.id,
                    CustomerProfile.display_name,
                    CustomerProfile.first_name,
                    CustomerProfile.last_name,
                )
            )
        ).all()
        customer_names: dict[UUID, str] = {
            row[0]: (row[1] or f"{row[2] or ''} {row[3] or ''}".strip() or "Customer")
            for row in customers_rows
        }

        staff_rows = (
            await self.db.execute(select(StaffProfile.id, StaffProfile.full_name))
        ).all()
        staff_names: dict[UUID, str] = {row[0]: row[1] for row in staff_rows}

        # Current staff assignments keyed by (insurance_type, claim_id)
        assign_rows = (
            await self.db.execute(
                select(StaffAssignment)
                .where(StaffAssignment.is_current.is_(True))
                .order_by(StaffAssignment.assigned_at.desc())
            )
        ).scalars().all()
        assignments_by_claim: dict[tuple[str, UUID], StaffAssignment] = {}
        for assign in assign_rows:
            key = (assign.insurance_type, assign.claim_id)
            if key not in assignments_by_claim:
                assignments_by_claim[key] = assign

        # Latest non-superseded motor assessment per claim_id
        assess_rows = (
            await self.db.execute(
                select(MotorClaimAssessment)
                .where(MotorClaimAssessment.assessment_status != "SUPERSEDED")
                .order_by(MotorClaimAssessment.assessment_version.desc())
            )
        ).scalars().all()
        motor_assess_by_claim: dict[UUID, MotorClaimAssessment] = {}
        for assess in assess_rows:
            if assess.claim_id not in motor_assess_by_claim:
                motor_assess_by_claim[assess.claim_id] = assess

        # Latest non-superseded motor decision record per claim_id
        dec_rows = (
            await self.db.execute(
                select(MotorClaimDecisionRecord)
                .where(MotorClaimDecisionRecord.decision_status != "SUPERSEDED")
                .order_by(MotorClaimDecisionRecord.decision_version.desc())
            )
        ).scalars().all()
        motor_decision_by_claim: dict[UUID, MotorClaimDecisionRecord] = {}
        for dec in dec_rows:
            if dec.claim_id not in motor_decision_by_claim:
                motor_decision_by_claim[dec.claim_id] = dec

        # Fallback ClaimDecision per claim_id
        legacy_dec_rows = (
            await self.db.execute(
                select(ClaimDecision).order_by(ClaimDecision.decision_date.desc())
            )
        ).scalars().all()
        legacy_decision_by_claim: dict[UUID, ClaimDecision] = {}
        for ldec in legacy_dec_rows:
            if ldec.claim_id not in legacy_decision_by_claim:
                legacy_decision_by_claim[ldec.claim_id] = ldec

        # Latest settlement per claim_id
        settle_rows = (
            await self.db.execute(
                select(ClaimSettlement).order_by(ClaimSettlement.created_at.desc())
            )
        ).scalars().all()
        settlement_by_claim: dict[UUID, ClaimSettlement] = {}
        for stl in settle_rows:
            if stl.claim_id not in settlement_by_claim:
                settlement_by_claim[stl.claim_id] = stl

        items: list[AdminClaimReportItem] = []

        # 1. Motor claims
        if normalized_type in (None, "motor"):
            motor_rows = (
                await self.db.execute(
                    select(Claim, Policy.policy_number)
                    .join(Policy, Claim.policy_id == Policy.id)
                    .where(Claim.internal_status != "draft")
                )
            ).all()
            for claim, policy_number in motor_rows:
                submitted = _ensure_utc(claim.submitted_at or claim.created_at) or datetime.now(UTC)
                updated = _ensure_utc(claim.updated_at) or submitted
                canonical, label = _normalize_status(claim.internal_status)
                current_assign = assignments_by_claim.get(("motor", claim.id))
                current_assess = motor_assess_by_claim.get(claim.id)
                current_mdec = motor_decision_by_claim.get(claim.id)
                current_ldec = legacy_decision_by_claim.get(claim.id)
                current_stl = settlement_by_claim.get(claim.id)

                approved_amount: int | None = None
                decision_ref: str | None = None
                decision_stat: str | None = None
                if current_mdec is not None:
                    decision_ref = current_mdec.decision_reference
                    decision_stat = current_mdec.decision_status
                    if current_mdec.decision_status == "APPROVED_BY_REVIEWER":
                        approved_amount = current_mdec.approved_amount_paise
                elif current_ldec is not None:
                    decision_ref = current_ldec.decision_reference
                    decision_stat = current_ldec.decision_type
                    if current_ldec.decision_type in {"approved", "partially_approved"}:
                        approved_amount = current_ldec.approved_amount_paise

                settled_amount: int | None = None
                settlement_stat: str | None = None
                if current_stl is not None:
                    settlement_stat = current_stl.settlement_status
                    if current_stl.settlement_status in {"paid", "settled", "partially_settled"}:
                        settled_amount = current_stl.net_payable_paise

                assigned_staff_id = current_assign.staff_user_id if current_assign else None
                items.append(
                    AdminClaimReportItem(
                        claim_id=claim.id,
                        claim_reference=claim.claim_number,
                        insurance_type="motor",
                        customer_id=claim.customer_id,
                        customer_name=customer_names.get(claim.customer_id, "Customer"),
                        policy_reference=policy_number,
                        claim_type=claim.claim_type,
                        raw_status=claim.internal_status,
                        canonical_status=canonical,
                        status_label=label,
                        assignment_status="assigned" if current_assign else "unassigned",
                        assigned_staff_id=assigned_staff_id,
                        assigned_staff_name=staff_names.get(assigned_staff_id)
                        if assigned_staff_id is not None
                        else None,
                        claimed_amount_paise=claim.customer_estimated_amount_paise,
                        approved_amount_paise=approved_amount,
                        settled_amount_paise=settled_amount,
                        assessment_status=current_assess.assessment_status
                        if current_assess
                        else None,
                        decision_reference=decision_ref,
                        decision_status=decision_stat,
                        settlement_status=settlement_stat,
                        submitted_at=submitted,
                        updated_at=updated,
                    )
                )

        # 2. Health claims
        if normalized_type in (None, "health"):
            health_rows = (
                await self.db.execute(
                    select(HealthInsuranceClaim, HealthInsurancePolicy.policy_reference)
                    .join(
                        HealthInsurancePolicy,
                        HealthInsuranceClaim.policy_id == HealthInsurancePolicy.id,
                    )
                    .where(HealthInsuranceClaim.claim_status != "draft")
                )
            ).all()
            for hclaim, policy_ref in health_rows:
                submitted = _ensure_utc(hclaim.created_at) or datetime.now(UTC)
                updated = _ensure_utc(hclaim.updated_at) or submitted
                canonical, label = _normalize_status(hclaim.claim_status)
                current_assign = assignments_by_claim.get(("health", hclaim.id))
                assigned_staff_id = current_assign.staff_user_id if current_assign else None
                items.append(
                    AdminClaimReportItem(
                        claim_id=hclaim.id,
                        claim_reference=hclaim.claim_reference,
                        insurance_type="health",
                        customer_id=hclaim.customer_id,
                        customer_name=customer_names.get(
                            hclaim.customer_id, hclaim.insured_member_name
                        ),
                        policy_reference=policy_ref,
                        claim_type=hclaim.claim_type,
                        raw_status=hclaim.claim_status,
                        canonical_status=canonical,
                        status_label=label,
                        assignment_status="assigned" if current_assign else "unassigned",
                        assigned_staff_id=assigned_staff_id,
                        assigned_staff_name=staff_names.get(assigned_staff_id)
                        if assigned_staff_id is not None
                        else None,
                        claimed_amount_paise=hclaim.claimed_amount_paise,
                        approved_amount_paise=None,
                        settled_amount_paise=None,
                        submitted_at=submitted,
                        updated_at=updated,
                    )
                )

        # 3. Life claims
        if normalized_type in (None, "life"):
            life_rows = (
                await self.db.execute(
                    select(LifeInsuranceClaim, LifeInsurancePolicy.policy_reference)
                    .join(
                        LifeInsurancePolicy,
                        LifeInsuranceClaim.policy_id == LifeInsurancePolicy.id,
                    )
                    .where(LifeInsuranceClaim.claim_status != "draft")
                )
            ).all()
            for lclaim, policy_ref in life_rows:
                submitted = _ensure_utc(lclaim.created_at) or datetime.now(UTC)
                updated = _ensure_utc(lclaim.updated_at) or submitted
                canonical, label = _normalize_status(lclaim.claim_status)
                current_assign = assignments_by_claim.get(("life", lclaim.id))
                assigned_staff_id = current_assign.staff_user_id if current_assign else None
                items.append(
                    AdminClaimReportItem(
                        claim_id=lclaim.id,
                        claim_reference=lclaim.claim_reference,
                        insurance_type="life",
                        customer_id=lclaim.customer_id,
                        customer_name=customer_names.get(lclaim.customer_id, lclaim.claimant_name),
                        policy_reference=policy_ref,
                        claim_type="death_claim",
                        raw_status=lclaim.claim_status,
                        canonical_status=canonical,
                        status_label=label,
                        assignment_status="assigned" if current_assign else "unassigned",
                        assigned_staff_id=assigned_staff_id,
                        assigned_staff_name=staff_names.get(assigned_staff_id)
                        if assigned_staff_id is not None
                        else None,
                        claimed_amount_paise=None,
                        approved_amount_paise=None,
                        settled_amount_paise=None,
                        submitted_at=submitted,
                        updated_at=updated,
                    )
                )

        # Apply filters consistently so overview & drill-down list always reconcile
        filtered: list[AdminClaimReportItem] = []
        status_filter = claim_status.strip().lower() if claim_status else None
        if status_filter == "all":
            status_filter = None

        assign_filter = assignment_status.strip().lower() if assignment_status else None
        if assign_filter == "all":
            assign_filter = None

        search_q = search.strip().lower() if search else None

        for item in items:
            if start_dt is not None and item.submitted_at < start_dt:
                continue
            if end_dt is not None and item.submitted_at > end_dt:
                continue
            if status_filter is not None and (
                item.canonical_status != status_filter and item.raw_status.lower() != status_filter
            ):
                continue
            if assign_filter is not None and item.assignment_status != assign_filter:
                continue
            if search_q is not None:
                haystack = " ".join(
                    [
                        item.claim_reference,
                        item.policy_reference,
                        item.customer_name,
                        item.insurance_type,
                        item.claim_type,
                        item.status_label,
                        item.assigned_staff_name or "",
                    ]
                ).lower()
                if search_q not in haystack:
                    continue
            filtered.append(item)

        return filtered

    async def get_overview(
        self,
        *,
        insurance_type: str | None = None,
        date_from: datetime | None = None,
        date_to: datetime | None = None,
    ) -> AdminReportsOverviewResponse:
        items = await self._load_unified_claims(
            insurance_type=insurance_type,
            date_from=date_from,
            date_to=date_to,
        )
        total = len(items)
        counts: dict[str, int] = defaultdict(int)
        unassigned = 0
        total_claimed = 0
        total_approved = 0
        total_settled = 0

        by_cat: dict[str, list[AdminClaimReportItem]] = {"motor": [], "health": [], "life": []}
        for item in items:
            counts[item.canonical_status] += 1
            if item.assignment_status == "unassigned":
                unassigned += 1
            if item.claimed_amount_paise:
                total_claimed += item.claimed_amount_paise
            if item.approved_amount_paise:
                total_approved += item.approved_amount_paise
            if item.settled_amount_paise:
                total_settled += item.settled_amount_paise
            if item.insurance_type in by_cat:
                by_cat[item.insurance_type].append(item)

        cat_breakdown: list[AdminCategoryBreakdownItem] = []
        for cat_key in ("motor", "health", "life"):
            cat_items = by_cat[cat_key]
            cat_total = len(cat_items)
            pct = round((cat_total / total) * 100, 1) if total > 0 else 0.0
            cat_breakdown.append(
                AdminCategoryBreakdownItem(
                    insurance_type=cat_key,
                    label=_CATEGORY_LABELS[cat_key],
                    total_claims=cat_total,
                    percentage=pct,
                    open_claims=sum(
                        1 for c in cat_items if c.canonical_status not in _TERMINAL_CANONICAL_STATUSES
                    ),
                    approved_claims=sum(1 for c in cat_items if c.canonical_status == "approved"),
                    rejected_claims=sum(1 for c in cat_items if c.canonical_status == "rejected"),
                    settled_claims=sum(1 for c in cat_items if c.canonical_status == "settled"),
                )
            )

        distribution: list[AdminReportMetricBucket] = [
            AdminReportMetricBucket(
                key=key,
                label=label,
                count=counts[key],
                percentage=round((counts[key] / total) * 100, 1) if total > 0 else 0.0,
            )
            for key, label in _STATUS_BUCKET_ORDER
        ]

        # Operational attention items: unassigned or awaiting docs/decision/assessment, oldest first
        attention_candidates = [
            c
            for c in items
            if c.canonical_status not in _TERMINAL_CANONICAL_STATUSES
            and (
                c.assignment_status == "unassigned"
                or c.canonical_status
                in {"awaiting_documents", "awaiting_assessment", "decision_pending", "submitted"}
            )
        ]
        attention_candidates.sort(key=lambda c: c.submitted_at)
        attention_items: list[AdminOperationalAttentionItem] = []
        for c in attention_candidates[:15]:
            if c.assignment_status == "unassigned":
                reason = "Unassigned claim awaiting staff allocation"
            elif c.canonical_status == "awaiting_documents":
                reason = "Awaiting customer documents or verification"
            elif c.canonical_status == "awaiting_assessment":
                reason = "Awaiting Claims Officer assessment"
            elif c.canonical_status == "decision_pending":
                reason = "Assessment completed — awaiting authorised decision"
            else:
                reason = "Newly submitted claim awaiting triage"
            attention_items.append(
                AdminOperationalAttentionItem(
                    claim_id=c.claim_id,
                    claim_reference=c.claim_reference,
                    insurance_type=c.insurance_type,
                    canonical_status=c.canonical_status,
                    status_label=c.status_label,
                    attention_reason=reason,
                    submitted_at=c.submitted_at,
                    assigned_staff_name=c.assigned_staff_name,
                )
            )

        return AdminReportsOverviewResponse(
            generated_at=datetime.now(UTC),
            filters_applied={
                "insurance_type": insurance_type or "all",
                "date_from": date_from.isoformat() if date_from else None,
                "date_to": date_to.isoformat() if date_to else None,
            },
            total_claims=total,
            new_claims=counts["submitted"],
            unassigned_claims=unassigned,
            in_progress_claims=counts["in_progress"],
            awaiting_documents_claims=counts["awaiting_documents"],
            awaiting_assessment_claims=counts["awaiting_assessment"],
            decision_pending_claims=counts["decision_pending"],
            approved_claims=counts["approved"],
            rejected_claims=counts["rejected"],
            settlement_processing_claims=counts["settlement_processing"],
            settled_claims=counts["settled"],
            total_claimed_amount_paise=total_claimed,
            total_approved_amount_paise=total_approved,
            total_settled_amount_paise=total_settled,
            category_breakdown=cat_breakdown,
            status_distribution=distribution,
            attention_items=attention_items,
        )

    async def list_claims(
        self,
        *,
        insurance_type: str | None = None,
        claim_status: str | None = None,
        assignment_status: str | None = None,
        search: str | None = None,
        date_from: datetime | None = None,
        date_to: datetime | None = None,
        sort: str = "newest",
        page: int = 1,
        page_size: int = 25,
    ) -> AdminClaimsReportListResponse:
        items = await self._load_unified_claims(
            insurance_type=insurance_type,
            claim_status=claim_status,
            assignment_status=assignment_status,
            search=search,
            date_from=date_from,
            date_to=date_to,
        )

        if sort == "oldest":
            items.sort(key=lambda c: c.submitted_at)
        elif sort == "updated_desc":
            items.sort(key=lambda c: c.updated_at, reverse=True)
        else:
            items.sort(key=lambda c: c.submitted_at, reverse=True)

        total = len(items)
        start_idx = (page - 1) * page_size
        paged = items[start_idx : start_idx + page_size]

        return AdminClaimsReportListResponse(
            generated_at=datetime.now(UTC),
            total=total,
            page=page,
            page_size=page_size,
            items=paged,
        )

    async def get_status_distribution(
        self,
        *,
        insurance_type: str | None = None,
        date_from: datetime | None = None,
        date_to: datetime | None = None,
    ) -> AdminStatusDistributionResponse:
        overview = await self.get_overview(
            insurance_type=insurance_type,
            date_from=date_from,
            date_to=date_to,
        )
        return AdminStatusDistributionResponse(
            generated_at=overview.generated_at,
            total_claims=overview.total_claims,
            buckets=overview.status_distribution,
        )

    async def get_submission_trends(
        self,
        *,
        granularity: str = "daily",
        insurance_type: str | None = None,
        date_from: datetime | None = None,
        date_to: datetime | None = None,
    ) -> AdminSubmissionTrendsResponse:
        items = await self._load_unified_claims(
            insurance_type=insurance_type,
            date_from=date_from,
            date_to=date_to,
        )
        buckets: dict[str, dict[str, int]] = defaultdict(
            lambda: {"total": 0, "motor": 0, "health": 0, "life": 0}
        )
        norm_gran = granularity.strip().lower()
        if norm_gran not in {"daily", "weekly", "monthly"}:
            norm_gran = "daily"

        for item in items:
            dt = item.submitted_at
            if norm_gran == "monthly":
                period = dt.strftime("%Y-%m")
            elif norm_gran == "weekly":
                iso = dt.isocalendar()
                period = f"{iso.year}-W{iso.week:02d}"
            else:
                period = dt.strftime("%Y-%m-%d")

            buckets[period]["total"] += 1
            if item.insurance_type in buckets[period]:
                buckets[period][item.insurance_type] += 1

        points = [
            AdminSubmissionTrendPoint(
                period=period,
                total=vals["total"],
                motor=vals["motor"],
                health=vals["health"],
                life=vals["life"],
            )
            for period, vals in sorted(buckets.items())
        ]
        return AdminSubmissionTrendsResponse(
            generated_at=datetime.now(UTC),
            granularity=norm_gran,
            points=points,
        )

    async def list_pending_claims(
        self,
        *,
        insurance_type: str | None = None,
        search: str | None = None,
        page: int = 1,
        page_size: int = 25,
    ) -> AdminClaimsReportListResponse:
        items = await self._load_unified_claims(
            insurance_type=insurance_type,
            search=search,
        )
        pending = [c for c in items if c.canonical_status not in _TERMINAL_CANONICAL_STATUSES]
        pending.sort(key=lambda c: c.submitted_at)
        total = len(pending)
        start_idx = (page - 1) * page_size
        return AdminClaimsReportListResponse(
            generated_at=datetime.now(UTC),
            total=total,
            page=page,
            page_size=page_size,
            items=pending[start_idx : start_idx + page_size],
        )

    async def get_decisions_report(
        self,
        *,
        date_from: datetime | None = None,
        date_to: datetime | None = None,
        limit: int = 100,
    ) -> AdminDecisionsReportResponse:
        start_dt, end_dt = _parse_date_bounds(date_from, date_to)
        staff_rows = (
            await self.db.execute(select(StaffProfile.id, StaffProfile.full_name))
        ).all()
        staff_names = {row[0]: row[1] for row in staff_rows}

        rows = (
            await self.db.execute(
                select(MotorClaimDecisionRecord, Claim.claim_number)
                .join(Claim, MotorClaimDecisionRecord.claim_id == Claim.id)
                .where(MotorClaimDecisionRecord.decision_status != "SUPERSEDED")
                .order_by(MotorClaimDecisionRecord.created_at.desc())
            )
        ).all()

        items: list[AdminDecisionReportItem] = []
        approved_count = 0
        rejected_count = 0
        pending_count = 0
        total_approved_paise = 0

        for dec, claim_number in rows:
            created = _ensure_utc(dec.created_at) or datetime.now(UTC)
            submitted = _ensure_utc(dec.submitted_at)
            if start_dt is not None and created < start_dt:
                continue
            if end_dt is not None and created > end_dt:
                continue

            if dec.decision_status == "APPROVED_BY_REVIEWER":
                approved_count += 1
                if dec.approved_amount_paise:
                    total_approved_paise += dec.approved_amount_paise
            elif dec.decision_status == "REJECTED_BY_REVIEWER":
                rejected_count += 1
            else:
                pending_count += 1

            items.append(
                AdminDecisionReportItem(
                    decision_id=dec.id,
                    decision_reference=dec.decision_reference,
                    claim_id=dec.claim_id,
                    claim_reference=claim_number,
                    insurance_type="motor",
                    decision_type=dec.decision_type,
                    decision_status=dec.decision_status,
                    approved_amount_paise=dec.approved_amount_paise,
                    authority_reference=dec.authority_reference,
                    reviewer_role=dec.reviewer_role,
                    reviewer_name=staff_names.get(dec.reviewer_user_id),
                    submitted_at=submitted,
                    created_at=created,
                )
            )

        return AdminDecisionsReportResponse(
            generated_at=datetime.now(UTC),
            total=len(items),
            approved_count=approved_count,
            rejected_count=rejected_count,
            pending_or_returned_count=pending_count,
            total_approved_amount_paise=total_approved_paise,
            items=items[:limit],
        )

    async def get_settlements_report(
        self,
        *,
        date_from: datetime | None = None,
        date_to: datetime | None = None,
        limit: int = 100,
    ) -> AdminSettlementsReportResponse:
        start_dt, end_dt = _parse_date_bounds(date_from, date_to)
        rows = (
            await self.db.execute(
                select(ClaimSettlement, Claim.claim_number)
                .join(Claim, ClaimSettlement.claim_id == Claim.id)
                .order_by(ClaimSettlement.created_at.desc())
            )
        ).all()

        items: list[AdminSettlementReportItem] = []
        paid_count = 0
        processing_count = 0
        total_paid_paise = 0

        for stl, claim_number in rows:
            created = _ensure_utc(stl.created_at) or datetime.now(UTC)
            paid_at = _ensure_utc(stl.paid_at)
            if start_dt is not None and created < start_dt:
                continue
            if end_dt is not None and created > end_dt:
                continue

            if stl.settlement_status in {"paid", "settled"}:
                paid_count += 1
                total_paid_paise += stl.net_payable_paise
            else:
                processing_count += 1

            items.append(
                AdminSettlementReportItem(
                    settlement_id=stl.id,
                    settlement_reference=stl.settlement_reference,
                    claim_id=stl.claim_id,
                    claim_reference=claim_number,
                    insurance_type="motor",
                    settlement_status=stl.settlement_status,
                    net_payable_paise=stl.net_payable_paise,
                    paid_at=paid_at,
                    created_at=created,
                )
            )

        return AdminSettlementsReportResponse(
            generated_at=datetime.now(UTC),
            total=len(items),
            paid_count=paid_count,
            processing_count=processing_count,
            total_paid_amount_paise=total_paid_paise,
            items=items[:limit],
        )

    async def export_claims_csv(
        self,
        staff: StaffPrincipal,
        *,
        insurance_type: str | None = None,
        claim_status: str | None = None,
        assignment_status: str | None = None,
        search: str | None = None,
        date_from: datetime | None = None,
        date_to: datetime | None = None,
    ) -> str:
        items = await self._load_unified_claims(
            insurance_type=insurance_type,
            claim_status=claim_status,
            assignment_status=assignment_status,
            search=search,
            date_from=date_from,
            date_to=date_to,
        )
        items.sort(key=lambda c: c.submitted_at, reverse=True)

        buf = io.StringIO()
        writer = csv.writer(buf)
        writer.writerow(
            [
                "Claim Reference",
                "Insurance Type",
                "Policy Reference",
                "Customer Name",
                "Claim Type",
                "Status",
                "Raw Status",
                "Assignment Status",
                "Assigned Staff",
                "Claimed Amount (INR)",
                "Approved Amount (INR)",
                "Settled Amount (INR)",
                "Submitted At (UTC)",
                "Updated At (UTC)",
            ]
        )
        for item in items:
            writer.writerow(
                [
                    _sanitize_csv_cell(item.claim_reference),
                    _sanitize_csv_cell(item.insurance_type.upper()),
                    _sanitize_csv_cell(item.policy_reference),
                    _sanitize_csv_cell(item.customer_name),
                    _sanitize_csv_cell(item.claim_type),
                    _sanitize_csv_cell(item.status_label),
                    _sanitize_csv_cell(item.raw_status),
                    _sanitize_csv_cell(item.assignment_status),
                    _sanitize_csv_cell(item.assigned_staff_name or "Unassigned"),
                    f"{item.claimed_amount_paise / 100:.2f}"
                    if item.claimed_amount_paise is not None
                    else "",
                    f"{item.approved_amount_paise / 100:.2f}"
                    if item.approved_amount_paise is not None
                    else "",
                    f"{item.settled_amount_paise / 100:.2f}"
                    if item.settled_amount_paise is not None
                    else "",
                    item.submitted_at.isoformat(),
                    item.updated_at.isoformat(),
                ]
            )

        self.db.add(
            StaffAuditLog(
                actor_id=staff.user_id,
                actor_role=staff.role,
                action="admin.reports.claims_exported",
                resource_type="claim_report",
                resource_id="all_claims",
                details_json={
                    "row_count": len(items),
                    "insurance_type": insurance_type or "all",
                    "claim_status": claim_status or "all",
                    "assignment_status": assignment_status or "all",
                },
            )
        )
        await self.db.commit()
        return buf.getvalue()
