"""Tests for rate limiting, log PII scrubbing, and Alembic SQLite migration roundtrip."""

from pathlib import Path
from uuid import uuid4

from alembic.config import Config
from httpx import AsyncClient

from alembic import command
from app.core.logging import scrub_sensitive_fields
from tests.conftest import mint_test_jwt


def test_logging_scrubber_redacts_secrets_and_pii() -> None:
    dirty = {
        "user_id": "123",
        "password": "MySecretPassword1!",
        "otp": "123456",
        "access_token": "eyJhbGciOi...",
        "email": "karthik@example.com",
        "phone_e164": "+919876543210",
        "service_role_key": "sb_secret_xyz",
    }
    cleaned = scrub_sensitive_fields(None, "info", dict(dirty))
    assert cleaned["user_id"] == "123"
    for secret_key in ("password", "otp", "access_token", "email", "phone_e164", "service_role_key"):
        assert cleaned[secret_key] == "[REDACTED]"


async def test_rate_limit_enforced_on_auth_events(client: AsyncClient) -> None:
    uid = uuid4()
    token = mint_test_jwt(user_id=uid, aal="aal2")
    await client.post("/api/v1/auth/session-sync", headers={"Authorization": f"Bearer {token}"})

    # Limit is 20 per minute
    for _ in range(20):
        resp = await client.post(
            "/api/v1/auth/events",
            json={"event_type": "mfa_challenge_failed", "outcome": "failure"},
            headers={"Authorization": f"Bearer {token}"},
        )
        assert resp.status_code == 202

    blocked = await client.post(
        "/api/v1/auth/events",
        json={"event_type": "mfa_challenge_failed", "outcome": "failure"},
        headers={"Authorization": f"Bearer {token}"},
    )
    assert blocked.status_code == 429
    assert "retry-after" in blocked.headers


def test_alembic_upgrade_and_downgrade_sqlite(tmp_path: Path, monkeypatch) -> None:
    db_file = tmp_path / "alembic_test.db"
    monkeypatch.setenv("SYNC_DATABASE_URL", f"sqlite:///{db_file}")
    from app.core.config import get_settings

    get_settings.cache_clear()
    ini_path = Path(__file__).resolve().parents[1] / "alembic.ini"
    cfg = Config(str(ini_path))
    cfg.set_main_option("script_location", str(ini_path.parent / "alembic"))

    command.upgrade(cfg, "head")
    command.downgrade(cfg, "base")
    command.upgrade(cfg, "head")
    get_settings.cache_clear()
