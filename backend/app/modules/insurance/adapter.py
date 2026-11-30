"""Provider-independent InsuranceProviderAdapter interface, capabilities & honest adapters."""

from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from typing import Any, Protocol
from uuid import uuid4

from app.core.config import Settings, get_settings


@dataclass(frozen=True)
class ProviderCapabilities:
    provider_code: str
    display_name: str
    integration_status: str  # unavailable | sandbox_fixture | partner_live
    vehicle_validation: bool = False
    policy_verification: bool = False
    policy_retrieval: bool = False
    quote_generation: bool = False
    quote_status: bool = False
    policy_purchase: bool = False
    renewal_quotation: bool = False
    renewal_proposal: bool = False
    endorsement_request: bool = False
    cancellation_request: bool = False
    policy_document_retrieval: bool = False


@dataclass(frozen=True)
class VehicleVerificationOutcome:
    status: str  # verified | verification_failed | verification_unavailable | pending_verification
    source: str
    provider_reference: str | None = None
    failure_category: str | None = None
    message: str = ""


@dataclass(frozen=True)
class QuoteOptionPayload:
    provider_code: str
    insurer_name: str
    product_type: str
    product_name: str
    source_type: str  # partner_live | demonstration_sandbox
    base_premium_paise: int
    tax_paise: int
    total_premium_paise: int
    idv_paise: int
    compulsory_deductible_paise: int
    voluntary_deductible_paise: int
    coverage_snapshot: dict[str, Any]
    addons_snapshot: list[dict[str, Any]]
    exclusions_snapshot: list[str]
    provider_quote_reference: str
    expires_at: datetime
    terms_url: str | None = None


@dataclass(frozen=True)
class QuoteGenerationOutcome:
    available: bool
    reason_code: str | None = None
    message: str = ""
    options: list[QuoteOptionPayload] = field(default_factory=list)


@dataclass(frozen=True)
class PartnerRequestOutcome:
    accepted: bool
    status: str
    provider_reference: str | None = None
    failure_category: str | None = None
    message: str = ""
    extra: dict[str, Any] = field(default_factory=dict)


class InsuranceProviderAdapter(Protocol):
    def capabilities(self) -> ProviderCapabilities: ...

    async def validate_vehicle(
        self, *, registration_normalized: str, vehicle_category: str, make: str, model: str
    ) -> VehicleVerificationOutcome: ...

    async def verify_policy(
        self, *, provider_code: str, policy_number: str, registration_normalized: str
    ) -> PartnerRequestOutcome: ...

    async def retrieve_policy(self, *, provider_reference: str) -> PartnerRequestOutcome: ...

    async def generate_quotes(
        self,
        *,
        registration_normalized: str,
        vehicle_category: str,
        make: str,
        model: str,
        manufacturing_year: int,
        fuel_type: str,
        product_type: str,
    ) -> QuoteGenerationOutcome: ...

    async def get_quote_status(self, *, provider_quote_reference: str) -> PartnerRequestOutcome: ...

    async def create_purchase_proposal(
        self, *, provider_quote_reference: str, idempotency_key: str
    ) -> PartnerRequestOutcome: ...

    async def get_proposal_status(self, *, provider_reference: str) -> PartnerRequestOutcome: ...

    async def request_renewal_quote(
        self, *, policy_number: str, registration_normalized: str
    ) -> PartnerRequestOutcome: ...

    async def submit_renewal_proposal(
        self, *, policy_number: str, quote_reference: str
    ) -> PartnerRequestOutcome: ...

    async def submit_endorsement(
        self, *, policy_number: str, change_type: str, proposed_data: dict[str, Any]
    ) -> PartnerRequestOutcome: ...

    async def submit_cancellation(
        self, *, policy_number: str, reason: str
    ) -> PartnerRequestOutcome: ...

    async def retrieve_policy_document(
        self, *, policy_number: str, document_type: str
    ) -> PartnerRequestOutcome: ...


