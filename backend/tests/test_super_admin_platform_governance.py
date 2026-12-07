"""Comprehensive tests for Super Admin Platform Management, Security, Health, Maintenance & Audit."""

from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.identity.models import UserRole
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
                employee_code=f"SA-{uid.hex[:6].upper()}",
                full_name=full_name,
                work_email=email,
                insurance_scope="all",
                employment_status="active",
                account_status="active",
                mfa_required=True,
                claims_authority_limit_paise=0,
            )
        )
        await db_session.commit()
    return uid, headers


async def test_super_admin_platform_governance_and_security(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    sa_id, sa_headers = await _make_user(
        client,
        db_session,
        role="super_admin",
        email="superadmin@autoinsure.in",
        full_name="Root Super Admin",
    )
    admin_id, admin_headers = await _make_user(
        client,
        db_session,
        role="admin",
        email="admin-gov@autoinsure.in",
        full_name="Ops Admin",
    )
    _, staff_headers = await _make_user(
        client,
        db_session,
        role="claims_officer",
        email="staff-gov@autoinsure.in",
        full_name="Claims Staff",
    )
    _, cust_headers = await _make_user(
        client,
        db_session,
        role="customer",
        email="cust-gov@example.com",
        full_name="Customer",
    )

    # 1. Privilege boundaries: customer, staff, AND ordinary admin get 403 on Super Admin routes
    for hdrs in (cust_headers, staff_headers, admin_headers):
        assert (await client.get("/api/v1/super-admin/platform/overview", headers=hdrs)).status_code == 403
        assert (await client.get("/api/v1/super-admin/administrators", headers=hdrs)).status_code == 403
        assert (await client.get("/api/v1/super-admin/security/overview", headers=hdrs)).status_code == 403
        assert (await client.get("/api/v1/super-admin/maintenance", headers=hdrs)).status_code == 403
        assert (await client.get("/api/v1/super-admin/backups", headers=hdrs)).status_code == 403
        assert (await client.get("/api/v1/super-admin/audit", headers=hdrs)).status_code == 403

    # 2. Platform overview returns genuine DB health, redacted integrations, and job counts
    ov_res = await client.get("/api/v1/super-admin/platform/overview", headers=sa_headers)
    assert ov_res.status_code == 200
    ov = ov_res.json()
    assert ov["database_status"] == "CONNECTED"
    assert ov["platform_status"] == "HEALTHY"
    assert ov["active_admins_count"] == 1
    assert ov["active_super_admins_count"] == 1
    assert "service_role" not in ov_res.text.lower() or "service-role" in ov_res.text.lower()

    # 3. Last active Super Admin lockout safeguard
    self_susp = await client.patch(
        f"/api/v1/super-admin/administrators/{sa_id}/status",
        headers=sa_headers,
        json={"account_status": "suspended", "reason": "Self suspension test"},
    )
    assert self_susp.status_code == 400

    # Ordinary admin can be suspended & re-activated
    adm_susp = await client.patch(
        f"/api/v1/super-admin/administrators/{admin_id}/status",
        headers=sa_headers,
        json={"account_status": "suspended", "reason": "Routine rotation"},
    )
    assert adm_susp.status_code == 200
    assert adm_susp.json()["account_status"] == "suspended"

    # 4. Security incident lifecycle (cannot resolve without resolution_summary)
    inc_res = await client.post(
        "/api/v1/super-admin/security/incidents",
        headers=sa_headers,
        json={
            "category": "repeated_auth_failure",
            "severity": "HIGH",
            "affected_service": "auth",
            "title": "Brute force spike detected",
        },
    )
    assert inc_res.status_code == 201
    inc_id = inc_res.json()["id"]

    # Overview now DEGRADED because of open incident
    ov_deg = (await client.get("/api/v1/super-admin/platform/overview", headers=sa_headers)).json()
    assert ov_deg["platform_status"] == "DEGRADED"
    assert ov_deg["open_security_incidents_count"] == 1

    bad_res = await client.patch(
        f"/api/v1/super-admin/security/incidents/{inc_id}",
        headers=sa_headers,
        json={"status": "RESOLVED"},
    )
    assert bad_res.status_code == 400

    ok_res = await client.patch(
        f"/api/v1/super-admin/security/incidents/{inc_id}",
        headers=sa_headers,
        json={
            "status": "RESOLVED",
            "resolution_summary": "IP range throttled and affected tokens revoked.",
        },
    )
    assert ok_res.status_code == 200
    assert ok_res.json()["status"] == "RESOLVED"

    # 5. Maintenance mode lifecycle
    now = datetime.now(UTC)
    mnt_res = await client.post(
        "/api/v1/super-admin/maintenance",
        headers=sa_headers,
        json={
            "title": "Index Rebuild",
            "affected_services": ["database"],
            "scheduled_start": now.isoformat(),
            "scheduled_end": (now + timedelta(hours=1)).isoformat(),
            "enable_maintenance_mode": True,
        },
    )
    assert mnt_res.status_code == 201
    mnt_id = mnt_res.json()["id"]

    ov_mnt = (await client.get("/api/v1/super-admin/platform/overview", headers=sa_headers)).json()
    assert ov_mnt["platform_status"] == "MAINTENANCE"

    done_mnt = await client.patch(
        f"/api/v1/super-admin/maintenance/{mnt_id}",
        headers=sa_headers,
        json={"status": "COMPLETED", "maintenance_mode_enabled": False},
    )
    assert done_mnt.status_code == 200
    ov_rec = (await client.get("/api/v1/super-admin/platform/overview", headers=sa_headers)).json()
    assert ov_rec["platform_status"] == "HEALTHY"

    # 6. Backup oversight & Global Audit History
    bkp = await client.get("/api/v1/super-admin/backups", headers=sa_headers)
    assert bkp.status_code == 200
    assert bkp.json()["last_backup_at"] is None

    aud = await client.get("/api/v1/super-admin/audit", headers=sa_headers)
    assert aud.status_code == 200
    actions = {item["action"] for item in aud.json()}
    assert "super_admin.administrator_status_updated" in actions
    assert "super_admin.security_incident.created" in actions
    assert "super_admin.maintenance.created" in actions
