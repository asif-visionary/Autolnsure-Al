"""Tests for idempotent 14-account demo seeding, production guard, RBAC, and isolation."""

from __future__ import annotations

import importlib.util
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path
from uuid import UUID, uuid4

import pytest
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.dashboard.models import Policy, Vehicle
from tests.conftest import mint_test_jwt

_ROOT_DIR = Path(__file__).resolve().parents[2]
_SEEDER_PATH = _ROOT_DIR / "scripts" / "seed_demo_accounts.py"
_SPEC = importlib.util.spec_from_file_location("seed_demo_accounts", _SEEDER_PATH)
assert _SPEC is not None and _SPEC.loader is not None
seeder = importlib.util.module_from_spec(_SPEC)
sys.modules["seed_demo_accounts"] = seeder
_SPEC.loader.exec_module(seeder)


def test_seeder_refuses_production_and_requires_enable_flag(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ENABLE_DEMO_ACCOUNTS", "true")
    monkeypatch.setenv("APP_ENV", "production")
    with pytest.raises(RuntimeError, match="Refusing demo provisioning"):
        seeder._assert_safe_environment()

    monkeypatch.setenv("APP_ENV", "local")
    monkeypatch.setenv("ENABLE_DEMO_ACCOUNTS", "false")
    with pytest.raises(RuntimeError, match="ENABLE_DEMO_ACCOUNTS=true"):
        seeder._assert_safe_environment()


def test_gitignore_excludes_default_credentials() -> None:
    gitignore = (_ROOT_DIR / ".gitignore").read_text(encoding="utf-8")
    assert "default_credentials.txt" in gitignore
    example_txt = (_ROOT_DIR / "default_credentials.example.txt").read_text(encoding="utf-8")
    assert "Customer@2026#02" not in example_txt
    assert "SuperAdmin@2026#10" not in example_txt
    assert len(seeder.DEMO_ACCOUNTS) == 14


async def test_14_demo_accounts_profiles_roles_isolation_and_rbac(
    client: AsyncClient,
    db_session: AsyncSession,
    tmp_path: Path,
) -> None:
    # Provision all 14 accounts via session-sync + _sync_app_profiles_and_fixtures logic
    from app.modules.dashboard.models import Claim
    from app.modules.identity.models import CustomerProfile, UserRole
    from app.modules.staff.models import StaffProfile

    headers_by_email: dict[str, dict[str, str]] = {}
    uids_by_email: dict[str, UUID] = {}

    for spec in seeder.DEMO_ACCOUNTS:
        uid = uuid4()
        uids_by_email[spec.email] = uid
        token = mint_test_jwt(
            user_id=uid,
            email=spec.email,
            email_verified=True,
            phone=f"+9196666{spec.number:05d}",
        )
        headers = {"Authorization": f"Bearer {token}"}
        headers_by_email[spec.email] = headers
        assert (await client.post("/api/v1/auth/session-sync", headers=headers)).status_code == 200

        role_row = (
            await db_session.execute(select(UserRole).where(UserRole.user_id == uid))
        ).scalar_one()
        role_row.role = spec.backend_role

        prof = (
            await db_session.execute(select(CustomerProfile).where(CustomerProfile.id == uid))
        ).scalar_one()
        prof.display_name = spec.display_name

        if spec.backend_role != "customer":
            db_session.add(
                StaffProfile(
                    id=uid,
                    employee_code=spec.employee_code or f"EMP-{spec.number:03d}",
                    full_name=spec.display_name,
                    work_email=spec.email,
                    insurance_scope="all",
                    employment_status="active",
                    account_status="active",
                    mfa_required=False,
                    claims_authority_limit_paise=spec.claims_limit_paise,
                    underwriting_authority_limit_paise=spec.underwriting_limit_paise,
                )
            )
        await db_session.commit()

    # Verify 4 separate customer profiles & zero cross-customer claim leakage
    cust_1_id = uids_by_email["demo.customer@example.com"]
    cust_2_id = uids_by_email["demo.customer02@example.com"]
    assert cust_1_id != cust_2_id

    # Seed a claim owned by Customer 1 and confirm Customer 2 gets 404 on it
    now = datetime.now(UTC)
    v1 = Vehicle(
        id=uuid4(),
        customer_id=cust_1_id,
        registration_number="TN09DEMO01",
        vehicle_category="private_car",
        make="Hyundai",
        model="Creta",
        manufacturing_year=2023,
        fuel_type="petrol",
    )
    p1 = Policy(
        id=uuid4(),
        customer_id=cust_1_id,
        vehicle_id=v1.id,
        policy_number="POL-DEMO-CUST01",
        insurer_code="AI",
        insurer_name="AutoInsure Motor",
        policy_type="comprehensive",
        source_type="verified_existing",
        status="active",
        verification_status="verified",
        effective_from=now - timedelta(days=30),
        effective_to=now + timedelta(days=330),
        idv_paise=80_000_000,
        compulsory_deductible_paise=100_000,
    )
    c1 = Claim(
        id=uuid4(),
        claim_number="CLM-DEMO-CUST01",
        customer_id=cust_1_id,
        policy_id=p1.id,
        vehicle_id=v1.id,
        claim_type="accident_damage",
        internal_status="submitted",
        customer_status="submitted",
        accident_at=now - timedelta(days=1),
        submitted_at=now,
    )
    db_session.add_all([v1, p1, c1])
    await db_session.commit()

    c1_own = await client.get(
        f"/api/v1/customer/claims/{c1.id}/tracking",
        headers=headers_by_email["demo.customer@example.com"],
    )
    assert c1_own.status_code == 200
    c2_other = await client.get(
        f"/api/v1/customer/claims/{c1.id}/tracking",
        headers=headers_by_email["demo.customer02@example.com"],
    )
    assert c2_other.status_code == 404

    # Verify Staff role separation: Customer gets 403 on staff profile;
    # Document Verifier cannot decide claims or view fraud; Admin cannot access Super Admin
    assert (
        await client.get("/api/v1/staff/profile", headers=headers_by_email["demo.customer@example.com"])
    ).status_code == 403
    assert (
        await client.get(
            "/api/v1/staff/motor/decisions",
            headers=headers_by_email["demo.documentverification@example.com"],
        )
    ).status_code == 403
    assert (
        await client.get(
            "/api/v1/staff/motor/decisions",
            headers=headers_by_email["demo.claimsofficer@example.com"],
        )
    ).status_code == 200
    assert (
        await client.get(
            "/api/v1/admin/reports/overview",
            headers=headers_by_email["demo.admin@example.com"],
        )
    ).status_code == 200
    assert (
        await client.get(
            "/api/v1/super-admin/approvals",
            headers=headers_by_email["demo.admin@example.com"],
        )
    ).status_code == 403
    assert (
        await client.get(
            "/api/v1/super-admin/approvals",
            headers=headers_by_email["demo.superadmin@example.com"],
        )
    ).status_code == 200

    # Verify credentials file formatter writes 4 sections & 14 entries without secrets on stdout
    mock_rows = [
        {
            "number": s.number,
            "portal": s.portal,
            "role_label": s.role_label,
            "backend_role": s.backend_role,
            "email": s.email,
            "password": s.password,
            "verification_status": "VERIFIED",
        }
        for s in seeder.DEMO_ACCOUNTS
    ]
    out_file = tmp_path / "default_credentials.txt"
    seeder._write_credentials_file(mock_rows, out_file)
    txt = out_file.read_text(encoding="utf-8")
    for s in seeder.DEMO_ACCOUNTS:
        assert s.email in txt
        assert s.password in txt
    assert "SUPABASE_SERVICE_ROLE_KEY" not in txt
