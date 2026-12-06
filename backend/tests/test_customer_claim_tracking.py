"""Comprehensive tests for Customer Claim Tracking, Verified Status Timeline, Isolation & Workflow Synchronization."""

from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.claims.models import ClaimEvent, ClaimSettlement
from app.modules.dashboard.models import Claim, Policy, Vehicle
from app.modules.identity.models import UserRole
from app.modules.motor.assessments.models import MotorClaimAssessment
from app.modules.staff.models import StaffProfile
from tests.conftest import mint_test_jwt


async def _seed_customer_claim(
    client: AsyncClient,
    db_session: AsyncSession,
    *,
    email: str,
    internal_status: str = "fraud_review_pending",
) -> tuple[UUID, UUID, dict[str, str]]:
    uid = uuid4()
    token = mint_test_jwt(
        user_id=uid,
        email=email,
        email_verified=True,
        phone=f"+9198765{uid.int % 100000:05d}",
    )
    headers = {"Authorization": f"Bearer {token}"}
    assert (await client.post("/api/v1/auth/session-sync", headers=headers)).status_code == 200

    now = datetime.now(UTC)
    veh = Vehicle(
        id=uuid4(),
        customer_id=uid,
        registration_number=f"TN09{uid.hex[:6].upper()}",
        vehicle_category="private_car",
        make="Hyundai",
        model="i20",
        manufacturing_year=2022,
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
        idv_paise=70_000_000,
        compulsory_deductible_paise=100_000,
        voluntary_deductible_paise=0,
    )
    clm = Claim(
        id=uuid4(),
        customer_id=uid,
        vehicle_id=veh.id,
        policy_id=pol.id,
        claim_number=f"CLM-TRK-{uid.hex[:6].upper()}",
        accident_type="collision",
        accident_at=now - timedelta(days=1),
        accident_location_address="Anna Nagar, Chennai",
        accident_description="Left door dent.",
        internal_status=internal_status,
        customer_status="under_review",
        customer_estimated_amount_paise=2_800_000,
        fraud_review_flagged=True,
        submitted_at=now - timedelta(hours=2),
    )
    db_session.add_all([veh, pol, clm])
    await db_session.flush()

    # Add one customer-visible event and one internal-only event
    db_session.add_all(
        [
            ClaimEvent(
                claim_id=clm.id,
                customer_id=uid,
                event_type="claim_submitted",
                previous_status=None,
                new_status="submitted",
                actor_type="customer",
                is_customer_visible=True,
                description="Claim submitted successfully.",
                source="platform",
                dedup_key=f"sub:{clm.id}",
                created_at=now - timedelta(hours=2),
            ),
            ClaimEvent(
                claim_id=clm.id,
                customer_id=uid,
                event_type="internal_fraud_note",
                previous_status="submitted",
                new_status="fraud_review_pending",
                actor_type="staff",
                is_customer_visible=False,
                description="CONFIDENTIAL: High anomaly score 0.88",
                source="internal_fraud",
                dedup_key=f"int:{clm.id}",
                created_at=now - timedelta(hours=1),
            ),
        ]
    )
    await db_session.commit()
    return uid, clm.id, headers


async def _provision_reviewer(
    client: AsyncClient,
    db_session: AsyncSession,
) -> tuple[UUID, dict[str, str]]:
    uid = uuid4()
    token = mint_test_jwt(user_id=uid, email="trk-reviewer@autoinsure.in", aal="aal2")
    assert (await client.post("/api/v1/auth/session-sync", headers={"Authorization": f"Bearer {token}"})).status_code == 200
    ur = await db_session.scalar(select(UserRole).where(UserRole.user_id == uid))
    assert ur is not None
    ur.role = "claims_officer"
    db_session.add(
        StaffProfile(
            id=uid,
            employee_code=f"EMP-{uid.hex[:6].upper()}",
            full_name="Tracking Reviewer",
            work_email="trk-reviewer@autoinsure.in",
            insurance_scope="all",
            employment_status="active",
            account_status="active",
            underwriting_authority_limit_paise=0,
            claims_authority_limit_paise=10_000_000,
        )
    )
    await db_session.commit()
    return uid, {"Authorization": f"Bearer {token}"}


