"""End-to-end tests for Automatic Staff Claim Assignment, Eligibility, Least-Loaded, Unassigned Fallback, Notifications & Admin Reassignment."""

from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.dashboard.models import Policy, Vehicle
from app.modules.identity.models import CustomerProfile, UserRole
from app.modules.staff.models import StaffAssignment, StaffAvailability, StaffProfile
from tests.conftest import mint_test_jwt


async def _create_staff(
    client: AsyncClient,
    db: AsyncSession,
    *,
    role: str,
    email: str,
    emp_code: str,
    scope: str = "motor",
    employment_status: str = "active",
    account_status: str = "active",
    is_available: bool = True,
    max_load: int = 10,
) -> tuple[UUID, str]:
    uid = uuid4()
    token = mint_test_jwt(user_id=uid, email=email, aal="aal2")
    sync = await client.post("/api/v1/auth/session-sync", headers={"Authorization": f"Bearer {token}"})
    assert sync.status_code == 200
    ur = await db.scalar(select(UserRole).where(UserRole.user_id == uid))
    assert ur is not None
    ur.role = role
    db.add(
        StaffProfile(
            id=uid,
            employee_code=emp_code,
            full_name=f"Staff {emp_code}",
            work_email=email,
            insurance_scope=scope,
            employment_status=employment_status,
            account_status=account_status,
        )
    )
    await db.flush()
    db.add(
        StaffAvailability(
            staff_user_id=uid,
            is_available=is_available,
            maximum_active_assignments=max_load,
            availability_status="available" if is_available else "offline",
        )
    )
    await db.commit()
    return uid, token


async def _create_customer_vehicle_policy(
    client: AsyncClient, db: AsyncSession, email: str
) -> tuple[str, Vehicle, Policy]:
    uid = uuid4()
    token = mint_test_jwt(user_id=uid, email=email, email_verified=True)
    await client.post("/api/v1/auth/session-sync", headers={"Authorization": f"Bearer {token}"})
    cust = await db.scalar(select(CustomerProfile).where(CustomerProfile.id == uid))
    assert cust is not None
    cust.onboarding_completed_at = datetime.now(UTC)
    cust.phone_verified_at = datetime.now(UTC)
    cust.phone_e164 = f"+9197{str(uid.int)[:8]}"

    veh = Vehicle(
        customer_id=uid,
        registration_number=f"TN09EF{str(uid.int)[:4]}",
        vehicle_category="private_car",
        make="Tata",
        model="Nexon",
        manufacturing_year=2024,
    )
    db.add(veh)
    await db.flush()
    now = datetime.now(UTC)
    pol = Policy(
        customer_id=uid,
        vehicle_id=veh.id,
        policy_number=f"POL-{uuid4().hex[:8].upper()}",
        policy_number_masked="****5678",
        insurer_code="AUTOINS",
        insurer_name="AutoInsure General",
        policy_type="comprehensive",
        product_name="Motor Shield",
        idv_paise=900_000_00,
        total_premium_paise=1_600_000,
        status="active",
        effective_from=now - timedelta(days=10),
        effective_to=now + timedelta(days=355),
    )
    db.add(pol)
    await db.commit()
    return token, veh, pol


