"""Provider-independent InsuranceClaimsProvider interface & honest unavailable default."""

import hashlib
import hmac
from dataclasses import dataclass, field
from typing import Any, Protocol
from uuid import uuid4

from app.core.config import Settings, get_settings


@dataclass(frozen=True)
class ClaimsProviderCapabilities:
    provider_code: str
    display_name: str
    integration_status: str  # unavailable | sandbox_fixture | partner_live
    claim_registration: bool = False
    status_sync: bool = False
    document_sync: bool = False
    info_response_sync: bool = False
    assessment_sync: bool = False
    decision_sync: bool = False
    settlement_sync: bool = False


@dataclass(frozen=True)
class ClaimRegistrationOutcome:
    registered: bool
    insurer_registration_status: str  # not_registered | registration_pending | registered | registration_failed | provider_unavailable
    insurer_claim_reference: str | None = None
    provider_reference: str | None = None
    message: str = ""
    extra: dict[str, Any] = field(default_factory=dict)


class InsuranceClaimsProvider(Protocol):
    def capabilities(self) -> ClaimsProviderCapabilities: ...

    async def register_claim(
        self, *, claim_number: str, policy_number: str, registration_normalized: str, accident_type: str
    ) -> ClaimRegistrationOutcome: ...

    async def retrieve_claim_status(self, *, insurer_claim_reference: str) -> ClaimRegistrationOutcome: ...

    async def submit_claim_documents(
        self, *, insurer_claim_reference: str, document_count: int
    ) -> ClaimRegistrationOutcome: ...

    async def submit_additional_information(
        self, *, insurer_claim_reference: str, request_reference: str
    ) -> ClaimRegistrationOutcome: ...

    async def retrieve_assessment_updates(self, *, insurer_claim_reference: str) -> ClaimRegistrationOutcome: ...

    async def retrieve_claim_decision(self, *, insurer_claim_reference: str) -> ClaimRegistrationOutcome: ...

    async def retrieve_settlement_status(self, *, insurer_claim_reference: str) -> ClaimRegistrationOutcome: ...


class UnavailableInsuranceClaimsProvider:
    """Honest default when no authorized insurer claims API is integrated."""

    def capabilities(self) -> ClaimsProviderCapabilities:
        return ClaimsProviderCapabilities(
            provider_code="UNCONFIGURED",
            display_name="No Live Insurer Claims Integration",
            integration_status="unavailable",
        )

    async def register_claim(
        self, *, claim_number: str, policy_number: str, registration_normalized: str, accident_type: str
    ) -> ClaimRegistrationOutcome:
        return ClaimRegistrationOutcome(
            registered=False,
            insurer_registration_status="provider_unavailable",
            insurer_claim_reference=None,
            message=(
                "Your claim has been received by AutoInsure AI. Insurer registration has not yet been confirmed."
            ),
        )

    async def retrieve_claim_status(self, *, insurer_claim_reference: str) -> ClaimRegistrationOutcome:
        return ClaimRegistrationOutcome(
            registered=False,
            insurer_registration_status="provider_unavailable",
            message="Insurer claim status sync is currently unavailable.",
        )

    async def submit_claim_documents(
        self, *, insurer_claim_reference: str, document_count: int
    ) -> ClaimRegistrationOutcome:
        return ClaimRegistrationOutcome(
            registered=False,
            insurer_registration_status="provider_unavailable",
            message="Insurer document forwarding is unavailable until partner integration is active.",
        )

    async def submit_additional_information(
        self, *, insurer_claim_reference: str, request_reference: str
    ) -> ClaimRegistrationOutcome:
        return ClaimRegistrationOutcome(
            registered=False,
            insurer_registration_status="provider_unavailable",
            message="Response recorded on AutoInsure AI for authorized review.",
        )

    async def retrieve_assessment_updates(self, *, insurer_claim_reference: str) -> ClaimRegistrationOutcome:
        return ClaimRegistrationOutcome(
            registered=False,
            insurer_registration_status="provider_unavailable",
            message="External insurer assessment feed is unavailable.",
        )

    async def retrieve_claim_decision(self, *, insurer_claim_reference: str) -> ClaimRegistrationOutcome:
        return ClaimRegistrationOutcome(
            registered=False,
            insurer_registration_status="provider_unavailable",
            message="External insurer decision feed is unavailable.",
        )

    async def retrieve_settlement_status(self, *, insurer_claim_reference: str) -> ClaimRegistrationOutcome:
        return ClaimRegistrationOutcome(
            registered=False,
            insurer_registration_status="provider_unavailable",
            message="External insurer settlement feed is unavailable.",
        )


