"""Honest communication & external grievance provider abstractions for Phase 9."""

import hashlib
import hmac
from dataclasses import dataclass
from typing import Literal, Protocol

from app.core.config import Settings


@dataclass(frozen=True)
class ChannelDeliveryResult:
    status: Literal["sent", "delivered", "unavailable", "failed"]
    provider_name: str
    provider_message_id: str | None
    response_code: str
    detail: str


class ChannelProvider(Protocol):
    channel: str

    def is_configured(self) -> bool: ...

    def send(
        self,
        *,
        recipient: str | None,
        title: str,
        body: str,
        dedup_key: str,
    ) -> ChannelDeliveryResult: ...


class InAppProvider:
    channel = "in_app"

    def is_configured(self) -> bool:
        return True

    def send(
        self,
        *,
        recipient: str | None,
        title: str,
        body: str,
        dedup_key: str,
    ) -> ChannelDeliveryResult:
        return ChannelDeliveryResult(
            status="delivered",
            provider_name="autoinsure_in_app",
            provider_message_id=dedup_key,
            response_code="IN_APP_STORED",
            detail="Delivered to customer in-app notification inbox.",
        )


class UnavailableChannelProvider:
    """Honest default adapter when external Email/SMS/WhatsApp credentials or DLT/templates are absent."""

    def __init__(self, channel: str, provider_name: str, reason: str) -> None:
        self.channel = channel
        self._provider_name = provider_name
        self._reason = reason

    def is_configured(self) -> bool:
        return False

    def send(
        self,
        *,
        recipient: str | None,
        title: str,
        body: str,
        dedup_key: str,
    ) -> ChannelDeliveryResult:
        return ChannelDeliveryResult(
            status="unavailable",
            provider_name=self._provider_name,
            provider_message_id=None,
            response_code="PROVIDER_UNAVAILABLE",
            detail=self._reason,
        )


def build_channel_providers(settings: Settings) -> dict[str, ChannelProvider]:
    """Return configured channel adapters; unconfigured channels explicitly report unavailable."""
    providers: dict[str, ChannelProvider] = {"in_app": InAppProvider()}

    if settings.email_provider_mode == "unavailable":
        providers["email"] = UnavailableChannelProvider(
            channel="email",
            provider_name="email_unconfigured",
            reason="Email delivery provider is not configured in this environment.",
        )
    else:
        providers["email"] = UnavailableChannelProvider(
            channel="email",
            provider_name=settings.email_provider_mode,
            reason=f"Email provider '{settings.email_provider_mode}' requires live worker dispatch credentials.",
        )

    if settings.sms_provider_mode == "unavailable" or not (
        settings.sms_dlt_entity_id and settings.sms_dlt_sender_id
    ):
        providers["sms"] = UnavailableChannelProvider(
            channel="sms",
            provider_name="sms_dlt_unconfigured",
            reason="SMS delivery requires an active provider and India TRAI/DLT entity & sender registration.",
        )
    else:
        providers["sms"] = UnavailableChannelProvider(
            channel="sms",
            provider_name=settings.sms_provider_mode,
            reason=f"SMS provider '{settings.sms_provider_mode}' requires live gateway credentials.",
        )

    if settings.whatsapp_provider_mode == "unavailable" or not settings.whatsapp_business_phone_id:
        providers["whatsapp"] = UnavailableChannelProvider(
            channel="whatsapp",
            provider_name="whatsapp_unconfigured",
            reason="WhatsApp Business Platform is not configured or templates are not approved.",
        )
    else:
        providers["whatsapp"] = UnavailableChannelProvider(
            channel="whatsapp",
            provider_name=settings.whatsapp_provider_mode,
            reason="WhatsApp Cloud API requires live business token & approved templates.",
        )

    return providers


def verify_notification_webhook_signature(
    secret: str,
    raw_body: bytes,
    provided_signature: str | None,
) -> bool:
    """Verify HMAC-SHA256 webhook signature over raw request bytes."""
    if not provided_signature or not secret:
        return False
    expected = hmac.new(secret.encode("utf-8"), raw_body, hashlib.sha256).hexdigest()
    normalized = provided_signature.removeprefix("sha256=").strip().lower()
    return hmac.compare_digest(expected, normalized)


def get_external_grievance_status(settings: Settings) -> tuple[str, str]:
    """Return honest external insurer grievance integration status."""
    if settings.external_grievance_provider_mode == "unavailable":
        return (
            "not_configured",
            "External insurer / Bima Bharosa API integration is not configured in this environment; grievance is tracked on AutoInsure AI.",
        )
    return (
        "pending_submission",
        "External insurer grievance adapter is configured and awaiting dispatch.",
    )
