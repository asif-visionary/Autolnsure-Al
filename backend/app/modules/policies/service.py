"""Insurance Policy Management, Coverage, Documents, Renewals, Changes, Cancellation & Quote Service."""

from datetime import UTC, datetime
from math import ceil
from uuid import UUID
from zoneinfo import ZoneInfo

from fastapi import status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings, get_settings
from app.core.exceptions import AppError
from app.core.security import CurrentPrincipal
from app.modules.dashboard.models import CustomerActivityEvent, Policy, Vehicle
from app.modules.dashboard.status_mappings import AUTHORIZED_POLICY_SOURCES, mask_policy_number
from app.modules.identity.repository import IdentityRepository
from app.modules.insurance.adapter import InsuranceProviderAdapter, get_insurance_provider_adapter
from app.modules.insurance.models import (
    InsuranceProposal,
    InsuranceQuote,
    PolicyAddon,
    PolicyCancellationRequest,
    PolicyChangeRequest,
    PolicyCoverage,
    PolicyDocument,
    PolicyExclusion,
    RenewalRequest,
)
from app.modules.insurance.state_machines import PERMITTED_POLICY_CHANGE_TYPES
from app.modules.policies.repository import PolicyRepository
from app.modules.policies.schemas import (
    PolicyAddonItemResponse,
    PolicyCancellationCreateRequest,
    PolicyCancellationRequestResponse,
    PolicyChangeCreateRequest,
    PolicyChangeRequestResponse,
    PolicyCoverageItemResponse,
    PolicyCoverageResponse,
    PolicyDetailResponse,
    PolicyDocumentDownloadResponse,
    PolicyDocumentResponse,
    PolicyExclusionItemResponse,
    PolicyListResponse,
    PolicySummaryResponse,
    ProposalCreateRequest,
    ProposalResponse,
    QuoteCompareItem,
    QuoteCompareRequest,
    QuoteCompareResponse,
    QuoteCreateRequest,
    QuoteListResponse,
    QuoteResponse,
    RenewalRequestResponse,
)
from app.modules.vehicles.document_storage import get_document_storage
from app.modules.vehicles.repository import VehicleRepository

PROHIBITED_CHANGE_KEYS = frozenset(
    {
        "premium_amount_paise",
        "total_premium_paise",
        "idv_paise",
        "status",
        "verification_status",
        "effective_to",
        "customer_id",
        "policy_number",
    }
)