class SandboxFixtureClaimsProvider:
    """Strictly isolated local/test fixture provider. Banned in production/staging."""

    def capabilities(self) -> ClaimsProviderCapabilities:
        return ClaimsProviderCapabilities(
            provider_code="SANDBOX_CLAIMS",
            display_name="AutoInsure Claims Sandbox Fixture",
            integration_status="sandbox_fixture",
            claim_registration=True,
            status_sync=True,
            document_sync=True,
            info_response_sync=True,
        )

    async def register_claim(
        self, *, claim_number: str, policy_number: str, registration_normalized: str, accident_type: str
    ) -> ClaimRegistrationOutcome:
        return ClaimRegistrationOutcome(
            registered=True,
            insurer_registration_status="registered",
            insurer_claim_reference=f"SBX-INS-CLM-{uuid4().hex[:8].upper()}",
            provider_reference=f"SBX-REQ-{uuid4().hex[:8].upper()}",
            message="Claim registered in isolated test sandbox fixture (non-production).",
        )

    async def retrieve_claim_status(self, *, insurer_claim_reference: str) -> ClaimRegistrationOutcome:
        return ClaimRegistrationOutcome(
            registered=True,
            insurer_registration_status="registered",
            insurer_claim_reference=insurer_claim_reference,
            message="Sandbox claim under review.",
        )

    async def submit_claim_documents(
        self, *, insurer_claim_reference: str, document_count: int
    ) -> ClaimRegistrationOutcome:
        return ClaimRegistrationOutcome(
            registered=True,
            insurer_registration_status="registered",
            insurer_claim_reference=insurer_claim_reference,
            message=f"Forwarded {document_count} document reference(s) to sandbox.",
        )

    async def submit_additional_information(
        self, *, insurer_claim_reference: str, request_reference: str
    ) -> ClaimRegistrationOutcome:
        return ClaimRegistrationOutcome(
            registered=True,
            insurer_registration_status="registered",
            insurer_claim_reference=insurer_claim_reference,
            message="Sandbox response acknowledged.",
        )

    async def retrieve_assessment_updates(self, *, insurer_claim_reference: str) -> ClaimRegistrationOutcome:
        return ClaimRegistrationOutcome(
            registered=False,
            insurer_registration_status="provider_unavailable",
            message="Sandbox assessment endpoint not used.",
        )

    async def retrieve_claim_decision(self, *, insurer_claim_reference: str) -> ClaimRegistrationOutcome:
        return ClaimRegistrationOutcome(
            registered=False,
            insurer_registration_status="provider_unavailable",
            message="Sandbox decision endpoint not used.",
        )

    async def retrieve_settlement_status(self, *, insurer_claim_reference: str) -> ClaimRegistrationOutcome:
        return ClaimRegistrationOutcome(
            registered=False,
            insurer_registration_status="provider_unavailable",
            message="Sandbox settlement endpoint not used.",
        )


def get_insurance_claims_provider(settings: Settings | None = None) -> InsuranceClaimsProvider:
    cfg = settings or get_settings()
    if cfg.insurance_provider_mode == "sandbox_fixture" and cfg.app_env in {"local", "test"}:
        return SandboxFixtureClaimsProvider()
    return UnavailableInsuranceClaimsProvider()


def verify_claims_webhook_hmac(secret: str, raw_body: bytes, signature_header: str) -> bool:
    if not secret or not signature_header:
        return False
    expected = hmac.new(secret.encode("utf-8"), raw_body, hashlib.sha256).hexdigest()
    cleaned = signature_header.strip().removeprefix("sha256=")
    return hmac.compare_digest(expected, cleaned)
