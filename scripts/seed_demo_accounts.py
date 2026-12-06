"""Idempotent Role-Based Demo Account Seeder for AutoInsure AI (Development / Test only).

Usage (PowerShell):
    $env:ENABLE_DEMO_ACCOUNTS="true"
    backend\\.venv\\Scripts\\python.exe scripts/seed_demo_accounts.py --confirm-seed

Options:
    --confirm-seed       Required safety flag to execute provisioning.
    --repair-passwords   Explicitly update passwords on existing demo accounts (off by default).
    --verify-only        Skip creation; verify login + DB profile/role for existing demo accounts.
"""

from __future__ import annotations

import argparse
import asyncio
import os
import sys
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any
from uuid import UUID, uuid4

import httpx
from dotenv import load_dotenv
from sqlalchemy import select

_ROOT_DIR = Path(__file__).resolve().parents[1]
_BACKEND_DIR = _ROOT_DIR / "backend"
if str(_BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(_BACKEND_DIR))

load_dotenv(_BACKEND_DIR / ".env", override=False)

from app.core.config import get_settings
from app.core.database import get_session_factory, reset_engine_cache
from app.modules.claims.models import ClaimEvent
from app.modules.dashboard.models import Claim, Policy, Vehicle
from app.modules.identity.models import CustomerProfile, UserRole
from app.modules.staff.models import StaffProfile


@dataclass(frozen=True)
class DemoAccountSpec:
    number: int
    portal: str
    role_label: str
    backend_role: str
    email: str
    password: str
    first_name: str
    last_name: str
    display_name: str
    employee_code: str | None = None
    claims_limit_paise: int = 0
    underwriting_limit_paise: int = 0
    customer_code: str | None = None


