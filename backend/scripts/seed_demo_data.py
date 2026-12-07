"""Optional idempotent synthetic demo seed script (strictly blocked outside APP_ENV=demo).

Seeds 14 complete synthetic customer accounts (DEMO-CUSTOMER-001 .. DEMO-CUSTOMER-014)
with dataset-driven Motor claim scenarios, vehicles, policies, coverages, add-ons,
claim lifecycle events, assessments/decisions/settlements, notifications (in-app only),
support tickets, and grievances.

Usage:
    $env:APP_ENV="demo"
    .venv\\Scripts\\python.exe scripts\\seed_demo_data.py --confirm-seed
"""

from __future__ import annotations

import argparse
import asyncio
import os
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path
from uuid import NAMESPACE_URL, UUID, uuid5

from dotenv import load_dotenv
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

_BACKEND_DIR = Path(__file__).resolve().parents[1]
_ROOT_DIR = _BACKEND_DIR.parent
if str(_BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(_BACKEND_DIR))

load_dotenv(_BACKEND_DIR / ".env", override=False)

from app.core.database import get_engine, get_session_factory, reset_engine_cache  # noqa: E402
from app.modules.claims.models import (  # noqa: E402
    ClaimAssessment,
    ClaimDamageDetail,
    ClaimDecision,
    ClaimEvent,
    ClaimInformationRequest,
    ClaimSettlement,
)
from app.modules.dashboard.models import (  # noqa: E402
    Claim,
    CustomerActivityEvent,
    Notification,
    Policy,
    Vehicle,
)
from app.modules.identity.models import CustomerProfile, UserRole  # noqa: E402
from app.modules.insurance.models import Insurer, PolicyAddon, PolicyCoverage  # noqa: E402
from app.modules.phase9.models import Grievance, NotificationPreference  # noqa: E402
from app.modules.services.models import SupportTicket  # noqa: E402
from scripts.demo_dataset_transformer import (  # noqa: E402
    build_customer_demo_bundles,
    load_benchmark_distributions,
)

DEMO_CUSTOMER_ID: UUID = uuid5(NAMESPACE_URL, "autoinsure-demo-customer-001")
DEMO_INSURER_ID: UUID = uuid5(NAMESPACE_URL, "autoinsure-demo-insurer-001")


