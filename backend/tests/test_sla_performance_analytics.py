"""Comprehensive tests for Admin SLA Monitoring & Operational Performance Analytics."""

from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.admin.exceptions_models import OperationalException
from app.modules.claims.models import ClaimSettlement
from app.modules.dashboard.models import Claim, Policy, Vehicle
from app.modules.health.models import (
    HealthInsuranceClaim,
    HealthInsurancePolicy,
    HealthInsuranceProduct,
)
from app.modules.identity.models import UserRole
from app.modules.motor.assessments.models import MotorClaimAssessment
from app.modules.motor.decisions.models import MotorClaimDecisionRecord
from app.modules.staff.models import Department, StaffAssignment, StaffProfile
from tests.conftest import mint_test_jwt


async def _make_user(
    client: AsyncClient,
    db_session: AsyncSession,
    *,
    role: str,
    email: str,
    full_name: str,
    department_id: UUID | None = None,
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
                employee_code=f"EMP-{uid.hex[:6].upper()}",
                full_name=full_name,
                work_email=email,
                department_id=department_id,
                insurance_scope="all",
                employment_status="active",
                account_status="active",
                mfa_required=False,
                claims_authority_limit_paise=10_000_000,
            )
        )
        await db_session.commit()
    return uid, headers


async def test_sla_policy_versioning_clocks_and_analytics(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    dept = Department(name="Motor Claims Ops", code=f"MCO-{uuid4().hex[:4].upper()}")
    db_session.add(dept)
    await db_session.flush()

    _, admin_headers = await _make_user(
        client,
        db_session,
        role="admin",
        email="sla-admin@autoinsure.in",
        full_name="SLA Admin",
        department_id=dept.id,
    )
    officer_id, staff_headers = await _make_user(
        client,
        db_session,
        role="claims_officer",
        email="sla-officer@autoinsure.in",
        full_name="SLA Officer",
        department_id=dept.id,
    )
    cust_id, cust_headers = await _make_user(
        client,
        db_session,
        role="customer",
        email="sla-cust@example.com",
        full_name="SLA Customer",
    )

    # RBAC check: customer and non-admin staff cannot access SLA performance endpoints
    assert (await client.get("/api/v1/admin/performance/overview", headers=cust_headers)).status_code == 403
    assert (await client.get("/api/v1/admin/performance/overview", headers=staff_headers)).status_code == 403

    # Initial empty state: compliance_pct must be None (not 100%)
    empty_overview = await client.get("/api/v1/admin/performance/overview", headers=admin_headers)
    assert empty_overview.status_code == 200
    assert empty_overview.json()["sla_compliance_pct"] is None

    # Create Motor Policy/Vehicle & 3 Motor Claims + 1 Health Claim
    now = datetime.now(UTC)
    vehicle = Vehicle(
        id=uuid4(),
        customer_id=cust_id,
        registration_number=f"KA01SLA{uuid4().hex[:3].upper()}",
        vehicle_category="private_car",
        make="Tata",
        model="Nexon",
        manufacturing_year=2024,
        fuel_type="petrol",
    )
    db_session.add(vehicle)
    await db_session.flush()

    policy = Policy(
        id=uuid4(),
        customer_id=cust_id,
        vehicle_id=vehicle.id,
        policy_number=f"POL-SLA-{uuid4().hex[:6].upper()}",
        insurer_code="AI",
        insurer_name="AutoInsure Motor",
        policy_type="comprehensive",
        source_type="verified_existing",
        status="active",
        verification_status="verified",
        effective_from=now - timedelta(days=30),
        effective_to=now + timedelta(days=335),
        idv_paise=800_000_00,
        compulsory_deductible_paise=100_000,
    )
    db_session.add(policy)
    await db_session.flush()

    # Claim 1: Completed end-to-end (submitted 5h ago, assigned +15m, ack +30m, assess +2h, decision +3h, settled +4h)
    c1 = Claim(
        id=uuid4(),
        customer_id=cust_id,
        policy_id=policy.id,
        vehicle_id=vehicle.id,
        claim_number=f"CLM-SLA-{uuid4().hex[:5].upper()}",
        claim_type="accident_damage",
        accident_at=now - timedelta(hours=6),
        internal_status="settled",
        customer_status="settled",
        submitted_at=now - timedelta(hours=5),
        updated_at=now - timedelta(hours=1),
    )
    # Claim 2: Pending and breached (submitted 10h ago, assigned 9h ago, still open)
    c2 = Claim(
        id=uuid4(),
        customer_id=cust_id,
        policy_id=policy.id,
        vehicle_id=vehicle.id,
        claim_number=f"CLM-SLA-{uuid4().hex[:5].upper()}",
        claim_type="accident_damage",
        accident_at=now - timedelta(hours=11),
        internal_status="under_review",
        customer_status="in_review",
        submitted_at=now - timedelta(hours=10),
        updated_at=now - timedelta(hours=9),
    )
    # Claim 3: Pending and breached (submitted 8h ago)
    c3 = Claim(
        id=uuid4(),
        customer_id=cust_id,
        policy_id=policy.id,
        vehicle_id=vehicle.id,
        claim_number=f"CLM-SLA-{uuid4().hex[:5].upper()}",
        claim_type="accident_damage",
        accident_at=now - timedelta(hours=9),
        internal_status="under_review",
        customer_status="in_review",
        submitted_at=now - timedelta(hours=8),
        updated_at=now - timedelta(hours=7),
    )
    db_session.add_all([c1, c2, c3])
    await db_session.flush()

    assess_id = uuid4()
    h_prod = HealthInsuranceProduct(
        id=uuid4(),
        code=f"HPROD-{uuid4().hex[:5].upper()}",
        name="Health Plus",
        insurer_name="AutoInsure Health",
        product_type="family_floater",
        min_sum_insured_paise=50_000_000,
        max_sum_insured_paise=200_000_000,
        room_rent_limit="Single Private AC Room",
        icu_limit="Actuals",
        ncb_summary="10% per claim-free year",
        network_hospitals_info="10000+ cashless hospitals",
        renewal_conditions="Lifelong renewal",
        source_reference="IRDAI-REF-01",
        last_verified_date="2026-12-01",
    )
    db_session.add(h_prod)
    await db_session.flush()
    h_pol = HealthInsurancePolicy(
        id=uuid4(),
        customer_id=cust_id,
        product_id=h_prod.id,
        policy_reference=f"HPOL-{uuid4().hex[:5].upper()}",
        product_type="family_floater",
        insurer_name="AutoInsure Health",
        plan_name="Health Plus Family",
        pincode="560001",
        policy_status="active",
        sum_insured_paise=50_000_000,
        base_premium_paise=1_000_000,
        gst_paise=180_000,
        total_premium_paise=1_180_000,
    )
    db_session.add(h_pol)
    await db_session.flush()

    db_session.add_all(
        [
            StaffAssignment(
                claim_id=c1.id,
                claim_reference=c1.claim_number,
                insurance_type="motor",
                staff_user_id=officer_id,
                assignment_status="completed",
                is_current=True,
                assigned_at=now - timedelta(minutes=285),
                accepted_at=now - timedelta(minutes=270),
                completed_at=now - timedelta(hours=1),
            ),
            StaffAssignment(
                claim_id=c2.id,
                claim_reference=c2.claim_number,
                insurance_type="motor",
                staff_user_id=officer_id,
                assignment_status="in_progress",
                is_current=True,
                assigned_at=now - timedelta(hours=9),
            ),
            StaffAssignment(
                claim_id=c3.id,
                claim_reference=c3.claim_number,
                insurance_type="motor",
                staff_user_id=officer_id,
                assignment_status="in_progress",
                is_current=True,
                assigned_at=now - timedelta(hours=7),
            ),
            MotorClaimAssessment(
                id=assess_id,
                assessment_reference=f"ASS-{uuid4().hex[:6].upper()}",
                claim_id=c1.id,
                author_user_id=officer_id,
                assessment_status="SUBMITTED",
                assessment_outcome="READY_FOR_AUTHORISED_DECISION",
                submitted_at=now - timedelta(hours=3),
            ),
            MotorClaimDecisionRecord(
                decision_reference=f"DEC-{uuid4().hex[:6].upper()}",
                claim_id=c1.id,
                assessment_id=assess_id,
                reviewer_user_id=officer_id,
                reviewer_role="authorised_reviewer",
                decision_type="APPROVE",
                decision_status="APPROVED_BY_REVIEWER",
                submitted_at=now - timedelta(hours=2),
            ),
            ClaimSettlement(
                claim_id=c1.id,
                customer_id=cust_id,
                settlement_reference=f"SET-{uuid4().hex[:6].upper()}",
                gross_amount_paise=5_000_000,
                net_payable_paise=4_800_000,
                settlement_status="settled",
                created_at=now - timedelta(hours=2),
                paid_at=now - timedelta(hours=1),
            ),
            HealthInsuranceClaim(
                customer_id=cust_id,
                policy_id=h_pol.id,
                claim_reference=f"HLT-SLA-{uuid4().hex[:5].upper()}",
                insured_member_name="SLA Customer",
                claim_type="cashless",
                hospital_name="Apollo Hospital",
                hospital_location="Bengaluru",
                admission_date=(now - timedelta(days=2)).strftime("%Y-%m-%d"),
                treatment_category="surgical",
                claim_status="approved",
                claimed_amount_paise=2_000_000,
                created_at=now - timedelta(hours=6),
                updated_at=now - timedelta(hours=2),
            ),
        ]
    )
    await db_session.commit()

    # 1. Create SLA policy (overall motor 360m = 6h)
    pol_res = await client.post(
        "/api/v1/admin/sla-policies",
        headers=admin_headers,
        json={
            "policy_code": "MOTOR-OVERALL-6H",
            "name": "Motor Overall 6h SLA",
            "sla_category": "overall_claim_processing",
            "insurance_type": "motor",
            "workflow_stage": "overall_claim_processing",
            "target_minutes": 360,
            "warning_threshold_minutes": 240,
            "clock_type": "calendar",
            "start_event": "claim_submitted",
            "stop_event": "claim_settled",
            "pause_conditions": ["documents_pending"],
        },
    )
    assert pol_res.status_code == 201
    policy_id = pol_res.json()["id"]
    assert pol_res.json()["policy_version"] == 1

    # 2. Evaluate SLA clocks (c1=4h compliant, c2=10h breached, c3=8h breached; Health excluded from motor policy!)
    eval_res = await client.post("/api/v1/admin/performance/evaluate", headers=admin_headers)
    assert eval_res.status_code == 200
    eval_data = eval_res.json()
    assert eval_data["measurements_created"] == 3
    assert eval_data["breaches_detected"] == 2
    assert eval_data["exceptions_created"] == 2

    # Idempotency: running evaluate again must not duplicate measurements or exceptions
    eval_res_2 = await client.post("/api/v1/admin/performance/evaluate", headers=admin_headers)
    assert eval_res_2.status_code == 200
    assert eval_res_2.json()["measurements_created"] == 0
    assert eval_res_2.json()["exceptions_created"] == 0

    ex_rows = (await db_session.execute(select(OperationalException))).scalars().all()
    assert len(ex_rows) == 2

    # 3. Verify explicit SLA compliance denominator (1 compliant / 3 evaluated = 33.33%; Health excluded as no_policy)
    overview = (await client.get("/api/v1/admin/performance/overview", headers=admin_headers)).json()
    assert overview["total_claims"] == 4
    assert overview["completed_claims"] == 2  # c1 + health claim
    assert overview["pending_claims"] == 2  # c2 + c3
    assert overview["sla_evaluated_count"] == 3
    assert overview["sla_compliant_count"] == 1
    assert overview["sla_breached_count"] == 2
    assert overview["sla_no_policy_count"] == 1
    assert round(overview["sla_compliance_pct"], 1) == 33.3

    # 4. Policy versioning: updating policy to 120m increments version to 2 without rewriting v1 snapshots
    upd_res = await client.patch(
        f"/api/v1/admin/sla-policies/{policy_id}",
        headers=admin_headers,
        json={"target_minutes": 120, "warning_threshold_minutes": 90, "reason": "Tighten SLA"},
    )
    assert upd_res.status_code == 200
    assert upd_res.json()["policy_version"] == 2

    summary = (await client.get("/api/v1/admin/performance/sla-summary", headers=admin_headers)).json()
    assert all(m["policy_version"] == 1 and m["target_minutes_snapshot"] == 360 for m in summary["measurements"])

    # 5. Clock Pause / Resume / Stop / Reopen lifecycle on c2
    open_m = next(m for m in summary["measurements"] if m["claim_id"] == str(c2.id))
    mid = open_m["id"]
    p_res = await client.post(
        f"/api/v1/admin/performance/sla/{mid}/pause",
        headers=admin_headers,
        json={"reason": "Waiting for customer RC copy"},
    )
    assert p_res.status_code == 200
    assert p_res.json()["measurement"]["clock_status"] == "PAUSED"

    r_res = await client.post(
        f"/api/v1/admin/performance/sla/{mid}/resume",
        headers=admin_headers,
        json={"reason": "Customer uploaded RC copy"},
    )
    assert r_res.status_code == 200
    assert r_res.json()["measurement"]["clock_status"] in {"RUNNING", "BREACHED"}

    s_res = await client.post(
        f"/api/v1/admin/performance/sla/{mid}/stop",
        headers=admin_headers,
        json={"reason": "Claim closed manually"},
    )
    assert s_res.status_code == 200
    assert s_res.json()["measurement"]["clock_status"] == "COMPLETED"

    re_res = await client.post(
        f"/api/v1/admin/performance/sla/{mid}/reopen",
        headers=admin_headers,
        json={"reason": "Appeal reopened"},
    )
    assert re_res.status_code == 200
    assert re_res.json()["measurement"]["clock_status"] == "REOPENED"
    assert re_res.json()["measurement"]["attempt_number"] == 2
    assert len(re_res.json()["events"]) >= 5

    # 6. Bottleneck Detection: min_sample_size=4 skips 3-sample group; min_sample_size=3 detects it
    bnk_skip = await client.post(
        "/api/v1/admin/performance/bottlenecks/detect",
        headers=admin_headers,
        json={"min_sample_size": 4, "breach_rate_threshold_pct": 20.0},
    )
    assert bnk_skip.status_code == 200
    assert bnk_skip.json() == []

    bnk_hit = await client.post(
        "/api/v1/admin/performance/bottlenecks/detect",
        headers=admin_headers,
        json={"min_sample_size": 3, "breach_rate_threshold_pct": 20.0},
    )
    assert bnk_hit.status_code == 200
    assert len(bnk_hit.json()) == 1
    assert bnk_hit.json()[0]["workflow_stage"] == "overall_claim_processing"
    assert bnk_hit.json()[0]["status"] == "ACTIVE"

    # 7. Stage, Department, and Staff Workload analytics return genuine data
    stages = (await client.get("/api/v1/admin/performance/stages", headers=admin_headers)).json()
    init_stage = next(s for s in stages if s["stage_key"] == "initial_assignment")
    assert init_stage["stats"]["sample_count"] == 3
    assert init_stage["stats"]["median_seconds"] == 3600.0

    depts = (await client.get("/api/v1/admin/performance/departments", headers=admin_headers)).json()
    assert any(d["department_name"] == "Motor Claims Ops" for d in depts)

    staff_wl = (await client.get("/api/v1/admin/performance/staff-workload", headers=admin_headers)).json()
    assert any(s["full_name"] == "SLA Officer" and s["completed_assignments"] == 1 for s in staff_wl)
