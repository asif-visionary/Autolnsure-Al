"""Regression tests for security and access hardening controls."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import AsyncMock, MagicMock
from uuid import uuid4

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient

from app.core.config import get_settings
from app.core.exceptions import AppError
from app.core.logging import scrub_sensitive_fields
from app.core.security import AuthenticatedClaims, CurrentPrincipal
from app.main import create_app
from app.modules.payments.finance_service import FinanceSettlementService
from app.modules.staff.rbac import get_current_staff_principal


def test_production_rejects_default_notification_webhook_secret(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    get_settings.cache_clear()
    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.setenv("ALLOWED_ORIGINS", "https://app.autoinsure.example")
    monkeypatch.setenv("SUPABASE_URL", "https://proj.supabase.co")
    monkeypatch.setenv("SUPABASE_SERVICE_ROLE_KEY", "srv-prod-key")
    monkeypatch.setenv("POLICY_REF_HMAC_KEY", "prod-hmac-key-32-bytes-minimum-len")
    monkeypatch.setenv("POLICY_REF_ENCRYPTION_KEY", "prod-fernet-key-placeholder")
    monkeypatch.setenv("AVATAR_STORAGE_BACKEND", "supabase_storage")
    monkeypatch.setenv("AVATAR_SIGNING_SECRET", "prod-avatar-secret")
    monkeypatch.setenv("DOCUMENT_STORAGE_BACKEND", "supabase_storage")
    monkeypatch.setenv("DOCUMENT_SIGNING_SECRET", "prod-doc-secret")
    monkeypatch.setenv("INTERNAL_SERVICE_TOKEN", "prod-internal-token")
    monkeypatch.setenv("TEST_JWT_PUBLIC_KEY_PEM", "")
    monkeypatch.setenv("POLICY_VERIFICATION_PROVIDER", "unavailable")
    monkeypatch.setenv("INSURANCE_PROVIDER_MODE", "unavailable")
    monkeypatch.setenv("PAYMENT_GATEWAY_MODE", "unavailable")
    monkeypatch.setenv("NOTIFICATION_WEBHOOK_SECRET", "dev-only-notification-webhook-secret")

    with pytest.raises(RuntimeError, match="notification_webhook_secret"):
        get_settings()
    get_settings.cache_clear()


@pytest.mark.asyncio
async def test_payout_webhook_fails_closed_without_secret_in_production(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    get_settings.cache_clear()
    monkeypatch.setenv("APP_ENV", "staging")
    monkeypatch.setenv("TEST_JWT_PUBLIC_KEY_PEM", "")
    monkeypatch.setenv("RAZORPAY_WEBHOOK_SECRET", "")

    svc = FinanceSettlementService(AsyncMock())
    with pytest.raises(HTTPException) as exc:
        await svc.process_payout_webhook(
            raw_body=b'{"event_id":"ev_1","provider_reference":"pr_1"}',
            signature="deadbeef",
        )
    assert exc.value.status_code == 503
    get_settings.cache_clear()


def test_recursive_log_scrubbing_redacts_nested_pii_and_secrets() -> None:
    payload = {
        "event": "test",
        "nested": {
            "aadhaar_number": "1234-5678-9012",
            "webhook_secret": "whsec_12345",  # noqa: S105
            "safe_id": "abc-123",
        },
        "items": [{"signed_url": "https://example.com?token=xyz"}],
    }
    scrubbed = scrub_sensitive_fields(None, "info", payload)
    assert scrubbed["nested"]["aadhaar_number"] == "[REDACTED]"
    assert scrubbed["nested"]["webhook_secret"] == "[REDACTED]"  # noqa: S105
    assert scrubbed["nested"]["safe_id"] == "abc-123"
    assert scrubbed["items"][0]["signed_url"] == "[REDACTED]"


@pytest.mark.asyncio
async def test_privileged_staff_role_requires_aal2_in_staging_and_production(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    get_settings.cache_clear()
    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.setenv("ALLOWED_ORIGINS", "https://app.autoinsure.example")
    monkeypatch.setenv("SUPABASE_URL", "https://proj.supabase.co")
    monkeypatch.setenv("SUPABASE_SERVICE_ROLE_KEY", "srv-prod-key")
    monkeypatch.setenv("POLICY_REF_HMAC_KEY", "prod-hmac-key-32-bytes-minimum-len")
    monkeypatch.setenv("POLICY_REF_ENCRYPTION_KEY", "prod-fernet-key-placeholder")
    monkeypatch.setenv("AVATAR_STORAGE_BACKEND", "supabase_storage")
    monkeypatch.setenv("AVATAR_SIGNING_SECRET", "prod-avatar-secret")
    monkeypatch.setenv("DOCUMENT_STORAGE_BACKEND", "supabase_storage")
    monkeypatch.setenv("DOCUMENT_SIGNING_SECRET", "prod-doc-secret")
    monkeypatch.setenv("INTERNAL_SERVICE_TOKEN", "prod-internal-token")
    monkeypatch.setenv("TEST_JWT_PUBLIC_KEY_PEM", "")
    monkeypatch.setenv("POLICY_VERIFICATION_PROVIDER", "unavailable")
    monkeypatch.setenv("INSURANCE_PROVIDER_MODE", "unavailable")
    monkeypatch.setenv("PAYMENT_GATEWAY_MODE", "unavailable")
    monkeypatch.setenv("NOTIFICATION_WEBHOOK_SECRET", "prod-notify-secret")

    uid = uuid4()
    principal = CurrentPrincipal(
        user_id=uid,
        role="super_admin",
        account_status="active",
        email="superadmin@example.com",
        email_verified=True,
        phone_e164=None,
        phone_verified=False,
        aal="aal1",
        mfa_enrolled=False,
        onboarding_completed=True,
        claims=AuthenticatedClaims(
            user_id=uid,
            email="superadmin@example.com",
            email_verified=True,
            phone=None,
            aal="aal1",
            amr_methods=("pwd",),
            iat=None,
            session_id=None,
            raw_claims={},
        ),
    )

    with pytest.raises(AppError) as exc:
        await get_current_staff_principal(principal=principal, db=MagicMock())
    assert exc.value.code == "MFA_REQUIRED"
    assert exc.value.status_code == 403
    get_settings.cache_clear()


def test_api_security_headers_present_on_v1_responses() -> None:
    get_settings.cache_clear()
    client = TestClient(create_app())
    resp = client.get("/api/v1/health/live")
    assert resp.status_code == 200
    assert resp.headers.get("X-Content-Type-Options") == "nosniff"
    assert resp.headers.get("X-Frame-Options") == "DENY"
    assert resp.headers.get("Referrer-Policy") == "strict-origin-when-cross-origin"
    assert resp.headers.get("Cache-Control") == "no-store, private"
    assert "Permissions-Policy" in resp.headers


def test_gitignore_protects_credential_files() -> None:
    repo_root = Path(__file__).resolve().parents[2]
    gitignore = (repo_root / ".gitignore").read_text(encoding="utf-8")
    for expected in (".env", "default_credentials.txt", "acc_pass.txt", "docs/acc_pass.txt"):
        assert expected in gitignore
