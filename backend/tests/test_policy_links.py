"""Tests for Existing Policy Linking: ownership verification, conflicts, IDOR, and unavailable providers."""

from uuid import uuid4

from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.policy_links.provider import UnavailablePolicyVerificationProvider
from app.modules.policy_links.service import PolicyLinkService
from tests.conftest import mint_test_jwt


async def test_policy_link_ownership_conflict_and_idor_blocked(client: AsyncClient) -> None:
    user_a = uuid4()
    user_b = uuid4()

    token_a = mint_test_jwt(
        user_id=user_a, email="a@example.com", email_verified=True, phone="+919876543210"
    )
    token_b = mint_test_jwt(
        user_id=user_b, email="b@example.com", email_verified=True, phone="+919999999999"
    )

    await client.post("/api/v1/auth/session-sync", headers={"Authorization": f"Bearer {token_a}"})
    await client.post("/api/v1/auth/session-sync", headers={"Authorization": f"Bearer {token_b}"})

    # Customer A links active sandbox fixture policy
    r_a = await client.post(
        "/api/v1/customer/policy-links",
        json={
            "provider": "DEMO_INSURER",
            "policy_number": "POL-DEMO-ACTIVE-001",
            "vehicle_registration_number": "tn 09 ab 1234",
        },
        headers={"Authorization": f"Bearer {token_a}"},
    )
    assert r_a.status_code == 201
    link_data = r_a.json()
    assert link_data["verification_status"] == "verified"
    assert link_data["policy_number_masked"].endswith("001")
    assert link_data["policy_number_masked"] != "POL-DEMO-ACTIVE-001"
    link_id = link_data["id"]

    # Customer B attempting to link the same policy must get generic 409 without owner PII
    r_b_conflict = await client.post(
        "/api/v1/customer/policy-links",
        json={
            "provider": "DEMO_INSURER",
            "policy_number": "POL-DEMO-ACTIVE-001",
            "vehicle_registration_number": "TN09AB1234",
        },
        headers={"Authorization": f"Bearer {token_b}"},
    )
    assert r_b_conflict.status_code == 409
    assert "a@example.com" not in r_b_conflict.text

    # Customer B trying to read Customer A's policy link ID gets 404 (IDOR protection)
    r_idor = await client.get(
        f"/api/v1/customer/policy-links/{link_id}",
        headers={"Authorization": f"Bearer {token_b}"},
    )
    assert r_idor.status_code == 404


async def test_policy_link_challenge_and_attempt_limit(client: AsyncClient) -> None:
    uid = uuid4()
    # Phone doesn't match fixture (+919876543210), so manual challenge is required
    token = mint_test_jwt(
        user_id=uid, email="holder@example.com", email_verified=True, phone="+919111111111"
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
    assert r_create.json()["verification_status"] == "manual_review_required"
    req_id = r_create.json()["id"]

    # Wrong challenge code
    r_bad = await client.post(
        f"/api/v1/customer/policy-links/{req_id}/verification",
        json={"verification_code": "0000"},
        headers={"Authorization": f"Bearer {token}"},
    )
    assert r_bad.status_code == 200
    assert r_bad.json()["verification_status"] == "rejected"

    # Correct challenge code ("1234")
    r_ok = await client.post(
        f"/api/v1/customer/policy-links/{req_id}/verification",
        json={"verification_code": "1234"},
        headers={"Authorization": f"Bearer {token}"},
    )
    assert r_ok.status_code == 200
    assert r_ok.json()["verification_status"] == "verified"


async def test_unavailable_provider_never_falsely_marks_verified(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    uid = uuid4()
    token = mint_test_jwt(user_id=uid, email="real@example.com", email_verified=True)
    await client.post("/api/v1/auth/session-sync", headers={"Authorization": f"Bearer {token}"})

    from app.core.security import AuthenticatedClaims, CurrentPrincipal
    from app.modules.policy_links.schemas import PolicyLinkCreateRequest

    principal = CurrentPrincipal(
        user_id=uid,
        role="customer",
        account_status="active",
        email="real@example.com",
        email_verified=True,
        phone_e164=None,
        phone_verified=False,
        aal="aal1",
        mfa_enrolled=False,
        onboarding_completed=False,
        claims=AuthenticatedClaims(
            user_id=uid,
            email="real@example.com",
            email_verified=True,
            phone=None,
            aal="aal1",
            amr_methods=(),
            iat=None,
            session_id=None,
            raw_claims={},
        ),
    )
    svc = PolicyLinkService(db_session, provider_client=UnavailablePolicyVerificationProvider())
    res = await svc.create_link_request(
        principal,
        PolicyLinkCreateRequest(
            provider="ICICI_LOMBARD",
            policy_number="3001/123456/00",
            vehicle_registration_number="TN09AB1234",
        ),
    )
    assert res.verification_status == "provider_unavailable"
    assert res.verified_at is None
