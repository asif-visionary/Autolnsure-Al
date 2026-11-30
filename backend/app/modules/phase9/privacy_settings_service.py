"""Accessibility/Language Preferences, Privacy/Consent Overview & Account Deletion Service."""

from datetime import UTC, datetime
from typing import Any
from uuid import UUID, uuid4

from fastapi import status
from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.exceptions import AppError
from app.core.security import CurrentPrincipal
from app.modules.dashboard.models import Claim, Policy
from app.modules.identity.models import AuthAuditEvent, ConsentRecord, CustomerProfile
from app.modules.payments.models import Payment, Refund
from app.modules.phase9.models import CustomerSetting, DeletionHold, Grievance, PrivacyRequest
from app.modules.phase9.schemas import (
    AccountDeletionRequestCreate,
    CustomerSettingsResponse,
    CustomerSettingsUpdateRequest,
    DeletionHoldResponse,
    PrivacyOverviewResponse,
    PrivacyRequestCreate,
    PrivacyRequestResponse,
)

DATA_CATEGORIES_COLLECTED = [
    {
        "category": "Identity & Profile",
        "purpose": "Customer authentication, KYC matching, and policy ownership verification.",
        "retention": "Retained for active account + statutory insurance audit period.",
    },
    {
        "category": "Vehicles & Policies",
        "purpose": "Motor insurance policy tracking, IDV/coverage display, and renewal reminders.",
        "retention": "Retained while policies are active and per IRDAI record retention rules.",
    },
    {
        "category": "Claims, Repairs & Payments",
        "purpose": "Claim processing, surveyor coordination, payment verification, and receipts.",
        "retention": "Financial and claim audit records cannot be destructively erased during statutory retention.",
    },
    {
        "category": "InsureMate AI & Support Interactions",
        "purpose": "Customer-visible assistance, support tickets, and grievance resolution.",
        "retention": "Controlled by your consent settings and support audit policies.",
    },
]