class UnavailableInsuranceProviderAdapter:
    """Honest default adapter when no authorized insurer/aggregator contract is active."""

    def capabilities(self) -> ProviderCapabilities:
        return ProviderCapabilities(
            provider_code="UNCONFIGURED",
            display_name="No Live Insurer Partner Configured",
            integration_status="unavailable",
        )

    async def validate_vehicle(
        self, *, registration_normalized: str, vehicle_category: str, make: str, model: str
    ) -> VehicleVerificationOutcome:
        return VehicleVerificationOutcome(
            status="verification_unavailable",
            source="unavailable",
            failure_category="VEHICLE_PROVIDER_NOT_CONFIGURED",
            message=(
                "Authorized vehicle registration verification partner is not configured yet. "
                "Upload your Registration Certificate (RC) for manual authorized verification."
            ),
        )

    async def verify_policy(
        self, *, provider_code: str, policy_number: str, registration_normalized: str
    ) -> PartnerRequestOutcome:
        return PartnerRequestOutcome(
            accepted=False,
            status="verification_unavailable",
            failure_category="INSURER_INTEGRATION_NOT_CONFIGURED",
            message="Insurer policy verification API is currently unavailable.",
        )

    async def retrieve_policy(self, *, provider_reference: str) -> PartnerRequestOutcome:
        return PartnerRequestOutcome(
            accepted=False,
            status="unavailable",
            failure_category="INSURER_INTEGRATION_NOT_CONFIGURED",
            message="Authorized insurer policy retrieval is not configured.",
        )

    async def generate_quotes(
        self,
        *,
        registration_normalized: str,
        vehicle_category: str,
        make: str,
        model: str,
        manufacturing_year: int,
        fuel_type: str,
        product_type: str,
    ) -> QuoteGenerationOutcome:
        return QuoteGenerationOutcome(
            available=False,
            reason_code="QUOTE_PROVIDER_UNAVAILABLE",
            message=(
                "Live insurer quotation partners are not configured yet. "
                "AutoInsure AI never fabricates binding premiums or insurance quotations."
            ),
            options=[],
        )

    async def get_quote_status(self, *, provider_quote_reference: str) -> PartnerRequestOutcome:
        return PartnerRequestOutcome(
            accepted=False,
            status="unavailable",
            failure_category="QUOTE_PROVIDER_UNAVAILABLE",
            message="Quotation partner status lookup is unavailable.",
        )

    async def create_purchase_proposal(
        self, *, provider_quote_reference: str, idempotency_key: str
    ) -> PartnerRequestOutcome:
        return PartnerRequestOutcome(
            accepted=False,
            status="unavailable",
            failure_category="PURCHASE_PARTNER_UNAVAILABLE",
            message="Authorized policy issuance / purchase partner integration is not active yet.",
        )

    async def get_proposal_status(self, *, provider_reference: str) -> PartnerRequestOutcome:
        return PartnerRequestOutcome(
            accepted=False,
            status="unavailable",
            failure_category="PURCHASE_PARTNER_UNAVAILABLE",
            message="Proposal issuance status lookup is unavailable.",
        )

    async def request_renewal_quote(
        self, *, policy_number: str, registration_normalized: str
    ) -> PartnerRequestOutcome:
        return PartnerRequestOutcome(
            accepted=True,
            status="eligibility_pending",
            failure_category="RENEWAL_PROVIDER_UNAVAILABLE",
            message=(
                "Automated insurer renewal quoting is not configured; your renewal request "
                "has been recorded cleanly for authorized review."
            ),
        )

    async def submit_renewal_proposal(
        self, *, policy_number: str, quote_reference: str
    ) -> PartnerRequestOutcome:
        return PartnerRequestOutcome(
            accepted=False,
            status="unavailable",
            failure_category="RENEWAL_PROVIDER_UNAVAILABLE",
            message="Online renewal issuance requires an authorized insurer & payment partner.",
        )

    async def submit_endorsement(
        self, *, policy_number: str, change_type: str, proposed_data: dict[str, Any]
    ) -> PartnerRequestOutcome:
        return PartnerRequestOutcome(
            accepted=True,
            status="pending_review",
            failure_category="ENDORSEMENT_API_UNAVAILABLE",
            message="Change request saved for insurer / authorized staff review.",
        )

    async def submit_cancellation(
        self, *, policy_number: str, reason: str
    ) -> PartnerRequestOutcome:
        return PartnerRequestOutcome(
            accepted=True,
            status="pending_review",
            failure_category="CANCELLATION_API_UNAVAILABLE",
            message="Cancellation request recorded cleanly for insurer review. Your policy remains active until confirmed.",
        )

    async def retrieve_policy_document(
        self, *, policy_number: str, document_type: str
    ) -> PartnerRequestOutcome:
        return PartnerRequestOutcome(
            accepted=False,
            status="unavailable",
            failure_category="DOCUMENT_PROVIDER_UNAVAILABLE",
            message="Automated insurer PDF retrieval is unavailable.",
        )


