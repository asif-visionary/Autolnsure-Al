"""Automated tests for 14 synthetic demo customers, dataset transformer, idempotency, and isolation."""

from __future__ import annotations

from pathlib import Path
from uuid import uuid4

import pytest
from httpx import AsyncClient
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.claims.models import (
    ClaimDecision,
    ClaimEvent,
    ClaimInformationRequest,
    ClaimSettlement,
)
from app.modules.dashboard.models import Claim, Notification, Policy, Vehicle
from app.modules.identity.models import CustomerProfile, UserRole
from scripts.demo_dataset_transformer import (
    EXCLUDED_GOVERNANCE_FILES,
    EXCLUDED_LEAKAGE_COLUMNS,
    build_customer_demo_bundles,
    load_benchmark_distributions,
)
from scripts.seed_demo_data import seed_demo_data
from tests.conftest import mint_test_jwt


def test_dataset_transformer_excludes_governance_and_leakage_columns() -> None:
    repo_root = Path(__file__).resolve().parents[2]
    dist = load_benchmark_distributions(repo_root)
    assert "Research_DUAs_Report_Q3_2026.xlsx" in dist.excluded_files
    assert "LDS_REQUEST_WORKSHEET_2026_11_12.xlsx" in dist.excluded_files
    for col in ("injury_claim", "property_claim", "vehicle_claim", "PolicyNumber"):
        assert col in EXCLUDED_LEAKAGE_COLUMNS
    assert len(EXCLUDED_GOVERNANCE_FILES) == 2
    bundles = build_customer_demo_bundles()
    assert len(bundles) == 14
    assert len({b.customer_id for b in bundles}) == 14


@pytest.mark.asyncio
async def test_seed_demo_data_refuses_production(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("APP_ENV", "production")
    with pytest.raises(RuntimeError, match="Refusing to seed synthetic demo data"):
        await seed_demo_data()


@pytest.mark.asyncio
async def test_seed_14_demo_customers_idempotent_and_isolated(
    client: AsyncClient,
    db_session: AsyncSession,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Create an unrelated non-demo customer first to verify it is never modified
    non_demo_id = uuid4()
    db_session.add(
        CustomerProfile(
            id=non_demo_id,
            first_name="Real",
            last_name="Customer",
            display_name="Real Customer",
            account_status="active",
        )
    )
    db_session.add(UserRole(user_id=non_demo_id, role="customer"))
    await db_session.commit()

    monkeypatch.setenv("APP_ENV", "demo")
    seeded_count = await seed_demo_data(db_session=db_session)
    assert seeded_count == 14

    # Rerun idempotently -> still 14 demo customers (+1 non-demo = 15 profiles)
    await seed_demo_data(db_session=db_session)

    bundles = build_customer_demo_bundles()
    demo_ids = [b.customer_id for b in bundles]

    prof_count = (
        await db_session.execute(
            select(func.count()).select_from(CustomerProfile).where(CustomerProfile.id.in_(demo_ids))
        )
    ).scalar_one()
    assert prof_count == 14

    veh_count = (
        await db_session.execute(
            select(func.count()).select_from(Vehicle).where(Vehicle.customer_id.in_(demo_ids))
        )
    ).scalar_one()
    pol_count = (
        await db_session.execute(
            select(func.count()).select_from(Policy).where(Policy.customer_id.in_(demo_ids))
        )
    ).scalar_one()
    clm_count = (
        await db_session.execute(
            select(func.count()).select_from(Claim).where(Claim.customer_id.in_(demo_ids))
        )
    ).scalar_one()
    notif_count = (
        await db_session.execute(
            select(func.count()).select_from(Notification).where(Notification.customer_id.in_(demo_ids))
        )
    ).scalar_one()

    assert veh_count == 14
    assert pol_count == 14
    assert clm_count == 14
    assert notif_count == 14

    # Verify FK integrity, chronological events, and lifecycle consistency
    for b in bundles:
        claim = (await db_session.execute(select(Claim).where(Claim.id == b.claim_id))).scalar_one()
        assert claim.customer_id == b.customer_id
        assert claim.policy_id == b.policy_id
        assert claim.vehicle_id == b.vehicle_id

        events = (
            await db_session.execute(
                select(ClaimEvent).where(ClaimEvent.claim_id == b.claim_id).order_by(ClaimEvent.created_at.asc())
            )
        ).scalars().all()
        assert len(events) >= 1
        for prev, nxt in zip(events, events[1:], strict=False):
            assert prev.created_at <= nxt.created_at

        if claim.internal_status == "settled":
            dec = (await db_session.execute(select(ClaimDecision).where(ClaimDecision.claim_id == b.claim_id))).scalar_one()
            stl = (await db_session.execute(select(ClaimSettlement).where(ClaimSettlement.claim_id == b.claim_id))).scalar_one()
            assert dec.decision_type == "approved"
            assert stl.settlement_status == "settled"
        elif claim.internal_status == "rejected":
            dec = (await db_session.execute(select(ClaimDecision).where(ClaimDecision.claim_id == b.claim_id))).scalar_one()
            stl = (await db_session.execute(select(ClaimSettlement).where(ClaimSettlement.claim_id == b.claim_id))).scalar_one_or_none()
            assert dec.decision_type == "rejected"
            assert stl is None
        elif claim.internal_status == "awaiting_documents":
            req = (await db_session.execute(select(ClaimInformationRequest).where(ClaimInformationRequest.claim_id == b.claim_id))).scalar_one()
            assert req.status == "open"

    # Non-demo customer remains intact
    non_demo_prof = (
        await db_session.execute(select(CustomerProfile).where(CustomerProfile.id == non_demo_id))
    ).scalar_one()
    assert non_demo_prof.display_name == "Real Customer"

    # Cross-customer API isolation: Customer 1 cannot read Customer 2's claim
    c1 = bundles[0]
    c2 = bundles[1]
    c1_token = mint_test_jwt(c1.customer_id, email=c1.raw["email"])
    resp_own = await client.get(
        f"/api/v1/customer/claims/{c1.claim_id}",
        headers={"Authorization": f"Bearer {c1_token}"},
    )
    assert resp_own.status_code == 200

    resp_other = await client.get(
        f"/api/v1/customer/claims/{c2.claim_id}",
        headers={"Authorization": f"Bearer {c1_token}"},
    )
    assert resp_other.status_code == 404
