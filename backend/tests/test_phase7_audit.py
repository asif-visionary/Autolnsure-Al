"""Phase 7 Independent QA, Provider & Security Audit Tests (P7-AUD-01 through P7-AUD-08)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

import httpx
import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.rate_limit import rate_limiter
from app.modules.dashboard.models import Claim, Policy, Vehicle
from app.modules.documents.models import Document
from app.modules.services.models import Garage
from app.modules.services.providers import NominatimGeocodingProvider
from tests.conftest import mint_test_jwt

INTERNAL_TOKEN = "local-dev-internal-token-change-in-production-32b"  # noqa: S105


async def _seed_customer(client: AsyncClient, email: str, phone: str) -> tuple[UUID, dict[str, str]]:
    uid = uuid4()
    token = mint_test_jwt(user_id=uid, email=email, email_verified=True, phone=phone)
    headers = {"Authorization": f"Bearer {token}"}
    r = await client.post("/api/v1/auth/session-sync", headers=headers)
    assert r.status_code == 200
    return uid, headers


async def _seed_claim(db_session: AsyncSession, customer_id: UUID) -> tuple[Vehicle, Policy, Claim]:
    now = datetime.now(UTC)
    veh = Vehicle(
        customer_id=customer_id,
        registration_number=f"KA01XY{str(uuid4().int)[:4]}",
        make="Maruti",
        model="Baleno",
        manufacturing_year=2023,
    )
    db_session.add(veh)
    await db_session.flush()

    pol = Policy(
        customer_id=customer_id,
        vehicle_id=veh.id,
        policy_number=f"HDFC-AUD7-{str(uuid4().int)[:6]}",
        policy_number_masked="***9999",
        insurer_code="HDFC",
        insurer_name="HDFC ERGO",
        policy_type="comprehensive",
        product_name="Motor Secure",
        source_type="verified_existing",
        status="active",
        verification_status="verified",
        information_source="authorized_insurer_api",
        idv_paise=70_000_000,
        premium_amount_paise=1_200_000,
        tax_paise=0,
        total_premium_paise=1_200_000,
        currency="INR",
        effective_from=now - timedelta(days=10),
        effective_to=now + timedelta(days=355),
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
        accident_at=now - timedelta(days=1),
        accident_location_address="Indiranagar, Bengaluru",
        accident_description="Side door impact",
        idempotency_key=f"clm_{uuid4().hex}",
    )
    db_session.add(claim)
    await db_session.commit()
    return veh, pol, claim


@pytest.mark.asyncio
async def test_p7_aud_01_and_05_repair_duplicate_negative_estimate_and_cross_repair_approval(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    uid_a, _ = await _seed_customer(client, "p7aud01a@test.com", "+919700000001")
    uid_b, _ = await _seed_customer(client, "p7aud01b@test.com", "+919700000002")
    _, _, claim_a = await _seed_claim(db_session, uid_a)
    _, _, claim_b = await _seed_claim(db_session, uid_b)

    r1 = await client.post(
        "/api/v1/internal/services/repairs",
        json={"claim_id": str(claim_a.id), "actor_reference": "staff_1"},
        headers={"X-Internal-Service-Token": INTERNAL_TOKEN},
    )
    assert r1.status_code == 201
    rep_a = r1.json()["id"]

    # P7-AUD-05: Duplicate active repair job for same claim rejected
    r_dup = await client.post(
        "/api/v1/internal/services/repairs",
        json={"claim_id": str(claim_a.id), "actor_reference": "staff_1"},
        headers={"X-Internal-Service-Token": INTERNAL_TOKEN},
    )
    assert r_dup.status_code == 409
    assert r_dup.json()["error"]["code"] == "REPAIR_JOB_ALREADY_EXISTS"

    # P7-AUD-05: Discount > gross rejected 422
    r_neg = await client.post(
        f"/api/v1/internal/services/repairs/{rep_a}/estimates",
        json={
            "estimate_reference": "EST-NEG",
            "parts_paise": 1000,
            "labour_paise": 500,
            "tax_paise": 0,
            "discount_paise": 5000,
        },
        headers={"X-Internal-Service-Token": INTERNAL_TOKEN},
    )
    assert r_neg.status_code == 422
    assert r_neg.json()["error"]["code"] == "INVALID_ESTIMATE_AMOUNT"

    # P7-AUD-01: Estimate from claim B cannot be approved on claim A's repair job
    r2 = await client.post(
        "/api/v1/internal/services/repairs",
        json={"claim_id": str(claim_b.id), "actor_reference": "staff_1"},
        headers={"X-Internal-Service-Token": INTERNAL_TOKEN},
    )
    assert r2.status_code == 201
    rep_b = r2.json()["id"]

    est_b = await client.post(
        f"/api/v1/internal/services/repairs/{rep_b}/estimates",
        json={
            "estimate_reference": "EST-B",
            "parts_paise": 50_000,
            "labour_paise": 10_000,
            "tax_paise": 10_800,
        },
        headers={"X-Internal-Service-Token": INTERNAL_TOKEN},
    )
    assert est_b.status_code == 201

    r_cross_app = await client.post(
        f"/api/v1/internal/services/repairs/{rep_a}/approvals",
        json={
            "estimate_id": est_b.json()["id"],
            "approval_status": "approved",
            "approved_amount_paise": 70_800,
            "authorization_source": "insurer_desk",
            "approved_by_reference": "surv_1",
        },
        headers={"X-Internal-Service-Token": INTERNAL_TOKEN},
    )
    assert r_cross_app.status_code == 404
    assert r_cross_app.json()["error"]["code"] == "ESTIMATE_NOT_FOUND"


@pytest.mark.asyncio
async def test_p7_aud_02_support_attachment_blocks_unuploaded_deleted_and_cross_ticket_msg(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    uid_a, headers_a = await _seed_customer(client, "p7aud02@test.com", "+919700000003")

    pending_doc = Document(
        customer_id=uid_a,
        document_type="other",
        original_filename="pending.pdf",
        storage_object_key=f"quarantine/{uid_a}/pending.pdf",
        content_type="application/pdf",
        file_size=1024,
        file_hash="c" * 64,
        upload_status="upload_pending",
        processing_status="uploaded",
        verification_status="pending",
        malware_scan_status="pending",
    )
    deleted_doc = Document(
        customer_id=uid_a,
        document_type="other",
        original_filename="deleted.pdf",
        storage_object_key=f"verified/{uid_a}/deleted.pdf",
        content_type="application/pdf",
        file_size=1024,
        file_hash="d" * 64,
        upload_status="uploaded",
        processing_status="completed",
        verification_status="automated_checks_passed",
        malware_scan_status="clean",
        deleted_at=datetime.now(UTC),
    )
    clean_doc = Document(
        customer_id=uid_a,
        document_type="other",
        original_filename="clean.pdf",
        storage_object_key=f"verified/{uid_a}/clean.pdf",
        content_type="application/pdf",
        file_size=1024,
        file_hash="e" * 64,
        upload_status="uploaded",
        processing_status="completed",
        verification_status="automated_checks_passed",
        malware_scan_status="clean",
    )
    db_session.add_all([pending_doc, deleted_doc, clean_doc])
    await db_session.commit()

    t1 = await client.post(
        "/api/v1/customer/support/tickets",
        json={
            "category": "general_inquiry",
            "subject": "Ticket One",
            "description": "Testing attachment validation one.",
        },
        headers={**headers_a, "Idempotency-Key": str(uuid4())},
    )
    t2 = await client.post(
        "/api/v1/customer/support/tickets",
        json={
            "category": "general_inquiry",
            "subject": "Ticket Two",
            "description": "Testing attachment validation two.",
        },
        headers={**headers_a, "Idempotency-Key": str(uuid4())},
    )
    t1_id = t1.json()["id"]
    t2_msg_id = t2.json()["messages"][0]["id"]

    # Pending upload rejected 409
    r_pend = await client.post(
        f"/api/v1/customer/support/tickets/{t1_id}/attachments",
        json={"document_id": str(pending_doc.id)},
        headers=headers_a,
    )
    assert r_pend.status_code == 409
    assert r_pend.json()["error"]["code"] == "DOCUMENT_NOT_UPLOADED"

    # Deleted doc rejected 404
    r_del = await client.post(
        f"/api/v1/customer/support/tickets/{t1_id}/attachments",
        json={"document_id": str(deleted_doc.id)},
        headers=headers_a,
    )
    assert r_del.status_code == 404

    # Cross-ticket message_id rejected 404
    r_msg = await client.post(
        f"/api/v1/customer/support/tickets/{t1_id}/attachments",
        json={"document_id": str(clean_doc.id), "message_id": t2_msg_id},
        headers=headers_a,
    )
    assert r_msg.status_code == 404
    assert r_msg.json()["error"]["code"] == "MESSAGE_NOT_FOUND"


@pytest.mark.asyncio
async def test_p7_aud_03_deleted_vehicle_rejected_for_roadside(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    uid_a, headers_a = await _seed_customer(client, "p7aud03@test.com", "+919700000004")
    veh = Vehicle(
        customer_id=uid_a,
        registration_number=f"KA09ZZ{str(uuid4().int)[:4]}",
        make="Honda",
        model="City",
        manufacturing_year=2022,
        deleted_at=datetime.now(UTC),
    )
    db_session.add(veh)
    await db_session.commit()

    r = await client.post(
        "/api/v1/customer/roadside-assistance/requests",
        json={
            "vehicle_id": str(veh.id),
            "assistance_type": "battery",
            "location_address": "Whitefield Main Road",
            "contact_phone": "+919700000004",
            "issue_description": "Battery dead on archived vehicle",
        },
        headers={**headers_a, "Idempotency-Key": str(uuid4())},
    )
    assert r.status_code == 404


@pytest.mark.asyncio
async def test_p7_aud_04_nominatim_outage_graceful_fallback_and_nearby_rate_limit(
    client: AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    # 1. Nominatim outage returns None instead of crashing
    class FailingClient:
        def __init__(self, *args: object, **kwargs: object) -> None:
            pass

        async def __aenter__(self) -> FailingClient:
            return self

        async def __aexit__(self, *args: object) -> None:
            return None

        async def get(self, *args: object, **kwargs: object) -> object:
            raise httpx.ConnectTimeout("Nominatim unreachable")

    monkeypatch.setattr(httpx, "AsyncClient", FailingClient)
    rate_limiter.reset()
    pt = await NominatimGeocodingProvider("AutoInsureTest/1.0").geocode_postal_or_query("560001")
    assert pt is None

    # 2. Nearby endpoint enforces per-customer rate limit
    _, headers_a = await _seed_customer(client, "p7aud04@test.com", "+919700000005")
    rate_limiter.reset()
    hit_429 = False
    for _ in range(65):
        resp = await client.get(
            "/api/v1/customer/garages/nearby?latitude=12.97&longitude=77.59",
            headers=headers_a,
        )
        if resp.status_code == 429:
            hit_429 = True
            break
    rate_limiter.reset()
    assert hit_429


@pytest.mark.asyncio
async def test_p7_aud_06_07_08_rejected_garage_invalid_tz_and_unconfigured_webhook(
    client: AsyncClient, db_session: AsyncSession, monkeypatch: pytest.MonkeyPatch
) -> None:
    uid_a, headers_a = await _seed_customer(client, "p7aud06@test.com", "+919700000006")
    _, _, claim_a = await _seed_claim(db_session, uid_a)

    # P7-AUD-06: Rejected garage excluded from search
    db_session.add(
        Garage(
            name="Rejected Fraud Workshop",
            address="Hidden Lane",
            city="Bengaluru",
            state="Karnataka",
            postal_code="560001",
            garage_status="operational",
            verification_status="rejected",
            data_source="internal_audit",
        )
    )
    await db_session.commit()
    r_gar = await client.get("/api/v1/customer/garages?q=Rejected", headers=headers_a)
    assert r_gar.status_code == 200
    assert r_gar.json()["total"] == 0

    # P7-AUD-07: Invalid IANA timezone rejected 422
    future_dt = (datetime.now(UTC) + timedelta(days=2)).isoformat()
    r_tz = await client.post(
        f"/api/v1/customer/claims/{claim_a.id}/surveyor-appointment-requests",
        json={
            "preferred_scheduled_at": future_dt,
            "timezone": "Mars/Olympus_Mons",
            "location": "Koramangala",
        },
        headers=headers_a,
    )
    assert r_tz.status_code == 422
    assert r_tz.json()["error"]["code"] == "INVALID_TIMEZONE"

    # P7-AUD-08: Unknown provider -> 404; unconfigured secret -> 503
    r_unk = await client.post("/api/v1/webhooks/services/unknown_vendor", content=b"{}")
    assert r_unk.status_code == 404

    monkeypatch.setenv("ROADSIDE_WEBHOOK_SECRET", "")
    get_settings.cache_clear()
    try:
        r_unconf = await client.post("/api/v1/webhooks/services/roadside", content=b"{}")
        assert r_unconf.status_code == 503
        assert r_unconf.json()["error"]["code"] == "PROVIDER_WEBHOOK_UNAVAILABLE"
    finally:
        get_settings.cache_clear()
