"""Red-Team penetration tests verifying Phase 1 security audit fixes."""

from datetime import UTC, datetime, timedelta
from uuid import uuid4

from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.identity.models import CustomerProfile, PolicyLinkRequest, UserRole
from tests.conftest import mint_test_jwt


async def test_user_metadata_email_verified_spoofing_rejected(client: AsyncClient) -> None:
    """AUD-01: Attacker setting user_metadata.email_verified=true cannot bypass verification."""
    uid = uuid4()
    spoofed_token = mint_test_jwt(
        user_id=uid,
        email="attacker@example.com",
        email_verified=False,
        extra_claims={"user_metadata": {"email_verified": True}},
    )
    r_sync = await client.post(
        "/api/v1/auth/session-sync",
        headers={"Authorization": f"Bearer {spoofed_token}"},
    )
    assert r_sync.status_code == 200
    assert r_sync.json()["email_verified"] is False

    r_link = await client.post(
        "/api/v1/customer/policy-links",
        json={
            "provider": "DEMO_INSURER",
            "policy_number": "POL-DEMO-ACTIVE-001",
            "vehicle_registration_number": "TN09AB1234",
        },
        headers={"Authorization": f"Bearer {spoofed_token}"},
    )
    assert r_link.status_code == 403
    assert r_link.json()["error"]["code"] == "EMAIL_NOT_VERIFIED"