async def test_customer_claim_tracking_isolation_filtering_and_decision_sync(
    client: AsyncClient,
    db_session: AsyncSession,
) -> None:
    _, claim_id, cust_headers = await _seed_customer_claim(
        client, db_session, email="trk-cust1@example.com", internal_status="fraud_review_pending"
    )
    _, _, other_headers = await _seed_customer_claim(
        client, db_session, email="trk-cust2@example.com"
    )
    rev_id, rev_headers = await _provision_reviewer(client, db_session)

    # 1. Unauthenticated & cross-customer isolation
    assert (await client.get(f"/api/v1/customer/claims/{claim_id}/tracking")).status_code in (401, 403)
    assert (await client.get(f"/api/v1/customer/claims/{claim_id}/tracking", headers=other_headers)).status_code == 404
    assert (await client.get(f"/api/v1/customer/claims/{claim_id}/tracking/history", headers=other_headers)).status_code == 404

    # 2. Internal-only fraud event & flags are NEVER exposed
    trk = await client.get(f"/api/v1/customer/claims/{claim_id}/tracking", headers=cust_headers)
    assert trk.status_code == 200
    body = trk.json()
    assert body["customer_visible_status"] == "submitted"
    assert body["verified_decision"] is None
    assert len(body["timeline"]) == 1
    assert "CONFIDENTIAL" not in str(body)
    assert "fraud" not in str(body).lower()

    # 3. Safety guard: even if internal_status were "approved" without a verified decision, never project approved
    clm = await db_session.scalar(select(Claim).where(Claim.id == claim_id))
    assert clm is not None
    clm.internal_status = "approved"
    await db_session.commit()

    trk_guard = await client.get(f"/api/v1/customer/claims/{claim_id}/tracking", headers=cust_headers)
    assert trk_guard.status_code == 200
    assert trk_guard.json()["customer_visible_status"] != "approved"
    assert trk_guard.json()["verified_decision"] is None

    # 4. Authorised reviewer records and submits an APPROVE decision -> customer tracking updates cleanly
    asm = MotorClaimAssessment(
        id=uuid4(),
        assessment_reference=f"MTR-ASM-{uuid4().hex[:8].upper()}",
        claim_id=claim_id,
        author_user_id=rev_id,
        assessment_version=1,
        review_category="standard_motor_review",
        assessment_status="SUBMITTED",
        assessment_outcome="READY_FOR_AUTHORISED_DECISION",
        assessment_summary="Verified estimate and policy coverage.",
        key_findings="All documents verified.",
        submitted_at=datetime.now(UTC),
    )
    db_session.add(asm)
    await db_session.commit()

    draft = await client.post(
        f"/api/v1/staff/motor/claims/{claim_id}/decisions/draft",
        headers=rev_headers,
        json={
            "assessment_id": str(asm.id),
            "decision_type": "APPROVE",
            "decision_summary": "Approved repair cost of ₹25,000.",
            "decision_justification": "Consistent with estimate and active comprehensive policy.",
            "customer_facing_explanation": "Your claim has been approved for ₹25,000.",
            "approved_amount_paise": 2_500_000,
        },
    )
    assert draft.status_code == 201
    sub = await client.post(
        f"/api/v1/staff/motor/decisions/{draft.json()['id']}/submit",
        headers=rev_headers,
        json={"confirm_decision": True},
    )
    assert sub.status_code == 200

    trk_after = await client.get(f"/api/v1/customer/claims/{claim_id}/tracking", headers=cust_headers)
    assert trk_after.status_code == 200
    after_body = trk_after.json()
    assert after_body["customer_visible_status"] == "approved"
    assert after_body["status_label"] == "Claim Approved"
    assert after_body["verified_decision"]["approved_amount_paise"] == 2_500_000
    assert len(after_body["timeline"]) == 3
    assert after_body["timeline"][-1]["customer_visible_status"] == "approved"

    # 5. Settlement recorded -> settlement_summary appears separately and status updates to settled
    db_session.add(
        ClaimSettlement(
            claim_id=claim_id,
            customer_id=clm.customer_id,
            settlement_reference=f"SET-{uuid4().hex[:8].upper()}",
            gross_amount_paise=2_500_000,
            deductible_paise=100_000,
            other_deductions_paise=0,
            net_payable_paise=2_400_000,
            currency="INR",
            settlement_status="settled",
            paid_at=datetime.now(UTC),
        )
    )
    await db_session.commit()

    trk_settled = await client.get(f"/api/v1/customer/claims/{claim_id}/tracking", headers=cust_headers)
    assert trk_settled.status_code == 200
    assert trk_settled.json()["customer_visible_status"] == "settled"
    assert trk_settled.json()["settlement_summary"]["settled_amount_paise"] == 2_400_000
