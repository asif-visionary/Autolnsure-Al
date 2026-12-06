"""Pytest fixtures: RSA keypair for real RS256 JWT tests and isolated async SQLite DB."""

import os
from collections.abc import AsyncGenerator
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID, uuid4

import jwt
import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

# Generate ephemeral RSA keypair once per test session
_PRIVATE_KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048)
_PRIVATE_PEM = _PRIVATE_KEY.private_bytes(
    encoding=serialization.Encoding.PEM,
    format=serialization.PrivateFormat.PKCS8,
    encryption_algorithm=serialization.NoEncryption(),
).decode()
_PUBLIC_PEM = _PRIVATE_KEY.public_key().public_bytes(
    encoding=serialization.Encoding.PEM,
    format=serialization.PublicFormat.SubjectPublicKeyInfo,
).decode()

os.environ["APP_ENV"] = "test"
os.environ["SUPABASE_URL"] = "https://test-project.supabase.co"
os.environ["SUPABASE_JWKS_URL"] = ""
os.environ["SUPABASE_JWT_ISSUER"] = ""
os.environ["SUPABASE_JWT_AUDIENCE"] = "authenticated"
os.environ["TEST_JWT_PUBLIC_KEY_PEM"] = _PUBLIC_PEM
os.environ["POLICY_VERIFICATION_PROVIDER"] = "sandbox_fixture"
os.environ["DATABASE_URL"] = "sqlite+aiosqlite:///:memory:"

from app.core.config import get_settings  # noqa: E402
from app.core.database import Base, get_db  # noqa: E402
from app.core.rate_limit import rate_limiter  # noqa: E402
from app.main import create_app  # noqa: E402
from app.modules.claims import models as _claims_models  # noqa: E402, F401
from app.modules.dashboard import models as _dashboard_models  # noqa: E402, F401
from app.modules.documents import models as _documents_models  # noqa: E402, F401
from app.modules.insurance import models as _insurance_models  # noqa: E402, F401
from app.modules.intelligence import models as _intelligence_models  # noqa: E402, F401
from app.modules.motor.ml import models as _motor_ml_models  # noqa: E402, F401
from app.modules.motor.assessments import models as _motor_assess_models  # noqa: E402, F401
from app.modules.motor.decisions import models as _motor_dec_models  # noqa: E402, F401
from app.modules.fraud import models as _fraud_models  # noqa: E402, F401
from app.modules.payments import models as _payments_models  # noqa: E402, F401
from app.modules.admin import models as _admin_models  # noqa: E402, F401
from app.modules.phase9 import models as _phase9_models  # noqa: E402, F401
from app.modules.staff import models as _staff_models  # noqa: E402, F401

get_settings.cache_clear()


def mint_test_jwt(
    user_id: UUID | None = None,
    email: str | None = "customer@example.com",
    email_verified: bool = True,
    phone: str | None = None,
    aal: str = "aal1",
    exp_delta: timedelta = timedelta(minutes=30),
    iat_override: datetime | None = None,
    issuer: str = "https://test-project.supabase.co/auth/v1",
    audience: str = "authenticated",
    algorithm: str = "RS256",
    extra_claims: dict[str, Any] | None = None,
) -> str:
    now = datetime.now(UTC)
    iat = iat_override or now
    payload: dict[str, Any] = {
        "sub": str(user_id or uuid4()),
        "aud": audience,
        "iss": issuer,
        "iat": int(iat.timestamp()),
        "nbf": int(iat.timestamp()) - 5,
        "exp": int((now + exp_delta).timestamp()),
        "aal": aal,
        "email_verified": email_verified,
        "role": "authenticated",
    }
    if email is not None:
        payload["email"] = email
    if phone is not None:
        payload["phone"] = phone
    if extra_claims:
        payload.update(extra_claims)

    if algorithm == "HS256":
        return jwt.encode(payload, "wrong-secret-key-at-least-32-bytes!", algorithm="HS256")
    return jwt.encode(payload, _PRIVATE_PEM, algorithm=algorithm, headers={"kid": "test-key-1"})


@pytest.fixture
async def db_session() -> AsyncGenerator[AsyncSession, None]:
    engine = create_async_engine("sqlite+aiosqlite:///:memory:", future=True)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    session_factory = async_sessionmaker(bind=engine, class_=AsyncSession, expire_on_commit=False)
    async with session_factory() as session:
        yield session

    await engine.dispose()


@pytest.fixture
async def client(db_session: AsyncSession) -> AsyncGenerator[AsyncClient, None]:
    rate_limiter.reset()
    app = create_app()

    async def _override_get_db() -> AsyncGenerator[AsyncSession, None]:
        yield db_session

    app.dependency_overrides[get_db] = _override_get_db
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://testserver") as ac:
        yield ac
    app.dependency_overrides.clear()
