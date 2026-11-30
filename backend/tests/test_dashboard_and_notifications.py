"""Phase 2 Backend Tests: Dashboard Aggregation, Renewal Boundaries, Activities, Notifications & IDOR."""

from datetime import UTC, datetime, timedelta
from unittest.mock import patch
from uuid import uuid4

from httpx import AsyncClient
from sqlalchemy import event
from sqlalchemy.exc import OperationalError
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.dashboard.models import (
    Claim,
    CustomerActivityEvent,
    Notification,
    Policy,
    Vehicle,
)
from tests.conftest import mint_test_jwt


async def _seed_customer(client: AsyncClient, *, email: str, phone: str | None = None) -> tuple[str, dict[str, str]]:
    uid = uuid4()
    token = mint_test_jwt(user_id=uid, email=email, email_verified=True, phone=phone)
    headers = {"Authorization": f"Bearer {token}"}
    resp = await client.post("/api/v1/auth/session-sync", headers=headers)
    assert resp.status_code == 200
    return str(uid), headers


async def test_dashboard_empty_new_customer_returns_real_zeroes_and_honest_actions(
    client: AsyncClient,
) -> None:
    _, headers = await _seed_customer(client, email="newcust@example.com")
    resp = await client.get("/api/v1/customer/dashboard", headers=headers)
    assert resp.status_code == 200
    assert "no-store" in resp.headers.get("cache-control", "")
    data = resp.json()

    assert data["statistics"] == {
        "active_policy_count": 0,
        "vehicle_count": 0,
        "total_claim_count": 0,
        "pending_claim_count": 0,
        "policy_link_request_count": 0,
        "verified_policy_link_count": 0,
    }
    assert data["active_policies"] == []
    assert data["renewal_reminders"] == []
    assert data["recent_activities"] == []
    assert data["notifications_preview"]["unread_count"] == 0
    assert data["notifications_preview"]["items"] == []
    assert data["section_states"]["active_policies"] == "empty"
    assert data["section_states"]["notifications_preview"] == "empty"
    assert data["account_overview"]["profile_completion"]["is_complete"] is False
    # Verify optional avatar/DOB are NOT counted in mandatory profile fields
    req_fields = {f["field"] for f in data["account_overview"]["profile_completion"]["missing_fields"]}
    assert "avatar_path" not in req_fields
    assert "date_of_birth" not in req_fields
    # Implemented phases are available; future phases are honestly marked unavailable
    by_id = {a["action_id"]: a for a in data["quick_actions"]}
    assert by_id["manage_profile"]["available"] is True
    assert by_id["submit_claim"]["available"] is True
    assert by_id["track_claims"]["available"] is True
    assert by_id["pay_premium"]["available"] is False
    assert "Phase 6" in (by_id["pay_premium"]["disabled_reason"] or "")


