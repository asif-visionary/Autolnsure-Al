"""Comprehensive tests for Authorised Motor Claim Decisions, Authority Limits, Maker-Checker, Insurer Referrals & Audit History."""

from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.dashboard.models import Claim, Policy, Vehicle
from app.modules.identity.models import UserRole
from app.modules.motor.assessments.models import MotorClaimAssessment
from app.modules.motor.decisions.models import (
    InsurerDecisionRecord,
    MotorClaimDecisionApproval,
    MotorClaimDecisionEvent,
    MotorClaimDecisionRecord,
)
from app.modules.staff.models import StaffProfile
from tests.conftest import mint_test_jwt


async def _seed_submitted_assessment(
    client: AsyncClient,
    db_session: AsyncSession,
    *,
    officer_id: UUID,
) -> tuple[UUID, UUID, UUID, dict[str, str]]:
    uid = uuid4()
    token = mint_test_jwt(
        user_id=uid,
        email=f"dec-cust-{uid.hex[:8]}@example.com",
        email_verified=True,
        phone="+919876500666",
    )
    headers = {"Authorization": f"Bearer {token}"}
    assert (await client.post("/api/v1/auth/session-sync", headers=headers)).status_code == 200

    now = datetime.now(UTC)
    veh = Vehicle(
        id=uuid4(),
        customer_id=uid,
        registration_number=f"TN09{uid.hex[:6].upper()}",
        vehicle_category="private_car",
        make="Honda",
        model="City",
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
        effective_from=now - timedelta(days=30),
        effective_to=now + timedelta(days=330),
        idv_paise=100_000_000,
        compulsory_deductible_paise=100_000,
        voluntary_deductible_paise=0,
    )
    clm = Claim(
        id=uuid4(),
        customer_id=uid,
        vehicle_id=veh.id,
        policy_id=pol.id,
        claim_number=f"CLM-DEC-{uid.hex[:6].upper()}",
        accident_type="collision",
        accident_at=now - timedelta(days=1),
        accident_location_address="Adyar, Chennai",
        accident_description="Front fender and suspension damage.",
        internal_status="under_review",
        customer_status="under_review",
        customer_estimated_amount_paise=7_500_000,
        submitted_at=now,
    )
    asm = MotorClaimAssessment(
        id=uuid4(),
        assessment_reference=f"MTR-ASM-{uid.hex[:8].upper()}",
        claim_id=clm.id,
        author_user_id=officer_id,
        assessment_version=1,
        review_category="standard_motor_review",
        assessment_status="SUBMITTED",
        assessment_outcome="READY_FOR_AUTHORISED_DECISION",
        assessment_summary="Verified policy, RC, and repair estimate.",
        key_findings="Damage consistent with collision; IDV sufficient.",
        submitted_at=now,
    )
    db_session.add_all([veh, pol, clm, asm])
    await db_session.commit()
    return uid, clm.id, asm.id, headers


async def _provision_staff(
    client: AsyncClient,
    db_session: AsyncSession,
    *,
    role: str,
    email: str,
    claims_limit_paise: int,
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
            underwriting_authority_limit_paise=0,
            claims_authority_limit_paise=claims_limit_paise,
        )
    )
    await db_session.commit()
    return uid, {"Authorization": f"Bearer {token}"}