class SandboxFixtureInsuranceProviderAdapter:
    """Explicitly labeled development/test fixture adapter. Never permitted in production."""

    def capabilities(self) -> ProviderCapabilities:
        return ProviderCapabilities(
            provider_code="SANDBOX_FIXTURE",
            display_name="AutoInsure Development Fixture",
            integration_status="sandbox_fixture",
            vehicle_validation=True,
            policy_verification=True,
            quote_generation=True,
            quote_status=True,
            policy_purchase=False,  # Real issuance requires Phase 6 Razorpay + live partner
            renewal_quotation=True,
            endorsement_request=True,
            cancellation_request=True,
        )

    async def validate_vehicle(
        self, *, registration_normalized: str, vehicle_category: str, make: str, model: str
    ) -> VehicleVerificationOutcome:
        if registration_normalized.startswith("TR") or registration_normalized.endswith("0000"):
            return VehicleVerificationOutcome(
                status="additional_info_required",
                source="sandbox_fixture",
                provider_reference=f"SBX-VEH-{uuid4().hex[:8].upper()}",
                failure_category="DOCUMENT_REVIEW_REQUIRED",
                message="Sandbox fixture requires supporting RC document upload for this registration.",
            )
        return VehicleVerificationOutcome(
            status="verified",
            source="sandbox_fixture",
            provider_reference=f"SBX-VEH-{uuid4().hex[:8].upper()}",
            message="Verified against local development fixture (non-production).",
        )

    async def verify_policy(
        self, *, provider_code: str, policy_number: str, registration_normalized: str
    ) -> PartnerRequestOutcome:
        return PartnerRequestOutcome(
            accepted=True,
            status="pending_verification",
            provider_reference=f"SBX-POL-{uuid4().hex[:8].upper()}",
            message="Submitted to local sandbox fixture.",
        )

    async def retrieve_policy(self, *, provider_reference: str) -> PartnerRequestOutcome:
        return PartnerRequestOutcome(accepted=False, status="unavailable", message="Fixture retrieval stub.")

    async def generate_quotes(
        self,
        *,
        registration_normalized: str,
        vehicle_category: str,
        make: str,
        model: str,
        manufacturing_year: int,
        fuel_type: str,
        product_type: str,
    ) -> QuoteGenerationOutcome:
        now = datetime.now(UTC)
        # Strictly clearly marked development fixtures for test/comparison UI
        opts = [
            QuoteOptionPayload(
                provider_code="SBX_ALPHA",
                insurer_name="Sandbox Alpha Motor (Dev Fixture)",
                product_type=product_type,
                product_name=f"Alpha {product_type.replace('_', ' ').title()}",
                source_type="demonstration_sandbox",
                base_premium_paise=1_250_000,
                tax_paise=225_000,
                total_premium_paise=1_475_000,
                idv_paise=78_000_000 if product_type != "third_party" else 0,
                compulsory_deductible_paise=100_000,
                voluntary_deductible_paise=0,
                coverage_snapshot={
                    "own_damage": "covered" if product_type != "third_party" else "not_applicable",
                    "third_party_liability": "covered" if product_type != "standalone_od" else "not_covered",
                    "pa_owner_driver": "covered",
                },
                addons_snapshot=[
                    {"code": "zero_dep", "name": "Zero Depreciation", "included": product_type == "comprehensive"}
                ],
                exclusions_snapshot=["Driving without valid licence", "Consequential mechanical failure"],
                provider_quote_reference=f"Q-SBX-A-{uuid4().hex[:8].upper()}",
                expires_at=now + timedelta(hours=24),
            ),
            QuoteOptionPayload(
                provider_code="SBX_BETA",
                insurer_name="Sandbox Beta General (Dev Fixture)",
                product_type=product_type,
                product_name=f"Beta Shield {product_type.replace('_', ' ').title()}",
                source_type="demonstration_sandbox",
                base_premium_paise=1_120_000,
                tax_paise=201_600,
                total_premium_paise=1_321_600,
                idv_paise=72_000_000 if product_type != "third_party" else 0,
                compulsory_deductible_paise=100_000,
                voluntary_deductible_paise=250_000,
                coverage_snapshot={
                    "own_damage": "covered" if product_type != "third_party" else "not_applicable",
                    "third_party_liability": "unknown",
                    "pa_owner_driver": "not_covered",
                },
                addons_snapshot=[],
                exclusions_snapshot=["Commercial hire usage when registered private"],
                provider_quote_reference=f"Q-SBX-B-{uuid4().hex[:8].upper()}",
                expires_at=now + timedelta(hours=12),
            ),
        ]
        return QuoteGenerationOutcome(
            available=True,
            message="Development fixture quotes returned (not binding live offers).",
            options=opts,
        )

    async def get_quote_status(self, *, provider_quote_reference: str) -> PartnerRequestOutcome:
        return PartnerRequestOutcome(
            accepted=True,
            status="available",
            provider_reference=provider_quote_reference,
            message="Sandbox quote active.",
        )

    async def create_purchase_proposal(
        self, *, provider_quote_reference: str, idempotency_key: str
    ) -> PartnerRequestOutcome:
        return PartnerRequestOutcome(
            accepted=False,
            status="unavailable",
            failure_category="PAYMENT_PARTNER_REQUIRED",
            message="Policy purchase checkout requires authorized Razorpay payment confirmation (Phase 6).",
        )

    async def get_proposal_status(self, *, provider_reference: str) -> PartnerRequestOutcome:
        return PartnerRequestOutcome(accepted=False, status="unavailable", message="Issuance inactive.")

    async def request_renewal_quote(
        self, *, policy_number: str, registration_normalized: str
    ) -> PartnerRequestOutcome:
        return PartnerRequestOutcome(
            accepted=True,
            status="quote_available",
            provider_reference=f"SBX-REN-{uuid4().hex[:8].upper()}",
            message="Sandbox renewal quote prepared; online checkout completes after Phase 6 payment verification.",
            extra={"quote_reference": f"RQ-{uuid4().hex[:8].upper()}"},
        )

    async def submit_renewal_proposal(
        self, *, policy_number: str, quote_reference: str
    ) -> PartnerRequestOutcome:
        return PartnerRequestOutcome(
            accepted=False,
            status="payment_pending",
            failure_category="PAYMENT_PARTNER_REQUIRED",
            message="Payment gateway confirmation is required before policy issuance.",
        )

    async def submit_endorsement(
        self, *, policy_number: str, change_type: str, proposed_data: dict[str, Any]
    ) -> PartnerRequestOutcome:
        return PartnerRequestOutcome(
            accepted=True,
            status="pending_review",
            provider_reference=f"SBX-END-{uuid4().hex[:8].upper()}",
            message="Endorsement request queued in sandbox.",
        )

    async def submit_cancellation(
        self, *, policy_number: str, reason: str
    ) -> PartnerRequestOutcome:
        return PartnerRequestOutcome(
            accepted=True,
            status="pending_review",
            provider_reference=f"SBX-CAN-{uuid4().hex[:8].upper()}",
            message="Cancellation request received by sandbox; active policy unaffected until confirmed.",
        )

    async def retrieve_policy_document(
        self, *, policy_number: str, document_type: str
    ) -> PartnerRequestOutcome:
        return PartnerRequestOutcome(
            accepted=False,
            status="unavailable",
            failure_category="DOCUMENT_PROVIDER_UNAVAILABLE",
            message="Sandbox insurer PDF download unavailable.",
        )


def get_insurance_provider_adapter(settings: Settings | None = None) -> InsuranceProviderAdapter:
    cfg = settings or get_settings()
    if cfg.insurance_provider_mode == "sandbox_fixture" and cfg.app_env in {"local", "test"}:
        return SandboxFixtureInsuranceProviderAdapter()
    return UnavailableInsuranceProviderAdapter()
