"""PolicyVerificationProvider interface and honest production/dev implementations."""

from dataclasses import dataclass
from datetime import date
from typing import Protocol

from app.core.config import get_settings


@dataclass(frozen=True)
class PolicyVerificationResult:
    status: str  # verified | rejected | provider_unavailable | manual_review_required
    failure_category: str | None = None
    message: str = ""
    policy_status: str | None = None  # active | expired | cancelled
    holder_phone_e164: str | None = None
    holder_dob: date | None = None
    vehicle_registration_normalized: str | None = None
    is_sandbox_fixture: bool = False


class PolicyVerificationProvider(Protocol):
    async def request_verification(
        self,
        provider: str,
        policy_number: str,
        vehicle_registration_normalized: str,
        customer_phone_e164: str | None,
        customer_dob: date | None,
    ) -> PolicyVerificationResult: ...

    async def check_verification_status(self, request_id: str) -> PolicyVerificationResult: ...

    async def confirm_ownership(
        self,
        provider: str,
        policy_number: str,
        vehicle_registration_normalized: str,
        challenge_value: str,
        customer_phone_e164: str | None,
        customer_dob: date | None,
    ) -> PolicyVerificationResult: ...


class UnavailablePolicyVerificationProvider:
    """Safe default when no authorized insurer/IIB integration is configured."""

    async def request_verification(
        self,
        provider: str,
        policy_number: str,
        vehicle_registration_normalized: str,
        customer_phone_e164: str | None,
        customer_dob: date | None,
    ) -> PolicyVerificationResult:
        return PolicyVerificationResult(
            status="provider_unavailable",
            failure_category="INSURER_INTEGRATION_NOT_CONFIGURED",
            message=(
                "Automated insurer policy verification is not configured yet. "
                "Your linking request has been saved as pending verification for authorized review."
            ),
            is_sandbox_fixture=False,
        )

    async def check_verification_status(self, request_id: str) -> PolicyVerificationResult:
        return PolicyVerificationResult(
            status="provider_unavailable",
            failure_category="INSURER_INTEGRATION_NOT_CONFIGURED",
            message="Automated insurer verification integration is currently unavailable.",
        )

    async def confirm_ownership(
        self,
        provider: str,
        policy_number: str,
        vehicle_registration_normalized: str,
        challenge_value: str,
        customer_phone_e164: str | None,
        customer_dob: date | None,
    ) -> PolicyVerificationResult:
        return PolicyVerificationResult(
            status="manual_review_required",
            failure_category="INSURER_INTEGRATION_NOT_CONFIGURED",
            message="Automated challenge verification is unavailable; manual insurer verification is required.",
        )


class DevSandboxPolicyVerificationProvider:
    """Clearly labelled local dev/test fixture provider. Prohibited in staging/production."""

    _FIXTURES: dict[str, dict[str, object]] = {
        "POL-DEMO-ACTIVE-001": {
            "provider": "DEMO_INSURER",
            "reg": "TN09AB1234",
            "phone": "+919876543210",
            "dob": date(1994, 5, 14),
            "policy_status": "active",
            "challenge": "1234",
        },
        "POL-DEMO-EXPIRED-002": {
            "provider": "DEMO_INSURER",
            "reg": "KA01CD5678",
            "phone": "+919876543210",
            "dob": date(1994, 5, 14),
            "policy_status": "expired",
            "challenge": "5678",
        },
        "POL-DEMO-CANCELLED-003": {
            "provider": "DEMO_INSURER",
            "reg": "MH02EF9012",
            "phone": "+919876543210",
            "dob": date(1994, 5, 14),
            "policy_status": "cancelled",
            "challenge": "9012",
        },
    }

    async def request_verification(
        self,
        provider: str,
        policy_number: str,
        vehicle_registration_normalized: str,
        customer_phone_e164: str | None,
        customer_dob: date | None,
    ) -> PolicyVerificationResult:
        fixture = self._FIXTURES.get(policy_number)
        if fixture is None or str(fixture["provider"]).upper() != provider.strip().upper():
            return PolicyVerificationResult(
                status="rejected",
                failure_category="POLICY_NOT_FOUND",
                message="Policy details could not be matched with the selected insurer.",
                is_sandbox_fixture=True,
            )

        if fixture["reg"] != vehicle_registration_normalized:
            return PolicyVerificationResult(
                status="rejected",
                failure_category="OWNERSHIP_MISMATCH",
                message="Policy details could not be verified against the provided vehicle registration.",
                is_sandbox_fixture=True,
            )

        if customer_phone_e164 and fixture["phone"] != customer_phone_e164:
            return PolicyVerificationResult(
                status="manual_review_required",
                failure_category="CONTACT_MISMATCH_CHALLENGE_REQUIRED",
                message="Additional ownership verification is required before linking this policy.",
                policy_status=str(fixture["policy_status"]),
                is_sandbox_fixture=True,
            )

        return PolicyVerificationResult(
            status="verified",
            message="Verified against local development sandbox fixture.",
            policy_status=str(fixture["policy_status"]),
            vehicle_registration_normalized=vehicle_registration_normalized,
            is_sandbox_fixture=True,
        )

    async def check_verification_status(self, request_id: str) -> PolicyVerificationResult:
        return PolicyVerificationResult(
            status="pending_verification",
            message="Sandbox verification status checked.",
            is_sandbox_fixture=True,
        )

    async def confirm_ownership(
        self,
        provider: str,
        policy_number: str,
        vehicle_registration_normalized: str,
        challenge_value: str,
        customer_phone_e164: str | None,
        customer_dob: date | None,
    ) -> PolicyVerificationResult:
        fixture = self._FIXTURES.get(policy_number)
        if fixture and challenge_value.strip() == str(fixture["challenge"]):
            return PolicyVerificationResult(
                status="verified",
                message="Ownership confirmed via local development sandbox challenge.",
                policy_status=str(fixture["policy_status"]),
                vehicle_registration_normalized=vehicle_registration_normalized,
                is_sandbox_fixture=True,
            )
        return PolicyVerificationResult(
            status="rejected",
            failure_category="CHALLENGE_FAILED",
            message="Verification challenge did not match insurer records.",
            is_sandbox_fixture=True,
        )


def get_policy_verification_provider() -> PolicyVerificationProvider:
    settings = get_settings()
    if settings.policy_verification_provider == "sandbox_fixture" and settings.app_env in {"local", "test"}:
        return DevSandboxPolicyVerificationProvider()
    return UnavailablePolicyVerificationProvider()