DEMO_ACCOUNTS: tuple[DemoAccountSpec, ...] = (
    # A. Customer Portal — 4 Accounts
    DemoAccountSpec(
        number=1,
        portal="Customer Portal",
        role_label="Customer 1",
        backend_role="customer",
        email="demo.customer@example.com",
        password=os.getenv("DEMO_CUST_1_PASSWORD", "demo@123"),
        first_name="Aarav",
        last_name="Sundaram",
        display_name="Aarav Sundaram (Demo 1)",
        customer_code="CUST01",
    ),
    DemoAccountSpec(
        number=2,
        portal="Customer Portal",
        role_label="Customer 2",
        backend_role="customer",
        email="demo.customer02@example.com",
        password=os.getenv("DEMO_CUST_2_PASSWORD", "Customer@2026#02"),
        first_name="Diya",
        last_name="Menon",
        display_name="Diya Menon (Demo 2)",
        customer_code="CUST02",
    ),
    DemoAccountSpec(
        number=3,
        portal="Customer Portal",
        role_label="Customer 3",
        backend_role="customer",
        email="demo.customer03@example.com",
        password=os.getenv("DEMO_CUST_3_PASSWORD", "Customer@2026#03"),
        first_name="Rohan",
        last_name="Kulkarni",
        display_name="Rohan Kulkarni (Demo 3)",
        customer_code="CUST03",
    ),
    DemoAccountSpec(
        number=4,
        portal="Customer Portal",
        role_label="Customer 4",
        backend_role="customer",
        email="demo.customer04@example.com",
        password=os.getenv("DEMO_CUST_4_PASSWORD", "Customer@2026#04"),
        first_name="Ananya",
        last_name="Iyer",
        display_name="Ananya Iyer (Demo 4)",
        customer_code="CUST04",
    ),
    # B. Staff Portal — 8 Accounts
    DemoAccountSpec(
        number=5,
        portal="Staff Portal",
        role_label="Claims Officer",
        backend_role="claims_officer",
        email="demo.claimsofficer@example.com",
        password=os.getenv("DEMO_STAFF_CLAIMS_PASSWORD", "ClaimDemo@2026#01"),
        first_name="Meera",
        last_name="Krishnan",
        display_name="Meera Krishnan (Claims Officer)",
        employee_code="STF-CLM-001",
        claims_limit_paise=10_000_000,
    ),
    DemoAccountSpec(
        number=6,
        portal="Staff Portal",
        role_label="Underwriter",
        backend_role="underwriter",
        email="demo.underwriter@example.com",
        password=os.getenv("DEMO_STAFF_UW_PASSWORD", "UnderDemo@2026#02"),
        first_name="Arjun",
        last_name="Desai",
        display_name="Arjun Desai (Underwriter)",
        employee_code="STF-UW-002",
        underwriting_limit_paise=25_000_000,
    ),
    DemoAccountSpec(
        number=7,
        portal="Staff Portal",
        role_label="Document Verification Officer",
        backend_role="document_verifier",
        email="demo.documentverification@example.com",
        password=os.getenv("DEMO_STAFF_DOC_PASSWORD", "DocVerify@2026#03"),
        first_name="Kavya",
        last_name="Rao",
        display_name="Kavya Rao (Document Verifier)",
        employee_code="STF-DOC-003",
    ),
    DemoAccountSpec(
        number=8,
        portal="Staff Portal",
        role_label="Fraud Analyst",
        backend_role="fraud_investigator",
        email="demo.fraudanalyst@example.com",
        password=os.getenv("DEMO_STAFF_FRAUD_PASSWORD", "FraudDemo@2026#04"),
        first_name="Vikram",
        last_name="Nair",
        display_name="Vikram Nair (Fraud Analyst)",
        employee_code="STF-FRD-004",
    ),
    DemoAccountSpec(
        number=9,
        portal="Staff Portal",
        role_label="Customer Support Officer",
        backend_role="customer_support",
        email="demo.customersupport@example.com",
        password=os.getenv("DEMO_STAFF_SUP_PASSWORD", "Support@2026#05"),
        first_name="Sneha",
        last_name="Patel",
        display_name="Sneha Patel (Customer Support)",
        employee_code="STF-SUP-005",
    ),
    DemoAccountSpec(
        number=10,
        portal="Staff Portal",
        role_label="Finance Officer",
        backend_role="finance_manager",
        email="demo.finance@example.com",
        password=os.getenv("DEMO_STAFF_FIN_PASSWORD", "Finance@2026#06"),
        first_name="Priya",
        last_name="Raman",
        display_name="Priya Raman (Finance Officer)",
        employee_code="STF-FIN-006",
    ),
    DemoAccountSpec(
        number=11,
        portal="Staff Portal",
        role_label="Operations Supervisor",
        backend_role="operations_supervisor",
        email="demo.operationssupervisor@example.com",
        password=os.getenv("DEMO_STAFF_OPS_PASSWORD", "OpsSuper@2026#07"),
        first_name="Suresh",
        last_name="Babu",
        display_name="Suresh Babu (Operations Supervisor)",
        employee_code="STF-OPS-007",
    ),
    DemoAccountSpec(
        number=12,
        portal="Staff Portal",
        role_label="Authorised Reviewer (mapped to claims_officer with elevated limit)",
        backend_role="claims_officer",
        email="demo.authorisedreviewer@example.com",
        password=os.getenv("DEMO_STAFF_REV_PASSWORD", "Review@2026#08"),
        first_name="Nandini",
        last_name="Verma",
        display_name="Nandini Verma (Authorised Reviewer)",
        employee_code="STF-REV-008",
        claims_limit_paise=50_000_000,
    ),
    # C. Admin Portal — 1 Account
    DemoAccountSpec(
        number=13,
        portal="Admin Portal",
        role_label="Admin",
        backend_role="admin",
        email="demo.admin@example.com",
        password=os.getenv("DEMO_ADMIN_PASSWORD", "AdminDemo@2026#09"),
        first_name="Karthik",
        last_name="Subramanian",
        display_name="Karthik Subramanian (Admin)",
        employee_code="ADM-001",
    ),
    # D. Super Admin Portal — 1 Account
    DemoAccountSpec(
        number=14,
        portal="Super Admin Portal",
        role_label="Super Admin",
        backend_role="super_admin",
        email="demo.superadmin@example.com",
        password=os.getenv("DEMO_SUPERADMIN_PASSWORD", "SuperAdmin@2026#10"),
        first_name="Siddharth",
        last_name="Narayanan",
        display_name="Siddharth Narayanan (Super Admin)",
        employee_code="SADM-001",
    ),
)


