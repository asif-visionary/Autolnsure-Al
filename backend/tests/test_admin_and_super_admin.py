"""Comprehensive tests for Admin Portal, Super Admin Portal, RBAC Privilege Protection, Product Governance, AI Ops, and Maker-Checker."""

from uuid import UUID, uuid4

from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.identity.models import UserRole
from app.modules.staff.models import StaffProfile
from tests.conftest import mint_test_jwt


async def _provision_role_user(
    client: AsyncClient,
    db: AsyncSession,
    *,
    role: str,
    email: str,
) -> tuple[UUID, str]:
    uid = uuid4()
    token = mint_test_jwt(user_id=uid, email=email, aal="aal2")
    sync = await client.post("/api/v1/auth/session-sync", headers={"Authorization": f"Bearer {token}"})
    assert sync.status_code == 200
    ur = await db.scalar(select(UserRole).where(UserRole.user_id == uid))
    assert ur is not None
    ur.role = role
    if role != "customer":
        db.add(
            StaffProfile(
                id=uid,
                employee_code=f"ADM-{str(uid)[:6].upper()}",
                full_name=f"Test {role}",
                work_email=email,
                insurance_scope="all",
                employment_status="active",
                account_status="active",
            )
        )
    await db.commit()
    return uid, token


async def test_admin_dashboard_and_privilege_protection(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    _, cust_tok = await _provision_role_user(client, db_session, role="customer", email="cust-adm@example.com")
    _, staff_tok = await _provision_role_user(client, db_session, role="claims_officer", email="off-adm@autoinsure.in")
    _, admin_tok = await _provision_role_user(client, db_session, role="admin", email="adm1@autoinsure.in")
    _, sa_tok = await _provision_role_user(client, db_session, role="super_admin", email="sa1@autoinsure.in")

    # Customer & staff blocked from admin dashboard
    assert (await client.get("/api/v1/admin/dashboard", headers={"Authorization": f"Bearer {cust_tok}"})).status_code == 403
    assert (await client.get("/api/v1/admin/dashboard", headers={"Authorization": f"Bearer {staff_tok}"})).status_code == 403

    # Admin can view dashboard KPIs
    r_dash = await client.get("/api/v1/admin/dashboard", headers={"Authorization": f"Bearer {admin_tok}"})
    assert r_dash.status_code == 200
    assert "kpis" in r_dash.json()
    assert r_dash.json()["kpis"]["total_customers"] >= 1

    # Ordinary Admin CANNOT access Super Admin endpoints
    r_sa_deny = await client.get("/api/v1/super-admin/dashboard", headers={"Authorization": f"Bearer {admin_tok}"})
    assert r_sa_deny.status_code == 403

    # Ordinary Admin CANNOT invite a Super Admin
    r_inv_deny = await client.post(
        "/api/v1/staff/admin/invitations",
        json={"email": "rogue@autoinsure.in", "full_name": "Rogue", "role_code": "super_admin"},
        headers={"Authorization": f"Bearer {admin_tok}"},
    )
    assert r_inv_deny.status_code == 403
    assert r_inv_deny.json()["error"]["code"] == "SUPER_ADMIN_PRIVILEGE_REQUIRED"

    # Ordinary Admin CANNOT grant super_admin.* permissions
    r_perm_deny = await client.put(
        "/api/v1/admin/roles/claims_officer/permissions",
        json={"permissions": ["super_admin.admins.manage"], "reason": "Privilege escalation attempt"},
        headers={"Authorization": f"Bearer {admin_tok}"},
    )
    assert r_perm_deny.status_code == 403

    # Super Admin CAN access Super Admin dashboard
    r_sa_ok = await client.get("/api/v1/super-admin/dashboard", headers={"Authorization": f"Bearer {sa_tok}"})
    assert r_sa_ok.status_code == 200
    assert r_sa_ok.json()["system_health"]["api"] == "healthy"


async def test_departments_products_and_maker_checker_approvals(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    _, admin_tok = await _provision_role_user(client, db_session, role="admin", email="adm-prod@autoinsure.in")
    _, sa_tok = await _provision_role_user(client, db_session, role="super_admin", email="sa-app@autoinsure.in")

    # Department creation
    r_dept = await client.post(
        "/api/v1/admin/departments",
        json={"code": "motor_ops", "name": "Motor Insurance Operations", "description": "Motor Ops"},
        headers={"Authorization": f"Bearer {admin_tok}"},
    )
    assert r_dept.status_code == 201

    # Create motor product -> submit for approval -> Super Admin approves (maker-checker)
    r_prod = await client.post(
        "/api/v1/admin/products/motor",
        json={
            "code": f"MOT-{uuid4().hex[:6].upper()}",
            "name": "Comprehensive Car Shield",
            "insurer_name": "AutoInsure General",
            "vehicle_category": "private_car",
            "base_premium_paise": 900_000,
        },
        headers={"Authorization": f"Bearer {admin_tok}"},
    )
    assert r_prod.status_code == 201
    prod_id = r_prod.json()["id"]

    r_pend = await client.patch(
        f"/api/v1/admin/products/motor/{prod_id}/status",
        json={"status": "pending_approval", "reason": "Ready for governance sign-off"},
        headers={"Authorization": f"Bearer {admin_tok}"},
    )
    assert r_pend.status_code == 200

    r_apps = await client.get("/api/v1/super-admin/approvals", headers={"Authorization": f"Bearer {sa_tok}"})
    assert r_apps.status_code == 200
    req_id = r_apps.json()[0]["id"]

    r_dec = await client.post(
        f"/api/v1/super-admin/approvals/{req_id}/decide",
        json={"decision": "approved", "note": "Verified IRDAI wording"},
        headers={"Authorization": f"Bearer {sa_tok}"},
    )
    assert r_dec.status_code == 200
    assert r_dec.json()["status"] == "approved"


async def test_ai_ops_feature_flags_and_emergency_revocation(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    adm_uid, adm_tok = await _provision_role_user(client, db_session, role="admin", email="adm-rev@autoinsure.in")
    _, sa_tok = await _provision_role_user(client, db_session, role="super_admin", email="sa-rev@autoinsure.in")

    # AI Ops config
    r_ai = await client.put(
        "/api/v1/admin/ai/agents/claims_assistant",
        json={"model_name": "qwen3.5:4b", "is_active": True},
        headers={"Authorization": f"Bearer {adm_tok}"},
    )
    assert r_ai.status_code == 200
    assert r_ai.json()["model_name"] == "qwen3.5:4b"

    # Feature flag toggle by Super Admin
    r_flag = await client.put(
        "/api/v1/super-admin/feature-flags/maintenance_mode",
        json={"name": "Maintenance Mode", "enabled": False, "environment": "all"},
        headers={"Authorization": f"Bearer {sa_tok}"},
    )
    assert r_flag.status_code == 200

    # Emergency revoke admin -> old JWT rejected immediately
    r_rev = await client.post(
        f"/api/v1/super-admin/admins/{adm_uid}/revoke",
        json={"reason": "Suspected credential compromise"},
        headers={"Authorization": f"Bearer {sa_tok}"},
    )
    assert r_rev.status_code == 200

    r_after = await client.get("/api/v1/admin/dashboard", headers={"Authorization": f"Bearer {adm_tok}"})
    assert r_after.status_code in {401, 403}
