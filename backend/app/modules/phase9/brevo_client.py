"""Brevo REST API v3 client for Transactional Email, SMS, and WhatsApp."""

from __future__ import annotations

import html
import re
import time
from dataclasses import dataclass
from typing import Any

import httpx

from app.core.logging import get_logger

logger = get_logger(__name__)

_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
_E164_RE = re.compile(r"^\+[1-9]\d{7,14}$")


@dataclass(frozen=True)
class BrevoSendResult:
    ok: bool
    status: str  # "sent" | "failed" | "unavailable"
    message_id: str | None
    response_code: str
    detail: str


class BrevoClient:
    """Server-side Brevo v3 REST client with timeouts, bounded retries, and safe logging."""

    def __init__(
        self,
        *,
        api_key: str,
        base_url: str = "https://api.brevo.com/v3",
        timeout_seconds: float = 10.0,
        max_retries: int = 2,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        self._api_key = api_key.strip()
        self._base_url = base_url.rstrip("/")
        self._timeout = timeout_seconds
        self._max_retries = max(0, max_retries)
        self._transport = transport

    def _headers(self) -> dict[str, str]:
        return {
            "api-key": self._api_key,
            "accept": "application/json",
            "content-type": "application/json",
        }

    def _post_with_retry(self, path: str, payload: dict[str, Any]) -> BrevoSendResult:
        if not self._api_key:
            return BrevoSendResult(
                ok=False,
                status="unavailable",
                message_id=None,
                response_code="BREVO_KEY_MISSING",
                detail="Brevo API key is not configured.",
            )

        url = f"{self._base_url}{path}"
        last_error = "Brevo request failed."

        for attempt in range(self._max_retries + 1):
            try:
                with httpx.Client(timeout=self._timeout, transport=self._transport) as client:
                    resp = client.post(url, json=payload, headers=self._headers())

                if 200 <= resp.status_code < 300:
                    data = resp.json() if resp.content else {}
                    msg_id = str(data.get("messageId") or data.get("message_id") or "")
                    return BrevoSendResult(
                        ok=True,
                        status="sent",
                        message_id=msg_id or None,
                        response_code=f"HTTP_{resp.status_code}",
                        detail="Accepted by Brevo for delivery.",
                    )

                # Permanent client errors (4xx except 429): do not retry
                if 400 <= resp.status_code < 500 and resp.status_code != 429:
                    err_code = f"HTTP_{resp.status_code}"
                    err_msg = "Brevo rejected request."
                    try:
                        err_json = resp.json()
                        if isinstance(err_json, dict):
                            err_code = str(err_json.get("code") or err_code)
                            err_msg = str(err_json.get("message") or err_msg)[:180]
                    except Exception as exc:
                        logger.debug("brevo_error_json_parse_skipped", error_type=type(exc).__name__)
                    logger.warning("brevo_permanent_error", path=path, status_code=resp.status_code, code=err_code)
                    return BrevoSendResult(
                        ok=False,
                        status="failed",
                        message_id=None,
                        response_code=err_code,
                        detail=err_msg,
                    )

                last_error = f"Brevo transient HTTP {resp.status_code}"
            except (httpx.TimeoutException, httpx.TransportError) as exc:
                last_error = f"Brevo network error: {type(exc).__name__}"

            if attempt < self._max_retries:
                time.sleep(min(2.0, 0.25 * (2**attempt)))

        logger.warning("brevo_retries_exhausted", path=path, reason=last_error)
        return BrevoSendResult(
            ok=False,
            status="failed",
            message_id=None,
            response_code="BREVO_TRANSIENT_FAILURE",
            detail=last_error,
        )

    def send_email(
        self,
        *,
        sender_email: str,
        sender_name: str,
        recipient_email: str | None,
        subject: str,
        html_content: str | None = None,
        text_content: str | None = None,
        template_id: int | None = None,
        params: dict[str, Any] | None = None,
        tags: list[str] | None = None,
    ) -> BrevoSendResult:
        if not sender_email or not _EMAIL_RE.match(sender_email.strip()):
            return BrevoSendResult(
                ok=False,
                status="unavailable",
                message_id=None,
                response_code="SENDER_NOT_CONFIGURED",
                detail="Valid BREVO_SENDER_EMAIL is required.",
            )
        if not recipient_email or not _EMAIL_RE.match(recipient_email.strip()):
            return BrevoSendResult(
                ok=False,
                status="failed",
                message_id=None,
                response_code="INVALID_RECIPIENT_EMAIL",
                detail="Customer email address is missing or invalid.",
            )

        payload: dict[str, Any] = {
            "sender": {"email": sender_email.strip(), "name": sender_name.strip() or "AutoInsure AI"},
            "to": [{"email": recipient_email.strip()}],
            "subject": subject.strip()[:240] or "AutoInsure AI Notification",
        }
        if template_id is not None:
            payload["templateId"] = template_id
            if params:
                payload["params"] = params
        else:
            safe_text = text_content or subject
            payload["textContent"] = safe_text
            payload["htmlContent"] = html_content or f"<p>{html.escape(safe_text)}</p>"

        if tags:
            payload["tags"] = tags

        return self._post_with_retry("/smtp/email", payload)

    def send_sms(
        self,
        *,
        sender: str,
        recipient_phone: str | None,
        content: str,
        tag: str | None = None,
    ) -> BrevoSendResult:
        if not sender.strip():
            return BrevoSendResult(
                ok=False,
                status="unavailable",
                message_id=None,
                response_code="SMS_SENDER_NOT_CONFIGURED",
                detail="BREVO_SMS_SENDER is required.",
            )
        phone = (recipient_phone or "").strip()
        if not _E164_RE.match(phone):
            return BrevoSendResult(
                ok=False,
                status="failed",
                message_id=None,
                response_code="INVALID_RECIPIENT_PHONE",
                detail="Recipient phone must be in E.164 format with country code (e.g., +919876543210).",
            )

        payload: dict[str, Any] = {
            "sender": sender.strip()[:15],
            "recipient": phone,
            "content": content.strip()[:480],
            "type": "transactional",
        }
        if tag:
            payload["tag"] = tag
        return self._post_with_retry("/transactionalSMS/send", payload)

    def send_whatsapp(
        self,
        *,
        enabled: bool,
        sender_number: str,
        recipient_phone: str | None,
        template_id: int | None,
        params: dict[str, Any] | None = None,
    ) -> BrevoSendResult:
        if not enabled or not sender_number.strip():
            return BrevoSendResult(
                ok=False,
                status="unavailable",
                message_id=None,
                response_code="channel_not_configured",
                detail="Brevo WhatsApp Business account and approved sender are not activated.",
            )
        if template_id is None:
            return BrevoSendResult(
                ok=False,
                status="unavailable",
                message_id=None,
                response_code="WHATSAPP_TEMPLATE_REQUIRED",
                detail="Approved Brevo WhatsApp template ID is required.",
            )
        phone = (recipient_phone or "").strip()
        if not _E164_RE.match(phone):
            return BrevoSendResult(
                ok=False,
                status="failed",
                message_id=None,
                response_code="INVALID_RECIPIENT_PHONE",
                detail="Recipient phone must be in E.164 format with country code.",
            )

        payload: dict[str, Any] = {
            "senderNumber": sender_number.strip(),
            "contactNumbers": [phone],
            "templateId": template_id,
        }
        if params:
            payload["params"] = params
        return self._post_with_retry("/whatsapp/sendMessage", payload)
