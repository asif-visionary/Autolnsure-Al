"""Tests for Demo Account Seeding, Secure Password Generation, and Role Separation."""

import json
from pathlib import Path
from uuid import UUID, uuid4

import httpx
import pytest
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.modules.dashboard.models import Claim, Notification, Policy, Vehicle
from app.modules.identity.models import CustomerProfile, UserRole
from app.modules.payments.models import PremiumObligation
from scripts.seed_demo_users import (
    DEMO_USER_SPECS,
    generate_secure_demo_password,
    seed_demo_users_and_fixtures,
)
from tests.conftest import mint_test_jwt


def test_generate_secure_demo_password_is_unique_and_strong() -> None:
    passwords = {generate_secure_demo_password() for _ in range(10)}
    assert len(passwords) == 10
    assert all(len(p) >= 20 for p in passwords)


@pytest.mark.asyncio
async def test_seed_demo_users_blocked_by_default_and_in_production(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("DEMO_SEED_ENABLED", "false")
    get_settings.cache_clear()
    with pytest.raises(RuntimeError, match="DEMO_SEED_ENABLED"):
        await seed_demo_users_and_fixtures()

    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.setenv("DEMO_SEED_ENABLED", "true")
    monkeypatch.setenv("POLICY_REF_HMAC_KEY", "a" * 32)
    monkeypatch.setenv("POLICY_REF_ENCRYPTION_KEY", "b" * 32)
    monkeypatch.setenv("AVATAR_STORAGE_BACKEND", "supabase_storage")
    monkeypatch.setenv("AVATAR_SIGNING_SECRET", "c" * 32)
    monkeypatch.setenv("DOCUMENT_STORAGE_BACKEND", "supabase_storage")
    monkeypatch.setenv("DOCUMENT_SIGNING_SECRET", "d" * 32)
    monkeypatch.setenv("INTERNAL_SERVICE_TOKEN", "e" * 32)
    get_settings.cache_clear()
    try:
        with pytest.raises(RuntimeError, match="strictly forbidden in APP_ENV"):
            await seed_demo_users_and_fixtures()
    finally:
        monkeypatch.setenv("APP_ENV", "test")
        monkeypatch.setenv("DEMO_SEED_ENABLED", "false")
        monkeypatch.setenv("AVATAR_STORAGE_BACKEND", "local_dev")
        monkeypatch.setenv("DOCUMENT_STORAGE_BACKEND", "local_dev")
        get_settings.cache_clear()


@pytest.mark.asyncio
async def test_seed_demo_users_provisions_all_5_roles_and_synthetic_data(
    db_session: AsyncSession,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    from sqlalchemy.ext.asyncio import async_sessionmaker

    # Point seed script's session factory to the isolated test DB engine
    test_factory = async_sessionmaker(bind=db_session.bind, expire_on_commit=False)
    monkeypatch.setattr(
        "scripts.seed_demo_users.get_session_factory",
        lambda: test_factory,
    )
    monkeypatch.setenv("APP_ENV", "test")
    monkeypatch.setenv("DEMO_SEED_ENABLED", "true")
    monkeypatch.setenv("SUPABASE_SERVICE_ROLE_KEY", "test-service-role-key")
    get_settings.cache_clear()

    created_users: dict[str, str] = {}

    def admin_handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/auth/v1/admin/users"
        assert request.headers["Authorization"] == "Bearer test-service-role-key"
        body = json.loads(request.content.decode("utf-8"))
        uid = str(uuid4())
        created_users[body["email"]] = uid
        return httpx.Response(201, json={"id": uid, "email": body["email"]})

    creds_file = tmp_path / "creds.json"
    try:
        async with httpx.AsyncClient(transport=httpx.MockTransport(admin_handler)) as mock_http:
            result = await seed_demo_users_and_fixtures(
                http_client=mock_http,
                credentials_output_path=creds_file,
            )
    finally:
        monkeypatch.setenv("DEMO_SEED_ENABLED", "false")
        monkeypatch.setenv("SUPABASE_SERVICE_ROLE_KEY", "")
        get_settings.cache_clear()

    assert len(result["emails"]) == 5
    assert creds_file.exists()
    creds_json = json.loads(creds_file.read_text(encoding="utf-8"))
    assert len(creds_json["accounts"]) == 5

    # Verify all 5 profiles and server-side roles exist in DB
    for spec in DEMO_USER_SPECS:
        uid = UUID(created_users[spec.email])
        role_row = (
            await db_session.execute(select(UserRole).where(UserRole.user_id == uid))
        ).scalar_one()
        assert role_row.role == spec.role

    cust_uid = UUID(created_users["demo.customer@autoinsure.demo"])
    assert (await db_session.execute(select(Vehicle).where(Vehicle.customer_id == cust_uid))).scalar_one_or_none() is not None
    assert (await db_session.execute(select(Policy).where(Policy.customer_id == cust_uid))).scalar_one_or_none() is not None
    assert (await db_session.execute(select(Claim).where(Claim.customer_id == cust_uid))).scalar_one_or_none() is not None
    assert (await db_session.execute(select(PremiumObligation).where(PremiumObligation.customer_id == cust_uid))).scalar_one_or_none() is not None
    assert (await db_session.execute(select(Notification).where(Notification.customer_id == cust_uid))).scalar_one_or_none() is not None


@pytest.mark.asyncio
async def test_demo_staff_and_customer_role_boundaries(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    cust_id = uuid4()
    claims_id = uuid4()
    db_session.add_all(
        [
            CustomerProfile(id=cust_id, display_name="Demo Cust", onboarding_step=5),
            CustomerProfile(id=claims_id, display_name="Demo Claims", onboarding_step=5),
            UserRole(user_id=cust_id, role="customer"),
            UserRole(user_id=claims_id, role="claims_officer"),
        ]
    )
    await db_session.commit()

    cust_token = mint_test_jwt(user_id=cust_id, email="demo.customer@autoinsure.demo")
    claims_token = mint_test_jwt(user_id=claims_id, email="demo.claims@autoinsure.demo", aal="aal2")

    # Customer cannot assign roles
    admin_res = await client.post(
        f"/api/v1/admin/users/{cust_id}/role",
        headers={"Authorization": f"Bearer {cust_token}"},
        json={"role": "admin"},
    )
    assert admin_res.status_code == 403

    # Claims officer cannot access customer-only policy portfolio route
    cust_only_res = await client.get(
        "/api/v1/customer/policies",
        headers={"Authorization": f"Bearer {claims_token}"},
    )
    assert cust_only_res.status_code == 403
