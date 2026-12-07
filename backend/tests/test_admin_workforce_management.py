"""Comprehensive tests for Admin Staff, Department, Role, Availability & Workload Management."""

from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.dashboard.models import Claim, Policy, Vehicle
from app.modules.identity.models import UserRole
from app.modules.staff.models import (
    Department,
    StaffAssignment,
    StaffAuditLog,
    StaffNotification,
    StaffProfile,
)
from tests.conftest import mint_test_jwt


async def _make_account(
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
        phone=f"+9194444{uid.int % 100000:05d}",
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
                insurance_scope="all",
                employment_status="active",
                account_status="active",
                mfa_required=False,
                claims_authority_limit_paise=10_000_000,
            )
        )
        await db_session.commit()
    return uid, headers


async def test_staff_department_role_workload_and_privilege_boundaries(
    client: AsyncClient,
    db_session: AsyncSession,
) -> None:
    cust_id, cust_headers = await _make_account(
        client, db_session, role="customer", email="wf-cust@example.com", full_name="Cust"
    )
    staff_id, staff_headers = await _make_account(
        client, db_session, role="claims_officer", email="wf-officer@autoinsure.in", full_name="Officer One"
    )
    admin_id, admin_headers = await _make_account(
        client, db_session, role="admin", email="wf-admin@autoinsure.in", full_name="Admin One"
    )

    # Customer and ordinary staff blocked from Admin workforce APIs
    assert (await client.get("/api/v1/admin/staff", headers=cust_headers)).status_code == 403
    assert (await client.get("/api/v1/admin/staff", headers=staff_headers)).status_code == 403
    assert (await client.get("/api/v1/admin/workload/overview", headers=staff_headers)).status_code == 403

    # Create department and add staff member
    dept = Department(id=uuid4(), code="MOTOR-CLM", name="Motor Claims", description="Motor", is_active=True)
    db_session.add(dept)
    await db_session.commit()

    add_mem = await client.post(
        f"/api/v1/admin/departments/{dept.id}/members",
        headers=admin_headers,
        json={"staff_user_id": str(staff_id), "reason": "Initial placement"},
    )
    assert add_mem.status_code == 200
    assert add_mem.json()["staff_count"] == 1

    # Seed an active claim assignment to verify workload & department deactivation guard
    now = datetime.now(UTC)
    veh = Vehicle(
        id=uuid4(),
        customer_id=cust_id,
        registration_number="TN09WF001",
        vehicle_category="private_car",
        make="Honda",
        model="City",
        manufacturing_year=2023,
        fuel_type="petrol",
    )
    pol = Policy(
        id=uuid4(),
        customer_id=cust_id,
        vehicle_id=veh.id,
        policy_number="POL-WF-001",
        insurer_code="AI",
        insurer_name="AutoInsure Motor",
        policy_type="comprehensive",
        source_type="verified_existing",
        status="active",
        verification_status="verified",
        effective_from=now - timedelta(days=10),
        effective_to=now + timedelta(days=355),
        idv_paise=80_000_000,
        compulsory_deductible_paise=100_000,
    )
    clm = Claim(
        id=uuid4(),
        claim_number="CLM-WF-001",
        customer_id=cust_id,
        policy_id=pol.id,
        vehicle_id=veh.id,
        claim_type="accident_damage",
        internal_status="under_review",
        customer_status="under_review",
        accident_at=now - timedelta(hours=2),
        submitted_at=now - timedelta(hours=1),
    )
    db_session.add_all([veh, pol, clm])
    await db_session.flush()
    db_session.add(
        StaffAssignment(
            id=uuid4(),
            claim_id=clm.id,
            claim_reference="CLM-WF-001",
            insurance_type="motor",
            staff_user_id=staff_id,
            assignment_status="in_progress",
            is_current=True,
        )
    )
    await db_session.commit()

    # Cannot deactivate department with active assignments (409)
    deact_res = await client.patch(
        f"/api/v1/admin/departments/{dept.id}",
        headers=admin_headers,
        json={"is_active": False},
    )
    assert deact_res.status_code == 409

    # Availability & Capacity updates
    assert (
        await client.patch(
            f"/api/v1/admin/staff/{staff_id}/availability",
            headers=admin_headers,
            json={"availability_status": "available", "is_available": True, "reason": "On shift"},
        )
    ).status_code == 200
    cap_res = await client.patch(
        f"/api/v1/admin/staff/{staff_id}/capacity",
        headers=admin_headers,
        json={"maximum_active_assignments": 5, "reason": "Standard capacity"},
    )
    assert cap_res.status_code == 200
    assert cap_res.json()["staff"]["active_claims"] == 1
    assert cap_res.json()["staff"]["workload_percentage"] == 20.0

    # Privilege escalation guards
    assert (
        await client.patch(
            f"/api/v1/admin/staff/{admin_id}/role",
            headers=admin_headers,
            json={"new_role": "super_admin", "reason": "Self-promotion attempt"},
        )
    ).status_code == 403
    assert (
        await client.patch(
            f"/api/v1/admin/staff/{staff_id}/role",
            headers=admin_headers,
            json={"new_role": "super_admin", "reason": "Escalate staff"},
        )
    ).status_code == 403

    # Valid role change revokes obsolete permissions (`claims.decide` removed for operations_supervisor)
    role_upd = await client.patch(
        f"/api/v1/admin/staff/{staff_id}/role",
        headers=admin_headers,
        json={"new_role": "operations_supervisor", "reason": "Promoted to supervisor"},
    )
    assert role_upd.status_code == 200
    assert role_upd.json()["staff"]["role"] == "operations_supervisor"
    assert "claims.decide" not in role_upd.json()["permissions"]
    assert (await client.get("/api/v1/staff/motor/decisions", headers=staff_headers)).status_code == 403

    # Workload overview reconciles
    wl_res = await client.get("/api/v1/admin/workload/overview", headers=admin_headers)
    assert wl_res.status_code == 200
    assert wl_res.json()["assigned_claims"] == 1
    assert wl_res.json()["total_staff"] >= 2

    # Audit & notification records created
    audits = (
        await db_session.execute(
            select(StaffAuditLog).where(StaffAuditLog.resource_id == str(staff_id))
        )
    ).scalars().all()
    assert len(audits) >= 3
    notifs = (
        await db_session.execute(select(StaffNotification).where(StaffNotification.staff_id == staff_id))
    ).scalars().all()
    assert len(notifs) >= 2
