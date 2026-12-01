"""Unit tests for Cloudflare Turnstile server-side Siteverify validation."""

import httpx
import pytest

from app.core.config import Settings
from app.core.exceptions import AppError
from app.services.security.turnstile_service import TurnstileService


def _settings(**overrides: object) -> Settings:
    base = Settings(
        turnstile_secret_key="0x4AAAAAAA_test_secret",  # noqa: S106
        turnstile_allowed_hostnames="autolnsure-al.vercel.app,localhost",
    )
    for k, v in overrides.items():
        setattr(base, k, v)
    return base


@pytest.mark.anyio
async def test_turnstile_valid_token_and_action() -> None:
    def handler(_req: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={"success": True, "hostname": "autolnsure-al.vercel.app", "action": "support"},
        )

    svc = TurnstileService(_settings(), transport=httpx.MockTransport(handler))
    res = await svc.verify_token("valid-token-123", remote_ip="127.0.0.1", expected_action="support")
    assert res.verified is True
    assert res.hostname == "autolnsure-al.vercel.app"
    assert res.action == "support"


@pytest.mark.anyio
async def test_turnstile_missing_invalid_expired_hostname_and_timeout() -> None:
    svc_ok = TurnstileService(_settings())
    with pytest.raises(AppError) as e_missing:
        await svc_ok.verify_token("")
    assert e_missing.value.code == "TURNSTILE_TOKEN_MISSING"

    # Expired / duplicate / invalid token
    def handler_reject(_req: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={"success": False, "error-codes": ["timeout-or-duplicate"]},
        )

    svc_reject = TurnstileService(_settings(), transport=httpx.MockTransport(handler_reject))
    with pytest.raises(AppError) as e_rej:
        await svc_reject.verify_token("reused-token")
    assert e_rej.value.code == "TURNSTILE_VERIFICATION_FAILED"
    assert e_rej.value.status_code == 403

    # Wrong hostname
    def handler_host(_req: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"success": True, "hostname": "evil.example.com"})

    svc_host = TurnstileService(_settings(), transport=httpx.MockTransport(handler_host))
    with pytest.raises(AppError) as e_host:
        await svc_host.verify_token("tok")
    assert e_host.value.code == "TURNSTILE_HOSTNAME_MISMATCH"

    # Wrong action
    def handler_act(_req: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={"success": True, "hostname": "localhost", "action": "login"},
        )

    svc_act = TurnstileService(_settings(), transport=httpx.MockTransport(handler_act))
    with pytest.raises(AppError) as e_act:
        await svc_act.verify_token("tok", expected_action="support")
    assert e_act.value.code == "TURNSTILE_ACTION_MISMATCH"

    # Network timeout -> fail closed 503
    def handler_timeout(_req: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("Timed out")

    svc_to = TurnstileService(_settings(), transport=httpx.MockTransport(handler_timeout))
    with pytest.raises(AppError) as e_to:
        await svc_to.verify_token("tok")
    assert e_to.value.code == "TURNSTILE_UNAVAILABLE"
    assert e_to.value.status_code == 503
