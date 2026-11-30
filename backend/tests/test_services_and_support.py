"""Phase 7 tests: Repair Tracking, Surveyors, Garages, Roadside Assistance, Support Tickets & RLS."""

from __future__ import annotations

import hashlib
import hmac
import json
from datetime import UTC, datetime, timedelta
from pathlib import Path
from uuid import UUID, uuid4

import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.modules.dashboard.models import Claim, Policy, Vehicle
from app.modules.documents.models import Document
from app.modules.services.models import (
    Garage,
    GarageServiceItem,
    InsurerGarageNetwork,
)
from app.modules.services.state_machines import (
    DELIVERY_TRANSITIONS,
    REPAIR_JOB_TRANSITIONS,
    ROADSIDE_TRANSITIONS,
    SUPPORT_TICKET_TRANSITIONS,
    SURVEYOR_APPOINTMENT_TRANSITIONS,
    can_transition,
    haversine_km,
)
from tests.conftest import mint_test_jwt

INTERNAL_TOKEN = "local-dev-internal-token-change-in-production-32b"  # noqa: S105
MIGRATION_P7_PATH = (
    Path(__file__).resolve().parents[1]
    / "alembic"
    / "versions"
    / "20261130_0009_phase7_services_and_support.py"
)


async def _seed_customer(client: AsyncClient, email: str, phone: str) -> tuple[UUID, dict[str, str]]:
    uid = uuid4()
    token = mint_test_jwt(user_id=uid, email=email, email_verified=True, phone=phone)
    headers = {"Authorization": f"Bearer {token}"}
    r = await client.post("/api/v1/auth/session-sync", headers=headers)
    assert r.status_code == 200
    return uid, headers


async def _seed_vehicle_policy_claim(
    db_session: AsyncSession,
    customer_id: UUID,
    *,
    rsa_addon: bool = True,
) -> tuple[Vehicle, Policy, Claim]:
    now = datetime.now(UTC)
    veh = Vehicle(
        customer_id=customer_id,
        registration_number=f"KA05MN{str(uuid4().int)[:4]}",
        make="Tata",
        model="Nexon",
        manufacturing_year=2024,
    )
    db_session.add(veh)
    await db_session.flush()

    pol = Policy(
        customer_id=customer_id,
        vehicle_id=veh.id,
        policy_number=f"BAJAJ-2026-{str(uuid4().int)[:6]}",
        policy_number_masked="***5678",
        insurer_code="BAJAJ",
        insurer_name="Bajaj Allianz",
        policy_type="comprehensive",
        product_name="DriveSmart",
        source_type="verified_existing",
        status="active",
        verification_status="verified",
        information_source="authorized_insurer_api",
        idv_paise=85_000_000,
        premium_amount_paise=1_500_000,
        tax_paise=0,
        total_premium_paise=1_500_000,
        currency="INR",
        coverage_summary_json={"roadside_assist": rsa_addon},
        effective_from=now - timedelta(days=20),
        effective_to=now + timedelta(days=345),
    )
    db_session.add(pol)
    await db_session.flush()

    claim = Claim(
        claim_number=f"CLM-2026-{str(uuid4().int)[:8]}",
        customer_id=customer_id,
        vehicle_id=veh.id,
        policy_id=pol.id,
        claim_type="accident_damage",
        customer_status="under_review",
        internal_status="insurer_registered",
        accident_at=now - timedelta(days=2),
        accident_location_address="MG Road, Bengaluru",
        accident_description="Rear bumper collision",
        idempotency_key=f"clm_{uuid4().hex}",
    )
    db_session.add(claim)
    await db_session.commit()
    return veh, pol, claim


