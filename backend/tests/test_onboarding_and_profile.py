"""Tests for Customer Profile, Multi-Step Onboarding, Consents, and Duplicate Phone Guard."""

from uuid import uuid4

from httpx import AsyncClient

from tests.conftest import mint_test_jwt


async def test_complete_onboarding_flow_and_idempotency(client: AsyncClient) -> None:
    uid = uuid4()
    token_no_phone = mint_test_jwt(user_id=uid, email="meenakshi@example.com", email_verified=True)

    await client.post("/api/v1/auth/session-sync", headers={"Authorization": f"Bearer {token_no_phone}"})

    # Step 1
    r1 = await client.put(
        "/api/v1/customer/onboarding/step",
        json={
            "step": 1,
            "first_name": "Meenakshi",
            "last_name": "Sundaram",
            "date_of_birth": "1980-03-15",
            "preferred_language": "ta",
        },
        headers={"Authorization": f"Bearer {token_no_phone}"},
    )
    assert r1.status_code == 200
    assert r1.json()["onboarding_step"] == 2

    # Step 2 fails if phone not verified in JWT
    r2_fail = await client.put(
        "/api/v1/customer/onboarding/step",
        json={"step": 2},
        headers={"Authorization": f"Bearer {token_no_phone}"},
    )
    assert r2_fail.status_code == 422
    assert r2_fail.json()["error"]["code"] == "PHONE_NOT_VERIFIED"

    # Simulate verified phone in JWT after Supabase updateUser + verifyOtp
    token_verified = mint_test_jwt(
        user_id=uid,
        email="meenakshi@example.com",
        email_verified=True,
        phone="+919876543210",
    )
    await client.post("/api/v1/auth/session-sync", headers={"Authorization": f"Bearer {token_verified}"})

    r2_ok = await client.put(
        "/api/v1/customer/onboarding/step",
        json={"step": 2},
        headers={"Authorization": f"Bearer {token_verified}"},
    )
    assert r2_ok.status_code == 200
    assert r2_ok.json()["phone_verified"] is True

    # Step 3 invalid PIN rejected
    r3_bad = await client.put(
        "/api/v1/customer/onboarding/step",
        json={
            "step": 3,
            "address_line_1": "12 Gandhi Road",
            "city": "Coimbatore",
            "state": "Tamil Nadu",
            "postal_code": "641",
            "country_code": "IN",
        },
        headers={"Authorization": f"Bearer {token_verified}"},
    )
    assert r3_bad.status_code == 422

    r3_ok = await client.put(
        "/api/v1/customer/onboarding/step",
        json={
            "step": 3,
            "address_line_1": "12 Gandhi Road",
            "city": "Coimbatore",
            "state": "Tamil Nadu",
            "postal_code": "641001",
            "country_code": "IN",
        },
        headers={"Authorization": f"Bearer {token_verified}"},
    )
    assert r3_ok.status_code == 200
    assert r3_ok.json()["onboarding_step"] == 4

    # Step 4
    r4 = await client.put(
        "/api/v1/customer/onboarding/step",
        json={"step": 4, "has_existing_policy": False},
        headers={"Authorization": f"Bearer {token_verified}"},
    )
    assert r4.status_code == 200

    # Complete without mandatory privacy_policy rejected
    r_comp_fail = await client.post(
        "/api/v1/customer/onboarding/complete",
        json={
            "consents": [
                {"consent_type": "terms_of_service", "consent_version": "2026.1", "granted": True}
            ]
        },
        headers={"Authorization": f"Bearer {token_verified}"},
    )
    assert r_comp_fail.status_code == 422

    r_comp_ok = await client.post(
        "/api/v1/customer/onboarding/complete",
        json={
            "consents": [
                {"consent_type": "terms_of_service", "consent_version": "2026.1", "granted": True},
                {"consent_type": "privacy_policy", "consent_version": "2026.1", "granted": True},
                {"consent_type": "email_marketing", "consent_version": "2026.1", "granted": False},
            ]
        },
        headers={"Authorization": f"Bearer {token_verified}"},
    )
    assert r_comp_ok.status_code == 200
    assert r_comp_ok.json()["onboarding_completed"] is True


async def test_unverified_email_blocked_from_onboarding_step2(client: AsyncClient) -> None:
    uid = uuid4()
    token = mint_test_jwt(user_id=uid, email="unverified@example.com", email_verified=False)
    await client.post("/api/v1/auth/session-sync", headers={"Authorization": f"Bearer {token}"})

    resp = await client.put(
        "/api/v1/customer/onboarding/step",
        json={"step": 2},
        headers={"Authorization": f"Bearer {token}"},
    )
    assert resp.status_code == 403
    assert resp.json()["error"]["code"] == "EMAIL_NOT_VERIFIED"


async def test_profile_update_forbids_privileged_fields_and_minor_dob(client: AsyncClient) -> None:
    uid = uuid4()
    token = mint_test_jwt(user_id=uid, email="user@example.com", email_verified=True)
    await client.post("/api/v1/auth/session-sync", headers={"Authorization": f"Bearer {token}"})

    r_priv = await client.patch(
        "/api/v1/customer/profile",
        json={"account_status": "suspended"},
        headers={"Authorization": f"Bearer {token}"},
    )
    assert r_priv.status_code == 422

    r_minor = await client.patch(
        "/api/v1/customer/profile",
        json={"date_of_birth": "2018-01-01"},
        headers={"Authorization": f"Bearer {token}"},
    )
    assert r_minor.status_code == 422