async def test_unverified_oauth_email_blocked_from_provisioning(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    """AUD-02: OAuth provider returning unverified email is blocked before creating account."""
    uid = uuid4()
    token = mint_test_jwt(user_id=uid, email="victim@company.com", email_verified=False)

    resp = await client.post(
        "/api/v1/auth/session-sync",
        json={"provider": "github"},
        headers={"Authorization": f"Bearer {token}"},
    )
    assert resp.status_code == 403
    assert resp.json()["error"]["code"] == "UNVERIFIED_OAUTH_EMAIL"

    profile = (
        await db_session.execute(select(CustomerProfile).where(CustomerProfile.id == uid))
    ).scalar_one_or_none()
    assert profile is None


async def test_forged_client_auth_events_rejected_without_jwt_proof(client: AsyncClient) -> None:
    """AUD-02: Client cannot forge mfa_challenge_passed or phone_verified without token claim."""
    uid = uuid4()
    aal1_token = mint_test_jwt(user_id=uid, email="a@example.com", email_verified=True, aal="aal1")
    await client.post("/api/v1/auth/session-sync", headers={"Authorization": f"Bearer {aal1_token}"})

    r_mfa = await client.post(
        "/api/v1/auth/events",
        json={"event_type": "mfa_challenge_passed", "outcome": "success"},
        headers={"Authorization": f"Bearer {aal1_token}"},
    )
    assert r_mfa.status_code == 403
    assert r_mfa.json()["error"]["code"] == "MFA_REQUIRED"

    r_phone = await client.post(
        "/api/v1/auth/events",
        json={"event_type": "phone_verified", "outcome": "success"},
        headers={"Authorization": f"Bearer {aal1_token}"},
    )
    assert r_phone.status_code == 403
    assert r_phone.json()["error"]["code"] == "PHONE_NOT_VERIFIED"


async def test_mfa_enrolled_customer_blocked_with_aal1_token(client: AsyncClient) -> None:
    """AUD-03: Enrolled MFA user cannot bypass /mfa/challenge by calling API directly with AAL1 JWT."""
    uid = uuid4()
    aal1_token = mint_test_jwt(user_id=uid, email="mfa@example.com", email_verified=True, aal="aal1")
    await client.post("/api/v1/auth/session-sync", headers={"Authorization": f"Bearer {aal1_token}"})

    aal2_token = mint_test_jwt(user_id=uid, email="mfa@example.com", email_verified=True, aal="aal2")
    r_enroll = await client.post(
        "/api/v1/auth/events",
        json={"event_type": "mfa_enrolled", "outcome": "success"},
        headers={"Authorization": f"Bearer {aal2_token}"},
    )
    assert r_enroll.status_code == 202

    # Direct API call with AAL1 token must now fail with 403 MFA_REQUIRED
    r_profile_aal1 = await client.get(
        "/api/v1/customer/profile",
        headers={"Authorization": f"Bearer {aal1_token}"},
    )
    assert r_profile_aal1.status_code == 403
    assert r_profile_aal1.json()["error"]["code"] == "MFA_REQUIRED"

    # Attacker cannot clear mfa_enrolled using AAL1 token
    r_unenroll_aal1 = await client.post(
        "/api/v1/auth/events",
        json={"event_type": "mfa_unenrolled", "outcome": "success"},
        headers={"Authorization": f"Bearer {aal1_token}"},
    )
    assert r_unenroll_aal1.status_code == 403

    # AAL2 token succeeds
    r_profile_aal2 = await client.get(
        "/api/v1/customer/profile",
        headers={"Authorization": f"Bearer {aal2_token}"},
    )
    assert r_profile_aal2.status_code == 200


async def test_admin_role_assignment_requires_aal2(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    """AUD-03: Admin role assignment rejects AAL1 admin tokens."""
    admin_id = uuid4()
    target_id = uuid4()
    db_session.add(CustomerProfile(id=admin_id, display_name="Admin"))
    db_session.add(UserRole(user_id=admin_id, role="admin"))
    db_session.add(CustomerProfile(id=target_id, display_name="Target"))
    db_session.add(UserRole(user_id=target_id, role="customer"))
    await db_session.commit()

    admin_aal1 = mint_test_jwt(user_id=admin_id, email="admin@example.com", aal="aal1")
    resp = await client.post(
        f"/api/v1/admin/users/{target_id}/role",
        json={"role": "claims_officer", "reason": "Test AAL2 enforcement"},
        headers={"Authorization": f"Bearer {admin_aal1}"},
    )
    assert resp.status_code == 403
    assert resp.json()["error"]["code"] == "MFA_REQUIRED"


async def test_expired_policy_link_and_max_attempts_enforced(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    """AUD-04: Expired policy link request returns 410 and >5 challenge attempts return 429."""
    uid = uuid4()
    token = mint_test_jwt(
        user_id=uid, email="p@example.com", email_verified=True, phone="+919111111111"
    )
    await client.post("/api/v1/auth/session-sync", headers={"Authorization": f"Bearer {token}"})

    r_create = await client.post(
        "/api/v1/customer/policy-links",
        json={
            "provider": "DEMO_INSURER",
            "policy_number": "POL-DEMO-ACTIVE-001",
            "vehicle_registration_number": "TN09AB1234",
        },
        headers={"Authorization": f"Bearer {token}"},
    )
    assert r_create.status_code == 201
    req_id = r_create.json()["id"]

    # Exceed 5 total attempts (attempt_count started at 1)
    for _ in range(4):
        r_try = await client.post(
            f"/api/v1/customer/policy-links/{req_id}/verification",
            json={"verification_code": "0000"},
            headers={"Authorization": f"Bearer {token}"},
        )
        assert r_try.status_code == 200

    r_blocked = await client.post(
        f"/api/v1/customer/policy-links/{req_id}/verification",
        json={"verification_code": "1234"},
        headers={"Authorization": f"Bearer {token}"},
    )
    assert r_blocked.status_code == 429
    assert r_blocked.json()["error"]["code"] == "POLICY_LINK_ATTEMPTS_EXCEEDED"

    # Force expiry and verify 410 GONE
    from uuid import UUID

    row = (
        await db_session.execute(select(PolicyLinkRequest).where(PolicyLinkRequest.id == UUID(req_id)))
    ).scalar_one()
    row.attempt_count = 1
    row.expires_at = datetime.now(UTC) - timedelta(hours=1)
    await db_session.commit()

    r_expired = await client.post(
        f"/api/v1/customer/policy-links/{req_id}/verification",
        json={"verification_code": "1234"},
        headers={"Authorization": f"Bearer {token}"},
    )
    assert r_expired.status_code == 410
    assert r_expired.json()["error"]["code"] == "POLICY_LINK_EXPIRED"
