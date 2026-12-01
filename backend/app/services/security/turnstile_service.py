"""Server-side Cloudflare Turnstile Siteverify validation service."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import httpx
from fastapi import status

from app.core.config import Settings, get_settings
from app.core.exceptions import AppError
from app.core.logging import get_logger

logger = get_logger(__name__)


@dataclass(frozen=True)
class TurnstileVerificationResult:
    verified: bool
    hostname: str | None
    action: str | None


class TurnstileService:
    """Fail-closed Cloudflare Turnstile verifier using server-side Secret Key."""

    def __init__(
        self,
        settings: Settings | None = None,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self._settings = settings or get_settings()
        self._transport = transport

    def _allowed_hostnames(self) -> set[str]:
        return {
            h.strip().lower()
            for h in self._settings.turnstile_allowed_hostnames.split(",")
            if h.strip()
        }

    async def verify_token(
        self,
        token: str | None,
        *,
        remote_ip: str | None = None,
        expected_action: str | None = None,
    ) -> TurnstileVerificationResult:
        if not self._settings.turnstile_secret_key.strip():
            logger.warning("turnstile_secret_missing")
            raise AppError(
                code="TURNSTILE_NOT_CONFIGURED",
                message="Security verification is temporarily unavailable.",
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            )

        clean_token = (token or "").strip()
        if not clean_token or len(clean_token) > 4096:
            raise AppError(
                code="TURNSTILE_TOKEN_MISSING",
                message="Please complete the security verification challenge.",
                status_code=status.HTTP_400_BAD_REQUEST,
            )

        form_data: dict[str, str] = {
            "secret": self._settings.turnstile_secret_key.strip(),
            "response": clean_token,
        }
        if remote_ip:
            form_data["remoteip"] = remote_ip

        try:
            async with httpx.AsyncClient(
                timeout=self._settings.turnstile_timeout_seconds,
                transport=self._transport,
            ) as client:
                resp = await client.post(self._settings.turnstile_verify_url, data=form_data)
                resp.raise_for_status()
                payload: dict[str, Any] = resp.json()
        except (httpx.TimeoutException, httpx.TransportError, httpx.HTTPStatusError, ValueError) as exc:
            logger.warning("turnstile_siteverify_error", error_type=type(exc).__name__)
            raise AppError(
                code="TURNSTILE_UNAVAILABLE",
                message="Unable to verify security challenge. Please retry.",
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            ) from exc

        if not bool(payload.get("success")):
            err_codes = payload.get("error-codes")
            logger.warning(
                "turnstile_verification_rejected",
                error_codes=err_codes if isinstance(err_codes, list) else [],
            )
            raise AppError(
                code="TURNSTILE_VERIFICATION_FAILED",
                message="Security verification failed or expired. Please try again.",
                status_code=status.HTTP_403_FORBIDDEN,
            )

        hostname = str(payload.get("hostname") or "").strip().lower()
        allowed = self._allowed_hostnames()
        if allowed and hostname not in allowed:
            logger.warning("turnstile_hostname_mismatch", hostname=hostname)
            raise AppError(
                code="TURNSTILE_HOSTNAME_MISMATCH",
                message="Security verification is not valid for this host.",
                status_code=status.HTTP_403_FORBIDDEN,
            )

        action = str(payload.get("action") or "").strip() or None
        if expected_action and action != expected_action:
            logger.warning("turnstile_action_mismatch", expected=expected_action, actual=action)
            raise AppError(
                code="TURNSTILE_ACTION_MISMATCH",
                message="Security verification action mismatch. Please refresh and retry.",
                status_code=status.HTTP_403_FORBIDDEN,
            )

        return TurnstileVerificationResult(verified=True, hostname=hostname or None, action=action)
