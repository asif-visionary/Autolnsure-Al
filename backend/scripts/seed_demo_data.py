"""Optional idempotent synthetic demo seed script (strictly blocked outside APP_ENV=demo).

Usage:
    $env:APP_ENV="demo"
    .venv\\Scripts\\python.exe scripts\\seed_demo_data.py --confirm-seed
"""

import argparse
import asyncio
import os
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path
from uuid import NAMESPACE_URL, UUID, uuid5

from dotenv import load_dotenv
from sqlalchemy import select

_BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(_BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(_BACKEND_DIR))

load_dotenv(_BACKEND_DIR / ".env", override=False)

from app.core.database import get_engine, get_session_factory, reset_engine_cache  # noqa: E402
from app.modules.claims.models import ClaimEvent  # noqa: E402
from app.modules.dashboard.models import Claim, Notification, Policy, Vehicle  # noqa: E402
from app.modules.identity.models import CustomerProfile, UserRole  # noqa: E402
from app.modules.insurance.models import Insurer  # noqa: E402

DEMO_CUSTOMER_ID: UUID = uuid5(NAMESPACE_URL, "autoinsure-demo-customer-001")
DEMO_INSURER_ID: UUID = uuid5(NAMESPACE_URL, "autoinsure-demo-insurer-001")
DEMO_VEHICLE_ID: UUID = uuid5(NAMESPACE_URL, "autoinsure-demo-vehicle-001")
DEMO_POLICY_ID: UUID = uuid5(NAMESPACE_URL, "autoinsure-demo-policy-001")
DEMO_CLAIM_ID: UUID = uuid5(NAMESPACE_URL, "autoinsure-demo-claim-001")
DEMO_EVENT_ID: UUID = uuid5(NAMESPACE_URL, "autoinsure-demo-claim-event-001")
DEMO_NOTIF_ID: UUID = uuid5(NAMESPACE_URL, "autoinsure-demo-notif-001")


async def seed_demo_data() -> None:
    app_env = os.getenv("APP_ENV", "local").strip().lower()
    if app_env != "demo":
        raise RuntimeError(
            f"Refusing to seed synthetic demo data when APP_ENV={app_env!r}. Set APP_ENV=demo explicitly."
        )

    factory = get_session_factory()
    now = datetime.now(UTC)

    async with factory() as db:
        # 1. Synthetic Customer Profile + Customer Role
        if (await db.execute(select(CustomerProfile).where(CustomerProfile.id == DEMO_CUSTOMER_ID))).scalar_one_or_none() is None:
            db.add(
                CustomerProfile(
                    id=DEMO_CUSTOMER_ID,
                    first_name="Aarav",
                    last_name="Sundaram (Demo)",
                    display_name="Aarav Sundaram (Synthetic Demo)",
                    city="Chennai",
                    state="Tamil Nadu",
                    postal_code="600001",
                    country_code="IN",
                    preferred_language="en",
                    account_status="active",
                    onboarding_step=5,
                    onboarding_completed_at=now,
                )
            )
            db.add(UserRole(user_id=DEMO_CUSTOMER_ID, role="customer"))

        # 2. Synthetic Insurer
        if (await db.execute(select(Insurer).where(Insurer.provider_code == "DEMO_INSURER"))).scalar_one_or_none() is None:
            db.add(
                Insurer(
                    id=DEMO_INSURER_ID,
                    provider_code="DEMO_INSURER",
                    display_name="AutoInsure Synthetic Demo General Insurance",
                    integration_status="sandbox_fixture",
                )
            )

        await db.flush()

        # 3. Synthetic Vehicle
        if (await db.execute(select(Vehicle).where(Vehicle.id == DEMO_VEHICLE_ID))).scalar_one_or_none() is None:
            db.add(
                Vehicle(
                    id=DEMO_VEHICLE_ID,
                    customer_id=DEMO_CUSTOMER_ID,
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
            )

        await db.flush()

        # 4. Synthetic Policy
        if (await db.execute(select(Policy).where(Policy.id == DEMO_POLICY_ID))).scalar_one_or_none() is None:
            db.add(
                Policy(
                    id=DEMO_POLICY_ID,
                    customer_id=DEMO_CUSTOMER_ID,
                    vehicle_id=DEMO_VEHICLE_ID,
                    insurer_id=DEMO_INSURER_ID,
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
                    effective_from=now - timedelta(days=45),
                    effective_to=now + timedelta(days=320),
                )
            )

        await db.flush()

        # 5. Synthetic Claim + Event + Notification
        if (await db.execute(select(Claim).where(Claim.id == DEMO_CLAIM_ID))).scalar_one_or_none() is None:
            db.add(
                Claim(
                    id=DEMO_CLAIM_ID,
                    claim_number="CLM-DEMO-2026-0001",
                    customer_id=DEMO_CUSTOMER_ID,
                    policy_id=DEMO_POLICY_ID,
                    vehicle_id=DEMO_VEHICLE_ID,
                    insurer_id=DEMO_INSURER_ID,
                    insurer_registration_status="not_registered",
                    claim_type="accident_damage",
                    internal_status="submitted",
                    customer_status="submitted",
                    accident_at=now - timedelta(days=3),
                    accident_type="minor_collision",
                    accident_description="Synthetic demo claim for bumper scratch inspection.",
                    accident_city="Chennai",
                    accident_state="Tamil Nadu",
                    declaration_accepted=True,
                    idempotency_key="demo-claim-seed-001",
                )
            )
            await db.flush()
            db.add(
                ClaimEvent(
                    id=DEMO_EVENT_ID,
                    claim_id=DEMO_CLAIM_ID,
                    customer_id=DEMO_CUSTOMER_ID,
                    event_type="claim_submitted",
                    new_status="submitted",
                    is_customer_visible=True,
                    description="Synthetic demo claim recorded for hackathon testing.",
                    actor_type="system",
                )
            )

        if (await db.execute(select(Notification).where(Notification.id == DEMO_NOTIF_ID))).scalar_one_or_none() is None:
            db.add(
                Notification(
                    id=DEMO_NOTIF_ID,
                    customer_id=DEMO_CUSTOMER_ID,
                    channel="in_app",
                    event_type="demo_seed_notice",
                    dedup_key="demo-seed-welcome-001",
                    title="Synthetic Demo Workspace Ready",
                    body="This account contains clearly labelled synthetic demonstration records.",
                    action_url="/dashboard",
                    delivery_status="delivered",
                )
            )

        await db.commit()
    print("Synthetic demo data seed completed idempotently.")


def main() -> int:
    parser = argparse.ArgumentParser(description="Seed synthetic demo data (APP_ENV=demo only).")
    parser.add_argument(
        "--confirm-seed",
        action="store_true",
        help="Explicitly confirm inserting synthetic demo records.",
    )
    args = parser.parse_args()
    if not args.confirm_seed:
        print("Aborted: pass --confirm-seed to insert synthetic demo data.")
        return 1

    if sys.platform == "win32":
        asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())

    try:
        asyncio.run(seed_demo_data())
        return 0
    finally:
        asyncio.run(get_engine().dispose())
        reset_engine_cache()


if __name__ == "__main__":
    raise SystemExit(main())