def test_phase7_state_machines_and_haversine() -> None:
    assert can_transition(REPAIR_JOB_TRANSITIONS, "awaiting_garage_assignment", "garage_assigned")
    assert not can_transition(REPAIR_JOB_TRANSITIONS, "vehicle_delivered", "repair_in_progress")
    assert can_transition(SURVEYOR_APPOINTMENT_TRANSITIONS, "requested", "confirmed")
    assert not can_transition(SURVEYOR_APPOINTMENT_TRANSITIONS, "completed", "reschedule_requested")
    assert can_transition(DELIVERY_TRANSITIONS, "ready_for_pickup", "delivered")
    assert not can_transition(DELIVERY_TRANSITIONS, "repair_not_completed", "delivered")
    assert can_transition(ROADSIDE_TRANSITIONS, "pending_dispatch", "customer_cancelled")
    assert not can_transition(ROADSIDE_TRANSITIONS, "completed", "customer_cancelled")
    assert can_transition(SUPPORT_TICKET_TRANSITIONS, "resolved", "reopened")

    dist = haversine_km(12.9716, 77.5946, 12.9352, 77.6245)
    assert 4.0 < dist < 7.0


@pytest.mark.asyncio
async def test_repair_tracking_estimates_approvals_delivery_and_idor(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    uid_a, headers_a = await _seed_customer(client, "rep.a@test.com", "+919800000101")
    _, headers_b = await _seed_customer(client, "rep.b@test.com", "+919800000102")
    _, _, claim_a = await _seed_vehicle_policy_claim(db_session, uid_a)

    # Create repair job via internal endpoint
    r_create = await client.post(
        "/api/v1/internal/services/repairs",
        json={"claim_id": str(claim_a.id), "actor_reference": "ops_staff_1"},
        headers={"X-Internal-Service-Token": INTERNAL_TOKEN},
    )
    assert r_create.status_code == 201, r_create.text
    repair_id = r_create.json()["id"]

    # Add internal-only event and customer-visible event
    r_priv = await client.post(
        f"/api/v1/internal/services/repairs/{repair_id}/status",
        json={
            "target_status": "garage_assigned",
            "description": "INTERNAL NOTE: Suspect prior denting.",
            "customer_visible": False,
            "actor_reference": "ops_staff_1",
        },
        headers={"X-Internal-Service-Token": INTERNAL_TOKEN},
    )
    assert r_priv.status_code == 200

    r_pub = await client.post(
        f"/api/v1/internal/services/repairs/{repair_id}/status",
        json={
            "target_status": "vehicle_received",
            "description": "Vehicle received at authorized garage.",
            "customer_visible": True,
            "actor_reference": "garage_mgr",
        },
        headers={"X-Internal-Service-Token": INTERNAL_TOKEN},
    )
    assert r_pub.status_code == 200

    # Add two estimate revisions -> v1 superseded, v2 pending
    e1 = await client.post(
        f"/api/v1/internal/services/repairs/{repair_id}/estimates",
        json={
            "estimate_reference": "EST-001",
            "parts_paise": 1_000_000,
            "labour_paise": 200_000,
            "tax_paise": 216_000,
        },
        headers={"X-Internal-Service-Token": INTERNAL_TOKEN},
    )
    assert e1.status_code == 201
    e2 = await client.post(
        f"/api/v1/internal/services/repairs/{repair_id}/estimates",
        json={
            "estimate_reference": "EST-002",
            "parts_paise": 1_100_000,
            "labour_paise": 200_000,
            "tax_paise": 234_000,
        },
        headers={"X-Internal-Service-Token": INTERNAL_TOKEN},
    )
    assert e2.status_code == 201
    assert e2.json()["estimate_version"] == 2

    # Approve estimate
    app_r = await client.post(
        f"/api/v1/internal/services/repairs/{repair_id}/approvals",
        json={
            "estimate_id": e2.json()["id"],
            "approval_status": "approved",
            "approved_scope": "Bumper replacement & painting",
            "approved_amount_paise": 1_534_000,
            "authorization_source": "bajaj_surveyor_desk",
            "approved_by_reference": "surv_99",
        },
        headers={"X-Internal-Service-Token": INTERNAL_TOKEN},
    )
    assert app_r.status_code == 201

    # Customer A reads repair detail -> internal note MUST NOT appear
    r_det = await client.get(f"/api/v1/customer/repairs/{repair_id}", headers=headers_a)
    assert r_det.status_code == 200
    detail = r_det.json()
    assert len(detail["estimates"]) == 2
    assert detail["estimates"][0]["estimate_status"] == "superseded"
    assert all("INTERNAL NOTE" not in ev["description"] for ev in detail["timeline"])

    # Customer B IDOR -> 404
    r_idor = await client.get(f"/api/v1/customer/repairs/{repair_id}", headers=headers_b)
    assert r_idor.status_code == 404

    # Delivery cannot be acknowledged while repair_not_completed
    r_ack_early = await client.post(
        f"/api/v1/customer/repairs/{repair_id}/delivery/acknowledge",
        json={"action": "confirm_delivered"},
        headers=headers_a,
    )
    assert r_ack_early.status_code == 409

    # Move delivery to ready_for_pickup -> customer acknowledges delivered
    await client.post(
        f"/api/v1/internal/services/repairs/{repair_id}/delivery",
        json={"delivery_status": "quality_check_pending"},
        headers={"X-Internal-Service-Token": INTERNAL_TOKEN},
    )
    await client.post(
        f"/api/v1/internal/services/repairs/{repair_id}/delivery",
        json={"delivery_status": "quality_check_completed", "quality_check_status": "passed"},
        headers={"X-Internal-Service-Token": INTERNAL_TOKEN},
    )
    await client.post(
        f"/api/v1/internal/services/repairs/{repair_id}/delivery",
        json={"delivery_status": "ready_for_pickup", "pickup_location": "Indiranagar Hub"},
        headers={"X-Internal-Service-Token": INTERNAL_TOKEN},
    )
    r_ack_ok = await client.post(
        f"/api/v1/customer/repairs/{repair_id}/delivery/acknowledge",
        json={"action": "confirm_delivered", "notes": "Collected in good condition"},
        headers=headers_a,
    )
    assert r_ack_ok.status_code == 200
    assert r_ack_ok.json()["delivery_status"] == "delivered"


@pytest.mark.asyncio
async def test_surveyor_assignment_and_appointment_reschedule_guards(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    uid_a, headers_a = await _seed_customer(client, "surv.a@test.com", "+919800000201")
    _, _, claim_a = await _seed_vehicle_policy_claim(db_session, uid_a)

    # Assign surveyor internally
    r_assign = await client.post(
        f"/api/v1/internal/services/claims/{claim_a.id}/surveyor",
        json={
            "surveyor_display_name": "R. Karthik (IRDAI Licensed)",
            "surveyor_reference": "SLA-7788",
            "organization_reference": "Independent Motor Surveyors",
        },
        headers={"X-Internal-Service-Token": INTERNAL_TOKEN},
    )
    assert r_assign.status_code == 201

    future_dt = (datetime.now(UTC) + timedelta(days=2)).isoformat()
    r_req = await client.post(
        f"/api/v1/customer/claims/{claim_a.id}/surveyor-appointment-requests",
        json={
            "preferred_scheduled_at": future_dt,
            "timezone": "Asia/Kolkata",
            "location": "Customer Residence, Koramangala",
        },
        headers=headers_a,
    )
    assert r_req.status_code == 201
    appt_id = r_req.json()["id"]

    # Duplicate appointment request blocked
    r_dup = await client.post(
        f"/api/v1/customer/claims/{claim_a.id}/surveyor-appointment-requests",
        json={
            "preferred_scheduled_at": future_dt,
            "timezone": "Asia/Kolkata",
            "location": "Koramangala",
        },
        headers=headers_a,
    )
    assert r_dup.status_code == 409
    assert r_dup.json()["error"]["code"] == "DUPLICATE_APPOINTMENT_REQUEST"

    # Confirm internally, then customer requests reschedule
    r_conf = await client.post(
        f"/api/v1/internal/services/surveyor-appointments/{appt_id}/status",
        json={"target_status": "confirmed"},
        headers={"X-Internal-Service-Token": INTERNAL_TOKEN},
    )
    assert r_conf.status_code == 200

    new_dt = (datetime.now(UTC) + timedelta(days=4)).isoformat()
    r_resched = await client.post(
        f"/api/v1/customer/surveyor-appointments/{appt_id}/reschedule-requests",
        json={"requested_scheduled_at": new_dt, "reason": "Vehicle moved to workshop"},
        headers=headers_a,
    )
    assert r_resched.status_code == 200
    assert r_resched.json()["appointment_status"] == "reschedule_requested"


@pytest.mark.asyncio
async def test_garage_locator_cashless_verification_and_nearby_search(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    _, headers = await _seed_customer(client, "gar.a@test.com", "+919800000301")
    now = datetime.now(UTC)

    g1 = Garage(
        name="Apex Cashless Motors",
        address="100ft Road, Indiranagar",
        city="Bengaluru",
        state="Karnataka",
        postal_code="560038",
        latitude=12.9784,
        longitude=77.6408,
        verified_phone="+918040001111",
        garage_status="operational",
        verification_status="network_affiliated",
        data_source="insurer_network_feed",
        last_verified_at=now,
    )
    g2 = Garage(
        name="Expired Network Workshop",
        address="Bannerghatta Road",
        city="Bengaluru",
        state="Karnataka",
        postal_code="560076",
        latitude=12.8933,
        longitude=77.5976,
        garage_status="operational",
        verification_status="directory_listed",
        data_source="public_directory",
        last_verified_at=now - timedelta(days=180),
    )
    db_session.add_all([g1, g2])
    await db_session.flush()

    db_session.add(
        GarageServiceItem(
            garage_id=g1.id,
            service_type="body_repair",
            vehicle_categories_json=["four_wheeler"],
            availability_status="available",
            source="insurer_network_feed",
            verified_at=now,
        )
    )
    db_session.add(
        InsurerGarageNetwork(
            garage_id=g1.id,
            insurer_code="BAJAJ",
            insurer_name="Bajaj Allianz",
            network_status="cashless_verified",
            eligible_product_types_json=["comprehensive"],
            vehicle_categories_json=["four_wheeler"],
            effective_from=now - timedelta(days=30),
            effective_to=now + timedelta(days=300),
            verification_source="insurer_partner_api",
            last_verified_at=now,
        )
    )
    # Expired cashless entry on g2 must NOT qualify as cashless_verified_now
    db_session.add(
        InsurerGarageNetwork(
            garage_id=g2.id,
            insurer_code="BAJAJ",
            insurer_name="Bajaj Allianz",
            network_status="cashless_verified",
            eligible_product_types_json=["comprehensive"],
            vehicle_categories_json=["four_wheeler"],
            effective_from=now - timedelta(days=365),
            effective_to=now - timedelta(days=5),
            verification_source="insurer_partner_api",
            last_verified_at=now - timedelta(days=180),
        )
    )
    await db_session.commit()

    r_cashless = await client.get(
        "/api/v1/customer/garages?insurer_code=BAJAJ&cashless_only=true",
        headers=headers,
    )
    assert r_cashless.status_code == 200
    body = r_cashless.json()
    assert body["total"] == 1
    assert body["items"][0]["name"] == "Apex Cashless Motors"
    assert body["items"][0]["cashless_eligible_for_query"] is True

    r_nearby = await client.get(
        "/api/v1/customer/garages/nearby?latitude=12.9716&longitude=77.5946&radius_km=20",
        headers=headers,
    )
    assert r_nearby.status_code == 200
    assert r_nearby.json()["total"] == 2
    assert r_nearby.json()["items"][0]["distance_km"] < r_nearby.json()["items"][1]["distance_km"]


@pytest.mark.asyncio
async def test_roadside_eligibility_idempotency_honest_pending_and_cancel(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    uid_a, headers_a = await _seed_customer(client, "rsa.a@test.com", "+919800000401")
    veh_a, pol_a, _ = await _seed_vehicle_policy_claim(db_session, uid_a, rsa_addon=True)

    # Services catalog reports unavailable live dispatch honestly
    r_svc = await client.get("/api/v1/customer/roadside-assistance/services", headers=headers_a)
    assert r_svc.status_code == 200
    assert r_svc.json()["live_dispatch_available"] is False

    idem = str(uuid4())
    payload = {
        "vehicle_id": str(veh_a.id),
        "policy_id": str(pol_a.id),
        "assistance_type": "towing",
        "location_address": "Outer Ring Road near Bellandur",
        "latitude_approx": 12.9279123,
        "longitude_approx": 77.6762456,
        "contact_phone": "+919800000401",
        "issue_description": "Engine stalled, unable to restart.",
        "obstructing_traffic": True,
    }
    r1 = await client.post(
        "/api/v1/customer/roadside-assistance/requests",
        json=payload,
        headers={**headers_a, "Idempotency-Key": idem},
    )
    assert r1.status_code == 201, r1.text
    req_data = r1.json()
    assert req_data["request_status"] == "pending_dispatch"
    assert req_data["coverage_eligibility_status"] == "included_in_policy"
    assert req_data["assignment"] is None  # No fake driver/ETA
    assert req_data["latitude_approx"] == 12.928  # Rounded for location privacy

    # Idempotent replay returns same request
    r_replay = await client.post(
        "/api/v1/customer/roadside-assistance/requests",
        json=payload,
        headers={**headers_a, "Idempotency-Key": idem},
    )
    assert r_replay.status_code == 201
    assert r_replay.json()["id"] == req_data["id"]

    # Second distinct request for same vehicle blocked while active
    r_dup_veh = await client.post(
        "/api/v1/customer/roadside-assistance/requests",
        json=payload,
        headers={**headers_a, "Idempotency-Key": str(uuid4())},
    )
    assert r_dup_veh.status_code == 409
    assert r_dup_veh.json()["error"]["code"] == "ROADSIDE_REQUEST_ACTIVE"

    # Cancel request
    r_cancel = await client.post(
        f"/api/v1/customer/roadside-assistance/requests/{req_data['id']}/cancellation-requests",
        json={"reason": "Vehicle restarted on its own"},
        headers=headers_a,
    )
    assert r_cancel.status_code == 200
    assert r_cancel.json()["request_status"] == "customer_cancelled"

    # Emergency contacts include 112 disclaimer
    r_emg = await client.get("/api/v1/customer/emergency-contacts", headers=headers_a)
    assert r_emg.status_code == 200
    assert "112" in r_emg.json()["disclaimer"]


@pytest.mark.asyncio
async def test_support_tickets_visibility_attachments_escalation_and_feedback(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    uid_a, headers_a = await _seed_customer(client, "sup.a@test.com", "+919800000501")
    uid_b, headers_b = await _seed_customer(client, "sup.b@test.com", "+919800000502")
    _, _, claim_a = await _seed_vehicle_policy_claim(db_session, uid_a)

    # Seed a clean document for A and an infected document for A
    clean_doc = Document(
        customer_id=uid_a,
        claim_id=claim_a.id,
        document_type="repair_estimate",
        original_filename="estimate.pdf",
        storage_object_key=f"verified/{uid_a}/estimate.pdf",
        content_type="application/pdf",
        file_size=1024,
        file_hash="a" * 64,
        upload_status="uploaded",
        processing_status="completed",
        verification_status="automated_checks_passed",
        malware_scan_status="clean",
    )
    infected_doc = Document(
        customer_id=uid_a,
        document_type="other",
        original_filename="virus.pdf",
        storage_object_key=f"quarantine/{uid_a}/virus.pdf",
        content_type="application/pdf",
        file_size=512,
        file_hash="b" * 64,
        upload_status="uploaded",
        processing_status="quarantined",
        verification_status="rejected",
        malware_scan_status="infected",
    )
    db_session.add_all([clean_doc, infected_doc])
    await db_session.commit()

    # Customer B cannot link Customer A's claim to a ticket
    r_bad_rel = await client.post(
        "/api/v1/customer/support/tickets",
        json={
            "category": "claim_assistance",
            "subject": "Cross-customer probe",
            "description": "Trying to reference another customer claim ID.",
            "related_claim_id": str(claim_a.id),
        },
        headers={**headers_b, "Idempotency-Key": str(uuid4())},
    )
    assert r_bad_rel.status_code == 404

    # Customer A creates ticket
    r_tkt = await client.post(
        "/api/v1/customer/support/tickets",
        json={
            "category": "garage_repair_issue",
            "subject": "Delay in bumper parts arrival",
            "description": "Garage mentioned parts are delayed by 5 days.",
            "related_claim_id": str(claim_a.id),
        },
        headers={**headers_a, "Idempotency-Key": str(uuid4())},
    )
    assert r_tkt.status_code == 201
    tkt_id = r_tkt.json()["id"]

    # Infected attachment rejected 403; clean attachment accepted 201
    r_inf = await client.post(
        f"/api/v1/customer/support/tickets/{tkt_id}/attachments",
        json={"document_id": str(infected_doc.id)},
        headers=headers_a,
    )
    assert r_inf.status_code == 403

    r_clean = await client.post(
        f"/api/v1/customer/support/tickets/{tkt_id}/attachments",
        json={"document_id": str(clean_doc.id)},
        headers=headers_a,
    )
    assert r_clean.status_code == 201

    # Internal-only staff note vs customer-visible staff reply
    await client.post(
        f"/api/v1/internal/services/support/tickets/{tkt_id}/reply",
        json={
            "message": "INTERNAL STAFF NOTE: Check SLA breach",
            "visibility": "internal_only",
            "staff_reference": "agent_01",
        },
        headers={"X-Internal-Service-Token": INTERNAL_TOKEN},
    )
    await client.post(
        f"/api/v1/internal/services/support/tickets/{tkt_id}/reply",
        json={
            "message": "We have contacted the garage for an updated ETA.",
            "visibility": "customer_visible",
            "target_status": "resolved",
            "resolution_summary": "ETA confirmed with garage.",
            "staff_reference": "agent_01",
        },
        headers={"X-Internal-Service-Token": INTERNAL_TOKEN},
    )

    r_det = await client.get(f"/api/v1/customer/support/tickets/{tkt_id}", headers=headers_a)
    assert r_det.status_code == 200
    msgs = r_det.json()["messages"]
    assert all("INTERNAL STAFF NOTE" not in m["message"] for m in msgs)
    assert any("contacted the garage" in m["message"] for m in msgs)

    # Feedback on resolved ticket
    r_fb = await client.post(
        f"/api/v1/customer/support/tickets/{tkt_id}/feedback",
        json={"rating": 5, "comment": "Quick help"},
        headers=headers_a,
    )
    assert r_fb.status_code == 200
    assert r_fb.json()["feedback_rating"] == 5

    # Cross-customer ticket read -> 404
    r_idor = await client.get(f"/api/v1/customer/support/tickets/{tkt_id}", headers=headers_b)
    assert r_idor.status_code == 404


@pytest.mark.asyncio
async def test_service_provider_webhook_hmac_and_dedup(
    client: AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("ROADSIDE_WEBHOOK_SECRET", "rsa_wh_secret_123")
    get_settings.cache_clear()
    try:
        raw = json.dumps({"event_id": "evt_rsa_001", "event_type": "dispatch.accepted"}).encode()
        bad = await client.post(
            "/api/v1/webhooks/services/roadside",
            content=raw,
            headers={"Content-Type": "application/json", "X-Provider-Signature": "bad"},
        )
        assert bad.status_code == 400

        sig = hmac.new(b"rsa_wh_secret_123", raw, hashlib.sha256).hexdigest()
        ok = await client.post(
            "/api/v1/webhooks/services/roadside",
            content=raw,
            headers={"Content-Type": "application/json", "X-Provider-Signature": sig},
        )
        assert ok.status_code == 200
        assert ok.json()["processing_status"] == "processed"

        dup = await client.post(
            "/api/v1/webhooks/services/roadside",
            content=raw,
            headers={"Content-Type": "application/json", "X-Provider-Signature": sig},
        )
        assert dup.status_code == 200
        assert dup.json()["processing_status"] == "ignored_duplicate"
    finally:
        get_settings.cache_clear()


def test_phase7_migration_contains_rls_and_internal_revokes() -> None:
    sql_py = MIGRATION_P7_PATH.read_text(encoding="utf-8")
    assert "ENABLE ROW LEVEL SECURITY" in sql_py
    assert "REVOKE ALL ON service_integration_events FROM PUBLIC, anon, authenticated" in sql_py
    assert "visibility = 'customer_visible'" in sql_py
    assert "customer_visible = true" in sql_py
