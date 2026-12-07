"""Tests for Development, Staging, and Production environment isolation guardrails."""

import importlib.util
from pathlib import Path

import pytest

from app.core.config import get_settings

_VALIDATE_SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "validate_environment.py"
_SPEC = importlib.util.spec_from_file_location("validate_environment", _VALIDATE_SCRIPT)
assert _SPEC and _SPEC.loader
_VALIDATOR_MOD = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(_VALIDATOR_MOD)


def _set_valid_prod_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.setenv("ALLOWED_ORIGINS", "https://app.autoinsure.example.com")
    monkeypatch.setenv("ENABLE_DEMO_ACCOUNTS", "false")
    monkeypatch.setenv("TEST_JWT_PUBLIC_KEY_PEM", "")
    monkeypatch.setenv("SUPABASE_PROJECT_REF", "prodref123456")
    monkeypatch.setenv("SUPABASE_URL", "https://prodref123456.supabase.co")
    monkeypatch.setenv("SUPABASE_SERVICE_ROLE_KEY", "prod-secret-role-key")
    monkeypatch.setenv("POLICY_REF_HMAC_KEY", "a" * 64)
    monkeypatch.setenv("POLICY_REF_ENCRYPTION_KEY", "b" * 44)
    monkeypatch.setenv("POLICY_VERIFICATION_PROVIDER", "unavailable")
    monkeypatch.setenv("AVATAR_STORAGE_BACKEND", "supabase_storage")
    monkeypatch.setenv("AVATAR_SIGNING_SECRET", "prod-avatar-secret-value")
    monkeypatch.setenv("DOCUMENT_STORAGE_BACKEND", "supabase_storage")
    monkeypatch.setenv("DOCUMENT_SIGNING_SECRET", "prod-doc-secret-value")
    monkeypatch.setenv("INSURANCE_PROVIDER_MODE", "unavailable")
    monkeypatch.setenv("INTERNAL_SERVICE_TOKEN", "prod-internal-service-token")
    monkeypatch.setenv("NOTIFICATION_WEBHOOK_SECRET", "prod-notification-webhook-secret")
    monkeypatch.setenv("PAYMENT_GATEWAY_MODE", "unavailable")


def test_production_blocks_unsafe_settings(monkeypatch: pytest.MonkeyPatch) -> None:
    _set_valid_prod_env(monkeypatch)
    get_settings.cache_clear()
    summary = _VALIDATOR_MOD.validate_current_environment()
    assert summary["app_env"] == "production"
    assert summary["demo_accounts_enabled"] is False
    assert "prod-secret-role-key" not in str(summary)

    # Demo accounts blocked in production
    monkeypatch.setenv("ENABLE_DEMO_ACCOUNTS", "true")
    get_settings.cache_clear()
    with pytest.raises(RuntimeError, match="enable_demo_accounts"):
        get_settings()

    # Test JWT public key blocked in production
    _set_valid_prod_env(monkeypatch)
    monkeypatch.setenv("TEST_JWT_PUBLIC_KEY_PEM", "-----BEGIN PUBLIC KEY-----")
    get_settings.cache_clear()
    with pytest.raises(RuntimeError, match="test_jwt_public_key_pem"):
        get_settings()

    # Localhost CORS blocked in production
    _set_valid_prod_env(monkeypatch)
    monkeypatch.setenv("ALLOWED_ORIGINS", "http://localhost:5173")
    get_settings.cache_clear()
    with pytest.raises(RuntimeError, match="Localhost origins"):
        get_settings()

    # Razorpay test mode blocked in production
    _set_valid_prod_env(monkeypatch)
    monkeypatch.setenv("PAYMENT_GATEWAY_MODE", "razorpay_test")
    get_settings.cache_clear()
    with pytest.raises(RuntimeError, match="razorpay_test"):
        get_settings()


def test_staging_and_development_block_live_payments_and_mismatches(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Staging blocks demo accounts & live payments
    monkeypatch.setenv("APP_ENV", "staging")
    monkeypatch.setenv("ENABLE_DEMO_ACCOUNTS", "true")
    get_settings.cache_clear()
    with pytest.raises(RuntimeError, match="enable_demo_accounts"):
        get_settings()

    monkeypatch.setenv("ENABLE_DEMO_ACCOUNTS", "false")
    monkeypatch.setenv("PAYMENT_GATEWAY_MODE", "razorpay_live")
    get_settings.cache_clear()
    with pytest.raises(RuntimeError, match="razorpay_live"):
        get_settings()

    # Development blocks live payments
    monkeypatch.setenv("APP_ENV", "development")
    monkeypatch.setenv("PAYMENT_GATEWAY_MODE", "razorpay_live")
    get_settings.cache_clear()
    with pytest.raises(RuntimeError, match="razorpay_live"):
        get_settings()

    # Project ref mismatch fails validator
    monkeypatch.setenv("APP_ENV", "development")
    monkeypatch.setenv("PAYMENT_GATEWAY_MODE", "unavailable")
    monkeypatch.setenv("SUPABASE_PROJECT_REF", "wrongref")
    monkeypatch.setenv("SUPABASE_URL", "https://nbrrvlrplwjzhbhgnaip.supabase.co")
    get_settings.cache_clear()
    with pytest.raises(RuntimeError, match="project_ref mismatch"):
        _VALIDATOR_MOD.validate_current_environment()
    get_settings.cache_clear()


async def test_health_live_ready_and_deps_endpoints(client) -> None:  # type: ignore[no-untyped-def]
    live = await client.get("/api/v1/health/live")
    assert live.status_code == 200
    assert live.json()["status"] == "ok"

    ready = await client.get("/api/v1/health/ready")
    assert ready.status_code == 200

    deps = await client.get("/api/v1/health/deps")
    assert deps.status_code == 200
    body = deps.json()
    assert body["dependencies"]["database"] == "connected"
    assert "supabase_service_role_key" not in deps.text
    assert "password" not in deps.text.lower()
