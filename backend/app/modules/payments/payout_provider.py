"""Provider-independent outgoing Payout Provider adapter (distinct from incoming Razorpay Checkout)."""

from __future__ import annotations

import hashlib
import hmac
from dataclasses import dataclass
from typing import Protocol
from uuid import uuid4


@dataclass(frozen=True)
class PayoutInitiationResult:
    provider: str
    provider_reference: str
    attempt_status: str  # INITIATED | PROCESSING | REQUIRES_REVIEW | FAILED
    failure_code: str | None = None
    safe_failure_reason: str | None = None
    utr_reference: str | None = None


@dataclass(frozen=True)
class PayoutStatusResult:
    provider_reference: str
    attempt_status: str  # INITIATED | PROCESSING | SUCCESS | FAILED | RETURNED | REVERSED
    utr_reference: str | None = None
    failure_code: str | None = None
    safe_failure_reason: str | None = None


class PayoutProviderAdapter(Protocol):
    """Contract for outgoing insurance claim payout providers (e.g. RazorpayX / Bank NEFT)."""

    provider_name: str

    def initiate_payout(
        self,
        *,
        payment_reference: str,
        idempotency_key: str,
        amount_paise: int,
        currency: str,
        beneficiary_token: str | None,
        simulate_outcome: str | None = None,
    ) -> PayoutInitiationResult: ...

    def check_status(
        self,
        *,
        provider_reference: str,
        simulate_outcome: str | None = None,
    ) -> PayoutStatusResult: ...


class SandboxPayoutProviderAdapter:
    """Sandbox payout adapter for RazorpayX / Bank NEFT-RTGS without fake instant completion."""

    def __init__(self, provider_name: str = "razorpayx_sandbox") -> None:
        self.provider_name = provider_name

    def initiate_payout(
        self,
        *,
        payment_reference: str,
        idempotency_key: str,
        amount_paise: int,
        currency: str,
        beneficiary_token: str | None,
        simulate_outcome: str | None = None,
    ) -> PayoutInitiationResult:
        del amount_paise, currency, beneficiary_token
        ref_suffix = hashlib.sha256(idempotency_key.encode("utf-8")).hexdigest()[:12].upper()
        provider_ref = f"pout_{self.provider_name[:4]}_{ref_suffix}"

        if simulate_outcome == "timeout":
            # Network/provider timeout: outcome unknown -> REQUIRES_REVIEW, never blind retry
            return PayoutInitiationResult(
                provider=self.provider_name,
                provider_reference=provider_ref,
                attempt_status="REQUIRES_REVIEW",
                failure_code="PROVIDER_TIMEOUT",
                safe_failure_reason="Payout provider request timed out; status verification required before retry.",
            )
        if simulate_outcome == "failed":
            return PayoutInitiationResult(
                provider=self.provider_name,
                provider_reference=provider_ref,
                attempt_status="FAILED",
                failure_code="BENEFICIARY_BANK_REJECTED",
                safe_failure_reason="Payout rejected by beneficiary bank validation.",
            )
        # Normal initiation ALWAYS returns INITIATED/PROCESSING — never SUCCESS before authoritative confirmation!
        return PayoutInitiationResult(
            provider=self.provider_name,
            provider_reference=provider_ref,
            attempt_status="INITIATED",
        )

    def check_status(
        self,
        *,
        provider_reference: str,
        simulate_outcome: str | None = None,
    ) -> PayoutStatusResult:
        if simulate_outcome == "success":
            return PayoutStatusResult(
                provider_reference=provider_reference,
                attempt_status="SUCCESS",
                utr_reference=f"UTR{uuid4().hex[:10].upper()}",
            )
        if simulate_outcome == "failed":
            return PayoutStatusResult(
                provider_reference=provider_reference,
                attempt_status="FAILED",
                failure_code="PAYOUT_FAILED",
                safe_failure_reason="Provider reported payout failure during status check.",
            )
        if simulate_outcome == "returned":
            return PayoutStatusResult(
                provider_reference=provider_reference,
                attempt_status="RETURNED",
                failure_code="NEFT_RETURNED",
                safe_failure_reason="Funds returned by beneficiary bank.",
            )
        if simulate_outcome == "reversed":
            return PayoutStatusResult(
                provider_reference=provider_reference,
                attempt_status="REVERSED",
                failure_code="PAYOUT_REVERSED",
                safe_failure_reason="Provider reversed settled payout.",
            )
        return PayoutStatusResult(
            provider_reference=provider_reference,
            attempt_status="PROCESSING",
        )


def verify_payout_webhook_signature(raw_body: bytes, signature: str, secret: str) -> bool:
    """Verify HMAC-SHA256 webhook signature over raw request bytes."""
    if not secret or not signature:
        return False
    expected = hmac.new(secret.encode("utf-8"), raw_body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, signature.strip())


def mask_account_number(raw_account: str) -> str:
    """Mask bank account number keeping only the last 4 characters."""
    cleaned = "".join(ch for ch in raw_account.strip() if ch.isalnum())
    if len(cleaned) <= 4:
        return "****"
    return f"{'*' * max(4, len(cleaned) - 4)}{cleaned[-4:]}"
