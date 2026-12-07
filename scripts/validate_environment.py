"""Environment configuration & isolation validator (never prints secret values)."""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

_ROOT = Path(__file__).resolve().parents[1]
_BACKEND = _ROOT / "backend"
if str(_BACKEND) not in sys.path:
    sys.path.insert(0, str(_BACKEND))

from app.core.config import get_settings


def _extract_project_ref(supabase_url: str) -> str:
    host = urlparse(supabase_url).hostname or ""
    if host.endswith(".supabase.co"):
        return host.split(".")[0]
    return ""


def validate_current_environment() -> dict[str, Any]:
    """Validate backend Settings for the active APP_ENV without exposing secrets."""
    get_settings.cache_clear()
    s = get_settings()
    extracted_ref = _extract_project_ref(s.supabase_url)
    ref_mismatch = bool(
        s.supabase_project_ref and extracted_ref and s.supabase_project_ref != extracted_ref
    )
    if ref_mismatch:
        raise RuntimeError(
            f"Supabase project_ref mismatch: SUPABASE_PROJECT_REF={s.supabase_project_ref} != URL ref={extracted_ref}"
        )

    return {
        "app_env": s.app_env,
        "supabase_project_ref": extracted_ref or s.supabase_project_ref or "unconfigured",
        "supabase_url_host": urlparse(s.supabase_url).hostname or "",
        "database_configured": bool(s.database_url or s.db_host),
        "storage_backends": {
            "avatar": s.avatar_storage_backend,
            "document": s.document_storage_backend,
        },
        "payment_gateway_mode": s.payment_gateway_mode,
        "email_provider_mode": s.email_provider_mode,
        "sms_provider_mode": s.sms_provider_mode,
        "whatsapp_provider_mode": s.whatsapp_provider_mode,
        "demo_accounts_enabled": s.enable_demo_accounts,
        "allowed_origins": s.allowed_origins,
        "secrets_present": {
            "supabase_service_role_key": bool(s.supabase_service_role_key),
            "policy_ref_encryption_key": bool(s.policy_ref_encryption_key),
            "razorpay_webhook_secret": bool(s.razorpay_webhook_secret),
        },
    }


if __name__ == "__main__":
    summary = validate_current_environment()
    print(json.dumps(summary, indent=2))