class PrivacySettingsService:
    def __init__(self, db: AsyncSession) -> None:
        self.db = db
        self.settings = get_settings()

    async def get_or_create_settings(self, customer_id: UUID) -> CustomerSetting:
        res = await self.db.execute(
            select(CustomerSetting).where(CustomerSetting.customer_id == customer_id)
        )
        row = res.scalar_one_or_none()
        if row is None:
            prof_res = await self.db.execute(
                select(CustomerProfile).where(CustomerProfile.id == customer_id)
            )
            prof = prof_res.scalar_one_or_none()
            row = CustomerSetting(
                customer_id=customer_id,
                preferred_language=prof.preferred_language if prof is not None else "en",
            )
            self.db.add(row)
            await self.db.commit()
            await self.db.refresh(row)
        return row

    async def get_settings_response(
        self, principal: CurrentPrincipal
    ) -> CustomerSettingsResponse:
        row = await self.get_or_create_settings(principal.user_id)
        return CustomerSettingsResponse(
            preferred_language=row.preferred_language,  # type: ignore[arg-type]
            text_size=row.text_size,  # type: ignore[arg-type]
            high_contrast=row.high_contrast,
            reduced_motion=row.reduced_motion,
            screen_reader_hints=row.screen_reader_hints,
            date_format=row.date_format,
            currency_display=row.currency_display,
            updated_at=row.updated_at,
        )

    async def update_settings(
        self,
        principal: CurrentPrincipal,
        payload: CustomerSettingsUpdateRequest,
    ) -> CustomerSettingsResponse:
        row = await self.get_or_create_settings(principal.user_id)
        updates = payload.model_dump(exclude_unset=True)
        for key, value in updates.items():
            setattr(row, key, value)

        if "preferred_language" in updates:
            prof_res = await self.db.execute(
                select(CustomerProfile).where(CustomerProfile.id == principal.user_id)
            )
            prof = prof_res.scalar_one_or_none()
            if prof is not None:
                prof.preferred_language = updates["preferred_language"]

        await self.db.commit()
        await self.db.refresh(row)
        return await self.get_settings_response(principal)

    async def get_privacy_overview(
        self, principal: CurrentPrincipal
    ) -> PrivacyOverviewResponse:
        consents_res = await self.db.execute(
            select(ConsentRecord)
            .where(ConsentRecord.user_id == principal.user_id)
            .order_by(desc(ConsentRecord.granted_at))
        )
        latest_consents: dict[str, dict[str, object]] = {}
        for c in consents_res.scalars().all():
            if c.consent_type not in latest_consents:
                latest_consents[c.consent_type] = {
                    "id": str(c.id),
                    "consent_type": c.consent_type,
                    "consent_version": c.consent_version,
                    "granted": c.granted,
                    "granted_at": c.granted_at.isoformat(),
                    "revoked_at": c.revoked_at.isoformat() if c.revoked_at else None,
                    "collection_context": c.collection_context,
                }

        req_res = await self.db.execute(
            select(PrivacyRequest)
            .where(PrivacyRequest.customer_id == principal.user_id)
            .order_by(desc(PrivacyRequest.requested_at))
            .limit(15)
        )
        requests = list(req_res.scalars().all())
        active_deletion: dict[str, Any] | None = None
        serialized_requests: list[dict[str, Any]] = []
        for r in requests:
            holds_res = await self.db.execute(
                select(DeletionHold).where(
                    DeletionHold.privacy_request_id == r.id,
                    DeletionHold.customer_id == principal.user_id,
                )
            )
            holds = [
                {
                    "id": str(h.id),
                    "hold_type": h.hold_type,
                    "resource_type": h.resource_type,
                    "reason": h.reason,
                    "is_blocking": h.is_blocking,
                }
                for h in holds_res.scalars().all()
            ]
            item: dict[str, Any] = {
                "id": str(r.id),
                "request_reference": r.request_reference,
                "request_type": r.request_type,
                "status": r.status,
                "reason": r.reason,
                "hold_summary": r.hold_summary,
                "holds": holds,
                "requested_at": r.requested_at.isoformat(),
                "completed_at": r.completed_at.isoformat() if r.completed_at else None,
                "cancelled_at": r.cancelled_at.isoformat() if r.cancelled_at else None,
            }
            serialized_requests.append(item)
            if (
                r.request_type == "account_deletion"
                and r.status in {"submitted", "in_review", "on_hold"}
                and active_deletion is None
            ):
                active_deletion = item

        return PrivacyOverviewResponse(
            privacy_policy_version=self.settings.privacy_policy_version,
            terms_of_service_version=self.settings.terms_of_service_version,
            data_categories_collected=DATA_CATEGORIES_COLLECTED,
            consents=list(latest_consents.values()),
            active_deletion_request=active_deletion,
            recent_privacy_requests=serialized_requests,
        )

    async def _build_privacy_request_response(self, req: PrivacyRequest) -> PrivacyRequestResponse:
        holds_res = await self.db.execute(
            select(DeletionHold).where(
                DeletionHold.privacy_request_id == req.id,
                DeletionHold.customer_id == req.customer_id,
            )
        )
        return PrivacyRequestResponse(
            id=req.id,
            request_reference=req.request_reference,
            request_type=req.request_type,
            status=req.status,
            reason=req.reason,
            hold_summary=req.hold_summary,
            holds=[
                DeletionHoldResponse(
                    id=h.id,
                    hold_type=h.hold_type,
                    resource_type=h.resource_type,
                    resource_id=h.resource_id,
                    reason=h.reason,
                    is_blocking=h.is_blocking,
                )
                for h in holds_res.scalars().all()
            ],
            requested_at=req.requested_at,
            completed_at=req.completed_at,
            cancelled_at=req.cancelled_at,
        )

    async def create_privacy_request(
        self,
        principal: CurrentPrincipal,
        payload: PrivacyRequestCreate,
    ) -> PrivacyRequestResponse:
        if payload.request_type == "account_deletion":
            raise AppError(
                "USE_DELETION_ENDPOINT",
                "Use POST /customer/privacy/deletion-request with confirmation phrase to request account deletion.",
                status.HTTP_400_BAD_REQUEST,
            )
        now = datetime.now(UTC)
        ref = f"PRV-{now.year}-{uuid4().hex[:6].upper()}"
        req_status = "completed" if payload.request_type == "data_export" else "submitted"
        details: dict[str, object] | None = None
        if payload.request_type == "data_export":
            prof_res = await self.db.execute(
                select(CustomerProfile).where(CustomerProfile.id == principal.user_id)
            )
            prof = prof_res.scalar_one_or_none()
            pol_res = await self.db.execute(
                select(Policy.policy_number).where(Policy.customer_id == principal.user_id)
            )
            clm_res = await self.db.execute(
                select(Claim.claim_number).where(Claim.customer_id == principal.user_id)
            )
            details = {
                "generated_at": now.isoformat(),
                "display_name": prof.display_name if prof else None,
                "policy_numbers": [r[0] for r in pol_res.all()],
                "claim_numbers": [r[0] for r in clm_res.all()],
                "note": "Internal staff/fraud/reserve fields are excluded from customer data exports.",
            }

        req = PrivacyRequest(
            request_reference=ref,
            customer_id=principal.user_id,
            request_type=payload.request_type,
            status=req_status,
            reason=payload.reason.strip() if payload.reason else None,
            details_json=details,
            completed_at=now if req_status == "completed" else None,
        )
        self.db.add(req)
        await self.db.commit()
        await self.db.refresh(req)
        return await self._build_privacy_request_response(req)

    async def _evaluate_deletion_holds(self, customer_id: UUID) -> list[tuple[str, str, UUID | None, str]]:
        holds: list[tuple[str, str, UUID | None, str]] = []

        active_policies = await self.db.execute(
            select(Policy.id, Policy.policy_number, Policy.status).where(
                Policy.customer_id == customer_id,
                Policy.status.in_(["active", "pending_renewal", "grace_period"]),
            )
        )
        for pid, pnum, pstat in active_policies.all():
            holds.append(
                (
                    "active_policy",
                    "policy",
                    pid,
                    f"Policy {pnum} is currently '{pstat}' and must expire or be cancelled before account deletion.",
                )
            )

        open_claims = await self.db.execute(
            select(Claim.id, Claim.claim_number, Claim.customer_status).where(
                Claim.customer_id == customer_id,
                Claim.customer_status.notin_(["closed", "rejected", "settled"]),
            )
        )
        for cid, cnum, cstat in open_claims.all():
            holds.append(
                (
                    "open_claim",
                    "claim",
                    cid,
                    f"Claim {cnum} is currently '{cstat}' and must reach a terminal state before deletion.",
                )
            )

        pending_payments = await self.db.execute(
            select(Payment.id, Payment.payment_status).where(
                Payment.customer_id == customer_id,
                Payment.payment_status.in_(["created", "pending", "authorized"]),
            )
        )
        for pay_id, pay_status in pending_payments.all():
            holds.append(
                (
                    "pending_payment_or_refund",
                    "payment",
                    pay_id,
                    f"Payment {pay_id} is '{pay_status}' and must settle or expire first.",
                )
            )

        open_refunds = await self.db.execute(
            select(Refund.id, Refund.refund_status).where(
                Refund.customer_id == customer_id,
                Refund.refund_status.in_(["requested", "processing"]),
            )
        )
        for ref_id, ref_status in open_refunds.all():
            holds.append(
                (
                    "pending_payment_or_refund",
                    "refund",
                    ref_id,
                    f"Refund {ref_id} is '{ref_status}' and must complete before deletion.",
                )
            )

        open_grievances = await self.db.execute(
            select(Grievance.id, Grievance.grievance_reference, Grievance.status).where(
                Grievance.customer_id == customer_id,
                Grievance.status.notin_(["resolved", "closed"]),
            )
        )
        for gid, gref, gstat in open_grievances.all():
            holds.append(
                (
                    "open_grievance",
                    "grievance",
                    gid,
                    f"Grievance {gref} is '{gstat}' and must be resolved/closed before deletion.",
                )
            )

        return holds

    async def create_account_deletion_request(
        self,
        principal: CurrentPrincipal,
        payload: AccountDeletionRequestCreate,
        *,
        ip_hash: str | None = None,
    ) -> PrivacyRequestResponse:
        if payload.confirm_phrase.strip() != "DELETE MY ACCOUNT":
            raise AppError(
                "CONFIRMATION_PHRASE_MISMATCH",
                "Please type 'DELETE MY ACCOUNT' exactly to confirm your deletion request.",
                status.HTTP_400_BAD_REQUEST,
            )

        existing_res = await self.db.execute(
            select(PrivacyRequest).where(
                PrivacyRequest.customer_id == principal.user_id,
                PrivacyRequest.request_type == "account_deletion",
                PrivacyRequest.status.in_(["submitted", "in_review", "on_hold"]),
            )
        )
        existing = existing_res.scalar_one_or_none()
        if existing is not None:
            return await self._build_privacy_request_response(existing)

        blocking_holds = await self._evaluate_deletion_holds(principal.user_id)
        now = datetime.now(UTC)
        ref = f"DEL-{now.year}-{uuid4().hex[:6].upper()}"
        req_status = "on_hold" if blocking_holds else "submitted"
        hold_summary = (
            f"{len(blocking_holds)} active dependency hold(s) block immediate deletion. Financial & regulatory audit records are retained per statutory rules."
            if blocking_holds
            else "No active blocking holds found. Account placed in pending deletion review; financial/claim audit logs remain retained per statutory rules."
        )

        req = PrivacyRequest(
            request_reference=ref,
            customer_id=principal.user_id,
            request_type="account_deletion",
            status=req_status,
            reason=payload.reason.strip(),
            hold_summary=hold_summary,
        )
        self.db.add(req)
        await self.db.flush()

        for hold_type, resource_type, resource_id, reason in blocking_holds:
            self.db.add(
                DeletionHold(
                    privacy_request_id=req.id,
                    customer_id=principal.user_id,
                    hold_type=hold_type,
                    resource_type=resource_type,
                    resource_id=resource_id,
                    reason=reason,
                    is_blocking=True,
                )
            )

        if not blocking_holds:
            prof_res = await self.db.execute(
                select(CustomerProfile).where(CustomerProfile.id == principal.user_id)
            )
            prof = prof_res.scalar_one_or_none()
            if prof is not None:
                prof.account_status = "deletion_pending"
                prof.sessions_revoked_after = now

        self.db.add(
            AuthAuditEvent(
                user_id=principal.user_id,
                event_type="account_deletion_requested",
                provider="autoinsure_privacy",
                outcome="success",
                ip_hash=ip_hash,
                safe_metadata={
                    "request_reference": ref,
                    "status": req_status,
                    "hold_count": len(blocking_holds),
                },
            )
        )
        await self.db.commit()
        await self.db.refresh(req)
        return await self._build_privacy_request_response(req)

    async def cancel_deletion_request(
        self,
        principal: CurrentPrincipal,
        request_id: UUID,
        *,
        ip_hash: str | None = None,
    ) -> PrivacyRequestResponse:
        res = await self.db.execute(
            select(PrivacyRequest).where(
                PrivacyRequest.id == request_id,
                PrivacyRequest.customer_id == principal.user_id,
                PrivacyRequest.request_type == "account_deletion",
            )
        )
        req = res.scalar_one_or_none()
        if req is None:
            raise AppError("PRIVACY_REQUEST_NOT_FOUND", "Deletion request not found.", status.HTTP_404_NOT_FOUND)
        if req.status not in {"submitted", "in_review", "on_hold"}:
            raise AppError(
                "CANNOT_CANCEL_REQUEST",
                "Only pending or on-hold deletion requests can be cancelled.",
                status.HTTP_409_CONFLICT,
            )

        now = datetime.now(UTC)
        req.status = "cancelled"
        req.cancelled_at = now

        prof_res = await self.db.execute(
            select(CustomerProfile).where(CustomerProfile.id == principal.user_id)
        )
        prof = prof_res.scalar_one_or_none()
        if prof is not None and prof.account_status == "deletion_pending":
            prof.account_status = "active"

        self.db.add(
            AuthAuditEvent(
                user_id=principal.user_id,
                event_type="account_deletion_cancelled",
                provider="autoinsure_privacy",
                outcome="success",
                ip_hash=ip_hash,
                safe_metadata={"request_reference": req.request_reference},
            )
        )
        await self.db.commit()
        await self.db.refresh(req)
        return await self._build_privacy_request_response(req)
