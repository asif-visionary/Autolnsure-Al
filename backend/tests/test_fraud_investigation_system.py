"""Comprehensive tests for Fraud Analyst Investigation Creation, Assignment, Immutable Notes, Status & Security."""

from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.dashboard.models import Claim, Policy, Vehicle
from app.modules.fraud.models import (
    FraudInvestigationEvent,
    FraudInvestigationNote,
    FraudInvestigationOutcome,
    MotorFraudInvestigation,
)
from app.modules.identity.models import UserRole
from app.modules.staff.models import StaffProfile
from tests.conftest import mint_test_jwt


async def _seed_high_risk_claim(
    client: AsyncClient,
    db_session: AsyncSession,
) -> tuple[UUID, UUID, dict[str, str]]:
    uid = uuid4()
    token = mint_test_jwt(
        user_id=uid,
        email=f"fraud-cust-{uid.hex[:8]}@example.com",
        email_verified=True,
        phone="+919876500888",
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
        make="Hyundai",
        model="Creta",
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
        effective_from=now - timedelta(days=2),  # Within 14 days of inception -> triggers fraud indicator
        effective_to=now + timedelta(days=360),
        idv_paise=80_000_000,
        compulsory_deductible_paise=100_000,
        voluntary_deductible_paise=0,
    )
    clm = Claim(
        id=uuid4(),
        customer_id=uid,
        vehicle_id=veh.id,
        policy_id=pol.id,
        claim_number=f"CLM-FRD-{uid.hex[:6].upper()}",
        accident_type="collision",
        accident_at=now - timedelta(hours=12),
        accident_location_address="Guindy, Chennai",
        accident_description="Major front impact shortly after inception.",
        internal_status="submitted",
        customer_status="submitted",
        customer_estimated_amount_paise=72_000_000,  # 90% of IDV -> HIGH/CRITICAL risk
        fraud_review_flagged=True,
        submitted_at=now,
    )
    db_session.add_all([veh, pol, clm])
    await db_session.commit()
    return uid, clm.id, headers


async def _provision_staff(
    client: AsyncClient,
    db_session: AsyncSession,
    *,
    role: str,
    email: str,
    employment_status: str = "active",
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
            employment_status=employment_status,
            account_status="active" if employment_status == "active" else "suspended",
            underwriting_authority_limit_paise=10_000_000,
            claims_authority_limit_paise=10_000_000,
        )
    )
    await db_session.commit()
    return uid, {"Authorization": f"Bearer {token}"}