def _resolve_supabase_admin_key(settings: Any) -> str:
    """Resolve Supabase privileged admin key: SUPABASE_SECRET_KEY first, then SUPABASE_SERVICE_ROLE_KEY."""
    secret_key = (os.getenv("SUPABASE_SECRET_KEY") or "").strip()
    if secret_key:
        return secret_key
    service_key = (
        os.getenv("SUPABASE_SERVICE_ROLE_KEY") or getattr(settings, "supabase_service_role_key", "") or ""
    ).strip()
    if service_key:
        return service_key
    return ""


def _assert_safe_environment() -> tuple[Any, str]:
    raw_env = os.getenv("APP_ENV", "").strip().lower()
    if raw_env in {"production", "prod", "staging"}:
        raise RuntimeError(f"Refusing demo provisioning in APP_ENV={raw_env!r}.")
    get_settings.cache_clear()
    settings = get_settings()
    if settings.app_env in {"production", "prod", "staging"}:
        raise RuntimeError(f"Refusing demo provisioning in settings.app_env={settings.app_env!r}.")
    if settings.app_env not in {"development", "local", "test"}:
        raise RuntimeError(
            f"Demo provisioning only allowed in development/local/test, got {settings.app_env!r}."
        )
    if os.getenv("ENABLE_DEMO_ACCOUNTS", "").strip().lower() != "true":
        raise RuntimeError("ENABLE_DEMO_ACCOUNTS=true is required to run demo account seeding.")
    admin_key = _resolve_supabase_admin_key(settings)
    if not settings.supabase_url or not settings.supabase_publishable_key or not admin_key:
        raise RuntimeError(
            "SUPABASE_URL, SUPABASE_PUBLISHABLE_KEY, and SUPABASE_SECRET_KEY (or SUPABASE_SERVICE_ROLE_KEY) must be configured."
        )
    return settings, admin_key


async def _find_supabase_user_by_email(
    client: httpx.AsyncClient,
    base_url: str,
    headers: dict[str, str],
    email: str,
) -> dict[str, Any] | None:
    page = 1
    while page <= 10:
        resp = await client.get(
            f"{base_url}/auth/v1/admin/users",
            headers=headers,
            params={"page": str(page), "per_page": "200"},
            timeout=20.0,
        )
        resp.raise_for_status()
        users = resp.json().get("users") or []
        for u in users:
            if str(u.get("email") or "").lower() == email.lower():
                return dict(u)
        if len(users) < 200:
            break
        page += 1
    return None


async def _ensure_supabase_user(
    client: httpx.AsyncClient,
    supabase_url: str,
    service_role_key: str,
    spec: DemoAccountSpec,
    *,
    repair_passwords: bool,
    verify_only: bool,
) -> tuple[UUID, str]:
    base = supabase_url.rstrip("/")
    headers = {
        "Authorization": f"Bearer {service_role_key}",
        "apikey": service_role_key,
        "Content-Type": "application/json",
    }

    existing = await _find_supabase_user_by_email(client, base, headers, spec.email)
    if existing is not None:
        uid = UUID(str(existing["id"]))
        if repair_passwords and not verify_only:
            upd = await client.put(
                f"{base}/auth/v1/admin/users/{uid}",
                headers=headers,
                json={"password": spec.password, "email_confirm": True},
                timeout=20.0,
            )
            upd.raise_for_status()
            return uid, "repaired"
        return uid, "preserved"

    if verify_only:
        raise RuntimeError(f"Missing Supabase Auth account for {spec.email}")

    create_resp = await client.post(
        f"{base}/auth/v1/admin/users",
        headers=headers,
        json={
            "email": spec.email,
            "password": spec.password,
            "email_confirm": True,
            "user_metadata": {
                "display_name": spec.display_name,
                "is_demo": True,
            },
        },
        timeout=20.0,
    )
    if create_resp.status_code not in {200, 201}:
        raise RuntimeError(
            f"Supabase Auth create failed for {spec.email}: HTTP {create_resp.status_code}"
        )
    body: dict[str, Any] = create_resp.json()
    return UUID(str(body["id"])), "created"


