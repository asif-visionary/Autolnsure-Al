"""Backend security tests: JWT validation, algorithm confusion, revocation, and AAL2."""

import asyncio
from datetime import UTC, datetime, timedelta
from uuid import uuid4

from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.identity.models import CustomerProfile, UserRole
from tests.conftest import mint_test_jwt


async def test_unauthenticated_request_rejected(client: AsyncClient) -> None:
    resp = await client.get("/api/v1/auth/me")
    assert resp.status_code == 401
    assert resp.json()["error"]["code"] == "NOT_AUTHENTICATED"
    assert resp.headers["cache-control"] == "no-store, private"


async def test_expired_jwt_rejected(client: AsyncClient) -> None:
    token = mint_test_jwt(exp_delta=timedelta(minutes=-5))
    resp = await client.post("/api/v1/auth/session-sync", headers={"Authorization": f"Bearer {token}"})
    assert resp.status_code == 401
    assert resp.json()["error"]["code"] == "TOKEN_EXPIRED"


async def test_algorithm_confusion_hs256_rejected(client: AsyncClient) -> None:
    token = mint_test_jwt(algorithm="HS256")
    resp = await client.post("/api/v1/auth/session-sync", headers={"Authorization": f"Bearer {token}"})
    assert resp.status_code == 401
    assert resp.json()["error"]["code"] == "INVALID_TOKEN_ALGORITHM"


async def test_wrong_audience_and_issuer_rejected(client: AsyncClient) -> None:
    bad_aud = mint_test_jwt(audience="anon")
    r1 = await client.post("/api/v1/auth/session-sync", headers={"Authorization": f"Bearer {bad_aud}"})
    assert r1.status_code == 401

    bad_iss = mint_test_jwt(issuer="https://evil.example.com/auth/v1")
    r2 = await client.post("/api/v1/auth/session-sync", headers={"Authorization": f"Bearer {bad_iss}"})
    assert r2.status_code == 401


async def test_inactive_account_blocked(client: AsyncClient, db_session: AsyncSession) -> None:
    uid = uuid4()
    db_session.add(CustomerProfile(id=uid, display_name="Suspended", account_status="suspended"))
    db_session.add(UserRole(user_id=uid, role="customer"))
    await db_session.commit()

    token = mint_test_jwt(user_id=uid)
    resp = await client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert resp.status_code == 403
    assert resp.json()["error"]["code"] == "ACCOUNT_INACTIVE"


async def test_logout_all_revokes_prior_tokens_immediately(client: AsyncClient) -> None:
    uid = uuid4()
    old_iat = datetime.now(UTC) - timedelta(seconds=30)
    token_before = mint_test_jwt(user_id=uid, iat_override=old_iat)

    r_sync = await client.post(
        "/api/v1/auth/session-sync",
        headers={"Authorization": f"Bearer {token_before}"},
    )
    assert r_sync.status_code == 200

    r_logout = await client.post(
        "/api/v1/auth/logout-all",
        headers={"Authorization": f"Bearer {token_before}"},
    )
    assert r_logout.status_code == 200

    # Prior token issued before sessions_revoked_after must now be rejected
    r_me_stale = await client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token_before}"})
    assert r_me_stale.status_code == 401
    assert r_me_stale.json()["error"]["code"] == "SESSION_REVOKED"

    # Wait just over 1s so a freshly issued integer-second iat is strictly after sessions_revoked_after
    await asyncio.sleep(1.1)
    fresh_token = mint_test_jwt(user_id=uid)
    r_me_fresh = await client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {fresh_token}"})
    assert r_me_fresh.status_code == 200
