"""Comprehensive tests for Admin Operations Monitoring & Claim Reporting."""

from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.claims.models import ClaimEvent, ClaimSettlement
from app.modules.dashboard.models import Claim, Policy, Vehicle
from app.modules.health.models import (
    HealthInsuranceClaim,
    HealthInsurancePolicy,
    HealthInsuranceProduct,
)
from app.modules.identity.models import CustomerProfile, UserRole
from app.modules.life.models import (
    LifeInsuranceApplication,
    LifeInsuranceClaim,
    LifeInsurancePolicy,
    LifeInsuranceProduct,
)
from app.modules.motor.assessments.models import MotorClaimAssessment
from app.modules.motor.decisions.models import MotorClaimDecisionRecord
from app.modules.staff.models import StaffAssignment, StaffAuditLog, StaffProfile
from tests.conftest import mint_test_jwt


async def _create_staff_headers(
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
        phone=f"+9197777{uid.int % 100000:05d}",
        aal="aal2",
    )
    headers = {"Authorization": f"Bearer {token}"}
    assert (await client.post("/api/v1/auth/session-sync", headers=headers)).status_code == 200

    role_row = (
        await db_session.execute(select(UserRole).where(UserRole.user_id == uid))
    ).scalar_one()
    role_row.role = role
    db_session.add(
        StaffProfile(
            id=uid,
            employee_code=f"EMP-{uid.hex[:6].upper()}",
            full_name=full_name,
            work_email=email,
            insurance_scope="all",
            employment_status="active",
            account_status="active",
            claims_authority_limit_paise=50_000_000,
        )
    )
    await db_session.commit()
    return uid, headers


async def _create_customer(
    client: AsyncClient,
    db_session: AsyncSession,
    *,
    email: str,
    full_name: str = "Customer One",
) -> tuple[UUID, dict[str, str]]:
    uid = uuid4()
    token = mint_test_jwt(
        user_id=uid,
        email=email,
        email_verified=True,
        phone=f"+9198888{uid.int % 100000:05d}",
    )
    headers = {"Authorization": f"Bearer {token}"}
    assert (await client.post("/api/v1/auth/session-sync", headers=headers)).status_code == 200
    prof = (
        await db_session.execute(select(CustomerProfile).where(CustomerProfile.id == uid))
    ).scalar_one()
    prof.display_name = full_name
    await db_session.commit()
    return uid, headers


async def test_admin_reports_authorization_enforced(
    client: AsyncClient,
    db_session: AsyncSession,
) -> None:
    _, cust_headers = await _create_customer(
        client, db_session, email="cust-rep-auth@example.com"
    )
    _, officer_headers = await _create_staff_headers(
        client,
        db_session,
        role="claims_officer",
        email="officer-rep@autoinsure.in",
        full_name="Officer One",
    )
    _, admin_headers = await _create_staff_headers(
        client,
        db_session,
        role="admin",
        email="admin-rep@autoinsure.in",
        full_name="Admin One",
    )
    _, super_admin_headers = await _create_staff_headers(
        client,
        db_session,
        role="super_admin",
        email="super-rep@autoinsure.in",
        full_name="Super Admin One",
    )

    for path in (
        "/api/v1/admin/reports/overview",
        "/api/v1/admin/reports/claims",
        "/api/v1/admin/reports/status-distribution",
        "/api/v1/admin/reports/submission-trends",
        "/api/v1/admin/reports/pending",
        "/api/v1/admin/reports/decisions",
        "/api/v1/admin/reports/settlements",
        "/api/v1/admin/reports/claims/export",
    ):
        assert (await client.get(path, headers=cust_headers)).status_code == 403
        assert (await client.get(path, headers=officer_headers)).status_code == 403
        assert (await client.get(path, headers=admin_headers)).status_code == 200
        assert (await client.get(path, headers=super_admin_headers)).status_code == 200