async def _verify_supabase_login(
    client: httpx.AsyncClient,
    supabase_url: str,
    publishable_key: str,
    email: str,
    password: str,
) -> bool:
    base = supabase_url.rstrip("/")
    resp = await client.post(
        f"{base}/auth/v1/token?grant_type=password",
        headers={
            "apikey": publishable_key,
            "Content-Type": "application/json",
        },
        json={"email": email, "password": password},
        timeout=20.0,
    )
    return resp.status_code == 200 and bool(resp.json().get("access_token"))


async def _sync_app_profiles_and_fixtures(
    user_id: UUID,
    spec: DemoAccountSpec,
) -> None:
    factory = get_session_factory()
    now = datetime.now(UTC)
    async with factory() as db:
        prof = (
            await db.execute(select(CustomerProfile).where(CustomerProfile.id == user_id))
        ).scalar_one_or_none()
        if prof is None:
            db.add(
                CustomerProfile(
                    id=user_id,
                    first_name=spec.first_name,
                    last_name=spec.last_name,
                    display_name=spec.display_name,
                    preferred_language="en",
                    account_status="active",
                    onboarding_step=5,
                    onboarding_completed_at=now,
                )
            )
            await db.flush()
        else:
            prof.account_status = "active"
            if not prof.display_name:
                prof.display_name = spec.display_name

        role_row = (
            await db.execute(select(UserRole).where(UserRole.user_id == user_id))
        ).scalar_one_or_none()
        if role_row is None:
            db.add(UserRole(user_id=user_id, role=spec.backend_role))
        else:
            role_row.role = spec.backend_role

        if spec.backend_role != "customer":
            staff = (
                await db.execute(select(StaffProfile).where(StaffProfile.id == user_id))
            ).scalar_one_or_none()
            if staff is None:
                db.add(
                    StaffProfile(
                        id=user_id,
                        employee_code=spec.employee_code or f"EMP-{user_id.hex[:6].upper()}",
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
            else:
                staff.employment_status = "active"
                staff.account_status = "active"
                staff.mfa_required = False
                staff.claims_authority_limit_paise = spec.claims_limit_paise
                staff.underwriting_authority_limit_paise = spec.underwriting_limit_paise

        # Distinct synthetic records per customer (never shared across customers)
        if spec.backend_role == "customer" and spec.customer_code:
            reg_no = f"TN09{spec.customer_code}"
            veh = (
                await db.execute(
                    select(Vehicle).where(
                        Vehicle.customer_id == user_id,
                        Vehicle.registration_number == reg_no,
                    )
                )
            ).scalar_one_or_none()
            if veh is None:
                veh = Vehicle(
                    id=uuid4(),
                    customer_id=user_id,
                    registration_number=reg_no,
                    vehicle_category="private_car",
                    make="Hyundai",
                    model="Creta",
                    manufacturing_year=2023,
                    fuel_type="petrol",
                )
                db.add(veh)
                await db.flush()

            pol_no = f"POL-DEMO-{spec.customer_code}"
            pol = (
                await db.execute(
                    select(Policy).where(
                        Policy.customer_id == user_id,
                        Policy.policy_number == pol_no,
                    )
                )
            ).scalar_one_or_none()
            if pol is None:
                pol = Policy(
                    id=uuid4(),
                    customer_id=user_id,
                    vehicle_id=veh.id,
                    policy_number=pol_no,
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
                db.add(pol)
                await db.flush()

            clm_no = f"CLM-DEMO-{spec.customer_code}"
            clm = (
                await db.execute(
                    select(Claim).where(
                        Claim.customer_id == user_id,
                        Claim.claim_number == clm_no,
                    )
                )
            ).scalar_one_or_none()
            if clm is None:
                clm = Claim(
                    id=uuid4(),
                    claim_number=clm_no,
                    customer_id=user_id,
                    policy_id=pol.id,
                    vehicle_id=veh.id,
                    claim_type="accident_damage",
                    internal_status="submitted",
                    customer_status="submitted",
                    accident_at=now - timedelta(days=2),
                    customer_estimated_amount_paise=1_500_000,
                    submitted_at=now - timedelta(days=1),
                )
                db.add(clm)
                await db.flush()
                db.add(
                    ClaimEvent(
                        id=uuid4(),
                        claim_id=clm.id,
                        customer_id=user_id,
                        event_type="claim.submitted",
                        actor_type="customer",
                        actor_id=user_id,
                        is_customer_visible=True,
                        description=f"Claim {clm_no} submitted by {spec.display_name}.",
                    )
                )

        await db.commit()


def _write_credentials_file(results: list[dict[str, Any]], out_path: Path) -> None:
    sections = [
        ("1. CUSTOMER PORTAL", "Customer Portal"),
        ("2. STAFF PORTAL", "Staff Portal"),
        ("3. ADMIN PORTAL", "Admin Portal"),
        ("4. SUPER ADMIN PORTAL", "Super Admin Portal"),
    ]
    lines: list[str] = [
        "==================================================",
        "AUTOINSURE AI — DEFAULT DEMO LOGIN CREDENTIALS",
        "ENVIRONMENT: DEVELOPMENT / TEST ONLY",
        "==================================================",
        "",
    ]
    for title, portal_key in sections:
        lines.append(title)
        lines.append("")
        for row in results:
            if row["portal"] != portal_key:
                continue
            lines.extend(
                [
                    row["role_label"],
                    f"Email: {row['email']}",
                    f"Password: {row['password']}",
                    f"Status: {row['verification_status']}",
                    "",
                ]
            )
        lines.append("")
    lines.extend(
        [
            "==================================================",
            f"TOTAL ACCOUNTS: {len(results)}",
            "==================================================",
        ]
    )
    out_path.write_text("\n".join(lines), encoding="utf-8")


async def run_seeder(*, repair_passwords: bool, verify_only: bool) -> int:
    settings, admin_key = _assert_safe_environment()
    results: list[dict[str, Any]] = []
    failures = 0

    async with httpx.AsyncClient() as client:
        for spec in DEMO_ACCOUNTS:
            try:
                uid, prov_state = await _ensure_supabase_user(
                    client,
                    settings.supabase_url,
                    admin_key,
                    spec,
                    repair_passwords=repair_passwords,
                    verify_only=verify_only,
                )
                await _sync_app_profiles_and_fixtures(uid, spec)
                login_ok = await _verify_supabase_login(
                    client,
                    settings.supabase_url,
                    settings.supabase_publishable_key,
                    spec.email,
                    spec.password,
                )
                status_text = (
                    f"VERIFIED ({prov_state}; Supabase login OK; DB profile & role synced)"
                    if login_ok
                    else f"PROVISIONED ({prov_state}) — LOGIN FAILED (password mismatch; run with --repair-passwords if intended)"
                )
                if not login_ok:
                    failures += 1
                results.append(
                    {
                        "number": spec.number,
                        "portal": spec.portal,
                        "role_label": spec.role_label,
                        "backend_role": spec.backend_role,
                        "email": spec.email,
                        "password": spec.password,
                        "verification_status": status_text,
                        "verified": login_ok,
                    }
                )
                # Never print passwords to terminal output
                print(f"[{spec.number:02d}] {spec.email} ({spec.backend_role}): {status_text}")
            except (httpx.HTTPError, RuntimeError, ValueError, OSError) as exc:
                failures += 1
                print(f"[{spec.number:02d}] {spec.email} ({spec.backend_role}): ERROR - {exc}")

    verified_only = [r for r in results if r["verified"]]
    if verified_only:
        _write_credentials_file(verified_only, _ROOT_DIR / "default_credentials.txt")
        print(
            f"Wrote {len(verified_only)}/14 verified accounts to default_credentials.txt (secrets excluded from stdout)."
        )
    reset_engine_cache()
    return 1 if failures else 0


def main() -> None:
    parser = argparse.ArgumentParser(description="Seed AutoInsure AI 14 role-based demo accounts.")
    parser.add_argument("--confirm-seed", action="store_true", help="Confirm dev/test seeding.")
    parser.add_argument(
        "--repair-passwords",
        action="store_true",
        help="Explicitly reset existing demo account passwords to match the spec.",
    )
    parser.add_argument(
        "--verify-only",
        action="store_true",
        help="Verify existing demo accounts without creating new ones.",
    )
    args = parser.parse_args()
    if not args.confirm_seed and not args.verify_only:
        parser.error("Pass --confirm-seed (or --verify-only) to execute.")
    sys.exit(
        asyncio.run(
            run_seeder(
                repair_passwords=args.repair_passwords,
                verify_only=args.verify_only,
            )
        )
    )


if __name__ == "__main__":
    main()