async def test_auto_assignment_eligibility_least_loaded_notifications_and_isolation(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    # Ineligible staff: health-only, suspended, unavailable
    await _create_staff(client, db_session, role="claims_officer", email="health@autoinsure.in", emp_code="EMP-H1", scope="health")
    await _create_staff(client, db_session, role="claims_officer", email="susp@autoinsure.in", emp_code="EMP-S1", scope="motor", account_status="suspended")
    await _create_staff(client, db_session, role="claims_officer", email="off@autoinsure.in", emp_code="EMP-O1", scope="motor", is_available=False)

    # Two eligible motor claims officers with max_load=1
    off1_id, off1_tok = await _create_staff(
        client, db_session, role="claims_officer", email="m1@autoinsure.in", emp_code="EMP-M1", scope="motor", max_load=1
    )
    off2_id, off2_tok = await _create_staff(
        client, db_session, role="claims_officer", email="m2@autoinsure.in", emp_code="EMP-M2", scope="all", max_load=1
    )
    sup_id, sup_tok = await _create_staff(
        client, db_session, role="admin", email="adm-asg@autoinsure.in", emp_code="EMP-ADM1", scope="all"
    )

    cust_tok, veh, pol = await _create_customer_vehicle_policy(client, db_session, "asg-cust@example.com")

    def _claim_body(desc: str) -> dict:
        return {
            "vehicle_id": str(veh.id),
            "policy_id": str(pol.id),
            "claim_type": "accident_damage",
            "accident_at": (datetime.now(UTC) - timedelta(hours=1)).isoformat(),
            "accident_timezone": "Asia/Kolkata",
            "accident_type": "collision",
            "accident_description": desc,
            "accident_location_address": "OMR, Chennai",
            "declaration_accepted": True,
            "declaration_version": "v1.0",
        }

    # Claim 1 -> deterministic tie-break selects EMP-M1
    r1 = await client.post(
        "/api/v1/motor/claims",
        json=_claim_body("First collision incident at OMR signal."),
        headers={"Authorization": f"Bearer {cust_tok}", "Idempotency-Key": f"asg1-{uuid4()}"},
    )
    assert r1.status_code == 201
    c1_id = r1.json()["claim"]["id"]

    # EMP-M1 sees Claim 1 in My Assigned Tasks (/staff/assignments) and notification
    r_m1_asg = await client.get("/api/v1/staff/assignments", headers={"Authorization": f"Bearer {off1_tok}"})
    assert r_m1_asg.status_code == 200
    assert len(r_m1_asg.json()) == 1
    asg1_id = r_m1_asg.json()[0]["id"]
    assert r_m1_asg.json()[0]["claim_id"] == c1_id
    assert r_m1_asg.json()[0]["assignment_status"] == "assigned"

    r_notif = await client.get("/api/v1/staff/notifications", headers={"Authorization": f"Bearer {off1_tok}"})
    assert r_notif.status_code == 200
    assert any(n["title"] == "New Motor Claim Assigned" for n in r_notif.json())

    # EMP-M2 cannot access EMP-M1's assignment (403)
    r_iso = await client.get(f"/api/v1/staff/assignments/{asg1_id}", headers={"Authorization": f"Bearer {off2_tok}"})
    assert r_iso.status_code == 403

    # EMP-M1 accepts and starts work
    assert (await client.post(f"/api/v1/staff/assignments/{asg1_id}/accept", headers={"Authorization": f"Bearer {off1_tok}"})).status_code == 200
    assert (await client.post(f"/api/v1/staff/assignments/{asg1_id}/start", headers={"Authorization": f"Bearer {off1_tok}"})).status_code == 200

    # Claim 2 -> least-loaded selects EMP-M2 (0 load vs EMP-M1's 1 load)
    r2 = await client.post(
        "/api/v1/motor/claims",
        json=_claim_body("Second separate collision incident on ECR."),
        headers={"Authorization": f"Bearer {cust_tok}", "Idempotency-Key": f"asg2-{uuid4()}"},
    )
    assert r2.status_code == 201
    r_m2_asg = await client.get("/api/v1/staff/assignments", headers={"Authorization": f"Bearer {off2_tok}"})
    assert len(r_m2_asg.json()) == 1

    # Claim 3 -> both EMP-M1 and EMP-M2 at max_load=1 -> fallback to UNASSIGNED queue
    r3 = await client.post(
        "/api/v1/motor/claims",
        json=_claim_body("Third separate collision incident on GST Road."),
        headers={"Authorization": f"Bearer {cust_tok}", "Idempotency-Key": f"asg3-{uuid4()}"},
    )
    assert r3.status_code == 201
    c3_id = r3.json()["claim"]["id"]

    r_unassigned = await client.get("/api/v1/admin/assignments/unassigned", headers={"Authorization": f"Bearer {sup_tok}"})
    assert r_unassigned.status_code == 200
    assert any(u["claim_id"] == c3_id and u["assignment_status"] == "unassigned" for u in r_unassigned.json())

    # Admin manually assigns Claim 3 to EMP-M1, then reassigns to EMP-M2
    r_man = await client.post(
        f"/api/v1/admin/assignments/manual?claim_id={c3_id}&staff_user_id={off1_id}&reason=Urgent+override",
        headers={"Authorization": f"Bearer {sup_tok}"},
    )
    assert r_man.status_code == 200
    man_asg_id = r_man.json()["id"]

    r_reasg = await client.post(
        f"/api/v1/admin/assignments/{man_asg_id}/reassign?staff_user_id={off2_id}&reason=Load+balance",
        headers={"Authorization": f"Bearer {sup_tok}"},
    )
    assert r_reasg.status_code == 200
    assert r_reasg.json()["staff_user_id"] == str(off2_id)

    # Verify historical assignment preserved (reassigned, is_current=False)
    hist = (
        await db_session.scalars(
            select(StaffAssignment).where(StaffAssignment.claim_id == UUID(c3_id))
        )
    ).all()
    assert len(hist) >= 2
    assert any(h.is_current is False and h.assignment_status == "reassigned" for h in hist)
    assert sum(1 for h in hist if h.is_current) == 1
