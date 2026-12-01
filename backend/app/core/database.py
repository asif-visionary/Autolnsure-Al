"""SQLAlchemy 2.x database engine, Supabase Session Pooler URL builder, and health helpers."""

import json
from collections.abc import AsyncGenerator
from typing import Any
from uuid import UUID

from sqlalchemy import URL, text
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.orm import DeclarativeBase

from app.core.config import get_settings


class Base(DeclarativeBase):
    """Declarative base for all AutoInsure AI ORM models."""


_engine: AsyncEngine | None = None
_session_factory: async_sessionmaker[AsyncSession] | None = None


def build_database_url(*, async_mode: bool = True) -> URL | str:
    """Safely construct a SQLAlchemy connection URL without manual password interpolation."""
    settings = get_settings()
    override = settings.database_url if async_mode else settings.sync_database_url
    if override:
        return override

    missing = [
        name
        for name, value in (
            ("DB_USER", settings.db_user),
            ("DB_PASSWORD", settings.db_password),
            ("DB_HOST", settings.db_host),
            ("DB_NAME", settings.db_name),
        )
        if not value
    ]
    if missing:
        raise RuntimeError(
            f"Missing required PostgreSQL configuration environment variable(s): {', '.join(missing)}"
        )

    driver = "postgresql+asyncpg" if async_mode else "postgresql+psycopg"
    query = {} if async_mode else {"sslmode": settings.db_sslmode or "require"}
    return URL.create(
        drivername=driver,
        username=settings.db_user,
        password=settings.db_password,
        host=settings.db_host,
        port=settings.db_port,
        database=settings.db_name,
        query=query,
    )


def build_migration_database_url() -> URL | str:
    """Return dedicated administrative/migration URL for Alembic (separate from runtime)."""
    settings = get_settings()
    if settings.migration_database_url:
        return settings.migration_database_url
    return build_database_url(async_mode=False)


def reset_engine_cache() -> None:
    """Reset cached engine and session factory (used in tests and config reloads)."""
    global _engine, _session_factory
    _engine = None
    _session_factory = None


def get_engine() -> AsyncEngine:
    global _engine
    if _engine is None:
        url = build_database_url(async_mode=True)
        is_sqlite = isinstance(url, str) and url.startswith("sqlite")
        is_asyncpg = (isinstance(url, URL) and url.drivername == "postgresql+asyncpg") or (
            isinstance(url, str) and url.startswith("postgresql+asyncpg")
        )
        engine_kwargs: dict[str, Any] = {
            "echo": False,
            "future": True,
        }
        if not is_sqlite:
            engine_kwargs["pool_pre_ping"] = True
            engine_kwargs["pool_recycle"] = 300
            engine_kwargs["pool_size"] = 5
            engine_kwargs["max_overflow"] = 10
            engine_kwargs["pool_timeout"] = 30
        if is_asyncpg:
            settings = get_settings()
            connect_args: dict[str, Any] = {"statement_cache_size": 0, "timeout": 10}
            if settings.db_sslmode != "disable":
                connect_args["ssl"] = settings.db_sslmode or "require"
            engine_kwargs["connect_args"] = connect_args
        _engine = create_async_engine(url, **engine_kwargs)
    return _engine


def get_session_factory() -> async_sessionmaker[AsyncSession]:
    global _session_factory
    if _session_factory is None:
        _session_factory = async_sessionmaker(
            bind=get_engine(),
            class_=AsyncSession,
            expire_on_commit=False,
            autoflush=False,
        )
    return _session_factory


SessionLocal = get_session_factory


async def get_db() -> AsyncGenerator[AsyncSession, None]:
    factory = get_session_factory()
    async with factory() as session:
        try:
            yield session
        finally:
            await session.close()


async def verify_database_connectivity() -> dict[str, str]:
    """Run a lightweight connectivity check without exposing credentials or internal errors."""
    engine = get_engine()
    async with engine.connect() as conn:
        await conn.execute(text("SELECT 1"))
    return {"status": "healthy", "database": "connected"}


async def apply_postgres_rls_context(
    session: AsyncSession,
    user_id: UUID,
    role: str,
) -> None:
    """Bind transaction-local PostgreSQL RLS & Supabase auth.uid() context variables."""
    bind = session.get_bind()
    if bind is not None and bind.dialect.name == "postgresql":
        uid_str = str(user_id)
        claims_json = json.dumps({"sub": uid_str, "role": role})
        await session.execute(
            text("SELECT set_config('request.jwt.claim.sub', :uid, true)"),
            {"uid": uid_str},
        )
        await session.execute(
            text("SELECT set_config('request.jwt.claims', :claims, true)"),
            {"claims": claims_json},
        )
        await session.execute(
            text("SELECT set_config('app.current_user_id', :uid, true)"),
            {"uid": uid_str},
        )
        await session.execute(
            text("SELECT set_config('app.current_role', :role, true)"),
            {"role": role},
        )
