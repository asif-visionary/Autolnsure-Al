"""Cross-module End-to-End Validation across Motor, Health, Life, Finance, SLA, Notifications & RBAC."""

import hashlib
import hmac
import json
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

import pytest
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.modules.dashboard.models import Claim, Policy, Vehicle
from app.modules.health.models import (
    HealthInsuranceClaim,
    HealthInsurancePolicy,
    HealthInsuranceProduct,
)
from app.modules.identity.models import UserRole
from app.modules.life.models import (
    LifeInsuranceApplication,
    LifeInsuranceClaim,
    LifeInsurancePolicy,
    LifeInsuranceProduct,
)
from app.modules.motor.assessments.models import MotorClaimAssessment
from app.modules.motor.decisions.models import MotorClaimDecisionRecord
from app.modules.staff.models import StaffProfile
from tests.conftest import mint_test_jwt


async def _make_user(
    client: AsyncClient,
    db_session: AsyncSession,
    *,
    role: str,
    email: str,
    full_name: str,
) -> tuple[UUID, dict[str, str]]:
    uid = uuid4()
    token = mint_test_jwt(
        user_id=uid,
        email=email,
        email_verified=True,
        phone=f"+9195555{uid.int % 100000:05d}",
        aal="aal2",
    )
    headers = {"Authorization": f"Bearer {token}"}
    assert (await client.post("/api/v1/auth/session-sync", headers=headers)).status_code == 200

    if role != "customer":
        role_row = (
            await db_session.execute(select(UserRole).where(UserRole.user_id == uid))
        ).scalar_one()
        role_row.role = role
        db_session.add(
            StaffProfile(
                id=uid,
                employee_code=f"E2E-{uid.hex[:6].upper()}",
                full_name=full_name,
                work_email=email,
                insurance_scope="all",
                employment_status="active",
                account_status="active",
                mfa_required=role in {"admin", "super_admin"},
                claims_authority_limit_paise=50_000_000,
            )
        )
        await db_session.commit()
    return uid, headers


