"""End-to-end tests for Customer Motor Insurance Claim Submission (/api/v1/motor/claims)."""

from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.dashboard.models import Policy, Vehicle
from app.modules.identity.models import CustomerProfile
from tests.conftest import mint_test_jwt


async def _setup_customer_vehicle_policy(
    client: AsyncClient, db: AsyncSession, email: str
) -> tuple[UUID, str, Vehicle, Policy]:
    uid = uuid4()
    token = mint_test_jwt(user_id=uid, email=email, email_verified=True)
    sync = await client.post("/api/v1/auth/session-sync", headers={"Authorization": f"Bearer {token}"})
    assert sync.status_code == 200

    cust = await db.scalar(select(CustomerProfile).where(CustomerProfile.id == uid))
    assert cust is not None
    cust.onboarding_completed_at = datetime.now(UTC)
    cust.phone_verified_at = datetime.now(UTC)
    cust.phone_e164 = f"+9198{str(uid.int)[:8]}"

    veh = Vehicle(
        customer_id=uid,
        registration_number=f"TN09CD{str(uid.int)[:4]}",
        vehicle_category="private_car",
        make="Hyundai",
        model="Creta",
        manufacturing_year=2023,
    )
    db.add(veh)
    await db.flush()

    now = datetime.now(UTC)
    pol = Policy(
        customer_id=uid,
        vehicle_id=veh.id,
        policy_number=f"POL-{uuid4().hex[:8].upper()}",
        policy_number_masked="****1234",
        insurer_code="AUTOINS",
        insurer_name="AutoInsure General",
        policy_type="comprehensive",
        product_name="Motor Shield",
        idv_paise=800_000_00,
        total_premium_paise=1_500_000,
        status="active",
        effective_from=now - timedelta(days=30),
        effective_to=now + timedelta(days=335),
    )
    db.add(pol)
    await db.commit()
    return uid, token, veh, pol


async def test_motor_claim_submission_idempotency_and_isolation(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    # 1. Unauthenticated rejected
    r_unauth = await client.post("/api/v1/motor/claims", json={})
    assert r_unauth.status_code in {401, 403}

    _, tok1, veh1, pol1 = await _setup_customer_vehicle_policy(
        client, db_session, "motor-claim1@example.com"
    )
    _, tok2, veh2, pol2 = await _setup_customer_vehicle_policy(
        client, db_session, "motor-claim2@example.com"
    )

    valid_payload = {
        "vehicle_id": str(veh1.id),
        "policy_id": str(pol1.id),
        "claim_type": "accident_damage",
        "accident_at": (datetime.now(UTC) - timedelta(hours=2)).isoformat(),
        "accident_timezone": "Asia/Kolkata",
        "accident_type": "collision",
        "accident_description": "Rear bumper damaged at traffic signal in Chennai.",
        "accident_location_address": "Anna Salai, Chennai",
        "accident_city": "Chennai",
        "accident_state": "Tamil Nadu",
        "accident_postal_code": "600002",
        "circumstances": {
            "vehicles_involved": 2,
            "third_party_involved": True,
            "driver_name": "Karthik R",
            "driver_relationship": "Self",
            "driving_licence_available": True,
        },
        "declaration_accepted": True,
        "declaration_version": "v1.0",
    }

    # 2. Missing declaration rejected
    bad_decl = {**valid_payload, "declaration_accepted": False}
    r_bad = await client.post(
        "/api/v1/motor/claims",
        json=bad_decl,
        headers={"Authorization": f"Bearer {tok1}", "Idempotency-Key": f"idem-{uuid4()}"},
    )
    assert r_bad.status_code == 422

    # 3. Valid submission succeeds
    idem_key = f"mtr-{uuid4()}"
    r_ok = await client.post(
        "/api/v1/motor/claims",
        json=valid_payload,
        headers={"Authorization": f"Bearer {tok1}", "Idempotency-Key": idem_key},
    )
    assert r_ok.status_code == 201
    created = r_ok.json()
    claim_id = created["claim"]["id"]
    claim_num = created["claim"]["claim_number"]
    assert claim_num.startswith("CLM-")
    assert created["claim"]["customer_status"] in {"submitted", "registration_pending"}

    # 4. Idempotency replay returns same claim without duplicate
    r_replay = await client.post(
        "/api/v1/motor/claims",
        json=valid_payload,
        headers={"Authorization": f"Bearer {tok1}", "Idempotency-Key": idem_key},
    )
    assert r_replay.status_code == 201
    assert r_replay.json()["claim"]["id"] == claim_id

    # 5. Claim appears in GET /api/v1/motor/claims
    r_list = await client.get("/api/v1/motor/claims", headers={"Authorization": f"Bearer {tok1}"})
    assert r_list.status_code == 200
    assert any(item["id"] == claim_id for item in r_list.json()["items"])

    # 6. Cross-customer isolation: Customer 2 cannot view Customer 1's claim or submit with Customer 1's vehicle
    r_iso = await client.get(
        f"/api/v1/motor/claims/{claim_id}", headers={"Authorization": f"Bearer {tok2}"}
    )
    assert r_iso.status_code == 404

    r_hijack = await client.post(
        "/api/v1/motor/claims",
        json={**valid_payload, "vehicle_id": str(veh1.id), "policy_id": str(pol2.id)},
        headers={"Authorization": f"Bearer {tok2}", "Idempotency-Key": f"hijack-{uuid4()}"},
    )
    assert r_hijack.status_code in {403, 404, 409}