async def test_dashboard_aggregation_filters_demo_cancelled_fraud_and_isolates_customers(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    uid_a_str, headers_a = await _seed_customer(client, email="cust.a@example.com", phone="+919876543201")
    uid_b_str, headers_b = await _seed_customer(client, email="cust.b@example.com", phone="+919876543202")
    from uuid import UUID

    uid_a, uid_b = UUID(uid_a_str), UUID(uid_b_str)
    now = datetime.now(UTC)

    veh_a1 = Vehicle(
        customer_id=uid_a,
        registration_number="TN09AB1234",
        make="Hyundai",
        model="Creta",
        manufacturing_year=2023,
        fuel_type="petrol",
        vehicle_category="private_car",
        verification_status="partner_verified",
    )
    veh_a2 = Vehicle(
        customer_id=uid_a,
        registration_number="TN09DELETED",
        make="Maruti",
        model="Swift",
        manufacturing_year=2020,
        deleted_at=now,
    )
    veh_b1 = Vehicle(
        customer_id=uid_b,
        registration_number="KA01XY9999",
        make="Tata",
        model="Nexon",
        manufacturing_year=2024,
    )
    db_session.add_all([veh_a1, veh_a2, veh_b1])
    await db_session.flush()

    # Policies for Customer A:
    # 1. Verified active policy expiring in 5 days (urgent reminder + active count +1)
    p_active_urgent = Policy(
        customer_id=uid_a,
        vehicle_id=veh_a1.id,
        policy_number="POL-VERIFIED-9001",
        insurer_code="ICICI",
        insurer_name="ICICI Lombard",
        policy_type="comprehensive",
        source_type="verified_existing",
        status="expiring_soon",
        idv_paise=950_000_00,
        premium_amount_paise=18_500_00,
        effective_from=now - timedelta(days=360),
        effective_to=now + timedelta(days=5),
    )
    # 2. Cancelled policy -> excluded from active count and reminders
    p_cancelled = Policy(
        customer_id=uid_a,
        vehicle_id=veh_a1.id,
        policy_number="POL-CANCEL-9002",
        insurer_code="ICICI",
        insurer_name="ICICI Lombard",
        policy_type="third_party",
        source_type="verified_existing",
        status="cancelled",
        cancelled_at=now - timedelta(days=10),
        effective_from=now - timedelta(days=100),
        effective_to=now + timedelta(days=200),
    )
    # 3. Demo sandbox policy -> MUST NOT count as active coverage!
    p_demo = Policy(
        customer_id=uid_a,
        vehicle_id=veh_a1.id,
        policy_number="POL-DEMO-9003",
        insurer_code="DEMO",
        insurer_name="Sandbox Demo Insurer",
        policy_type="comprehensive",
        source_type="demonstration_sandbox",
        status="active",
        effective_from=now - timedelta(days=20),
        effective_to=now + timedelta(days=340),
    )
    # 4. Already expired policy (2 days ago) -> excluded from active count, surfaces in expired reminders
    p_expired = Policy(
        customer_id=uid_a,
        vehicle_id=veh_a1.id,
        policy_number="POL-EXP-9004",
        insurer_code="HDFC",
        insurer_name="HDFC ERGO",
        policy_type="comprehensive",
        source_type="partner_live",
        status="expired",
        effective_from=now - timedelta(days=367),
        effective_to=now - timedelta(days=2),
    )
    # 5. Customer B active policy -> MUST NEVER appear in A's dashboard
    p_b = Policy(
        customer_id=uid_b,
        vehicle_id=veh_b1.id,
        policy_number="POL-CUSTB-8888",
        insurer_code="ACKO",
        insurer_name="Acko General",
        policy_type="comprehensive",
        source_type="partner_live",
        status="active",
        effective_from=now - timedelta(days=10),
        effective_to=now + timedelta(days=350),
    )
    db_session.add_all([p_active_urgent, p_cancelled, p_demo, p_expired, p_b])
    await db_session.flush()

    # Claims for Customer A:
    # 1. Pending claim internally flagged for fraud -> customer_status='under_review', NEVER leak fraud_review_flagged
    c_pending_fraud = Claim(
        claim_number="CLM-2026-000001",
        customer_id=uid_a,
        policy_id=p_active_urgent.id,
        vehicle_id=veh_a1.id,
        internal_status="fraud_review_pending",
        customer_status="under_review",
        accident_at=now - timedelta(days=3),
        fraud_review_flagged=True,
    )
    # 2. Settled terminal claim -> counts in total, NOT pending
    c_settled = Claim(
        claim_number="CLM-2026-000002",
        customer_id=uid_a,
        policy_id=p_expired.id,
        vehicle_id=veh_a1.id,
        internal_status="settled",
        customer_status="settled",
        accident_at=now - timedelta(days=90),
        fraud_review_flagged=False,
    )
    # 3. Customer B claim -> isolated
    c_b = Claim(
        claim_number="CLM-2026-999999",
        customer_id=uid_b,
        policy_id=p_b.id,
        vehicle_id=veh_b1.id,
        internal_status="submitted",
        customer_status="submitted",
        accident_at=now - timedelta(days=1),
    )
    db_session.add_all([c_pending_fraud, c_settled, c_b])

    # Notifications + Activities
    n_a1 = Notification(
        customer_id=uid_a,
        channel="in_app",
        event_type="renewal_reminder",
        dedup_key="rem-1",
        title="Policy Expiring Soon",
        body="Your ICICI Lombard policy expires in 5 days.",
        action_url="/policy-links",
    )
    n_b1 = Notification(
        customer_id=uid_b,
        channel="in_app",
        event_type="claim_update",
        dedup_key="b-1",
        title="Customer B Secret",
        body="Private B notice",
    )
    act_a1 = CustomerActivityEvent(
        customer_id=uid_a,
        event_type="claim_submitted",
        description="Submitted claim CLM-2026-000001.",
        related_resource_type="claim",
        related_resource_id=c_pending_fraud.id,
        occurred_at=now - timedelta(hours=1),
    )
    act_b1 = CustomerActivityEvent(
        customer_id=uid_b,
        event_type="profile_updated",
        description="Customer B updated address.",
        occurred_at=now,
    )
    db_session.add_all([n_a1, n_b1, act_a1, act_b1])
    await db_session.commit()

    # Count SQL queries executed by GET /customer/dashboard (must remain bounded, zero N+1)
    query_count = 0

    def _count_queries(*_args: object) -> None:
        nonlocal query_count
        query_count += 1

    sync_engine = db_session.get_bind()
    event.listen(sync_engine, "before_cursor_execute", _count_queries)
    try:
        resp = await client.get("/api/v1/customer/dashboard", headers=headers_a)
    finally:
        event.remove(sync_engine, "before_cursor_execute", _count_queries)

    assert resp.status_code == 200
    assert query_count <= 8  # Profile, role check, 1 aggregate stats query, policies join, activities, notifs
    raw_text = resp.text
    assert "fraud_review_flagged" not in raw_text
    assert "POL-CUSTB-8888" not in raw_text
    assert "Customer B" not in raw_text

    data = resp.json()
    assert data["statistics"]["active_policy_count"] == 1  # excludes cancelled, demo, expired, and B
    assert data["statistics"]["vehicle_count"] == 1  # excludes soft-deleted veh_a2 and B
    assert data["statistics"]["total_claim_count"] == 2
    assert data["statistics"]["pending_claim_count"] == 1

    reminders = {r["masked_policy_number"]: r for r in data["renewal_reminders"]}
    assert "*************9001" in reminders
    assert reminders["*************9001"]["reminder_category"] == "urgent"
    assert "********9004" in reminders
    assert reminders["********9004"]["reminder_category"] == "expired"
    assert not any(k.endswith("9002") for k in reminders)  # cancelled excluded

    # Notification mark-read & cross-customer IDOR test
    assert data["notifications_preview"]["unread_count"] == 1
    mark_other = await client.patch(f"/api/v1/customer/notifications/{n_b1.id}/read", headers=headers_a)
    assert mark_other.status_code == 404

    mark_own = await client.patch(f"/api/v1/customer/notifications/{n_a1.id}/read", headers=headers_a)
    assert mark_own.status_code == 200
    assert mark_own.json()["unread_count"] == 0
    assert mark_own.json()["notification"]["read_status"] == "read"

    # Customer B sees only B's dashboard
    resp_b = await client.get("/api/v1/customer/dashboard", headers=headers_b)
    assert resp_b.status_code == 200
    assert resp_b.json()["statistics"]["active_policy_count"] == 1
    assert resp_b.json()["statistics"]["vehicle_count"] == 1
    assert "POL-VERIFIED-9001" not in resp_b.text


async def test_activity_feed_cursor_pagination_filters_and_partial_failure_resilience(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    uid_str, headers = await _seed_customer(client, email="pager@example.com")
    from uuid import UUID

    uid = UUID(uid_str)
    base = datetime.now(UTC)
    for idx in range(5):
        db_session.add(
            CustomerActivityEvent(
                customer_id=uid,
                event_type="profile_updated" if idx % 2 == 0 else "policy_linked",
                description=f"Activity item {idx}",
                occurred_at=base - timedelta(minutes=idx),
            )
        )
    await db_session.commit()

    page1 = await client.get("/api/v1/customer/activities?limit=2", headers=headers)
    assert page1.status_code == 200
    p1 = page1.json()
    assert len(p1["items"]) == 2
    assert p1["has_more"] is True
    assert p1["next_cursor"] is not None

    page2 = await client.get(
        f"/api/v1/customer/activities?limit=2&cursor={p1['next_cursor']}",
        headers=headers,
    )
    assert page2.status_code == 200
    p2 = page2.json()
    assert len(p2["items"]) == 2
    assert p1["items"][0]["activity_id"] != p2["items"][0]["activity_id"]

    # Invalid cursor & date range rejected cleanly
    assert (await client.get("/api/v1/customer/activities?cursor=bad!!", headers=headers)).status_code == 400
    assert (
        await client.get(
            "/api/v1/customer/activities?date_from=2026-12-05T00:00:00Z&date_to=2026-12-01T00:00:00Z",
            headers=headers,
        )
    ).status_code == 422

    # Partial failure isolation: notifications DB failure does not zero out unread_count or crash dashboard
    with patch(
        "app.modules.dashboard.repository.DashboardRepository.get_notifications_preview",
        side_effect=OperationalError("stmt", {}, Exception("db glitch")),
    ):
        partial = await client.get("/api/v1/customer/dashboard", headers=headers)
    assert partial.status_code == 200
    body = partial.json()
    assert body["section_states"]["notifications_preview"] == "unavailable"
    assert body["notifications_preview"] is None
    assert "statistics" in body and body["statistics"] is not None


async def test_historical_expired_policies_do_not_truncate_active_policies(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    uid_str, headers = await _seed_customer(client, email="manypol@example.com")
    from uuid import UUID

    uid = UUID(uid_str)
    now = datetime.now(UTC)
    veh = Vehicle(
        customer_id=uid,
        registration_number="TN09MANY01",
        make="Tata",
        model="Harrier",
        manufacturing_year=2024,
    )
    db_session.add(veh)
    await db_session.flush()

    # 28 historical expired policies + 2 live verified policies + 1 expired expiring_soon anomaly
    for i in range(28):
        db_session.add(
            Policy(
                customer_id=uid,
                vehicle_id=veh.id,
                policy_number=f"OLD-EXP-{i:03d}",
                insurer_code="ICICI",
                insurer_name="ICICI Lombard",
                policy_type="comprehensive",
                source_type="verified_existing",
                status="expired",
                effective_from=now - timedelta(days=400 + i),
                effective_to=now - timedelta(days=30 + i),
            )
        )
    db_session.add(
        Policy(
            customer_id=uid,
            vehicle_id=veh.id,
            policy_number="ACT-LIVE-001",
            insurer_code="ACKO",
            insurer_name="Acko General",
            policy_type="comprehensive",
            source_type="partner_live",
            status="active",
            effective_from=now - timedelta(days=10),
            effective_to=now + timedelta(days=355),
        )
    )
    db_session.add(
        Policy(
            customer_id=uid,
            vehicle_id=veh.id,
            policy_number="ACT-LIVE-002",
            insurer_code="HDFC",
            insurer_name="HDFC ERGO",
            policy_type="third_party",
            source_type="verified_existing",
            status="expiring_soon",
            effective_from=now - timedelta(days=350),
            effective_to=now + timedelta(days=10),
        )
    )
    db_session.add(
        Policy(
            customer_id=uid,
            vehicle_id=veh.id,
            policy_number="STALE-EXP-003",
            insurer_code="HDFC",
            insurer_name="HDFC ERGO",
            policy_type="third_party",
            source_type="verified_existing",
            status="expiring_soon",
            effective_from=now - timedelta(days=366),
            effective_to=now - timedelta(days=1),
        )
    )
    await db_session.commit()

    resp = await client.get("/api/v1/customer/dashboard", headers=headers)
    assert resp.status_code == 200
    data = resp.json()
    assert data["statistics"]["active_policy_count"] == 2
    assert len(data["active_policies"]) == 2
    active_nums = {p["masked_policy_number"] for p in data["active_policies"]}
    assert not any(k.endswith("003") for k in active_nums)