async def test_authorised_decision_limits_maker_checker_insurer_referral_and_audit(
    client: AsyncClient,
    db_session: AsyncSession,
) -> None:
    officer_id, officer_headers = await _provision_staff(
        client, db_session, role="claims_officer", email="dec-officer@autoinsure.in", claims_limit_paise=8_000_000
    )
    _, second_reviewer_headers = await _provision_staff(
        client, db_session, role="claims_officer", email="dec-officer2@autoinsure.in", claims_limit_paise=10_000_000
    )
    _, zero_auth_headers = await _provision_staff(
        client, db_session, role="document_verifier", email="dec-doc@autoinsure.in", claims_limit_paise=0
    )
    _, admin_headers = await _provision_staff(
        client, db_session, role="admin", email="dec-admin@autoinsure.in", claims_limit_paise=0
    )
    _, claim_id, asm_id, cust_headers = await _seed_submitted_assessment(
        client, db_session, officer_id=officer_id
    )

    # 1. Security: Customer & staff without claims.decide denied
    assert (await client.get("/api/v1/staff/motor/decisions", headers=cust_headers)).status_code == 403
    assert (await client.get("/api/v1/staff/motor/decisions", headers=zero_auth_headers)).status_code == 403

    # 2. Decision queue lists submitted assessment
    q = await client.get("/api/v1/staff/motor/decisions", headers=officer_headers)
    assert q.status_code == 200
    assert any(i["assessment_id"] == str(asm_id) for i in q.json()["items"])

    # 3. Exceeding authority limit -> 403 AUTHORITY_LIMIT_EXCEEDED
    over_draft = await client.post(
        f"/api/v1/staff/motor/claims/{claim_id}/decisions/draft",
        headers=officer_headers,
        json={
            "assessment_id": str(asm_id),
            "decision_type": "APPROVE",
            "decision_summary": "Attempted approval above delegated limit.",
            "decision_justification": "Repair estimate exceeds ₹80,000 limit.",
            "approved_amount_paise": 9_500_000,
        },
    )
    assert over_draft.status_code == 201
    over_id = over_draft.json()["id"]
    over_sub = await client.post(
        f"/api/v1/staff/motor/decisions/{over_id}/submit",
        headers=officer_headers,
        json={"confirm_decision": True},
    )
    assert over_sub.status_code == 403
    assert over_sub.json()["error"]["code"] == "AUTHORITY_LIMIT_EXCEEDED"

    # 4. Within ₹80k limit but > ₹50k maker-checker threshold -> PENDING_APPROVAL
    upd = await client.patch(
        f"/api/v1/staff/motor/decisions/{over_id}/draft",
        headers=officer_headers,
        json={
            "decision_type": "APPROVE",
            "decision_summary": "Approved ₹70,000 within delegated limit subject to second approval.",
            "decision_justification": "Verified garage invoice and policy coverage.",
            "approved_amount_paise": 7_000_000,
        },
    )
    assert upd.status_code == 200

    sub = await client.post(
        f"/api/v1/staff/motor/decisions/{over_id}/submit",
        headers=officer_headers,
        json={"confirm_decision": True},
    )
    assert sub.status_code == 200
    assert sub.json()["decision_status"] == "PENDING_APPROVAL"

    # Maker-checker separation: original reviewer cannot approve own decision (403)
    self_app = await client.post(
        f"/api/v1/staff/motor/decisions/{over_id}/approve",
        headers=officer_headers,
        json={"approval_reason": "Self-approval attempt"},
    )
    assert self_app.status_code == 403
    assert self_app.json()["error"]["code"] == "SEPARATION_OF_DUTIES_VIOLATION"

    # Second authorised reviewer approves -> APPROVED_BY_REVIEWER
    sec_app = await client.post(
        f"/api/v1/staff/motor/decisions/{over_id}/approve",
        headers=second_reviewer_headers,
        json={"approval_reason": "Verified assessment and invoice; second approval granted."},
    )
    assert sec_app.status_code == 200
    assert sec_app.json()["decision_status"] == "APPROVED_BY_REVIEWER"

    # Submitted decision is immutable (409)
    imm = await client.patch(
        f"/api/v1/staff/motor/decisions/{over_id}/draft",
        headers=officer_headers,
        json={"decision_summary": "Attempt overwrite"},
    )
    assert imm.status_code == 409

    # 5. Refer to Insurer creates distinct InsurerDecisionRecord & audit event
    ref = await client.post(
        f"/api/v1/staff/motor/decisions/{over_id}/refer-to-insurer",
        headers=second_reviewer_headers,
        json={"reason": "Forwarding to underwriter insurer for final sign-off."},
    )
    assert ref.status_code == 200
    assert ref.json()["decision_status"] == "REFERRED_TO_INSURER"

    ins_ep = await client.get(f"/api/v1/admin/motor/claims/{claim_id}/insurer-decision", headers=admin_headers)
    assert ins_ep.status_code == 200
    assert len(ins_ep.json()) == 1
    assert ins_ep.json()[0]["insurer_decision_status"] == "REFERRED_PENDING_RESPONSE"

    # 6. Verify PostgreSQL persistence & append-only audit events
    db_dec = await db_session.scalar(
        select(MotorClaimDecisionRecord).where(MotorClaimDecisionRecord.id == UUID(over_id))
    )
    assert db_dec is not None
    db_events = (
        await db_session.scalars(
            select(MotorClaimDecisionEvent).where(MotorClaimDecisionEvent.decision_id == UUID(over_id))
        )
    ).all()
    assert len(db_events) >= 4
    db_app = await db_session.scalar(
        select(MotorClaimDecisionApproval).where(MotorClaimDecisionApproval.decision_id == UUID(over_id))
    )
    assert db_app is not None
    db_ins = await db_session.scalar(
        select(InsurerDecisionRecord).where(InsurerDecisionRecord.internal_decision_id == UUID(over_id))
    )
    assert db_ins is not None
