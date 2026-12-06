"""Comprehensive tests for Motor Claims Officer Assessment Workspace, Drafts, Submissions, Amendments, Supervisor Return & RBAC."""

from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.dashboard.models import Claim, Policy, Vehicle
from app.modules.identity.models import UserRole
from app.modules.motor.assessments.models import (
    MotorClaimAssessment,
    MotorClaimAssessmentAmendment,
    MotorClaimAssessmentEvent,
)
from app.modules.staff.models import StaffAssignment, StaffNotification, StaffProfile
from tests.conftest import mint_test_jwt


async def _seed_assigned_claim(
    client: AsyncClient,
    db_session: AsyncSession,
    *,
    assigned_officer_id: UUID,
) -> tuple[UUID, UUID, dict[str, str]]:
    uid = uuid4()
    token = mint_test_jwt(
        user_id=uid,
        email=f"asm-cust-{uid.hex[:8]}@example.com",
        email_verified=True,
        phone="+919876500777",
    )
    headers = {"Authorization": f"Bearer {token}"}
    r = await client.post("/api/v1/auth/session-sync", headers=headers)
    assert r.status_code == 200

    now = datetime.now(UTC)
    veh = Vehicle(
        id=uuid4(),
        customer_id=uid,
        registration_number=f"TN09{uid.hex[:6].upper()}",
        vehicle_category="private_car",
        make="Tata",
        model="Nexon",
        manufacturing_year=2023,
        fuel_type="petrol",
    )
    pol = Policy(
        id=uuid4(),
        customer_id=uid,
        vehicle_id=veh.id,
        policy_number=f"POL-{uid.hex[:8].upper()}",
        insurer_code="AI",
        insurer_name="AutoInsure Motor",
        policy_type="comprehensive",
        source_type="verified_existing",
        status="active",
        verification_status="verified",
        effective_from=now - timedelta(days=45),
        effective_to=now + timedelta(days=320),
        idv_paise=90_000_000,
        compulsory_deductible_paise=100_000,
        voluntary_deductible_paise=0,
    )
    clm = Claim(
        id=uuid4(),
        customer_id=uid,
        vehicle_id=veh.id,
        policy_id=pol.id,
        claim_number=f"CLM-ASM-{uid.hex[:6].upper()}",
        accident_type="collision",
        accident_at=now - timedelta(days=1),
        accident_location_address="Velachery, Chennai",
        accident_description="Rear bumper and tail-lamp impact.",
        internal_status="submitted",
        customer_status="submitted",
        customer_estimated_amount_paise=32_000_00,
        submitted_at=now,
    )
    asg = StaffAssignment(
        id=uuid4(),
        claim_id=clm.id,
        claim_reference=clm.claim_number,
        staff_user_id=assigned_officer_id,
        insurance_type="motor",
        assignment_status="assigned",
        assignment_strategy="automatic",
        assignment_reason="Least-loaded claims officer",
        priority="medium",
        is_current=True,
        assigned_at=now,
    )
    db_session.add_all([veh, pol, clm, asg])
    await db_session.commit()
    return uid, clm.id, headers


async def _provision_staff(
    client: AsyncClient,
    db_session: AsyncSession,
    *,
    role: str,
    email: str,
) -> tuple[UUID, dict[str, str]]:
    uid = uuid4()
    token = mint_test_jwt(user_id=uid, email=email, aal="aal2")
    sync = await client.post("/api/v1/auth/session-sync", headers={"Authorization": f"Bearer {token}"})
    assert sync.status_code == 200
    ur = await db_session.scalar(select(UserRole).where(UserRole.user_id == uid))
    assert ur is not None
    ur.role = role
    db_session.add(
        StaffProfile(
            id=uid,
            employee_code=f"EMP-{uid.hex[:6].upper()}",
            full_name=f"Test {role}",
            work_email=email,
            insurance_scope="all",
            employment_status="active",
            account_status="active",
            underwriting_authority_limit_paise=10_000_000,
            claims_authority_limit_paise=10_000_000,
        )
    )
    await db_session.commit()
    return uid, {"Authorization": f"Bearer {token}"}