async def test_fraud_investigation_lifecycle_notes_persistence_and_security(
    client: AsyncClient,
    db_session: AsyncSession,
) -> None:
    _, claim_id, cust_headers = await _seed_high_risk_claim(client, db_session)
    analyst_id, analyst_headers = await _provision_staff(
        client, db_session, role="fraud_investigator", email="analyst1@autoinsure.in"
    )
    _, other_analyst_headers = await _provision_staff(
        client, db_session, role="fraud_investigator", email="analyst2@autoinsure.in"
    )
    _, inactive_headers = await _provision_staff(
        client, db_session, role="fraud_investigator", email="inactive-fa@autoinsure.in", employment_status="terminated"
    )
    _, officer_headers = await _provision_staff(
        client, db_session, role="claims_officer", email="officer-frd@autoinsure.in"
    )
    _, admin_headers = await _provision_staff(
        client, db_session, role="admin", email="admin-frd@autoinsure.in"
    )

    # 1. Trigger ML assessment -> automatically creates Fraud Investigation & assigns active Fraud Analyst
    ml_res = await client.post(
        f"/api/v1/motor/claims/{claim_id}/ml-process?execute_now=true",
        headers=officer_headers,
        json={"force_reprocess": False},
    )
    assert ml_res.status_code == 202

    # Verify investigation exists in DB and is assigned to an active analyst (never inactive)
    inv_row = await db_session.scalar(
        select(MotorFraudInvestigation).where(MotorFraudInvestigation.claim_id == claim_id)
    )
    assert inv_row is not None
    assert inv_row.assigned_analyst_id is not None
    inv_id = str(inv_row.id)
    active_headers = analyst_headers if inv_row.assigned_analyst_id == analyst_id else other_analyst_headers
    non_owner_headers = other_analyst_headers if inv_row.assigned_analyst_id == analyst_id else analyst_headers

    # 2. Security: Customer, inactive analyst, ordinary claims officer, and non-assigned analyst cannot access
    assert (await client.get(f"/api/v1/staff/fraud/investigations/{inv_id}", headers=cust_headers)).status_code == 403
    assert (await client.get(f"/api/v1/staff/fraud/investigations/{inv_id}", headers=inactive_headers)).status_code == 403
    assert (await client.get(f"/api/v1/staff/fraud/investigations/{inv_id}", headers=officer_headers)).status_code == 403
    assert (await client.get(f"/api/v1/staff/fraud/investigations/{inv_id}", headers=non_owner_headers)).status_code == 403

    # 3. Assigned analyst opens investigation dashboard & detail
    dash = await client.get("/api/v1/staff/fraud/investigations", headers=active_headers)
    assert dash.status_code == 200
    assert any(i["id"] == inv_id for i in dash.json()["investigations"])

    det = await client.get(f"/api/v1/staff/fraud/investigations/{inv_id}", headers=active_headers)
    assert det.status_code == 200
    assert det.json()["advisory_label"] == "AI-generated fraud indicators — Investigation required."
    assert det.json()["ml_fraud_assessment"]["risk_category"] in ("HIGH", "CRITICAL")

    # 4. AI Draft Assistance works cleanly (non-binding)
    asst = await client.get(f"/api/v1/staff/fraud/investigations/{inv_id}/assistant-draft", headers=active_headers)
    assert asst.status_code == 200
    assert "human review required" in asst.json()["advisory_label"].lower()

    # 5. Save draft, edit draft, then submit immutable note
    draft = await client.post(
        f"/api/v1/staff/fraud/investigations/{inv_id}/drafts",
        headers=active_headers,
        json={
            "note_category": "Initial Review",
            "investigation_summary": "Initial draft review of high claim-to-IDV ratio.",
            "observations": "Checking inception timestamp vs accident.",
        },
    )
    assert draft.status_code == 201
    draft_id = draft.json()["id"]
    assert draft.json()["note_status"] == "draft"

    sub_note = await client.put(
        f"/api/v1/staff/fraud/drafts/{draft_id}",
        headers=active_headers,
        json={
            "investigation_summary": "Verified policy inception 2 days prior to reported collision.",
            "observations": "Requires workshop invoice verification.",
            "submit": True,
        },
    )
    assert sub_note.status_code == 200
    assert sub_note.json()["note_status"] == "submitted"

    # Attempting to edit a submitted note must fail (409 immutable)
    immutable_err = await client.put(
        f"/api/v1/staff/fraud/drafts/{draft_id}",
        headers=active_headers,
        json={"investigation_summary": "Attempted silent overwrite", "submit": True},
    )
    assert immutable_err.status_code == 409

    # Create an addendum referencing original submitted note
    addendum = await client.post(
        f"/api/v1/staff/fraud/investigations/{inv_id}/notes",
        headers=active_headers,
        json={
            "note_category": "Investigation Update",
            "investigation_summary": "Addendum: Garage confirmed OEM parts quote.",
            "note_status": "addendum",
            "parent_note_id": draft_id,
        },
    )
    assert addendum.status_code == 201
    assert addendum.json()["parent_note_id"] == draft_id

    # Retrieve persisted notes across "refresh" (fresh GET)
    notes_list = await client.get(f"/api/v1/staff/fraud/investigations/{inv_id}/notes", headers=active_headers)
    assert notes_list.status_code == 200
    assert len(notes_list.json()) == 2

    # 6. Status transitions & completion
    st_upd = await client.post(
        f"/api/v1/staff/fraud/investigations/{inv_id}/status",
        headers=active_headers,
        json={"new_status": "UNDER_INVESTIGATION", "reason": "Analyst started review"},
    )
    assert st_upd.status_code == 200
    assert st_upd.json()["investigation_status"] == "UNDER_INVESTIGATION"

    # Invalid transition (UNDER_INVESTIGATION -> CLOSED directly without supervisor) must fail
    bad_tr = await client.post(
        f"/api/v1/staff/fraud/investigations/{inv_id}/status",
        headers=active_headers,
        json={"new_status": "CLOSED", "reason": "Invalid jump"},
    )
    assert bad_tr.status_code == 400

    # Complete investigation with documented outcome
    comp = await client.post(
        f"/api/v1/staff/fraud/investigations/{inv_id}/complete",
        headers=active_headers,
        json={
            "outcome_type": "REFERRED_FOR_AUTHORISED_REVIEW",
            "outcome_summary": "Completed evidence review; referred for authorised claims review.",
            "final_note_id": draft_id,
        },
    )
    assert comp.status_code == 200
    assert comp.json()["outcome_type"] == "REFERRED_FOR_AUTHORISED_REVIEW"

    # 7. Admin oversight & DB persistence verification
    adm = await client.get("/api/v1/admin/fraud/investigations", headers=admin_headers)
    assert adm.status_code == 200
    assert any(i["id"] == inv_id for i in adm.json()["investigations"])

    db_notes = (
        await db_session.scalars(
            select(FraudInvestigationNote).where(FraudInvestigationNote.investigation_id == inv_row.id)
        )
    ).all()
    db_events = (
        await db_session.scalars(
            select(FraudInvestigationEvent).where(FraudInvestigationEvent.investigation_id == inv_row.id)
        )
    ).all()
    db_outcome = await db_session.scalar(
        select(FraudInvestigationOutcome).where(FraudInvestigationOutcome.investigation_id == inv_row.id)
    )
    assert len(db_notes) == 2
    assert len(db_events) >= 4
    assert db_outcome is not None
