"""Unit tests for Supabase Session Pooler URL construction and safe /health/ready behavior."""

from unittest.mock import AsyncMock, MagicMock, patch
from uuid import uuid4

import pytest
from httpx import AsyncClient
from sqlalchemy import URL

from app.core.config import get_settings
from app.core.database import (
    apply_postgres_rls_context,
    build_database_url,
    build_migration_database_url,
    reset_engine_cache,
)


def test_build_database_url_handles_special_characters_safely(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DATABASE_URL", "")
    monkeypatch.setenv("SYNC_DATABASE_URL", "")
    monkeypatch.setenv("DB_USER", "postgres.nbrrvlrplwjzhbhgnaip")
    monkeypatch.setenv("DB_PASSWORD", "p@ss#word:with/special?chars")
    monkeypatch.setenv("DB_HOST", "aws-0-ap-northeast-1.pooler.supabase.com")
    monkeypatch.setenv("DB_PORT", "5432")
    monkeypatch.setenv("DB_NAME", "postgres")
    monkeypatch.setenv("DB_SSLMODE", "require")
    get_settings.cache_clear()
    reset_engine_cache()

    try:
        url = build_database_url(async_mode=True)
        assert isinstance(url, URL)
        assert url.drivername == "postgresql+asyncpg"
        sync_url = build_database_url(async_mode=False)
        assert isinstance(sync_url, URL)
        assert sync_url.drivername == "postgresql+psycopg"
        assert url.username == "postgres.nbrrvlrplwjzhbhgnaip"
        assert url.password == "p@ss#word:with/special?chars"  # noqa: S105
        assert url.host == "aws-0-ap-northeast-1.pooler.supabase.com"
        assert url.port == 5432
        assert url.database == "postgres"
        assert sync_url.query["sslmode"] == "require"
    finally:
        monkeypatch.setenv("DATABASE_URL", "sqlite+aiosqlite:///:memory:")
        get_settings.cache_clear()
        reset_engine_cache()


def test_build_database_url_rejects_missing_required_vars(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DATABASE_URL", "")
    monkeypatch.setenv("DB_USER", "")
    monkeypatch.setenv("DB_PASSWORD", "")
    monkeypatch.setenv("DB_HOST", "")
    get_settings.cache_clear()
    reset_engine_cache()

    try:
        with pytest.raises(RuntimeError, match="Missing required PostgreSQL configuration"):
            build_database_url(async_mode=True)
    finally:
        monkeypatch.setenv("DATABASE_URL", "sqlite+aiosqlite:///:memory:")
        get_settings.cache_clear()
        reset_engine_cache()


@pytest.mark.asyncio
async def test_health_ready_returns_sanitized_healthy_and_failure_responses(
    client: AsyncClient,
) -> None:
    ok_res = await client.get("/api/v1/health/ready")
    assert ok_res.status_code == 200
    assert ok_res.json() == {"status": "healthy", "database": "connected"}

    with patch(
        "app.main.verify_database_connectivity",
        new=AsyncMock(side_effect=RuntimeError("postgresql://secret:pw@host:5432/postgres")),
    ):
        fail_res = await client.get("/api/v1/health/ready")
    assert fail_res.status_code == 503
    body = fail_res.json()
    assert body == {"status": "unhealthy", "database": "unavailable"}
    assert "secret" not in fail_res.text
    assert "host" not in fail_res.text


def test_migration_url_is_separated_from_runtime_url(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("MIGRATION_DATABASE_URL", "postgresql+psycopg://postgres:mig@host:5432/postgres")
    monkeypatch.setenv("DATABASE_URL", "postgresql+psycopg://autoinsure_app:app@host:5432/postgres")
    get_settings.cache_clear()
    reset_engine_cache()

    try:
        assert build_migration_database_url() == "postgresql+psycopg://postgres:mig@host:5432/postgres"
        assert build_database_url(async_mode=True) == "postgresql+psycopg://autoinsure_app:app@host:5432/postgres"
    finally:
        monkeypatch.setenv("MIGRATION_DATABASE_URL", "")
        monkeypatch.setenv("DATABASE_URL", "sqlite+aiosqlite:///:memory:")
        get_settings.cache_clear()
        reset_engine_cache()


@pytest.mark.asyncio
async def test_apply_postgres_rls_context_sets_transaction_local_jwt_claims() -> None:
    session = MagicMock()
    session.get_bind.return_value = MagicMock(dialect=MagicMock(name="postgresql"))
    session.get_bind.return_value.dialect.name = "postgresql"
    session.execute = AsyncMock()

    uid = uuid4()
    await apply_postgres_rls_context(session, uid, "customer")

    assert session.execute.await_count == 4
    sql_calls = [str(call.args[0]) for call in session.execute.await_args_list]
    assert any("request.jwt.claim.sub" in s and "true" in s for s in sql_calls)
    assert any("request.jwt.claims" in s and "true" in s for s in sql_calls)
    assert any("app.current_user_id" in s and "true" in s for s in sql_calls)
    assert any("app.current_role" in s and "true" in s for s in sql_calls)
