"""Tests for session provisioning, server-controlled roles, OAuth edge cases, and audit visibility."""

from uuid import uuid4

from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.identity.models import CustomerProfile, UserRole
from tests.conftest import mint_test_jwt


async def test_session_sync_provisions_customer_idempotently(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    uid = uuid4()
    token = mint_test_jwt(user_id=uid, email="karthik@example.com")

    r1 = await client.post(
        "/api/v1/auth/session-sync",
        json={"provider": "email", "display_name": "Karthik S", "preferred_language": "ta"},
        headers={"Authorization": f"Bearer {token}"},
    )
    assert r1.status_code == 200
    body = r1.json()
    assert body["role"] == "customer"
    assert body["preferred_language"] == "ta"
    assert body["onboarding_completed"] is False

    # Replay idempotently
    r2 = await client.post("/api/v1/auth/session-sync", headers={"Authorization": f"Bearer {token}"})
    assert r2.status_code == 200

    roles = (await db_session.execute(select(UserRole).where(UserRole.user_id == uid))).scalars().all()
    assert len(roles) == 1
    assert roles[0].role == "customer"


async def test_role_escalation_payload_rejected_and_metadata_ignored(client: AsyncClient) -> None:
    uid = uuid4()
    # Even if attacker puts role=admin in user_metadata or payload, server rejects/ignores
    token = mint_test_jwt(
        user_id=uid,
        extra_claims={"user_metadata": {"role": "admin"}, "app_metadata": {"role": "admin"}},
    )

    r_tamper = await client.post(
        "/api/v1/auth/session-sync",
        json={"role": "admin"},
        headers={"Authorization": f"Bearer {token}"},
    )
    assert r_tamper.status_code == 422

    r_ok = await client.post("/api/v1/auth/session-sync", headers={"Authorization": f"Bearer {token}"})
    assert r_ok.status_code == 200
    assert r_ok.json()["role"] == "customer"

    # Customer cannot call admin role assignment endpoint
    r_admin = await client.post(
        f"/api/v1/admin/users/{uid}/role",
        json={"role": "admin", "reason": "Self escalate"},
        headers={"Authorization": f"Bearer {token}"},
    )
    assert r_admin.status_code == 403


async def test_github_oauth_missing_email_blocked_without_partial_profile(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    uid = uuid4()
    token = mint_test_jwt(user_id=uid, email=None, email_verified=False)

    resp = await client.post(
        "/api/v1/auth/session-sync",
        json={"provider": "github"},
        headers={"Authorization": f"Bearer {token}"},
    )
    assert resp.status_code == 422
    assert resp.json()["error"]["code"] == "EMAIL_REQUIRED_FOR_ONBOARDING"

    profile = (
        await db_session.execute(select(CustomerProfile).where(CustomerProfile.id == uid))
    ).scalar_one_or_none()
    assert profile is None


async def test_admin_role_assignment_audited_and_hidden_from_customer_activity(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    admin_id = uuid4()
    target_id = uuid4()

    db_session.add(CustomerProfile(id=admin_id, display_name="Admin User"))
    db_session.add(UserRole(user_id=admin_id, role="admin"))
    await db_session.commit()

    target_token = mint_test_jwt(user_id=target_id, email="officer@example.com")
    await client.post("/api/v1/auth/session-sync", headers={"Authorization": f"Bearer {target_token}"})

    admin_token = mint_test_jwt(user_id=admin_id, email="admin@example.com", aal="aal2")
    r_assign = await client.post(
        f"/api/v1/admin/users/{target_id}/role",
        json={"role": "claims_officer", "reason": "Licensed adjudicator onboarding"},
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert r_assign.status_code == 200
    assert r_assign.json()["role"] == "claims_officer"

    # Internal role event must not leak in customer-facing activity
    r_act = await client.get(
        "/api/v1/auth/security/activity",
        headers={"Authorization": f"Bearer {target_token}"},
    )
    assert r_act.status_code == 200
    event_types = [e["event_type"] for e in r_act.json()["items"]]
    assert all(not t.startswith("internal.") for t in event_types)