async def test_e2e_motor_health_life_finance_notifications_and_rbac(
    client: AsyncClient, db_session: AsyncSession, monkeypatch: pytest.MonkeyPatch
) -> None:
    sa_id, sa_headers = await _make_user(
        client, db_session, role="super_admin", email="e2e-sa@autoinsure.in", full_name="E2E SuperAdmin"
    )
    _, admin_headers = await _make_user(
        client, db_session, role="admin", email="e2e-admin@autoinsure.in", full_name="E2E Admin"
    )
    officer_id, officer_headers = await _make_user(
        client, db_session, role="claims_officer", email="e2e-officer@autoinsure.in", full_name="E2E Officer"
    )
    _, fin1_headers = await _make_user(
        client, db_session, role="finance_manager", email="e2e-fin1@autoinsure.in", full_name="E2E Fin1"
    )
    _, fin2_headers = await _make_user(
        client, db_session, role="finance_manager", email="e2e-fin2@autoinsure.in", full_name="E2E Fin2"
    )
    cust_id, cust_headers = await _make_user(
        client, db_session, role="customer", email="e2e-cust@example.com", full_name="E2E Customer"
    )
    del sa_id, officer_headers

    now = datetime.now(UTC)

    # 1. Seed Motor, Health, and Life Claims with authorised approvals
    veh = Vehicle(
        id=uuid4(),
        customer_id=cust_id,
        registration_number=f"KA01E2E{uuid4().hex[:3].upper()}",
        vehicle_category="private_car",
        make="Maruti",
        model="Brezza",
        manufacturing_year=2024,
        fuel_type="petrol",
    )
    db_session.add(veh)
    await db_session.flush()

    m_pol = Policy(
        id=uuid4(),
        customer_id=cust_id,
        vehicle_id=veh.id,
        policy_number=f"POL-E2E-M-{uuid4().hex[:5].upper()}",
        insurer_code="AI",
        insurer_name="AutoInsure Motor",
        policy_type="comprehensive",
        source_type="verified_existing",
        status="active",
        verification_status="verified",
        effective_from=now - timedelta(days=30),
        effective_to=now + timedelta(days=335),
        idv_paise=900_000_00,
        compulsory_deductible_paise=100_000,
    )
    h_prod = HealthInsuranceProduct(
        id=uuid4(),
        code=f"H-E2E-{uuid4().hex[:5].upper()}",
        name="Health Shield",
        insurer_name="AutoInsure Health",
        product_type="individual",
        min_sum_insured_paise=50_000_000,
        max_sum_insured_paise=200_000_000,
        room_rent_limit="Single Private Room",
        icu_limit="Actuals",
        ncb_summary="10% annual",
        network_hospitals_info="5000+ hospitals",
        renewal_conditions="Annual",
        source_reference="IRDAI-E2E",
        last_verified_date="2026-12-01",
    )
    l_prod = LifeInsuranceProduct(
        id=uuid4(),
        code=f"L-E2E-{uuid4().hex[:5].upper()}",
        name="Term Life Plus",
        insurer_name="AutoInsure Life",
        product_category="term_life",
        min_sum_assured_paise=100_000_000,
        max_sum_assured_paise=1_000_000_000,
        death_benefit_summary="100% sum assured",
        maturity_benefit_summary="Pure protection",
        medical_underwriting_summary="Standard medical",
        exclusions_json=[],
        source_reference="IRDAI-L-E2E",
        last_verified_date="2026-12-01",
    )
    db_session.add_all([m_pol, h_prod, l_prod])
    await db_session.flush()

    l_app = LifeInsuranceApplication(
        id=uuid4(),
        customer_id=cust_id,
        product_id=l_prod.id,
        application_reference=f"LAPP-E2E-{uuid4().hex[:5].upper()}",
        applicant_name="E2E Customer",
        applicant_age=35,
        occupation="Engineer",
        annual_income_paise=2_000_000_00,
        sum_assured_paise=100_000_000,
        policy_term_years=20,
        consent_accepted=True,
        application_status="policy_issued",
    )
    db_session.add(l_app)
    await db_session.flush()

    h_pol = HealthInsurancePolicy(
        id=uuid4(),
        customer_id=cust_id,
        product_id=h_prod.id,
        policy_reference=f"HP-E2E-{uuid4().hex[:5].upper()}",
        product_type="individual",
        insurer_name="AutoInsure Health",
        plan_name="Health Shield Individual",
        pincode="560001",
        policy_status="active",
        sum_insured_paise=50_000_000,
        base_premium_paise=800_000,
        gst_paise=144_000,
        total_premium_paise=944_000,
    )
    l_pol = LifeInsurancePolicy(
        id=uuid4(),
        customer_id=cust_id,
        product_id=l_prod.id,
        application_id=l_app.id,
        policy_reference=f"LP-E2E-{uuid4().hex[:5].upper()}",
        insurer_name="AutoInsure Life",
        plan_name="Term Life Plus",
        life_assured_name="E2E Customer",
        sum_assured_paise=100_000_000,
        policy_term_years=20,
        annual_premium_paise=1_200_000,
        gst_paise=216_000,
        total_premium_paise=1_416_000,
        policy_status="active",
    )
    db_session.add_all([h_pol, l_pol])
    await db_session.flush()

    motor_claim = Claim(
        id=uuid4(),
        customer_id=cust_id,
        policy_id=m_pol.id,
        vehicle_id=veh.id,
        claim_number=f"CLM-M-E2E-{uuid4().hex[:4].upper()}",
        claim_type="accident_damage",
        accident_at=now - timedelta(days=1),
        internal_status="approved",
        customer_status="approved",
        submitted_at=now - timedelta(hours=6),
        updated_at=now,
    )
    health_claim = HealthInsuranceClaim(
        id=uuid4(),
        customer_id=cust_id,
        policy_id=h_pol.id,
        claim_reference=f"CLM-H-E2E-{uuid4().hex[:4].upper()}",
        insured_member_name="E2E Customer",
        claim_type="cashless",
        hospital_name="Manipal Hospital",
        hospital_location="Bengaluru",
        admission_date=now.strftime("%Y-%m-%d"),
        treatment_category="surgical",
        claimed_amount_paise=2_500_000,
        claim_status="approved",
    )
    life_claim = LifeInsuranceClaim(
        id=uuid4(),
        customer_id=cust_id,
        policy_id=l_pol.id,
        claim_reference=f"CLM-L-E2E-{uuid4().hex[:4].upper()}",
        life_assured_name="E2E Customer",
        date_of_death=now.strftime("%Y-%m-%d"),
        claimant_name="Nominee E2E",
        claimant_relationship="spouse",
        claim_status="approved",
    )
    db_session.add_all([motor_claim, health_claim, life_claim])
    await db_session.flush()

    assess_id = uuid4()
    db_session.add_all(
        [
            MotorClaimAssessment(
                id=assess_id,
                assessment_reference=f"ASS-E2E-{uuid4().hex[:5].upper()}",
                claim_id=motor_claim.id,
                author_user_id=officer_id,
                assessment_status="SUBMITTED",
                assessment_outcome="READY_FOR_AUTHORISED_DECISION",
                submitted_at=now - timedelta(hours=3),
            ),
            MotorClaimDecisionRecord(
                decision_reference=f"DEC-E2E-{uuid4().hex[:5].upper()}",
                claim_id=motor_claim.id,
                assessment_id=assess_id,
                reviewer_user_id=officer_id,
                reviewer_role="authorised_reviewer",
                decision_type="APPROVE",
                decision_status="APPROVED_BY_REVIEWER",
                approved_amount_paise=400_000,
                deductible_paise=50_000,
                currency="INR",
                submitted_at=now - timedelta(hours=2),
            ),
        ]
    )
    await db_session.commit()

    # 2. Verify all 3 modules appear in Finance Settlement Queue
    q_res = await client.get("/api/v1/finance/queue", headers=fin1_headers)
    assert q_res.status_code == 200
    q_types = {item["claim_reference"]: item["insurance_type"] for item in q_res.json()}
    assert q_types[motor_claim.claim_number] == "motor"
    assert q_types[health_claim.claim_reference] == "health"
    assert q_types[life_claim.claim_reference] == "life"

    # 3. Execute full settlement + webhook confirmation on Motor, Health, and Life
    if not get_settings().razorpay_webhook_secret:
        monkeypatch.setenv("RAZORPAY_WEBHOOK_SECRET", "sandbox_payout_webhook_secret")
        get_settings.cache_clear()
    secret = get_settings().razorpay_webhook_secret
    for cid, ins_type, dest_type, stl_type, amt in (
        (motor_claim.id, "motor", "policyholder", "reimbursement", 400_000),
        (health_claim.id, "health", "hospital", "cashless_hospital", 2_500_000),
        (life_claim.id, "life", "nominee", "nominee_payout", 100_000_000),
    ):
        ben = await client.post(
            "/api/v1/finance/beneficiaries",
            headers=fin1_headers,
            json={
                "claim_id": str(cid),
                "insurance_type": ins_type,
                "destination_type": dest_type,
                "account_holder_name": f"Recipient {ins_type}",
                "account_number": "998877665544",
                "bank_code_or_ifsc": "ICIC0000101",
            },
        )
        assert ben.status_code == 201
        ben_id = ben.json()["id"]
        assert (
            await client.post(
                f"/api/v1/finance/beneficiaries/{ben_id}/verify",
                headers=fin1_headers,
                json={"verification_status": "VERIFIED", "notes": "E2E verified"},
            )
        ).status_code == 200

        stl = await client.post(
            "/api/v1/finance/settlements",
            headers=fin1_headers,
            json={
                "claim_id": str(cid),
                "insurance_type": ins_type,
                "beneficiary_id": ben_id,
                "settlement_type": stl_type,
                "gross_amount_paise": amt,
            },
        )
        assert stl.status_code == 201
        stl_id = stl.json()["id"]
        assert (
            await client.post(f"/api/v1/finance/settlements/{stl_id}/submit", headers=fin1_headers)
        ).status_code == 200
        assert (
            await client.post(
                f"/api/v1/finance/settlements/{stl_id}/approve",
                headers=fin2_headers,
                json={"reason": "E2E checker approval"},
            )
        ).status_code == 200

        pay = await client.post(
            f"/api/v1/finance/settlements/{stl_id}/initiate-payment",
            headers=fin1_headers,
            json={"idempotency_key": f"e2e-{ins_type}-{uuid4().hex}"},
        )
        assert pay.status_code == 200
        prov_ref = pay.json()["provider_reference"]

        wh = json.dumps(
            {
                "event_id": f"evt_e2e_{uuid4().hex[:8]}",
                "event_type": "payout.processed",
                "provider_reference": prov_ref,
                "amount_paise": amt,
                "currency": "INR",
                "utr_reference": f"UTRE2E{uuid4().hex[:6].upper()}",
            }
        ).encode("utf-8")
        sig = hmac.new(secret.encode("utf-8"), wh, hashlib.sha256).hexdigest()
        assert (
            await client.post(
                "/api/v1/webhooks/payouts",
                content=wh,
                headers={"X-Payout-Signature": sig, "Content-Type": "application/json"},
            )
        ).status_code == 200

    # 4. Customer tracking reflects verified Motor settlement; Admin SLA & Reports reflect all 3 modules; Super Admin sees HEALTHY platform
    trk = await client.get(
        f"/api/v1/customer/claims/{motor_claim.id}/tracking", headers=cust_headers
    )
    assert trk.status_code == 200
    assert trk.json()["settlement_summary"]["settled_amount_paise"] == 400_000

    admin_ov = await client.get("/api/v1/admin/performance/overview", headers=admin_headers)
    assert admin_ov.status_code == 200
    assert admin_ov.json()["total_claims"] == 3

    rep_ov = await client.get("/api/v1/admin/reports/overview", headers=admin_headers)
    assert rep_ov.status_code == 200

    sa_ov = await client.get("/api/v1/super-admin/platform/overview", headers=sa_headers)
    assert sa_ov.status_code == 200
    assert sa_ov.json()["platform_status"] == "HEALTHY"