async def _seed_into_session(db: AsyncSession) -> int:
    now = datetime.now(UTC)
    distributions = load_benchmark_distributions(_ROOT_DIR)
    bundles = build_customer_demo_bundles()

    # Shared synthetic demo insurer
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

    for b in bundles:
        c = b.raw
        veh = c["vehicle"]
        pol = c["policy"]
        clm = c["claim"]

        # 1. Customer Profile + Customer Role (never overwrite non-demo data)
        if (await db.execute(select(CustomerProfile).where(CustomerProfile.id == b.customer_id))).scalar_one_or_none() is None:
            db.add(
                CustomerProfile(
                    id=b.customer_id,
                    first_name=c["first_name"],
                    last_name=c["last_name"],
                    display_name=c["display_name"],
                    city=c["city"],
                    state=c["state"],
                    postal_code=c["postal_code"],
                    country_code="IN",
                    preferred_language=c["preferred_language"],
                    account_status="active",
                    onboarding_step=5,
                    onboarding_completed_at=now - timedelta(days=30),
                )
            )
        if (await db.execute(select(UserRole).where(UserRole.user_id == b.customer_id))).scalar_one_or_none() is None:
            db.add(UserRole(user_id=b.customer_id, role="customer"))

        await db.flush()

        # 2. Vehicle
        if (await db.execute(select(Vehicle).where(Vehicle.id == b.vehicle_id))).scalar_one_or_none() is None:
            db.add(
                Vehicle(
                    id=b.vehicle_id,
                    customer_id=b.customer_id,
                    registration_number=veh["reg"],
                    display_registration_number=veh["display_reg"],
                    registration_state=c["state"],
                    make=veh["make"],
                    model=veh["model"],
                    manufacturing_year=veh["year"],
                    fuel_type=veh["fuel"],
                    vehicle_category=veh["category"],
                    verification_status="unverified",
                )
            )
        await db.flush()

        # 3. Policy + Coverage + Addon
        if (await db.execute(select(Policy).where(Policy.id == b.policy_id))).scalar_one_or_none() is None:
            premium = int(pol["premium_paise"])
            tax = round(premium * 0.18)
            db.add(
                Policy(
                    id=b.policy_id,
                    customer_id=b.customer_id,
                    vehicle_id=b.vehicle_id,
                    insurer_id=DEMO_INSURER_ID,
                    policy_number=pol["number"],
                    policy_number_masked=pol["masked"],
                    insurer_code="DEMO_INSURER",
                    insurer_name="AutoInsure Synthetic Demo General Insurance",
                    policy_type=pol["type"],
                    source_type="demonstration_sandbox",
                    status="active",
                    verification_status="customer_declared",
                    information_source="synthetic_demo_seed",
                    idv_paise=pol["idv_paise"],
                    premium_amount_paise=premium,
                    tax_paise=tax,
                    total_premium_paise=premium + tax,
                    compulsory_deductible_paise=100000,
                    ncb_percentage=pol["ncb"],
                    currency="INR",
                    effective_from=now - timedelta(days=45),
                    effective_to=now + timedelta(days=320),
                )
            )
            await db.flush()
            db.add(
                PolicyCoverage(
                    id=b.coverage_id,
                    policy_id=b.policy_id,
                    customer_id=b.customer_id,
                    coverage_code="OWN_DAMAGE" if pol["type"] == "comprehensive" else "THIRD_PARTY",
                    coverage_name="Synthetic Own Damage & Liability" if pol["type"] == "comprehensive" else "Synthetic Third-Party Liability",
                    availability_state="covered",
                    sum_insured_paise=pol["idv_paise"],
                    deductible_paise=100000,
                    clause_reference="DEMO-STD-01",
                    description="Synthetic demonstration coverage derived from manifest.",
                    source="synthetic_demo_seed",
                )
            )
            db.add(
                PolicyAddon(
                    id=b.addon_id,
                    policy_id=b.policy_id,
                    customer_id=b.customer_id,
                    addon_type="zero_depreciation" if pol["type"] == "comprehensive" else "roadside_assistance",
                    description="Synthetic demonstration add-on.",
                    limit_paise=pol["idv_paise"],
                    terms_reference="DEMO-ADDON-01",
                    source="synthetic_demo_seed",
                    verification_status="customer_declared",
                )
            )

        await db.flush()

        # 4. Claim + Damage + Chronological Events + Lifecycle Artifacts
        status_val = clm["status"]
        accident_at = now - timedelta(days=10 + b.index)
        if (await db.execute(select(Claim).where(Claim.id == b.claim_id))).scalar_one_or_none() is None:
            db.add(
                Claim(
                    id=b.claim_id,
                    claim_number=clm["number"],
                    customer_id=b.customer_id,
                    policy_id=b.policy_id,
                    vehicle_id=b.vehicle_id,
                    insurer_id=DEMO_INSURER_ID,
                    insurer_registration_status="not_registered",
                    claim_type=clm["type"],
                    internal_status=status_val,
                    customer_status=status_val,
                    fraud_review_flagged=bool(clm.get("fraud_flag", False)),
                    accident_at=accident_at,
                    accident_type=clm["accident_type"],
                    accident_description=(
                        f"{clm['desc']} [Synthetic benchmark: fraud_oracle={distributions.fraud_oracle_rows}, "
                        f"insurance_claims={distributions.insurance_claims_rows}]"
                    ),
                    accident_city=c["city"],
                    accident_state=c["state"],
                    declaration_accepted=True,
                    idempotency_key=f"demo-claim-seed-{b.index:03d}",
                )
            )
            await db.flush()

            db.add(
                ClaimDamageDetail(
                    id=b.damage_id,
                    claim_id=b.claim_id,
                    customer_id=b.customer_id,
                    damage_category=clm["damage_cat"],
                    damage_location=clm["damage_loc"],
                    description=clm["desc"],
                    customer_estimated_repair_paise=clm["est_paise"],
                )
            )

            # Event 1: submitted
            t1 = accident_at + timedelta(hours=2)
            db.add(
                ClaimEvent(
                    id=b.event_ids[0],
                    claim_id=b.claim_id,
                    customer_id=b.customer_id,
                    event_type="claim_submitted",
                    new_status="submitted",
                    is_customer_visible=True,
                    description="Synthetic demo claim submitted by customer.",
                    actor_type="customer",
                    created_at=t1,
                )
            )

            if status_val in {"under_review", "awaiting_documents", "approved", "rejected", "settled"}:
                t2 = t1 + timedelta(days=1)
                db.add(
                    ClaimEvent(
                        id=b.event_ids[1],
                        claim_id=b.claim_id,
                        customer_id=b.customer_id,
                        event_type="claim_status_updated",
                        previous_status="submitted",
                        new_status="awaiting_documents" if status_val == "awaiting_documents" else "under_review",
                        is_customer_visible=True,
                        description="Synthetic demo claim moved into operational review.",
                        actor_type="staff",
                        created_at=t2,
                    )
                )

            if status_val == "awaiting_documents":
                db.add(
                    ClaimInformationRequest(
                        id=b.info_request_id,
                        claim_id=b.claim_id,
                        customer_id=b.customer_id,
                        request_reference=f"REQ-DEMO-{b.index:03d}",
                        requested_by="demo_claims_officer",
                        request_description="Please upload synthetic supporting document/estimate.",
                        requested_items_json=["garage_estimate", "rc_copy"],
                        due_at=now + timedelta(days=7),
                        status="open",
                    )
                )

            if status_val in {"approved", "rejected", "settled"}:
                approved_amt = int(clm.get("approved_paise", 0))
                t3 = t1 + timedelta(days=3)
                db.add(
                    ClaimAssessment(
                        id=b.assessment_id,
                        claim_id=b.claim_id,
                        customer_id=b.customer_id,
                        assessment_type="surveyor_assessment",
                        assessment_source="synthetic_demo_surveyor",
                        assessment_status="completed",
                        assessed_amount_paise=approved_amt if status_val != "rejected" else 0,
                        currency="INR",
                        summary_text="Synthetic demonstration assessment.",
                        is_customer_visible=True,
                        completed_at=t3,
                    )
                )
                db.add(
                    ClaimDecision(
                        id=b.decision_id,
                        claim_id=b.claim_id,
                        customer_id=b.customer_id,
                        decision_type="approved" if status_val in {"approved", "settled"} else "rejected",
                        decided_by_type="authorized_reviewer",
                        authorized_source="synthetic_demo_reviewer",
                        customer_visible_reason=(
                            "Synthetic demo claim approved after deductible."
                            if status_val in {"approved", "settled"}
                            else "Synthetic demo claim excluded under third-party-only policy."
                        ),
                        approved_amount_paise=approved_amt if status_val in {"approved", "settled"} else 0,
                        currency="INR",
                        decision_reference=f"DEC-DEMO-{b.index:03d}",
                        decision_date=t3,
                    )
                )
                db.add(
                    ClaimEvent(
                        id=b.event_ids[2],
                        claim_id=b.claim_id,
                        customer_id=b.customer_id,
                        event_type="claim_decision_recorded",
                        previous_status="under_review",
                        new_status=status_val,
                        is_customer_visible=True,
                        description=f"Synthetic demo decision recorded: {status_val}.",
                        actor_type="staff",
                        created_at=t3 + timedelta(hours=1),
                    )
                )

            if status_val == "settled":
                approved_amt = int(clm.get("approved_paise", clm["est_paise"]))
                db.add(
                    ClaimSettlement(
                        id=b.settlement_id,
                        claim_id=b.claim_id,
                        customer_id=b.customer_id,
                        settlement_reference=f"STL-DEMO-{b.index:03d}",
                        gross_amount_paise=clm["est_paise"],
                        deductible_paise=max(0, clm["est_paise"] - approved_amt),
                        other_deductions_paise=0,
                        net_payable_paise=approved_amt,
                        currency="INR",
                        settlement_method="sandbox_neft",
                        settlement_status="settled",
                        payment_reference=f"PAY-DEMO-{b.index:03d}",
                        paid_at=t1 + timedelta(days=4),
                    )
                )

        # 5. In-app Notification (no real email/SMS/WhatsApp), Preference, Activity, Support, Grievance
        if (await db.execute(select(Notification).where(Notification.id == b.notif_id))).scalar_one_or_none() is None:
            db.add(
                Notification(
                    id=b.notif_id,
                    customer_id=b.customer_id,
                    channel="in_app",
                    event_type="demo_seed_notice",
                    dedup_key=f"demo-seed-welcome-{b.index:03d}",
                    title=f"Synthetic Demo Workspace Ready ({b.code})",
                    body=f"Scenario '{clm['accident_type']}' ({status_val}) seeded for demonstration.",
                    action_url="/dashboard",
                    delivery_status="delivered",
                )
            )

        if (await db.execute(select(NotificationPreference).where(NotificationPreference.customer_id == b.customer_id))).scalar_one_or_none() is None:
            db.add(
                NotificationPreference(
                    id=b.pref_id,
                    customer_id=b.customer_id,
                    in_app_enabled=True,
                    email_enabled=False,
                    sms_enabled=False,
                    whatsapp_enabled=False,
                )
            )

        if (await db.execute(select(CustomerActivityEvent).where(CustomerActivityEvent.id == b.activity_id))).scalar_one_or_none() is None:
            db.add(
                CustomerActivityEvent(
                    id=b.activity_id,
                    customer_id=b.customer_id,
                    event_type="claim_submitted",
                    description=f"Submitted synthetic claim {clm['number']}.",
                    related_resource_type="claim",
                    related_resource_id=b.claim_id,
                    dedup_key=f"demo-act-{b.index:03d}",
                    occurred_at=accident_at + timedelta(hours=2),
                )
            )

        if (await db.execute(select(SupportTicket).where(SupportTicket.id == b.ticket_id))).scalar_one_or_none() is None:
            db.add(
                SupportTicket(
                    id=b.ticket_id,
                    ticket_reference=f"SUP-DEMO-{b.index:03d}",
                    customer_id=b.customer_id,
                    category="claim_status",
                    subject=f"Demo inquiry for {clm['number']}",
                    description="Synthetic support inquiry for status verification.",
                    preferred_contact_method="in_app",
                    related_claim_id=b.claim_id,
                    related_policy_id=b.policy_id,
                    related_vehicle_id=b.vehicle_id,
                    status="open",
                    priority="normal",
                    idempotency_key=f"demo-ticket-{b.index:03d}",
                )
            )

        if b.index in {4, 8, 10} and (await db.execute(select(Grievance).where(Grievance.id == b.grievance_id))).scalar_one_or_none() is None:
            db.add(
                Grievance(
                    id=b.grievance_id,
                    grievance_reference=f"GRV-DEMO-{b.index:03d}",
                    customer_id=b.customer_id,
                    category="claim_delay",
                    subject=f"Synthetic escalation for {clm['number']}",
                    description="Synthetic grievance for customer escalation workflow demo.",
                    related_claim_id=b.claim_id,
                    related_policy_id=b.policy_id,
                    status="submitted",
                    priority="normal",
                    escalation_level="level_1_support",
                    idempotency_key=f"demo-grievance-{b.index:03d}",
                )
            )

    await db.commit()
    return len(bundles)


async def seed_demo_data(db_session: AsyncSession | None = None) -> int:
    app_env = os.getenv("APP_ENV", "local").strip().lower()
    if app_env != "demo":
        raise RuntimeError(
            f"Refusing to seed synthetic demo data when APP_ENV={app_env!r}. Set APP_ENV=demo explicitly."
        )

    if db_session is not None:
        return await _seed_into_session(db_session)

    factory = get_session_factory()
    async with factory() as db:
        count = await _seed_into_session(db)
    print(f"Synthetic demo data seed completed idempotently for {count} customer accounts.")
    return count


def main() -> int:
    parser = argparse.ArgumentParser(description="Seed 14 synthetic demo customers (APP_ENV=demo only).")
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