class PolicyService:
    def __init__(
        self,
        db: AsyncSession,
        *,
        settings: Settings | None = None,
        api_origin: str = "",
        adapter: InsuranceProviderAdapter | None = None,
    ) -> None:
        self.db = db
        self.settings = settings or get_settings()
        self.repo = PolicyRepository(db)
        self.vehicle_repo = VehicleRepository(db)
        self.identity_repo = IdentityRepository(db)
        self.adapter = adapter or get_insurance_provider_adapter(self.settings)
        self.doc_storage = get_document_storage(self.settings, api_origin=api_origin)

    async def list_policies(
        self,
        principal: CurrentPrincipal,
        *,
        status_filter: str | None = None,
        verification_filter: str | None = None,
        policy_type: str | None = None,
        vehicle_id: UUID | None = None,
        search: str | None = None,
        start_from: datetime | None = None,
        expiry_to: datetime | None = None,
        sort: str = "-created_at",
        page: int = 1,
        page_size: int = 20,
    ) -> PolicyListResponse:
        rows, total = await self.repo.list_policies(
            principal.user_id,
            status_filter=status_filter,
            verification_filter=verification_filter,
            policy_type=policy_type,
            vehicle_id=vehicle_id,
            search=search,
            start_from=start_from,
            expiry_to=expiry_to,
            sort=sort,
            page=page,
            page_size=page_size,
        )
        total_pages = max(1, ceil(total / page_size)) if total else 1
        return PolicyListResponse(
            items=[self._to_policy_summary(p, v) for p, v in rows],
            total_items=total,
            page=page,
            page_size=page_size,
            total_pages=total_pages,
        )

    async def get_policy_detail(
        self, principal: CurrentPrincipal, policy_id: UUID
    ) -> PolicyDetailResponse:
        found = await self.repo.get_customer_policy(principal.user_id, policy_id)
        if found is None:
            raise AppError("POLICY_NOT_FOUND", "Policy not found.", status.HTTP_404_NOT_FOUND)
        policy, vehicle = found
        covs, addons, excls = await self.repo.get_policy_coverages_addons_exclusions(
            principal.user_id, policy_id
        )
        docs = await self.repo.list_policy_documents(principal.user_id, policy_id)
        return PolicyDetailResponse(
            policy=self._to_policy_summary(policy, vehicle),
            insurer_contact=policy.insurer_contact_json,
            coverages=[self._to_cov_item(c) for c in covs],
            addons=[self._to_addon_item(a) for a in addons],
            exclusions=[self._to_excl_item(e) for e in excls],
            documents=[self._to_doc_item(d) for d in docs],
        )

    async def get_policy_coverage(
        self, principal: CurrentPrincipal, policy_id: UUID
    ) -> PolicyCoverageResponse:
        found = await self.repo.get_customer_policy(principal.user_id, policy_id)
        if found is None:
            raise AppError("POLICY_NOT_FOUND", "Policy not found.", status.HTTP_404_NOT_FOUND)
        policy, _ = found
        covs, addons, excls = await self.repo.get_policy_coverages_addons_exclusions(
            principal.user_id, policy_id
        )
        note = (
            None
            if covs
            else "Structured clause-level coverage schedule was not supplied by the insurer for this policy yet."
        )
        return PolicyCoverageResponse(
            policy_id=policy.id,
            verification_status=policy.verification_status,
            information_source=policy.information_source,
            coverages=[self._to_cov_item(c) for c in covs],
            addons=[self._to_addon_item(a) for a in addons],
            exclusions=[self._to_excl_item(e) for e in excls],
            notes=note,
        )

    async def list_policy_documents(
        self, principal: CurrentPrincipal, policy_id: UUID
    ) -> list[PolicyDocumentResponse]:
        found = await self.repo.get_customer_policy(principal.user_id, policy_id)
        if found is None:
            raise AppError("POLICY_NOT_FOUND", "Policy not found.", status.HTTP_404_NOT_FOUND)
        docs = await self.repo.list_policy_documents(principal.user_id, policy_id)
        return [self._to_doc_item(d) for d in docs]

    async def get_policy_document_download(
        self,
        principal: CurrentPrincipal,
        policy_id: UUID,
        document_id: UUID,
        *,
        ip_hash: str | None = None,
    ) -> PolicyDocumentDownloadResponse:
        doc = await self.repo.get_policy_document(principal.user_id, policy_id, document_id)
        if doc is None:
            raise AppError("POLICY_DOCUMENT_NOT_FOUND", "Policy document not found.", status.HTTP_404_NOT_FOUND)

        if not doc.private_object_key.startswith(f"{principal.user_id}/"):
            raise AppError("FORBIDDEN_DOCUMENT_ACCESS", "Document access denied.", status.HTTP_403_FORBIDDEN)

        signed = await self.doc_storage.create_signed_download_url(
            customer_id=principal.user_id,
            doc_id=doc.id,
            object_key=doc.private_object_key,
            ttl_seconds=self.settings.document_signed_url_ttl_seconds,
            resource_type="policy",
        )
        await self.identity_repo.add_audit_event(
            user_id=principal.user_id,
            event_type="document.download_url_issued",
            outcome="success",
            ip_hash=ip_hash,
            safe_metadata={"resource": "policy_document", "document_type": doc.document_type},
        )
        await self.db.commit()
        notice = (
            None
            if doc.is_official_contract
            else "System/uploaded summary only — not an insurer-issued official contract."
        )
        return PolicyDocumentDownloadResponse(
            document_id=doc.id,
            download_url=signed.download_url,
            expires_at=signed.expires_at,
            original_filename=doc.original_filename,
            is_official_contract=doc.is_official_contract,
            notice=notice,
        )

    async def request_policy_renewal(
        self,
        principal: CurrentPrincipal,
        policy_id: UUID,
        *,
        idempotency_key: str | None = None,
        ip_hash: str | None = None,
    ) -> RenewalRequestResponse:
        found = await self.repo.get_customer_policy(principal.user_id, policy_id)
        if found is None:
            raise AppError("POLICY_NOT_FOUND", "Policy not found.", status.HTTP_404_NOT_FOUND)
        policy, vehicle = found

        if idempotency_key:
            replayed = (
                await self.db.execute(
                    select(RenewalRequest).where(
                        RenewalRequest.customer_id == principal.user_id,
                        RenewalRequest.policy_id == policy_id,
                        RenewalRequest.idempotency_key == idempotency_key,
                    )
                )
            ).scalar_one_or_none()
            if replayed is not None:
                return self._to_renewal_response(
                    replayed,
                    message="Returned existing renewal request for this idempotency key.",
                )

        if policy.cancelled_at is not None or policy.status == "cancelled":
            raise AppError("POLICY_CANCELLED", "Cancelled policies cannot be renewed.", status.HTTP_409_CONFLICT)
        if policy.replaced_by_policy_id is not None or policy.renewal_status == "renewed":
            raise AppError("POLICY_ALREADY_RENEWED", "A replacement renewal policy already exists.", status.HTTP_409_CONFLICT)
        if policy.source_type not in AUTHORIZED_POLICY_SOURCES or policy.verification_status not in (
            "verified",
            "manually_reviewed",
        ):
            raise AppError(
                "POLICY_UNVERIFIED_FOR_RENEWAL",
                "Only verified policies can initiate an insurer renewal workflow.",
                status.HTTP_409_CONFLICT,
            )

        now = datetime.now(UTC)
        ist_tz = ZoneInfo("Asia/Kolkata")
        if policy.effective_to is not None:
            eff_to = policy.effective_to.replace(tzinfo=UTC) if policy.effective_to.tzinfo is None else policy.effective_to
            days_until_expiry = (eff_to.astimezone(ist_tz).date() - now.astimezone(ist_tz).date()).days
            if days_until_expiry > 60:
                raise AppError(
                    "RENEWAL_WINDOW_NOT_OPEN",
                    "Policy renewal window opens 60 days prior to policy expiry.",
                    status.HTTP_409_CONFLICT,
                )

        existing_open = (
            await self.db.execute(
                select(RenewalRequest).where(
                    RenewalRequest.customer_id == principal.user_id,
                    RenewalRequest.policy_id == policy_id,
                    RenewalRequest.request_status.in_(
                        (
                            "eligibility_pending",
                            "eligible",
                            "quote_requested",
                            "quote_available",
                            "customer_review",
                            "payment_pending",
                            "issuance_pending",
                        )
                    ),
                )
            )
        ).scalar_one_or_none()
        if existing_open is not None:
            raise AppError(
                "RENEWAL_ALREADY_PENDING",
                "An active renewal request already exists for this policy.",
                status.HTTP_409_CONFLICT,
            )

        outcome = await self.adapter.request_renewal_quote(
            policy_number=policy.policy_number,
            registration_normalized=vehicle.registration_number,
        )
        req = RenewalRequest(
            policy_id=policy.id,
            customer_id=principal.user_id,
            request_status=outcome.status,
            provider_reference=outcome.provider_reference,
            quote_reference=str(outcome.extra.get("quote_reference")) if outcome.extra.get("quote_reference") else None,
            idempotency_key=idempotency_key,
            failure_reason=None if outcome.accepted else outcome.message,
            requested_at=now,
        )
        self.db.add(req)
        await self.db.flush()

        self.db.add(
            CustomerActivityEvent(
                customer_id=principal.user_id,
                event_type="renewal_reminder_generated",
                description=f"Submitted renewal request for policy {policy.policy_number_masked or mask_policy_number(policy.policy_number)}.",
                related_resource_type="policy",
                related_resource_id=policy.id,
                occurred_at=now,
            )
        )
        await self.identity_repo.add_audit_event(
            user_id=principal.user_id,
            event_type="policy.renewal_requested",
            outcome="success" if outcome.accepted else "blocked",
            ip_hash=ip_hash,
            safe_metadata={"status": outcome.status},
        )
        await self.db.commit()
        await self.db.refresh(req)
        return self._to_renewal_response(req, message=outcome.message)

    async def create_change_request(
        self,
        principal: CurrentPrincipal,
        policy_id: UUID,
        payload: PolicyChangeCreateRequest,
        *,
        ip_hash: str | None = None,
    ) -> PolicyChangeRequestResponse:
        found = await self.repo.get_customer_policy(principal.user_id, policy_id)
        if found is None:
            raise AppError("POLICY_NOT_FOUND", "Policy not found.", status.HTTP_404_NOT_FOUND)
        policy, _ = found
        if payload.change_type not in PERMITTED_POLICY_CHANGE_TYPES:
            raise AppError("UNSUPPORTED_CHANGE_TYPE", "Unsupported policy change type.", status.HTTP_422_UNPROCESSABLE_ENTITY)

        forbidden_keys = sorted(k for k in payload.proposed_data if k in PROHIBITED_CHANGE_KEYS)
        if forbidden_keys:
            raise AppError(
                "PROHIBITED_POLICY_FIELD",
                f"Contract terms ({', '.join(forbidden_keys)}) cannot be altered via customer change requests.",
                status.HTTP_422_UNPROCESSABLE_ENTITY,
            )

        if policy.status == "cancelled" or policy.cancelled_at is not None:
            raise AppError("POLICY_CANCELLED", "Cancelled policies cannot accept endorsement requests.", status.HTTP_409_CONFLICT)
        if policy.status in ("expired", "lapsed"):
            raise AppError("POLICY_EXPIRED", "Expired policies cannot accept endorsement requests.", status.HTTP_409_CONFLICT)

        outcome = await self.adapter.submit_endorsement(
            policy_number=policy.policy_number,
            change_type=payload.change_type,
            proposed_data=payload.proposed_data,
        )
        req = PolicyChangeRequest(
            policy_id=policy.id,
            customer_id=principal.user_id,
            change_type=payload.change_type,
            proposed_data_json=payload.proposed_data,
            supporting_document_refs=payload.supporting_document_refs,
            request_status=outcome.status,
            provider_reference=outcome.provider_reference,
            notes=payload.notes,
        )
        self.db.add(req)
        await self.identity_repo.add_audit_event(
            user_id=principal.user_id,
            event_type="policy.change_requested",
            outcome="success",
            ip_hash=ip_hash,
            safe_metadata={"change_type": payload.change_type},
        )
        await self.db.commit()
        await self.db.refresh(req)
        return self._to_change_response(req)

    async def create_cancellation_request(
        self,
        principal: CurrentPrincipal,
        policy_id: UUID,
        payload: PolicyCancellationCreateRequest,
        *,
        ip_hash: str | None = None,
    ) -> PolicyCancellationRequestResponse:
        found = await self.repo.get_customer_policy(principal.user_id, policy_id)
        if found is None:
            raise AppError("POLICY_NOT_FOUND", "Policy not found.", status.HTTP_404_NOT_FOUND)
        policy, _ = found

        if policy.status == "cancelled" or policy.cancelled_at is not None:
            raise AppError("POLICY_ALREADY_CANCELLED", "Policy is already cancelled.", status.HTTP_409_CONFLICT)

        existing = (
            await self.db.execute(
                select(PolicyCancellationRequest).where(
                    PolicyCancellationRequest.customer_id == principal.user_id,
                    PolicyCancellationRequest.policy_id == policy_id,
                    PolicyCancellationRequest.request_status.in_(
                        ("submitted", "pending_review", "additional_information_required", "approved", "processing")
                    ),
                )
            )
        ).scalar_one_or_none()
        if existing is not None:
            raise AppError(
                "CANCELLATION_ALREADY_PENDING",
                "A cancellation request is already in progress for this policy.",
                status.HTTP_409_CONFLICT,
            )

        # Important: Submitting cancellation NEVER immediately sets Policy.status = 'cancelled' or invents refunds
        outcome = await self.adapter.submit_cancellation(
            policy_number=policy.policy_number,
            reason=payload.cancellation_reason,
        )
        req = PolicyCancellationRequest(
            policy_id=policy.id,
            customer_id=principal.user_id,
            cancellation_reason=payload.cancellation_reason.strip(),
            supporting_refs=payload.supporting_refs,
            request_status=outcome.status,
            provider_reference=outcome.provider_reference,
            terms_acknowledged=True,
            refund_amount_paise=None,
            refund_status="unavailable",
        )
        self.db.add(req)
        await self.identity_repo.add_audit_event(
            user_id=principal.user_id,
            event_type="policy.cancellation_requested",
            outcome="success",
            ip_hash=ip_hash,
        )
        await self.db.commit()
        await self.db.refresh(req)
        return self._to_cancel_response(req)

    async def generate_quotes(
        self,
        principal: CurrentPrincipal,
        payload: QuoteCreateRequest,
        *,
        ip_hash: str | None = None,
    ) -> QuoteListResponse:
        vehicle = await self.vehicle_repo.get_customer_vehicle(
            principal.user_id, payload.vehicle_id, include_archived=False
        )
        if vehicle is None:
            raise AppError("VEHICLE_NOT_FOUND", "Vehicle not found.", status.HTTP_404_NOT_FOUND)

        outcome = await self.adapter.generate_quotes(
            registration_normalized=vehicle.registration_number,
            vehicle_category=vehicle.vehicle_category,
            make=vehicle.make,
            model=vehicle.model,
            manufacturing_year=vehicle.manufacturing_year,
            fuel_type=vehicle.fuel_type,
            product_type=payload.product_type,
        )
        if not outcome.available:
            await self.identity_repo.add_audit_event(
                user_id=principal.user_id,
                event_type="quotes.unavailable",
                outcome="blocked",
                ip_hash=ip_hash,
                safe_metadata={"reason": outcome.reason_code},
            )
            await self.db.commit()
            raise AppError(
                code=outcome.reason_code or "QUOTE_PROVIDER_UNAVAILABLE",
                message=outcome.message,
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            )

        created: list[InsuranceQuote] = []
        for opt in outcome.options:
            q = InsuranceQuote(
                customer_id=principal.user_id,
                vehicle_id=vehicle.id,
                provider_code=opt.provider_code,
                insurer_name=opt.insurer_name,
                product_type=opt.product_type,
                product_name=opt.product_name,
                quote_status="available",
                source_type=opt.source_type,
                base_premium_paise=opt.base_premium_paise,
                tax_paise=opt.tax_paise,
                total_premium_paise=opt.total_premium_paise,
                idv_paise=opt.idv_paise,
                compulsory_deductible_paise=opt.compulsory_deductible_paise,
                voluntary_deductible_paise=opt.voluntary_deductible_paise,
                coverage_snapshot_json=opt.coverage_snapshot,
                addons_snapshot_json=opt.addons_snapshot,
                exclusions_snapshot_json=opt.exclusions_snapshot,
                terms_url=opt.terms_url,
                provider_quote_reference=opt.provider_quote_reference,
                expires_at=opt.expires_at,
            )
            self.db.add(q)
            created.append(q)

        await self.identity_repo.add_audit_event(
            user_id=principal.user_id,
            event_type="quotes.generated",
            outcome="success",
            ip_hash=ip_hash,
            safe_metadata={"count": len(created), "product_type": payload.product_type},
        )
        await self.db.commit()
        for q in created:
            await self.db.refresh(q)
        return QuoteListResponse(
            items=[self._to_quote_response(q) for q in created],
            provider_available=True,
            provider_status_message=outcome.message,
            total_items=len(created),
        )

    async def list_quotes(self, principal: CurrentPrincipal) -> QuoteListResponse:
        caps = self.adapter.capabilities()
        quotes = await self.repo.list_quotes(principal.user_id)
        return QuoteListResponse(
            items=[self._to_quote_response(q) for q in quotes],
            provider_available=caps.quote_generation,
            provider_status_message=(
                "Authorized quotation provider active."
                if caps.integration_status == "partner_live"
                else (
                    "Development fixture quotes enabled for non-production testing."
                    if caps.integration_status == "sandbox_fixture"
                    else "Live insurer quotation providers are not configured yet."
                )
            ),
            total_items=len(quotes),
        )

    async def get_quote(self, principal: CurrentPrincipal, quote_id: UUID) -> QuoteResponse:
        quote = await self.repo.get_quote(principal.user_id, quote_id)
        if quote is None:
            raise AppError("QUOTE_NOT_FOUND", "Insurance quote not found.", status.HTTP_404_NOT_FOUND)
        return self._to_quote_response(quote)

    async def compare_quotes(
        self, principal: CurrentPrincipal, payload: QuoteCompareRequest
    ) -> QuoteCompareResponse:
        quotes = await self.repo.get_quotes_by_ids(principal.user_id, payload.quote_ids)
        if len(quotes) != len(set(payload.quote_ids)):
            raise AppError("QUOTE_NOT_FOUND", "One or more quotes were not found.", status.HTTP_404_NOT_FOUND)

        now = datetime.now(UTC)
        product_types = {q.product_type for q in quotes}
        compatible = len(product_types) == 1
        warning = (
            None
            if compatible
            else "Selected quotes have different product types (e.g. Comprehensive vs Third Party) and cannot be compared on identical coverage terms."
        )

        items: list[QuoteCompareItem] = []
        for q in quotes:
            exp = q.expires_at.replace(tzinfo=UTC) if q.expires_at.tzinfo is None else q.expires_at
            missing = [
                k
                for k in ("own_damage", "third_party_liability", "pa_owner_driver")
                if q.coverage_snapshot_json.get(k) in (None, "unknown", "unavailable")
            ]
            items.append(
                QuoteCompareItem(
                    quote=self._to_quote_response(q),
                    is_expired=now > exp,
                    missing_fields=missing,
                )
            )
        return QuoteCompareResponse(
            items=items,
            compatible_products=compatible,
            compatibility_warning=warning,
            neutral_note="Review coverage scope, IDV, deductibles, and exclusions carefully before selecting an option.",
        )

    async def accept_quote(self, principal: CurrentPrincipal, quote_id: UUID) -> QuoteResponse:
        quote = await self.repo.get_quote(principal.user_id, quote_id)
        if quote is None:
            raise AppError("QUOTE_NOT_FOUND", "Insurance quote not found.", status.HTTP_404_NOT_FOUND)

        now = datetime.now(UTC)
        exp = quote.expires_at.replace(tzinfo=UTC) if quote.expires_at.tzinfo is None else quote.expires_at
        if now > exp:
            quote.quote_status = "expired"
            await self.db.commit()
            raise AppError("QUOTE_EXPIRED", "This quotation has expired. Request fresh quotes.", status.HTTP_410_GONE)

        if quote.quote_status not in ("available", "accepted"):
            raise AppError("QUOTE_NOT_ELIGIBLE", "Quotation cannot be accepted in its current status.", status.HTTP_409_CONFLICT)
        quote.quote_status = "accepted"
        await self.db.commit()
        await self.db.refresh(quote)
        return self._to_quote_response(quote)

    async def create_proposal(
        self,
        principal: CurrentPrincipal,
        payload: ProposalCreateRequest,
        *,
        ip_hash: str | None = None,
    ) -> ProposalResponse:
        quote = await self.repo.get_quote(principal.user_id, payload.quote_id)
        if quote is None:
            raise AppError("QUOTE_NOT_FOUND", "Insurance quote not found.", status.HTTP_404_NOT_FOUND)

        now = datetime.now(UTC)
        exp = quote.expires_at.replace(tzinfo=UTC) if quote.expires_at.tzinfo is None else quote.expires_at
        if now > exp:
            quote.quote_status = "expired"
            await self.db.commit()
            raise AppError("QUOTE_EXPIRED", "Selected quote has expired prior to proposal creation.", status.HTTP_410_GONE)

        idem = payload.idempotency_key or f"prop-{quote.id}"
        existing_proposal = (
            await self.db.execute(
                select(InsuranceProposal).where(
                    InsuranceProposal.customer_id == principal.user_id,
                    InsuranceProposal.idempotency_key == idem,
                )
            )
        ).scalar_one_or_none()
        if existing_proposal is not None:
            return self._to_proposal_response(existing_proposal)

        if quote.source_type == "demonstration_sandbox":
            raise AppError(
                code="SANDBOX_QUOTE_NOT_PURCHASABLE",
                message=(
                    "Development sandbox fixture quotations cannot be converted to binding "
                    "insurance proposals or real policies."
                ),
                status_code=status.HTTP_409_CONFLICT,
            )

        if quote.quote_status == "converted_to_proposal":
            raise AppError(
                code="QUOTE_ALREADY_CONVERTED",
                message="This quotation has already been converted to an active proposal.",
                status_code=status.HTTP_409_CONFLICT,
            )
        if quote.quote_status not in ("available", "accepted"):
            raise AppError(
                code="QUOTE_NOT_ELIGIBLE",
                message="Quotation is not eligible for proposal submission.",
                status_code=status.HTTP_409_CONFLICT,
            )

        caps = self.adapter.capabilities()
        if not caps.policy_purchase:
            raise AppError(
                code="PURCHASE_PARTNER_UNAVAILABLE",
                message=(
                    "Policy purchase and automated issuance are currently unavailable until authorized "
                    "insurer issuance & Razorpay checkout (Phase 6) are configured."
                ),
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            )

        outcome = await self.adapter.create_purchase_proposal(
            provider_quote_reference=quote.provider_quote_reference or str(quote.id),
            idempotency_key=idem,
        )
        if not outcome.accepted:
            raise AppError(
                code=outcome.failure_category or "PURCHASE_PARTNER_UNAVAILABLE",
                message=outcome.message,
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            )

        proposal = InsuranceProposal(
            quote_id=quote.id,
            customer_id=principal.user_id,
            provider_code=quote.provider_code,
            provider_reference=outcome.provider_reference,
            proposal_status="proposal_submitted",
            terms_acknowledged=True,
            issuance_status="issuance_pending",
            idempotency_key=idem,
        )
        quote.quote_status = "converted_to_proposal"
        self.db.add(proposal)
        await self.identity_repo.add_audit_event(
            user_id=principal.user_id,
            event_type="proposal.created",
            outcome="success",
            ip_hash=ip_hash,
        )
        try:
            await self.db.commit()
        except IntegrityError:
            await self.db.rollback()
            raise AppError(
                code="PROPOSAL_CONFLICT",
                message="Duplicate proposal submission detected. Refresh your proposal status.",
                status_code=status.HTTP_409_CONFLICT,
            ) from None
        await self.db.refresh(proposal)
        return self._to_proposal_response(proposal)

    async def get_proposal(self, principal: CurrentPrincipal, proposal_id: UUID) -> ProposalResponse:
        p = await self.repo.get_proposal(principal.user_id, proposal_id)
        if p is None:
            raise AppError("PROPOSAL_NOT_FOUND", "Insurance proposal not found.", status.HTTP_404_NOT_FOUND)
        return self._to_proposal_response(p)

    @staticmethod
    def _to_policy_summary(p: Policy, v: Vehicle) -> PolicySummaryResponse:
        veh_display = f"{v.manufacturing_year} {v.make} {v.model}".strip()
        return PolicySummaryResponse(
            id=p.id,
            vehicle_id=v.id,
            vehicle_display=f"{veh_display} ({v.display_registration_number or v.registration_number})",
            vehicle_registration_normalized=v.registration_number,
            masked_policy_number=p.policy_number_masked or mask_policy_number(p.policy_number),
            insurer_name=p.insurer_name,
            insurer_code=p.insurer_code,
            policy_type=p.policy_type,
            product_name=p.product_name,
            status=p.status,
            insurer_raw_status=p.insurer_raw_status,
            verification_status=p.verification_status,
            information_source=p.information_source,
            source_type=p.source_type,
            idv_paise=p.idv_paise,
            premium_amount_paise=p.premium_amount_paise,
            tax_paise=p.tax_paise,
            total_premium_paise=p.total_premium_paise or p.premium_amount_paise,
            compulsory_deductible_paise=p.compulsory_deductible_paise,
            voluntary_deductible_paise=p.voluntary_deductible_paise,
            ncb_percentage=p.ncb_percentage,
            currency=p.currency,
            issue_date=p.issue_date,
            effective_from=p.effective_from,
            effective_to=p.effective_to,
            verified_at=p.verified_at,
            renewal_status=p.renewal_status,
            created_at=p.created_at,
        )

    @staticmethod
    def _to_cov_item(c: PolicyCoverage) -> PolicyCoverageItemResponse:
        return PolicyCoverageItemResponse(
            id=c.id,
            coverage_code=c.coverage_code,
            coverage_name=c.coverage_name,
            availability_state=c.availability_state,  # type: ignore[arg-type]
            sum_insured_paise=c.sum_insured_paise,
            deductible_paise=c.deductible_paise,
            clause_reference=c.clause_reference,
            description=c.description,
            source=c.source,
        )

    @staticmethod
    def _to_addon_item(a: PolicyAddon) -> PolicyAddonItemResponse:
        return PolicyAddonItemResponse(
            id=a.id,
            addon_type=a.addon_type,
            description=a.description,
            limit_paise=a.limit_paise,
            terms_reference=a.terms_reference,
            source=a.source,
            verification_status=a.verification_status,
        )

    @staticmethod
    def _to_excl_item(e: PolicyExclusion) -> PolicyExclusionItemResponse:
        return PolicyExclusionItemResponse(
            id=e.id,
            exclusion_category=e.exclusion_category,
            description=e.description,
            source_document_reference=e.source_document_reference,
            verification_status=e.verification_status,
        )

    @staticmethod
    def _to_doc_item(d: PolicyDocument) -> PolicyDocumentResponse:
        return PolicyDocumentResponse(
            id=d.id,
            policy_id=d.policy_id,
            document_type=d.document_type,
            version=d.version,
            original_filename=d.original_filename,
            content_type=d.content_type,
            file_size=d.file_size,
            source=d.source,
            is_official_contract=d.is_official_contract,
            verification_status=d.verification_status,
            issued_at=d.issued_at,
            created_at=d.created_at,
        )

    @staticmethod
    def _to_renewal_response(r: RenewalRequest, message: str | None = None) -> RenewalRequestResponse:
        return RenewalRequestResponse(
            id=r.id,
            policy_id=r.policy_id,
            request_status=r.request_status,
            provider_reference=r.provider_reference,
            quote_reference=r.quote_reference,
            failure_reason=r.failure_reason,
            requested_at=r.requested_at,
            updated_at=r.updated_at,
            message=message,
        )

    @staticmethod
    def _to_change_response(c: PolicyChangeRequest) -> PolicyChangeRequestResponse:
        return PolicyChangeRequestResponse(
            id=c.id,
            policy_id=c.policy_id,
            change_type=c.change_type,
            proposed_data_json=c.proposed_data_json,
            supporting_document_refs=c.supporting_document_refs,
            request_status=c.request_status,
            provider_reference=c.provider_reference,
            notes=c.notes,
            effective_date=c.effective_date,
            requested_at=c.requested_at,
            completion_date=c.completion_date,
            updated_at=c.updated_at,
        )

    @staticmethod
    def _to_cancel_response(c: PolicyCancellationRequest) -> PolicyCancellationRequestResponse:
        return PolicyCancellationRequestResponse(
            id=c.id,
            policy_id=c.policy_id,
            cancellation_reason=c.cancellation_reason,
            request_status=c.request_status,
            provider_reference=c.provider_reference,
            terms_acknowledged=c.terms_acknowledged,
            confirmed_cancellation_date=c.confirmed_cancellation_date,
            refund_amount_paise=c.refund_amount_paise,
            refund_status=c.refund_status,
            requested_at=c.requested_at,
            updated_at=c.updated_at,
        )

    @staticmethod
    def _to_quote_response(q: InsuranceQuote) -> QuoteResponse:
        return QuoteResponse(
            id=q.id,
            vehicle_id=q.vehicle_id,
            provider_code=q.provider_code,
            insurer_name=q.insurer_name,
            product_type=q.product_type,
            product_name=q.product_name,
            quote_status=q.quote_status,
            source_type=q.source_type,
            base_premium_paise=q.base_premium_paise,
            tax_paise=q.tax_paise,
            total_premium_paise=q.total_premium_paise,
            currency=q.currency,
            idv_paise=q.idv_paise,
            compulsory_deductible_paise=q.compulsory_deductible_paise,
            voluntary_deductible_paise=q.voluntary_deductible_paise,
            coverage_snapshot_json=q.coverage_snapshot_json,
            addons_snapshot_json=q.addons_snapshot_json,
            exclusions_snapshot_json=q.exclusions_snapshot_json,
            provider_quote_reference=q.provider_quote_reference,
            expires_at=q.expires_at,
            created_at=q.created_at,
        )

    @staticmethod
    def _to_proposal_response(p: InsuranceProposal) -> ProposalResponse:
        return ProposalResponse(
            id=p.id,
            quote_id=p.quote_id,
            provider_code=p.provider_code,
            provider_reference=p.provider_reference,
            proposal_status=p.proposal_status,
            terms_acknowledged=p.terms_acknowledged,
            payment_reference=p.payment_reference,
            issuance_status=p.issuance_status,
            issued_policy_id=p.issued_policy_id,
            failure_reason=p.failure_reason,
            created_at=p.created_at,
            updated_at=p.updated_at,
        )
