"""Manual Supabase Auth Admin API demo user & synthetic data seeder.

Usage (requires DEMO_SEED_ENABLED=true and SUPABASE_SERVICE_ROLE_KEY in local backend/.env):
    cd backend
    .venv\\Scripts\\python.exe -m scripts.seed_demo_users --confirm-seed
"""

import argparse
import asyncio
import json
import os
import secrets
import sys
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any
from uuid import UUID

import httpx
from dotenv import load_dotenv
from sqlalchemy import select

_BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(_BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(_BACKEND_DIR))

load_dotenv(_BACKEND_DIR / ".env", override=False)

from app.core.config import get_settings  # noqa: E402
from app.core.database import get_engine, get_session_factory, reset_engine_cache  # noqa: E402
from app.modules.claims.models import ClaimEvent  # noqa: E402
from app.modules.dashboard.models import Claim, Notification, Policy, Vehicle  # noqa: E402
from app.modules.identity.models import CustomerProfile, UserRole  # noqa: E402
from app.modules.insurance.models import Insurer  # noqa: E402
from app.modules.payments.models import PremiumObligation  # noqa: E402


@dataclass(frozen=True)
class DemoUserSpec:
    email: str
    role: str
    display_name: str
    first_name: str
    last_name: str


DEMO_USER_SPECS: tuple[DemoUserSpec, ...] = (
    DemoUserSpec(
        email="demo.customer@autoinsure.demo",
        role="customer",
        display_name="Aarav Sundaram (Demo)",
        first_name="Aarav",
        last_name="Sundaram",
    ),
    DemoUserSpec(
        email="demo.claims@autoinsure.demo",
        role="claims_officer",
        display_name="Meera Krishnan (Demo)",
        first_name="Meera",
        last_name="Krishnan",
    ),
    DemoUserSpec(
        email="demo.fraud@autoinsure.demo",
        role="fraud_investigator",
        display_name="Vikram Nair (Demo)",
        first_name="Vikram",
        last_name="Nair",
    ),
    DemoUserSpec(
        email="demo.finance@autoinsure.demo",
        role="finance_manager",
        display_name="Priya Raman (Demo)",
        first_name="Priya",
        last_name="Raman",
    ),
    DemoUserSpec(
        email="demo.admin@autoinsure.demo",
        role="admin",
        display_name="Karthik Subramanian (Demo)",
        first_name="Karthik",
        last_name="Subramanian",
    ),
)


def generate_secure_demo_password() -> str:
    """Generate a high-entropy random password (never hardcoded or committed)."""
    return f"Ai!{secrets.token_urlsafe(18)}9"


async def provision_supabase_auth_user(
    *,
    client: httpx.AsyncClient,
    supabase_url: str,
    service_role_key: str,
    spec: DemoUserSpec,
    password: str,
) -> tuple[UUID, bool]:
    """Create or locate a user via Supabase Auth Admin API (never inserts directly into auth.users)."""
    base = supabase_url.rstrip("/")
    headers = {
        "Authorization": f"Bearer {service_role_key}",
        "apikey": service_role_key,
        "Content-Type": "application/json",
    }

    create_resp = await client.post(
        f"{base}/auth/v1/admin/users",
        headers=headers,
        json={
            "email": spec.email,
            "password": password,
            "email_confirm": True,
            "user_metadata": {"display_name": spec.display_name, "is_demo": True},
        },
        timeout=15.0,
    )
    if create_resp.status_code in {200, 201}:
        body: dict[str, Any] = create_resp.json()
        return UUID(str(body["id"])), True

    if create_resp.status_code in {400, 422}:
        list_resp = await client.get(
            f"{base}/auth/v1/admin/users",
            headers=headers,
            params={"page": "1", "per_page": "200"},
            timeout=15.0,
        )
        list_resp.raise_for_status()
        users = list_resp.json().get("users") or []
        for u in users:
            if str(u.get("email") or "").lower() == spec.email.lower():
                return UUID(str(u["id"])), False

    raise RuntimeError(
        f"Supabase Auth Admin API failed for {spec.email} with HTTP {create_resp.status_code}."
    )