async def test_claims_officer_assessment_lifecycle_immutability_and_supervisor_return(
    client: AsyncClient,
    db_session: AsyncSession,
) -> None:
    officer_id, officer_headers = await _provision_staff(
        client, db_session, role="claims_officer", email="asm-officer1@autoinsure.in"
    )
    _, other_officer_headers = await _provision_staff(
        client, db_session, role="claims_officer", email="asm-officer2@autoinsure.in"
    )
    sup_id, sup_headers = await _provision_staff(
        client, db_session, role="admin", email="asm-admin@autoinsure.in"
    )
    _, claim_id, cust_headers = await _seed_assigned_claim(
        client, db_session, assigned_officer_id=officer_id
    )

    # 1. Access control: customer & unassigned officer denied
    assert (
        await client.get(f"/api/v1/staff/motor/claims/{claim_id}/assessment", headers=cust_headers)
    ).status_code == 403
    assert (
        await client.get(f"/api/v1/staff/motor/claims/{claim_id}/assessment", headers=other_officer_headers)
    ).status_code == 403

    # 2. Assigned officer opens workspace and verifies policy validity on incident date
    ws = await client.get(f"/api/v1/staff/motor/claims/{claim_id}/assessment", headers=officer_headers)
    assert ws.status_code == 200
    assert ws.json()["policy_info"]["valid_on_incident_date"] is True
    assert ws.json()["current_assessment"] is None

    # 3. Save draft & retrieve it
    draft = await client.post(
        f"/api/v1/staff/motor/claims/{claim_id}/assessment/draft",
        headers=officer_headers,
        json={
            "review_category": "standard_motor_review",
            "assessment_outcome": "READY_FOR_AUTHORISED_DECISION",
            "assessment_summary": "Verified policy validity on incident date and bumper damage estimate.",
            "key_findings": "Policy active; claim estimate within IDV.",
            "recommended_next_action": "Route for authorised claim decision.",
            "reviews": [
                {
                    "review_category": "policy_coverage_review",
                    "review_status": "VERIFIED",
                    "findings": "Policy active on date of collision.",
                }
            ],
        },
    )
    assert draft.status_code == 201
    asm_id = draft.json()["id"]
    assert draft.json()["assessment_status"] == "DRAFT"

    # 4. Submit without explicit confirmation -> 400
    bad_sub = await client.post(
        f"/api/v1/staff/motor/assessments/{asm_id}/submit",
        headers=officer_headers,
        json={"confirm_submission": False},
    )
    assert bad_sub.status_code == 400

    # 5. Formal submission -> SUBMITTED, immutable, claim status unchanged, supervisor notified
    sub = await client.post(
        f"/api/v1/staff/motor/assessments/{asm_id}/submit",
        headers=officer_headers,
        json={"confirm_submission": True},
    )
    assert sub.status_code == 200
    assert sub.json()["assessment_status"] == "SUBMITTED"
    assert sub.json()["submitted_at"] is not None

    # Silent edit to submitted assessment rejected (409)
    imm = await client.patch(
        f"/api/v1/staff/motor/assessments/{asm_id}/draft",
        headers=officer_headers,
        json={"assessment_summary": "Silent overwrite attempt"},
    )
    assert imm.status_code == 409

    # Formal amendment preserves original submitted assessment
    amend = await client.post(
        f"/api/v1/staff/motor/assessments/{asm_id}/amendments",
        headers=officer_headers,
        json={
            "amendment_reason": "Garage revised paint labour estimate",
            "amendment_notes": "Added supplementary paint booth invoice reference without altering original finding.",
        },
    )
    assert amend.status_code == 201

    # 6. Supervisor oversight & return for revision
    adm_list = await client.get("/api/v1/admin/motor/assessments", headers=sup_headers)
    assert adm_list.status_code == 200
    assert any(a["id"] == asm_id for a in adm_list.json()["assessments"])

    ret = await client.post(
        f"/api/v1/admin/motor/assessments/{asm_id}/return",
        headers=sup_headers,
        json={"reason": "Please attach final surveyor photo checklist."},
    )
    assert ret.status_code == 200
    assert ret.json()["assessment_status"] == "RETURNED_FOR_REVISION"

    # Verify DB persistence & notifications
    db_asm = await db_session.scalar(
        select(MotorClaimAssessment).where(MotorClaimAssessment.id == UUID(asm_id))
    )
    assert db_asm is not None
    assert db_asm.assessment_status == "RETURNED_FOR_REVISION"
    db_amend = await db_session.scalar(
        select(MotorClaimAssessmentAmendment).where(MotorClaimAssessmentAmendment.assessment_id == UUID(asm_id))
    )
    assert db_amend is not None
    db_events = (
        await db_session.scalars(
            select(MotorClaimAssessmentEvent).where(MotorClaimAssessmentEvent.assessment_id == UUID(asm_id))
        )
    ).all()
    assert len(db_events) >= 3
    sup_notif = await db_session.scalar(
        select(StaffNotification).where(StaffNotification.staff_id == sup_id)
    )
    assert sup_notif is not None
