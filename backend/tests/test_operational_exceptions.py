"""Comprehensive tests for Admin Operational Exceptions Management & Escalation."""

from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.dashboard.models import Claim, Policy, Vehicle
from app.modules.identity.models import UserRole
from app.modules.staff.models import StaffAuditLog, StaffNotification, StaffProfile
from tests.conftest import mint_test_jwt


async def _make_user(
    client: AsyncClient,
    db_session: AsyncSession,
    *,
    role: str,
    email: str,
    full_name: str,
    active: bool = True,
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
                insurance_scope="all",
                employment_status="active" if active else "suspended",
                account_status="active" if active else "suspended",
                mfa_required=False,
                claims_authority_limit_paise=10_000_000,
            )
        )
        await db_session.commit()
    return uid, headers


async def test_operational_exceptions_end_to_end_lifecycle_and_rbac(
    client: AsyncClient,
    db_session: AsyncSession,
) -> None:
    cust_id, cust_headers = await _make_user(
        client, db_session, role="customer", email="exc-cust@example.com", full_name="Cust"
    )
    officer_id, officer_headers = await _make_user(
        client,
        db_session,
        role="claims_officer",
        email="exc-officer@autoinsure.in",
        full_name="Officer Active",
    )
    inactive_id, _ = await _make_user(
        client,
        db_session,
        role="claims_officer",
        email="exc-inactive@autoinsure.in",
        full_name="Officer Inactive",
        active=False,
    )
    sup_id, sup_headers = await _make_user(
        client,
        db_session,
        role="operations_supervisor",
        email="exc-sup@autoinsure.in",
        full_name="Ops Supervisor",
    )
    _, admin_headers = await _make_user(
        client,
        db_session,
        role="admin",
        email="exc-admin@autoinsure.in",
        full_name="Admin User",
    )

    # Customer is blocked from all exception endpoints
    assert (await client.get("/api/v1/admin/exceptions/overview", headers=cust_headers)).status_code == 403
    assert (await client.get("/api/v1/staff/exceptions/my", headers=cust_headers)).status_code == 403

    # Seed 1 unassigned old claim (> 60m) and 1 paused documents_pending claim (> 240m)
    now = datetime.now(UTC)
    veh = Vehicle(
        id=uuid4(),
        customer_id=cust_id,
        registration_number="TN09EXC01",
        vehicle_category="private_car",
        make="Tata",
        model="Nexon",
        manufacturing_year=2023,
        fuel_type="petrol",
    )
    pol = Policy(
        id=uuid4(),
        customer_id=cust_id,
        vehicle_id=veh.id,
        policy_number="POL-EXC-01",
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
    )
    stalled_unassigned = Claim(
        id=uuid4(),
        claim_number="CLM-EXC-001",
        customer_id=cust_id,
        policy_id=pol.id,
        vehicle_id=veh.id,
        claim_type="accident_damage",
        internal_status="submitted",
        customer_status="submitted",
        accident_at=now - timedelta(hours=5),
        submitted_at=now - timedelta(hours=3),
        updated_at=now - timedelta(hours=3),
    )
    paused_claim = Claim(
        id=uuid4(),
        claim_number="CLM-EXC-PAUSED",
        customer_id=cust_id,
        policy_id=pol.id,
        vehicle_id=veh.id,
        claim_type="accident_damage",
        internal_status="documents_pending",
        customer_status="awaiting_documents",
        accident_at=now - timedelta(days=2),
        submitted_at=now - timedelta(days=1),
        updated_at=now - timedelta(hours=10),
    )
    db_session.add_all([veh, pol, stalled_unassigned, paused_claim])
    await db_session.commit()

    # 1. Run detection engine (idempotent!)
    det_1 = await client.post("/api/v1/admin/exceptions/detect", headers=admin_headers)
    assert det_1.status_code == 200
    assert det_1.json()["detected_created"] >= 1

    det_2 = await client.post("/api/v1/admin/exceptions/detect", headers=admin_headers)
    assert det_2.status_code == 200
    assert det_2.json()["detected_created"] == 0

    # Paused customer-info claim must NOT trigger WORKFLOW_STALLED
    list_res = await client.get("/api/v1/admin/exceptions", headers=admin_headers)
    assert list_res.status_code == 200
    items = list_res.json()["items"]
    assert not any(
        i["claim_reference"] == "CLM-EXC-PAUSED" and i["exception_code"] == "WORKFLOW_STALLED"
        for i in items
    )

    exc = next(
        i for i in items if i["claim_reference"] == "CLM-EXC-001" and i["exception_code"] == "UNASSIGNED_CLAIM"
    )
    exc_id = exc["id"]

    # 2. Ineligible / inactive assignee rejected (400); eligible assignee succeeds
    bad_assign = await client.post(
        f"/api/v1/admin/exceptions/{exc_id}/assign",
        headers=admin_headers,
        json={"staff_user_id": str(inactive_id), "reason": "Test inactive"},
    )
    assert bad_assign.status_code == 400

    good_assign = await client.post(
        f"/api/v1/admin/exceptions/{exc_id}/assign",
        headers=admin_headers,
        json={
            "staff_user_id": str(officer_id),
            "reason": "Assigning to active claims officer",
            "expected_version": exc["version"],
        },
    )
    assert good_assign.status_code == 200
    assert good_assign.json()["exception"]["exception_status"] == "ASSIGNED"

    # Concurrent stale version rejected (409)
    stale_assign = await client.post(
        f"/api/v1/admin/exceptions/{exc_id}/reassign",
        headers=admin_headers,
        json={
            "staff_user_id": str(sup_id),
            "reason": "Stale version test",
            "expected_version": exc["version"],
        },
    )
    assert stale_assign.status_code == 409

    # 3. Assigned staff sees it in /staff/exceptions/my, acknowledges, and escalates
    my_res = await client.get("/api/v1/staff/exceptions/my", headers=officer_headers)
    assert my_res.status_code == 200
    assert any(i["id"] == exc_id for i in my_res.json()["items"])

    ack_res = await client.post(f"/api/v1/staff/exceptions/{exc_id}/acknowledge", headers=officer_headers)
    assert ack_res.status_code == 200
    assert ack_res.json()["exception"]["exception_status"] == "ACKNOWLEDGED"

    # Cannot route claim assignment exception to super_admin
    bad_esc = await client.post(
        f"/api/v1/staff/exceptions/{exc_id}/escalate",
        headers=officer_headers,
        json={"escalation_level": 3, "target_role": "super_admin", "reason": "Invalid escalation"},
    )
    assert bad_esc.status_code == 400

    esc_res = await client.post(
        f"/api/v1/staff/exceptions/{exc_id}/escalate",
        headers=officer_headers,
        json={
            "target_staff_id": str(sup_id),
            "target_role": "operations_supervisor",
            "escalation_level": 2,
            "reason": "Requires supervisor workload balancing",
        },
    )
    assert esc_res.status_code == 200
    assert esc_res.json()["exception"]["exception_status"] == "ESCALATED"

    # 4. Supervisor resolves, Admin closes, CLOSED cannot be silently resolved again, Reopen preserves history
    res_out = await client.post(
        f"/api/v1/admin/exceptions/{exc_id}/resolve",
        headers=sup_headers,
        json={"resolution_summary": "Assigned claim to backup officer and verified queue."},
    )
    assert res_out.status_code == 200
    assert res_out.json()["exception"]["exception_status"] == "RESOLVED"

    close_out = await client.post(f"/api/v1/admin/exceptions/{exc_id}/close", headers=admin_headers)
    assert close_out.status_code == 200
    assert close_out.json()["exception"]["exception_status"] == "CLOSED"

    bad_closed_edit = await client.post(
        f"/api/v1/admin/exceptions/{exc_id}/resolve",
        headers=admin_headers,
        json={"resolution_summary": "Silent modification attempt"},
    )
    assert bad_closed_edit.status_code == 409

    reopen_out = await client.post(
        f"/api/v1/admin/exceptions/{exc_id}/reopen",
        headers=admin_headers,
        json={"reason": "Follow-up audit required"},
    )
    assert reopen_out.status_code == 200
    assert reopen_out.json()["exception"]["exception_status"] == "REOPENED"
    assert len(reopen_out.json()["events"]) >= 6

    # Underlying Motor claim status must remain untouched!
    refreshed_claim = (
        await db_session.execute(select(Claim).where(Claim.id == stalled_unassigned.id))
    ).scalar_one()
    assert refreshed_claim.internal_status == "submitted"

    # Notification & Audit log created
    notifs = (
        await db_session.execute(select(StaffNotification).where(StaffNotification.staff_id == officer_id))
    ).scalars().all()
    assert len(notifs) >= 1

    # Rule update increments version and records audit log
    rules_res = await client.get("/api/v1/admin/exceptions/rules", headers=admin_headers)
    assert rules_res.status_code == 200
    first_rule = rules_res.json()[0]
    upd_rule = await client.patch(
        f"/api/v1/admin/exceptions/rules/{first_rule['id']}",
        headers=admin_headers,
        json={"threshold_minutes": 90},
    )
    assert upd_rule.status_code == 200
    assert upd_rule.json()["rule_version"] == first_rule["rule_version"] + 1
    audit_row = (
        await db_session.execute(
            select(StaffAuditLog).where(StaffAuditLog.action == "admin.exception_rule.updated")
        )
    ).scalar_one_or_none()
    assert audit_row is not None
