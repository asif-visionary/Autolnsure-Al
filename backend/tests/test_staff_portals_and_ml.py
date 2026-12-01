"""Tests for Staff, Fraud Risk Assessment (IsolationForest), Reserve Estimation, and Admin RBAC."""

from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

import pytest
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.dashboard.models import Claim, Policy, Vehicle
from app.modules.identity.models import UserRole
from tests.conftest import mint_test_jwt


async def _seed_role_user(
    client: AsyncClient,
    db: AsyncSession,
    *,
    role: str,
    email: str,
) -> tuple[str, dict[str, str]]:
    uid = uuid4()
    phone = f"+9198{str(uid.int)[:8]}"
    token = mint_test_jwt(user_id=uid, email=email, email_verified=True, phone=phone)
    headers = {"Authorization": f"Bearer {token}"}
    r = await client.post("/api/v1/auth/session-sync", headers=headers)
    assert r.status_code == 200
    if role != "customer":
        ur = await db.scalar(select(UserRole).where(UserRole.user_id == uid))
        assert ur is not None
        ur.role = role
        await db.commit()
    return str(uid), headers


async def _seed_claim_bundle(db: AsyncSession, customer_uid: str, *, est_paise: int = 1_500_000) -> Claim:
    cid = UUID(customer_uid)
    veh = Vehicle(
        customer_id=cid,
        registration_number=f"KA01AB{str(uuid4().int)[:4]}",
        make="Hyundai",
        model="Creta",
        manufacturing_year=2023,
        fuel_type="petrol",
        vehicle_category="private_car",
        usage_type="private",
        verification_status="verified",
    )
    db.add(veh)
    await db.flush()

    now = datetime.now(UTC)
    pol = Policy(
        customer_id=cid,
        vehicle_id=veh.id,
        policy_number=f"POL-STAFF-{str(uuid4().int)[:6]}",
        insurer_name="AutoInsure Demo",
        insurer_code="DEMO",
        policy_type="comprehensive",
        status="active",
        idv_paise=80_000_000,
        premium_amount_paise=1_500_000,
        tax_paise=270_000,
        total_premium_paise=1_770_000,
        effective_from=now - timedelta(days=5),
        effective_to=now + timedelta(days=360),
    )
    db.add(pol)
    await db.flush()

    claim = Claim(
        customer_id=cid,
        policy_id=pol.id,
        vehicle_id=veh.id,
        claim_number=f"CLM-2026-{str(uuid4().int)[:8]}",
        internal_status="under_review",
        customer_status="under_review",
        accident_at=now - timedelta(days=1),
        accident_type="collision",
        customer_estimated_amount_paise=est_paise,
        fraud_review_flagged=True,
    )
    db.add(claim)
    await db.commit()
    return claim


@pytest.mark.anyio
async def test_staff_rbac_blocks_customers_and_cross_role_access(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    _, cust_headers = await _seed_role_user(client, db_session, role="customer", email="cust.rbac@example.com")
    _, claims_headers = await _seed_role_user(client, db_session, role="claims_officer", email="claims.rbac@example.com")
    _, fraud_headers = await _seed_role_user(client, db_session, role="fraud_investigator", email="fraud.rbac@example.com")
    _, finance_headers = await _seed_role_user(client, db_session, role="finance_manager", email="fin.rbac@example.com")

    # Customers cannot access any /staff/* endpoint
    for path in (
        "/api/v1/staff/claims",
        "/api/v1/staff/fraud/assessments",
        "/api/v1/staff/finance/reserves",
        "/api/v1/staff/admin/overview",
    ):
        resp = await client.get(path, headers=cust_headers)
        assert resp.status_code == 403

    # Cross-role boundaries
    assert (await client.get("/api/v1/staff/finance/reserves", headers=fraud_headers)).status_code == 403
    assert (await client.get("/api/v1/staff/admin/overview", headers=claims_headers)).status_code == 403
    assert (await client.get("/api/v1/staff/claims", headers=finance_headers)).status_code == 403


@pytest.mark.anyio
async def test_claims_fraud_finance_and_admin_workflows(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    cust_uid, _ = await _seed_role_user(client, db_session, role="customer", email="cust.flow@example.com")
    _, claims_headers = await _seed_role_user(client, db_session, role="claims_officer", email="claims.flow@example.com")
    _, fraud_headers = await _seed_role_user(client, db_session, role="fraud_investigator", email="fraud.flow@example.com")
    _, finance_headers = await _seed_role_user(client, db_session, role="finance_manager", email="fin.flow@example.com")
    _, admin_headers = await _seed_role_user(client, db_session, role="admin", email="admin.flow@example.com")

    claim1 = await _seed_claim_bundle(db_session, cust_uid, est_paise=60_000_000)
    await _seed_claim_bundle(db_session, cust_uid, est_paise=2_000_000)
    await _seed_claim_bundle(db_session, cust_uid, est_paise=3_000_000)
    await _seed_claim_bundle(db_session, cust_uid, est_paise=4_000_000)

    # 1. Claims Officer queue & human decision
    r_queue = await client.get("/api/v1/staff/claims", headers=claims_headers)
    assert r_queue.status_code == 200
    assert len(r_queue.json()) >= 4

    r_dec = await client.post(
        f"/api/v1/staff/claims/{claim1.id}/decision",
        json={
            "decision": "approved",
            "reason": "Surveyor verified invoice and RC documents.",
            "approved_amount_paise": 50_000_000,
        },
        headers=claims_headers,
    )
    assert r_dec.status_code == 200
    assert r_dec.json()["internal_status"] == "approved"

    # 2. Fraud Investigator IsolationForest + anomaly assessment
    r_fraud = await client.get("/api/v1/staff/fraud/assessments", headers=fraud_headers)
    assert r_fraud.status_code == 200
    fraud_items = r_fraud.json()
    assert len(fraud_items) >= 4
    assert fraud_items[0]["scoring_method"] == "isolation_forest_plus_rules"
    assert "never proof of fraud" in fraud_items[0]["disclaimer"]

    # 3. Finance Manager reserve estimation
    r_fin = await client.get("/api/v1/staff/finance/reserves", headers=finance_headers)
    assert r_fin.status_code == 200
    fin = r_fin.json()
    assert fin["open_claims_count"] >= 3
    assert fin["portfolio_reserve_paise"] > 0
    assert "not a certified actuarial valuation" in fin["disclaimer"]

    # 4. Admin overview
    r_adm = await client.get("/api/v1/staff/admin/overview", headers=admin_headers)
    assert r_adm.status_code == 200
    adm = r_adm.json()
    assert adm["total_claims"] >= 4
    assert adm["users_by_role"]["customer"] >= 1
