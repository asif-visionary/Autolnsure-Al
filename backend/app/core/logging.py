"""Structured JSON logging with strict PII and credential scrubbing."""

import hashlib
import logging
from collections.abc import MutableMapping
from typing import Any

import structlog

from app.core.config import get_settings

SENSITIVE_KEYS = {
    "password",
    "token",
    "access_token",
    "refresh_token",
    "authorization",
    "secret",
    "webhook_secret",
    "api_key",
    "private_key",
    "credential",
    "signed_url",
    "otp",
    "code",
    "phone",
    "phone_e164",
    "email",
    "date_of_birth",
    "policy_number",
    "aadhaar",
    "pan",
    "account_number",
    "ifsc",
    "service_role_key",
}


def _scrub_value(value: Any) -> Any:
    if isinstance(value, dict):
        return {
            k: ("[REDACTED]" if any(s in str(k).lower() for s in SENSITIVE_KEYS) else _scrub_value(v))
            for k, v in value.items()
        }
    if isinstance(value, list):
        return [_scrub_value(item) for item in value]
    return value


def scrub_sensitive_fields(
    _logger: Any, _method_name: str, event_dict: MutableMapping[str, Any]
) -> MutableMapping[str, Any]:
    for key in list(event_dict.keys()):
        lowered = key.lower()
        if any(s in lowered for s in SENSITIVE_KEYS):
            event_dict[key] = "[REDACTED]"
        else:
            event_dict[key] = _scrub_value(event_dict[key])
    return event_dict


def configure_logging() -> None:
    settings = get_settings()
    level = getattr(logging, settings.log_level.upper(), logging.INFO)
    structlog.configure(
        processors=[
            structlog.contextvars.merge_contextvars,
            structlog.processors.add_log_level,
            structlog.processors.TimeStamper(fmt="iso", utc=True),
            scrub_sensitive_fields,
            structlog.processors.JSONRenderer(),
        ],
        wrapper_class=structlog.make_filtering_bound_logger(level),
        cache_logger_on_first_use=True,
    )


def hash_ip(ip_address: str | None) -> str:
    settings = get_settings()
    raw = f"{settings.ip_hash_salt}:{ip_address or 'unknown'}".encode()
    return hashlib.sha256(raw).hexdigest()


def get_logger(name: str) -> Any:
    return structlog.get_logger(name)