async def test_newly_committed_claims_appear_without_double_counting_and_reconcile(
    client: AsyncClient,
    db_session: AsyncSession,
) -> None:
    _, admin_headers = await _create_staff_headers(
        client,
        db_session,
        role="admin",
        email="admin-ops@autoinsure.in",
        full_name="Ops Admin",
    )
    officer_id, _ = await _create_staff_headers(
        client,
        db_session,
        role="claims_officer",
        email="officer-ops@autoinsure.in",
        full_name="Assigned Officer",
    )
    cust_id, _ = await _create_customer(
        client,
        db_session,
        email="cust-multi@example.com",
        # Include formula-like prefix to test CSV injection protection
        full_name="=CMD|'/C calc'!A0",
    )

    now = datetime.now(UTC)

    # 1. Motor policy + 2 submitted claims + 1 draft claim (draft must be excluded)
    veh = Vehicle(
        id=uuid4(),
        customer_id=cust_id,
        registration_number="TN09AB1234",
        vehicle_category="private_car",
        make="Maruti",
        model="Swift",
        manufacturing_year=2023,
        fuel_type="petrol",
    )
    motor_pol = Policy(
        id=uuid4(),
        customer_id=cust_id,
        vehicle_id=veh.id,
        policy_number="POL-MOTOR-001",
        insurer_code="AI",
        insurer_name="AutoInsure Motor",
        policy_type="comprehensive",
        source_type="verified_existing",
        status="active",
        verification_status="verified",
        effective_from=now - timedelta(days=30),
        effective_to=now + timedelta(days=330),
        idv_paise=60_000_000,
        compulsory_deductible_paise=100_000,
    )
    db_session.add_all([veh, motor_pol])

    motor_claim_1 = Claim(
        id=uuid4(),
        claim_number="CLM-MTR-1001",
        customer_id=cust_id,
        policy_id=motor_pol.id,
        vehicle_id=veh.id,
        claim_type="accident_damage",
        internal_status="approved",
        customer_status="approved",
        accident_at=now - timedelta(days=2),
        customer_estimated_amount_paise=2_500_000,
        submitted_at=now - timedelta(days=1),
    )
    motor_claim_2 = Claim(
        id=uuid4(),
        claim_number="CLM-MTR-1002",
        customer_id=cust_id,
        policy_id=motor_pol.id,
        vehicle_id=veh.id,
        claim_type="accident_damage",
        internal_status="submitted",
        customer_status="submitted",
        accident_at=now - timedelta(hours=3),
        customer_estimated_amount_paise=1_000_000,
        submitted_at=now - timedelta(hours=2),
    )
    motor_draft = Claim(
        id=uuid4(),
        claim_number="CLM-MTR-DRAFT",
        customer_id=cust_id,
        policy_id=motor_pol.id,
        vehicle_id=veh.id,
        claim_type="accident_damage",
        internal_status="draft",
        customer_status="draft",
        accident_at=now,
    )
    db_session.add_all([motor_claim_1, motor_claim_2, motor_draft])
    await db_session.flush()

    # Add multiple events + historical & current assignments to motor_claim_1 (must NOT double-count!)
    db_session.add_all(
        [
            ClaimEvent(
                id=uuid4(),
                claim_id=motor_claim_1.id,
                customer_id=cust_id,
                event_type="claim.submitted",
                actor_type="customer",
                actor_id=cust_id,
                is_customer_visible=True,
                description="Submitted",
            ),
            ClaimEvent(
                id=uuid4(),
                claim_id=motor_claim_1.id,
                customer_id=cust_id,
                event_type="claim.approved",
                actor_type="staff",
                actor_id=officer_id,
                is_customer_visible=True,
                description="Approved",
            ),
            StaffAssignment(
                id=uuid4(),
                claim_id=motor_claim_1.id,
                claim_reference="CLM-MTR-1001",
                insurance_type="motor",
                staff_user_id=officer_id,
                assignment_status="completed",
                is_current=False,
            ),
            StaffAssignment(
                id=uuid4(),
                claim_id=motor_claim_1.id,
                claim_reference="CLM-MTR-1001",
                insurance_type="motor",
                staff_user_id=officer_id,
                assignment_status="in_progress",
                is_current=True,
            ),
        ]
    )

    assess = MotorClaimAssessment(
        id=uuid4(),
        assessment_reference="ASSESS-1001",
        claim_id=motor_claim_1.id,
        author_user_id=officer_id,
        assessment_status="COMPLETED",
        assessment_outcome="READY_FOR_AUTHORISED_DECISION",
    )
    db_session.add(assess)
    await db_session.flush()

    db_session.add(
        MotorClaimDecisionRecord(
            id=uuid4(),
            decision_reference="DEC-1001",
            claim_id=motor_claim_1.id,
            assessment_id=assess.id,
            reviewer_user_id=officer_id,
            reviewer_role="claims_officer",
            decision_type="APPROVE",
            decision_status="APPROVED_BY_REVIEWER",
            approved_amount_paise=2_200_000,
            submitted_at=now,
        )
    )
    db_session.add(
        ClaimSettlement(
            id=uuid4(),
            claim_id=motor_claim_1.id,
            customer_id=cust_id,
            settlement_reference="STL-1001",
            gross_amount_paise=2_200_000,
            deductible_paise=100_000,
            net_payable_paise=2_100_000,
            settlement_status="settled",
            paid_at=now,
        )
    )

    # 2. Health claim
    hprod = HealthInsuranceProduct(
        id=uuid4(),
        code="H-PROD-1",
        name="Health Plus",
        insurer_name="AutoInsure Health",
        product_type="individual",
        min_sum_insured_paise=50_000_000,
        max_sum_insured_paise=200_000_000,
        room_rent_limit="Single Private",
        icu_limit="Actuals",
        ncb_summary="10%",
        network_hospitals_info="5000+",
        renewal_conditions="Lifelong",
        source_reference="internal",
        last_verified_date="2026-01-01",
    )
    db_session.add(hprod)
    await db_session.flush()
    hpol = HealthInsurancePolicy(
        id=uuid4(),
        customer_id=cust_id,
        product_id=hprod.id,
        policy_reference="HLTH-POL-001",
        product_type="individual",
        insurer_name="AutoInsure Health",
        plan_name="Health Plus",
        pincode="600001",
        sum_insured_paise=50_000_000,
        base_premium_paise=1_000_000,
        gst_paise=180_000,
        total_premium_paise=1_180_000,
        policy_status="active",
    )
    db_session.add(hpol)
    await db_session.flush()
    hclaim = HealthInsuranceClaim(
        id=uuid4(),
        customer_id=cust_id,
        policy_id=hpol.id,
        claim_reference="CLM-HLT-2001",
        insured_member_name="Customer Health",
        claim_type="cashless",
        hospital_name="Apollo",
        hospital_location="Chennai",
        admission_date="2026-12-01",
        treatment_category="cardiac",
        claimed_amount_paise=1_500_000,
        claim_status="documents_pending",
    )
    db_session.add(hclaim)

    # 3. Life claim
    lprod = LifeInsuranceProduct(
        id=uuid4(),
        code="L-PROD-1",
        name="Term Shield",
        insurer_name="AutoInsure Life",
        product_category="term_life",
        min_sum_assured_paise=100_000_000,
        max_sum_assured_paise=500_000_000,
        death_benefit_summary="100% Sum Assured",
        maturity_benefit_summary="None",
        medical_underwriting_summary="Standard",
        source_reference="internal",
        last_verified_date="2026-01-01",
    )
    db_session.add(lprod)
    await db_session.flush()
    lapp = LifeInsuranceApplication(
        id=uuid4(),
        customer_id=cust_id,
        product_id=lprod.id,
        application_reference="LIFE-APP-001",
        applicant_name="Life Assured",
        applicant_age=35,
        occupation="Engineer",
        annual_income_paise=120_000_000,
        sum_assured_paise=100_000_000,
        policy_term_years=20,
        consent_accepted=True,
        application_status="policy_issued",
    )
    db_session.add(lapp)
    await db_session.flush()
    lpol = LifeInsurancePolicy(
        id=uuid4(),
        customer_id=cust_id,
        product_id=lprod.id,
        application_id=lapp.id,
        policy_reference="LIFE-POL-001",
        insurer_name="AutoInsure Life",
        plan_name="Term Shield",
        life_assured_name="Life Assured",
        sum_assured_paise=100_000_000,
        policy_term_years=20,
        annual_premium_paise=1_500_000,
        gst_paise=270_000,
        total_premium_paise=1_770_000,
        policy_status="active",
    )
    db_session.add(lpol)
    await db_session.flush()
    lclaim = LifeInsuranceClaim(
        id=uuid4(),
        customer_id=cust_id,
        policy_id=lpol.id,
        claim_reference="CLM-LIF-3001",
        life_assured_name="Life Assured",
        date_of_death="2026-11-20",
        claimant_name="Nominee One",
        claimant_relationship="spouse",
        claim_status="under_review",
    )
    db_session.add(lclaim)
    await db_session.commit()

    # Check overview
    ov_res = await client.get("/api/v1/admin/reports/overview", headers=admin_headers)
    assert ov_res.status_code == 200
    ov = ov_res.json()
    assert ov["total_claims"] == 4  # 2 motor + 1 health + 1 life (draft excluded, no double count)
    assert ov["approved_claims"] == 1
    assert ov["new_claims"] == 1
    assert ov["awaiting_documents_claims"] == 1
    assert ov["in_progress_claims"] == 1
    assert ov["unassigned_claims"] == 3  # motor_claim_2 + health + life
    assert ov["total_claimed_amount_paise"] == 5_000_000  # 2.5M + 1.0M + 1.5M
    assert ov["total_approved_amount_paise"] == 2_200_000
    assert ov["total_settled_amount_paise"] == 2_100_000

    # Check All Claims report reconciles & filters work
    all_res = await client.get("/api/v1/admin/reports/claims", headers=admin_headers)
    assert all_res.status_code == 200
    assert all_res.json()["total"] == 4

    health_res = await client.get(
        "/api/v1/admin/reports/claims?insurance_type=health", headers=admin_headers
    )
    assert health_res.status_code == 200
    assert health_res.json()["total"] == 1
    assert health_res.json()["items"][0]["claim_reference"] == "CLM-HLT-2001"

    unassigned_res = await client.get(
        "/api/v1/admin/reports/claims?assignment_status=unassigned", headers=admin_headers
    )
    assert unassigned_res.status_code == 200
    assert unassigned_res.json()["total"] == 3

    pending_res = await client.get("/api/v1/admin/reports/pending", headers=admin_headers)
    assert pending_res.status_code == 200
    assert pending_res.json()["total"] == 3  # excludes approved motor_claim_1

    dec_res = await client.get("/api/v1/admin/reports/decisions", headers=admin_headers)
    assert dec_res.status_code == 200
    assert dec_res.json()["approved_count"] == 1
    assert dec_res.json()["total_approved_amount_paise"] == 2_200_000

    stl_res = await client.get("/api/v1/admin/reports/settlements", headers=admin_headers)
    assert stl_res.status_code == 200
    assert stl_res.json()["paid_count"] == 1
    assert stl_res.json()["total_paid_amount_paise"] == 2_100_000

    # Check CSV export formula-injection sanitization & audit log
    csv_res = await client.get("/api/v1/admin/reports/claims/export", headers=admin_headers)
    assert csv_res.status_code == 200
    assert "text/csv" in csv_res.headers["content-type"]
    assert "'=CMD|'/C calc'!A0" in csv_res.text

    audit_row = (
        await db_session.execute(
            select(StaffAuditLog).where(StaffAuditLog.action == "admin.reports.claims_exported")
        )
    ).scalar_one_or_none()
    assert audit_row is not None
    assert audit_row.details_json["row_count"] == 4