async def seed_demo_users_and_fixtures(
    *,
    http_client: httpx.AsyncClient | None = None,
    credentials_output_path: Path | None = None,
) -> dict[str, Any]:
    raw_env = os.getenv("APP_ENV", "").strip().lower()
    if raw_env in {"production", "staging"}:
        raise RuntimeError(f"Demo user seeding is strictly forbidden in APP_ENV={raw_env!r}.")
    get_settings.cache_clear()
    settings = get_settings()

    if settings.app_env in {"production", "staging"}:
        raise RuntimeError(f"Demo user seeding is strictly forbidden in APP_ENV={settings.app_env!r}.")
    if not settings.demo_seed_enabled:
        raise RuntimeError(
            "DEMO_SEED_ENABLED must be set to true to run seed_demo_users (defaults to false)."
        )
    if not settings.supabase_service_role_key:
        raise RuntimeError(
            "SUPABASE_SERVICE_ROLE_KEY must be configured in local backend/.env to call Supabase Auth Admin API."
        )

    own_client = http_client is None
    client = http_client or httpx.AsyncClient()
    generated_credentials: list[dict[str, str]] = []
    customer_user_id: UUID | None = None

    try:
        for spec in DEMO_USER_SPECS:
            password = generate_secure_demo_password()
            user_id, created = await provision_supabase_auth_user(
                client=client,
                supabase_url=settings.supabase_url,
                service_role_key=settings.supabase_service_role_key,
                spec=spec,
                password=password,
            )
            if spec.role == "customer":
                customer_user_id = user_id
            if created:
                generated_credentials.append(
                    {"email": spec.email, "role": spec.role, "password": password}
                )
            else:
                generated_credentials.append(
                    {"email": spec.email, "role": spec.role, "password": "(existing-user-unchanged)"}
                )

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

                role_row = (
                    await db.execute(select(UserRole).where(UserRole.user_id == user_id))
                ).scalar_one_or_none()
                if role_row is None:
                    db.add(UserRole(user_id=user_id, role=spec.role))
                else:
                    role_row.role = spec.role
                await db.commit()

        # Link synthetic policies, vehicle, claim, payment & notification to demo Customer
        if customer_user_id is not None:
            await _seed_customer_synthetic_records(customer_user_id)

        out_path = credentials_output_path or (_BACKEND_DIR / ".demo_credentials.local.json")
        out_path.write_text(
            json.dumps(
                {
                    "note": "Local-only synthetic demo credentials. Never commit this file.",
                    "accounts": generated_credentials,
                },
                indent=2,
            ),
            encoding="utf-8",
        )
        return {
            "emails": [spec.email for spec in DEMO_USER_SPECS],
            "credentials_file": str(out_path),
        }
    finally:
        if own_client:
            await client.aclose()


