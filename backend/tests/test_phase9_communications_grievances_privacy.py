"""Phase 9 Tests: Notifications, Provider Honesty, Grievances, Education, Settings & Privacy."""

import hashlib
import hmac
import json
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.modules.dashboard.models import Claim, Policy, Vehicle
from app.modules.identity.models import CustomerProfile, UserRole
from app.modules.phase9.models import GrievanceMessage
from app.modules.phase9.notifications_service import NotificationsService
from tests.conftest import mint_test_jwt


async def _seed_customer(db: AsyncSession, email: str = "p9user@example.com") -> tuple[CustomerProfile, dict[str, str]]:
    uid = uuid4()
    profile = CustomerProfile(
        id=uid,
        display_name="Phase9 Tester",
        preferred_language="en",
        account_status="active",
        onboarding_step=5,
        onboarding_completed_at=datetime.now(UTC),
    )
    db.add(profile)
    db.add(UserRole(user_id=uid, role="customer"))
    await db.commit()
    token = mint_test_jwt(user_id=uid, email=email)
    return profile, {"Authorization": f"Bearer {token}"}


@pytest.mark.asyncio
async def test_notifications_center_preferences_and_honest_provider_availability(
    client: AsyncClient, db_session: AsyncSession, monkeypatch: pytest.MonkeyPatch
) -> None:
    from app.core.config import get_settings

    monkeypatch.setenv("EMAIL_PROVIDER_MODE", "unavailable")
    monkeypatch.setenv("SMS_PROVIDER_MODE", "unavailable")
    monkeypatch.setenv("WHATSAPP_PROVIDER_MODE", "unavailable")
    get_settings.cache_clear()
    try:
        profile, headers = await _seed_customer(db_session)

        # Dispatch in-app (delivered) + email/sms (unavailable when unconfigured)
        service = NotificationsService(db_session)
        await service.dispatch_customer_notification(
            customer_id=profile.id,
            event_type="claim_status_updated",
            category="claims",
            dedup_key="claim_1_submitted",
            title="Claim submitted",
            body="Your claim has been submitted.",
            why_received_reason="Triggered by claim submission.",
            is_critical=True,
            channels=("in_app", "email", "sms"),
        )

        res = await client.get("/api/v1/customer/notifications", headers=headers)
        assert res.status_code == 200
        data = res.json()
        assert data["unread_count"] == 1
        assert data["total_count"] == 1
        assert data["items"][0]["why_received_reason"] == "Triggered by claim submission."

        # External channels must honestly report unavailable
        avail = {c["channel"]: c for c in data["channel_availability"]}
        assert avail["in_app"]["configured"] is True
        assert avail["email"]["status"] == "unavailable"
        assert avail["sms"]["status"] == "unavailable"
        assert avail["whatsapp"]["status"] == "unavailable"
    finally:
        monkeypatch.undo()
        get_settings.cache_clear()

    notif_id = data["items"][0]["id"]
    detail_res = await client.get(f"/api/v1/customer/notifications/{notif_id}", headers=headers)
    assert detail_res.status_code == 200
    assert detail_res.json()["why_received_reason"] == "Triggered by claim submission."

    # Mark all read
    mark_res = await client.post("/api/v1/customer/notifications/mark-all-read", headers=headers)
    assert mark_res.status_code == 200
    assert mark_res.json()["marked_count"] == 1

    # Preferences update
    pref_res = await client.patch(
        "/api/v1/customer/notifications/preferences",
        headers=headers,
        json={"marketing_updates": True, "quiet_hours_start": "22:00", "quiet_hours_end": "07:00"},
    )
    assert pref_res.status_code == 200
    assert pref_res.json()["marketing_updates"] is True
    assert pref_res.json()["quiet_hours_start"] == "22:00"


