"""Honest communication & external grievance provider abstractions for Phase 9."""

import hashlib
import hmac
from dataclasses import dataclass
from typing import Literal, Protocol

from app.core.config import Settings
from app.modules.phase9.brevo_client import BrevoClient
from app.modules.phase9.templates import render_notification_template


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


class BrevoEmailProvider:
    channel = "email"

    def __init__(self, settings: Settings, client: BrevoClient | None = None) -> None:
        self._settings = settings
        self._client = client or BrevoClient(
            api_key=settings.brevo_api_key,
            base_url=settings.brevo_api_base_url,
            timeout_seconds=settings.brevo_timeout_seconds,
            max_retries=settings.brevo_max_retries,
        )

    def is_configured(self) -> bool:
        return bool(self._settings.brevo_api_key and self._settings.brevo_sender_email)

    def send(
        self,
        *,
        recipient: str | None,
        title: str,
        body: str,
        dedup_key: str,
    ) -> ChannelDeliveryResult:
        if not self.is_configured():
            return ChannelDeliveryResult(
                status="unavailable",
                provider_name="brevo_email",
                provider_message_id=None,
                response_code="BREVO_EMAIL_UNCONFIGURED",
                detail="Brevo API key or sender email is missing.",
            )
        if not recipient:
            return ChannelDeliveryResult(
                status="unavailable",
                provider_name="brevo_email",
                provider_message_id=None,
                response_code="RECIPIENT_EMAIL_MISSING",
                detail="Customer email address not provided for dispatch.",
            )
        rendered = render_notification_template(event_type="notification", title=title, body=body, reference=dedup_key)
        res = self._client.send_email(
            sender_email=self._settings.brevo_sender_email,
            sender_name=self._settings.brevo_sender_name,
            recipient_email=recipient,
            subject=rendered.subject,
            html_content=rendered.html_content,
            text_content=rendered.text_content,
            tags=["autoinsure", "transactional"],
        )
        return ChannelDeliveryResult(
            status="sent" if res.ok else ("unavailable" if res.status == "unavailable" else "failed"),
            provider_name="brevo_email",
            provider_message_id=res.message_id,
            response_code=res.response_code,
            detail=res.detail,
        )


class BrevoSmsProvider:
    channel = "sms"

    def __init__(self, settings: Settings, client: BrevoClient | None = None) -> None:
        self._settings = settings
        self._client = client or BrevoClient(
            api_key=settings.brevo_api_key,
            base_url=settings.brevo_api_base_url,
            timeout_seconds=settings.brevo_timeout_seconds,
            max_retries=settings.brevo_max_retries,
        )

    def is_configured(self) -> bool:
        return bool(self._settings.brevo_api_key and self._settings.brevo_sms_sender)

    def send(
        self,
        *,
        recipient: str | None,
        title: str,
        body: str,
        dedup_key: str,
    ) -> ChannelDeliveryResult:
        if not self.is_configured():
            return ChannelDeliveryResult(
                status="unavailable",
                provider_name="brevo_sms",
                provider_message_id=None,
                response_code="BREVO_SMS_UNCONFIGURED",
                detail="Brevo SMS requires API key and sender ID (plus India TRAI/DLT registration for live Indian delivery).",
            )
        if not recipient:
            return ChannelDeliveryResult(
                status="unavailable",
                provider_name="brevo_sms",
                provider_message_id=None,
                response_code="RECIPIENT_PHONE_MISSING",
                detail="Customer phone number not available for SMS dispatch.",
            )
        rendered = render_notification_template(event_type="notification", title=title, body=body, reference=dedup_key)
        res = self._client.send_sms(
            sender=self._settings.brevo_sms_sender,
            recipient_phone=recipient,
            content=rendered.sms_content,
            tag="autoinsure_tx",
        )
        return ChannelDeliveryResult(
            status="sent" if res.ok else ("unavailable" if res.status == "unavailable" else "failed"),
            provider_name="brevo_sms",
            provider_message_id=res.message_id,
            response_code=res.response_code,
            detail=res.detail,
        )


class BrevoWhatsappProvider:
    channel = "whatsapp"

    def __init__(self, settings: Settings, client: BrevoClient | None = None) -> None:
        self._settings = settings
        self._client = client or BrevoClient(
            api_key=settings.brevo_api_key,
            base_url=settings.brevo_api_base_url,
            timeout_seconds=settings.brevo_timeout_seconds,
            max_retries=settings.brevo_max_retries,
        )

    def is_configured(self) -> bool:
        return bool(
            self._settings.brevo_whatsapp_enabled
            and self._settings.brevo_api_key
            and self._settings.brevo_whatsapp_sender_number
        )

    def send(
        self,
        *,
        recipient: str | None,
        title: str,
        body: str,
        dedup_key: str,
    ) -> ChannelDeliveryResult:
        if not self.is_configured():
            return ChannelDeliveryResult(
                status="unavailable",
                provider_name="brevo_whatsapp",
                provider_message_id=None,
                response_code="channel_not_configured",
                detail="Brevo WhatsApp Business account and approved sender are not activated.",
            )
        res = self._client.send_whatsapp(
            enabled=self._settings.brevo_whatsapp_enabled,
            sender_number=self._settings.brevo_whatsapp_sender_number,
            recipient_phone=recipient,
            template_id=None,
            params={"title": title, "body": body, "ref": dedup_key},
        )
        return ChannelDeliveryResult(
            status="sent" if res.ok else ("unavailable" if res.status == "unavailable" else "failed"),
            provider_name="brevo_whatsapp",
            provider_message_id=res.message_id,
            response_code=res.response_code,
            detail=res.detail,
        )


def build_channel_providers(settings: Settings) -> dict[str, ChannelProvider]:
    """Return configured channel adapters; unconfigured channels explicitly report unavailable."""
    providers: dict[str, ChannelProvider] = {"in_app": InAppProvider()}

    if settings.email_provider_mode == "brevo" and settings.brevo_api_key and settings.brevo_sender_email:
        providers["email"] = BrevoEmailProvider(settings)
    elif settings.email_provider_mode == "unavailable":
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

    if settings.sms_provider_mode == "brevo" and settings.brevo_api_key and settings.brevo_sms_sender:
        providers["sms"] = BrevoSmsProvider(settings)
    elif settings.sms_provider_mode == "unavailable" or not (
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

    if settings.whatsapp_provider_mode == "brevo":
        if settings.brevo_whatsapp_enabled and settings.brevo_whatsapp_sender_number and settings.brevo_api_key:
            providers["whatsapp"] = BrevoWhatsappProvider(settings)
        else:
            providers["whatsapp"] = UnavailableChannelProvider(
                channel="whatsapp",
                provider_name="brevo_whatsapp",
                reason="Brevo WhatsApp Business account and approved sender are not activated (channel_not_configured).",
            )
    elif settings.whatsapp_provider_mode == "unavailable" or not settings.whatsapp_business_phone_id:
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