async def _seed_customer_synthetic_records(customer_id: UUID) -> None:
    factory = get_session_factory()
    now = datetime.now(UTC)
    async with factory() as db:
        insurer = (
            await db.execute(select(Insurer).where(Insurer.provider_code == "DEMO_INSURER"))
        ).scalar_one_or_none()
        if insurer is None:
            insurer = Insurer(
                provider_code="DEMO_INSURER",
                display_name="AutoInsure Synthetic Demo General Insurance",
                integration_status="sandbox_fixture",
            )
            db.add(insurer)
            await db.flush()

        vehicle = (
            await db.execute(
                select(Vehicle).where(
                    Vehicle.customer_id == customer_id,
                    Vehicle.registration_number == "TN09DEMO0001",
                )
            )
        ).scalar_one_or_none()
        if vehicle is None:
            vehicle = Vehicle(
                customer_id=customer_id,
                registration_number="TN09DEMO0001",
                display_registration_number="TN 09 DEMO 0001",
                registration_state="Tamil Nadu",
                make="Tata",
                model="Nexon EV (Demo)",
                manufacturing_year=2024,
                fuel_type="ev",
                vehicle_category="private_car",
                verification_status="unverified",
            )
            db.add(vehicle)
            await db.flush()

        policy = (
            await db.execute(
                select(Policy).where(
                    Policy.customer_id == customer_id,
                    Policy.policy_number == "POL-DEMO-2026-0001",
                )
            )
        ).scalar_one_or_none()
        if policy is None:
            policy = Policy(
                customer_id=customer_id,
                vehicle_id=vehicle.id,
                insurer_id=insurer.id,
                policy_number="POL-DEMO-2026-0001",
                policy_number_masked="****0001",
                insurer_code="DEMO_INSURER",
                insurer_name="AutoInsure Synthetic Demo General Insurance",
                policy_type="comprehensive",
                source_type="demonstration_sandbox",
                status="active",
                verification_status="customer_declared",
                information_source="synthetic_demo_seed",
                idv_paise=95000000,
                premium_amount_paise=1800000,
                tax_paise=324000,
                total_premium_paise=2124000,
                compulsory_deductible_paise=100000,
                ncb_percentage=20,
                currency="INR",
                effective_from=now - timedelta(days=30),
                effective_to=now + timedelta(days=335),
            )
            db.add(policy)
            await db.flush()

        claim = (
            await db.execute(
                select(Claim).where(
                    Claim.customer_id == customer_id,
                    Claim.claim_number == "CLM-DEMO-2026-0001",
                )
            )
        ).scalar_one_or_none()
        if claim is None:
            claim = Claim(
                customer_id=customer_id,
                policy_id=policy.id,
                vehicle_id=vehicle.id,
                insurer_id=insurer.id,
                insurer_registration_status="not_registered",
                claim_number="CLM-DEMO-2026-0001",
                claim_type="accident_damage",
                internal_status="submitted",
                customer_status="submitted",
                accident_at=now - timedelta(days=2),
                accident_type="minor_collision",
                accident_description="Synthetic demo claim for bumper inspection.",
                accident_city="Chennai",
                accident_state="Tamil Nadu",
                declaration_accepted=True,
                idempotency_key="demo-user-claim-001",
            )
            db.add(claim)
            await db.flush()
            db.add(
                ClaimEvent(
                    claim_id=claim.id,
                    customer_id=customer_id,
                    event_type="claim_submitted",
                    new_status="submitted",
                    is_customer_visible=True,
                    description="Synthetic demo claim submitted for end-to-end testing.",
                    actor_type="system",
                )
            )

        ob = (
            await db.execute(
                select(PremiumObligation).where(
                    PremiumObligation.customer_id == customer_id,
                    PremiumObligation.policy_id == policy.id,
                )
            )
        ).scalar_one_or_none()
        if ob is None:
            ob = PremiumObligation(
                customer_id=customer_id,
                policy_id=policy.id,
                obligation_type="policy_premium",
                base_premium_paise=1800000,
                tax_paise=324000,
                discount_paise=0,
                amount_paise=2124000,
                currency="INR",
                status="unpaid",
                source_reference="POL-DEMO-2026-0001",
                due_at=now + timedelta(days=15),
            )
            db.add(ob)

        notif = (
            await db.execute(
                select(Notification).where(
                    Notification.customer_id == customer_id,
                    Notification.dedup_key == "demo-welcome-001",
                )
            )
        ).scalar_one_or_none()
        if notif is None:
            db.add(
                Notification(
                    customer_id=customer_id,
                    channel="in_app",
                    event_type="demo_account_notice",
                    dedup_key="demo-welcome-001",
                    title="Demo Customer Workspace Ready",
                    body="Synthetic demo policy, vehicle, claim, and premium obligation are linked to this account.",
                    action_url="/dashboard",
                    delivery_status="delivered",
                )
            )

        await db.commit()


def main() -> int:
    parser = argparse.ArgumentParser(description="Seed AutoInsure AI Supabase Auth demo accounts.")
    parser.add_argument(
        "--confirm-seed",
        action="store_true",
        help="Confirm provisioning demo users via Supabase Auth Admin API.",
    )
    args = parser.parse_args()
    if not args.confirm_seed:
        print("Aborted: pass --confirm-seed to provision demo users.")
        return 1

    if sys.platform == "win32":
        asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())

    try:
        res = asyncio.run(seed_demo_users_and_fixtures())
        print("Demo accounts provisioned:", ", ".join(res["emails"]))
        print("Generated credentials saved locally to:", res["credentials_file"])
        return 0
    finally:
        asyncio.run(get_engine().dispose())
        reset_engine_cache()


if __name__ == "__main__":
    raise SystemExit(main())