@pytest.mark.asyncio
async def test_notification_webhook_signature_and_deduplication(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    payload = {"event_id": "evt_001", "event_type": "delivered", "provider_message_id": "msg_1"}
    raw = json.dumps(payload).encode("utf-8")

    # Invalid signature must be rejected
    bad_res = await client.post(
        "/api/v1/webhooks/notifications/resend",
        content=raw,
        headers={"Content-Type": "application/json", "X-Notification-Signature": "sha256=deadbeef"},
    )
    assert bad_res.status_code == 401

    secret = get_settings().notification_webhook_secret
    sig = hmac.new(secret.encode("utf-8"), raw, hashlib.sha256).hexdigest()

    ok_res = await client.post(
        "/api/v1/webhooks/notifications/resend",
        content=raw,
        headers={"Content-Type": "application/json", "X-Notification-Signature": f"sha256={sig}"},
    )
    assert ok_res.status_code == 200
    assert ok_res.json()["status"] == "processed"

    dup_res = await client.post(
        "/api/v1/webhooks/notifications/resend",
        content=raw,
        headers={"Content-Type": "application/json", "X-Notification-Signature": f"sha256={sig}"},
    )
    assert dup_res.status_code == 200
    assert dup_res.json()["status"] == "duplicate_ignored"


@pytest.mark.asyncio
async def test_grievances_lifecycle_idor_and_visibility_split(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    p1, h1 = await _seed_customer(db_session, "grv1@example.com")
    _, h2 = await _seed_customer(db_session, "grv2@example.com")

    create_res = await client.post(
        "/api/v1/customer/grievances",
        headers=h1,
        json={
            "category": "claim_delay",
            "subject": "Claim assessment delayed over 10 days",
            "description": "My vehicle claim has been pending surveyor review for 10 days without update.",
            "priority": "high",
            "idempotency_key": "idem-grv-001",
        },
    )
    assert create_res.status_code == 201
    grv = create_res.json()
    grv_id = grv["id"]
    assert grv["external_insurer_status"] == "not_configured"
    assert grv["escalation_level"] == "level_1_support"

    # Inject an internal_only staff note directly in DB — customer must NEVER see it
    db_session.add(
        GrievanceMessage(
            grievance_id=p1.id.__class__(grv_id),
            customer_id=p1.id,
            sender_type="staff",
            sender_reference="internal_officer_1",
            message="INTERNAL FRAUD FLAG OR RESERVE NOTE - DO NOT EXPOSE",
            visibility="internal_only",
        )
    )
    await db_session.commit()

    # Cross-customer IDOR must return 404
    idor_res = await client.get(f"/api/v1/customer/grievances/{grv_id}", headers=h2)
    assert idor_res.status_code == 404

    # Customer detail must exclude internal_only message
    detail_res = await client.get(f"/api/v1/customer/grievances/{grv_id}", headers=h1)
    assert detail_res.status_code == 200
    messages = detail_res.json()["messages"]
    assert all("INTERNAL FRAUD FLAG" not in m["message"] for m in messages)

    # Escalate L1 -> L2
    esc_res = await client.post(
        f"/api/v1/customer/grievances/{grv_id}/escalate",
        headers=h1,
        json={"reason": "No response received within 7 days of initial filing."},
    )
    assert esc_res.status_code == 200
    assert esc_res.json()["status"] == "escalated"
    assert esc_res.json()["escalation_level"] == "level_2_grievance_officer"


@pytest.mark.asyncio
async def test_education_glossary_guidance_and_policy_comparison_ownership(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    p1, h1 = await _seed_customer(db_session, "edu1@example.com")
    p2, _ = await _seed_customer(db_session, "edu2@example.com")

    v1 = Vehicle(
        customer_id=p1.id,
        registration_number="TN01AB1234",
        make="Hyundai",
        model="i20",
        manufacturing_year=2023,
        fuel_type="petrol",
        vehicle_category="private_car",
    )
    v2 = Vehicle(
        customer_id=p2.id,
        registration_number="TN02CD5678",
        make="Maruti",
        model="Swift",
        manufacturing_year=2022,
        fuel_type="petrol",
        vehicle_category="private_car",
    )
    db_session.add_all([v1, v2])
    await db_session.flush()

    now = datetime.now(UTC)
    pol1 = Policy(
        customer_id=p1.id,
        vehicle_id=v1.id,
        policy_number="POL-CMP-1",
        insurer_code="ACKO",
        insurer_name="Acko General",
        policy_type="comprehensive",
        status="active",
        idv_paise=65000000,
        total_premium_paise=1450000,
        effective_from=now - timedelta(days=30),
        effective_to=now + timedelta(days=335),
    )
    pol2 = Policy(
        customer_id=p1.id,
        vehicle_id=v1.id,
        policy_number="POL-CMP-2",
        insurer_code="HDFC",
        insurer_name="HDFC ERGO",
        policy_type="third_party",
        status="expired",
        idv_paise=0,
        total_premium_paise=420000,
        effective_from=now - timedelta(days=400),
        effective_to=now - timedelta(days=35),
    )
    pol_other = Policy(
        customer_id=p2.id,
        vehicle_id=v2.id,
        policy_number="POL-OTHER",
        insurer_code="ICICI",
        insurer_name="ICICI Lombard",
        policy_type="comprehensive",
        status="active",
        idv_paise=50000000,
        total_premium_paise=1200000,
        effective_from=now - timedelta(days=10),
        effective_to=now + timedelta(days=355),
    )
    db_session.add_all([pol1, pol2, pol_other])
    await db_session.commit()

    glossary_res = await client.get("/api/v1/education/glossary?q=IDV")
    assert glossary_res.status_code == 200
    assert any(e["slug"] == "idv" for e in glossary_res.json())

    guidance_res = await client.get("/api/v1/education/accident-guidance")
    assert guidance_res.status_code == 200
    assert len(guidance_res.json()) >= 3

    # Compare own policies succeeds
    cmp_ok = await client.post(
        "/api/v1/customer/education/policy-compare",
        headers=h1,
        json={"policy_ids": [str(pol1.id), str(pol2.id)]},
    )
    assert cmp_ok.status_code == 200
    assert len(cmp_ok.json()["items"]) == 2

    # Comparing another customer's policy must return 404
    cmp_idor = await client.post(
        "/api/v1/customer/education/policy-compare",
        headers=h1,
        json={"policy_ids": [str(pol1.id), str(pol_other.id)]},
    )
    assert cmp_idor.status_code == 404


@pytest.mark.asyncio
async def test_settings_privacy_and_account_deletion_holds(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    p1, h1 = await _seed_customer(db_session, "priv1@example.com")
    v1 = Vehicle(
        customer_id=p1.id,
        registration_number="TN09XY9999",
        make="Tata",
        model="Nexon",
        manufacturing_year=2024,
        fuel_type="ev",
        vehicle_category="private_car",
    )
    db_session.add(v1)
    await db_session.flush()

    now = datetime.now(UTC)
    active_pol = Policy(
        customer_id=p1.id,
        vehicle_id=v1.id,
        policy_number="POL-HOLD-1",
        insurer_code="TATA",
        insurer_name="Tata AIG",
        policy_type="comprehensive",
        status="active",
        idv_paise=90000000,
        total_premium_paise=1900000,
        effective_from=now - timedelta(days=10),
        effective_to=now + timedelta(days=355),
    )
    db_session.add(active_pol)
    await db_session.flush()

    open_claim = Claim(
        customer_id=p1.id,
        policy_id=active_pol.id,
        vehicle_id=v1.id,
        claim_number="CLM-HOLD-1",
        customer_status="submitted",
        internal_status="submitted",
        accident_at=now - timedelta(days=1),
        idempotency_key="clm-hold-idem",
    )
    db_session.add(open_claim)
    await db_session.commit()

    # Settings update syncs preferred_language
    set_res = await client.patch(
        "/api/v1/customer/settings",
        headers=h1,
        json={"preferred_language": "ta", "text_size": "large", "high_contrast": True},
    )
    assert set_res.status_code == 200
    assert set_res.json()["preferred_language"] == "ta"
    assert set_res.json()["high_contrast"] is True

    # Data export request
    exp_res = await client.post(
        "/api/v1/customer/privacy/requests",
        headers=h1,
        json={"request_type": "data_export", "reason": "Personal copy"},
    )
    assert exp_res.status_code == 201
    assert exp_res.json()["status"] == "completed"

    # Deletion request must enter on_hold with active_policy and open_claim holds
    del_res = await client.post(
        "/api/v1/customer/privacy/deletion-request",
        headers=h1,
        json={"reason": "No longer using platform", "confirm_phrase": "DELETE MY ACCOUNT"},
    )
    assert del_res.status_code == 201
    del_data = del_res.json()
    assert del_data["status"] == "on_hold"
    hold_types = {h["hold_type"] for h in del_data["holds"]}
    assert "active_policy" in hold_types
    assert "open_claim" in hold_types

    # Cancel deletion request
    cancel_res = await client.post(
        f"/api/v1/customer/privacy/deletion-request/{del_data['id']}/cancel",
        headers=h1,
    )
    assert cancel_res.status_code == 200
    assert cancel_res.json()["status"] == "cancelled"
