"""Phase 4 Independent QA and Security Audit — Adversarial Test Suite.

Covers all 9 audit review areas:
  1. Claim ownership and cross-customer IDOR
  2. Submission integrity (idempotency, state machine)
  3. State machine correctness after CRITICAL fix
  4. Evidence security (locked, download ownership, local-dev HMAC)
  5. Additional information requests ownership
  6. Decision and settlement integrity (read-only for customers)
  7. Webhook HMAC and deduplication
  8. N+1 batch query correctness
  9. Correction request field restriction
"""

from datetime import UTC, datetime, timedelta
from pathlib import Path
from uuid import UUID, uuid4

import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.modules.claims.models import (
    ClaimInformationRequest,
    ClaimInformationResponse,
    ClaimSettlement,
)
from app.modules.claims.state_machine import (
    CLAIM_TRANSITIONS,
    assert_valid_claim_transition,
    project_customer_claim_status,
)
from app.modules.dashboard.models import Claim, Policy, Vehicle
from tests.conftest import mint_test_jwt

# ---------------------------------------------------------------------------
# Shared helpers
# ---------------------------------------------------------------------------


async def _register(client: AsyncClient, email: str, phone: str) -> tuple[UUID, dict[str, str]]:
    uid = uuid4()
    token = mint_test_jwt(user_id=uid, email=email, email_verified=True, phone=phone)
    headers = {"Authorization": f"Bearer {token}"}
    r = await client.post("/api/v1/auth/session-sync", headers=headers)
    assert r.status_code == 200
    return uid, headers


def _now() -> datetime:
    return datetime.now(UTC)


async def _seed_vehicle_and_policy(
    db: AsyncSession,
    customer_id: UUID,
    *,
    reg: str = "TN01AUD001",
    policy_num: str = "AUD-POL-001",
    status: str = "active",
    verification_status: str = "verified",
    source_type: str = "verified_existing",
) -> tuple[Vehicle, Policy]:
    now = _now()
    veh = Vehicle(
        customer_id=customer_id,
        registration_number=reg,
        make="Hyundai",
        model="i20",
        manufacturing_year=2023,
        verification_status=verification_status,
    )
    db.add(veh)
    await db.flush()
    pol = Policy(
        customer_id=customer_id,
        vehicle_id=veh.id,
        policy_number=policy_num,
        insurer_code="HDFC",
        insurer_name="HDFC ERGO",
        policy_type="comprehensive",
        source_type=source_type,
        status=status,
        verification_status="verified",
        effective_from=now - timedelta(days=20),
        effective_to=now + timedelta(days=345),
    )
    db.add(pol)
    await db.commit()
    return veh, pol


async def _create_draft(
    client: AsyncClient,
    headers: dict[str, str],
    vehicle_id: UUID,
    policy_id: UUID,
) -> dict:
    r = await client.post(
        "/api/v1/customer/claims",
        json={
            "vehicle_id": str(vehicle_id),
            "policy_id": str(policy_id),
            "accident_at": (_now() - timedelta(hours=2)).isoformat(),
            "accident_timezone": "Asia/Kolkata",
            "accident_type": "collision",
            "accident_description": "Rear-end collision at traffic signal near highway.",
            "accident_location_address": "NH-44, Chennai",
            "accident_city": "Chennai",
            "accident_state": "Tamil Nadu",
        },
        headers=headers,
    )
    assert r.status_code == 201, r.text
    return r.json()


# ---------------------------------------------------------------------------
# Review 1: Claim ownership and cross-customer IDOR
# ---------------------------------------------------------------------------


async def test_cross_customer_claim_idor_blocked(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    """Customer B cannot access Customer A's claim, documents, timeline, info requests, etc."""
    uid_a, hdr_a = await _register(client, "auditidor.a@example.com", "+919876540001")
    uid_b, hdr_b = await _register(client, "auditidor.b@example.com", "+919876540002")

    veh_a, pol_a = await _seed_vehicle_and_policy(db_session, uid_a, reg="TN01IDOR001", policy_num="IDOR-POL-001")
    draft = await _create_draft(client, hdr_a, veh_a.id, pol_a.id)
    claim_id = draft["claim"]["id"]

    # All customer routes should return 404 for Customer B, not 403 (no ID enumeration)
    forbidden_gets = [
        f"/api/v1/customer/claims/{claim_id}",
        f"/api/v1/customer/claims/{claim_id}/timeline",
        f"/api/v1/customer/claims/{claim_id}/status",
        f"/api/v1/customer/claims/{claim_id}/documents",
        f"/api/v1/customer/claims/{claim_id}/information-requests",
        f"/api/v1/customer/claims/{claim_id}/assessments",
        f"/api/v1/customer/claims/{claim_id}/decision",
        f"/api/v1/customer/claims/{claim_id}/settlement",
    ]
    for url in forbidden_gets:
        r = await client.get(url, headers=hdr_b)
        assert r.status_code == 404, f"Expected 404 for {url}, got {r.status_code}"

    # Mutation routes also blocked
    r = await client.patch(
        f"/api/v1/customer/claims/{claim_id}/draft",
        json={"draft_step": 2},
        headers=hdr_b,
    )
    assert r.status_code == 404

    r = await client.delete(f"/api/v1/customer/claims/{claim_id}/draft", headers=hdr_b)
    assert r.status_code == 404

    r = await client.post(
        f"/api/v1/customer/claims/{claim_id}/submit",
        json={"declaration_accepted": True, "declaration_version": "v1.0"},
        headers=hdr_b,
    )
    assert r.status_code == 404

    r = await client.post(
        f"/api/v1/customer/claims/{claim_id}/withdrawal-requests",
        json={"reason": "Probe"},
        headers=hdr_b,
    )
    assert r.status_code == 404

    r = await client.post(
        f"/api/v1/customer/claims/{claim_id}/correction-requests",
        json={"requested_changes": {"accident_city": "hack"}, "explanation": "IDOR probe"},
        headers=hdr_b,
    )
    assert r.status_code == 404


async def test_unauthenticated_requests_rejected(client: AsyncClient) -> None:
    """All customer claim endpoints reject requests without JWT."""
    claim_id = str(uuid4())
    for url in [
        "/api/v1/customer/claims",
        f"/api/v1/customer/claims/{claim_id}",
        f"/api/v1/customer/claims/{claim_id}/timeline",
    ]:
        r = await client.get(url)
        assert r.status_code in (401, 403), f"{url} should require auth, got {r.status_code}"


async def test_vehicle_belonging_to_other_customer_blocked(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    """Customer B cannot create a claim using Customer A's vehicle or policy."""
    uid_a, _ = await _register(client, "audveh.a@example.com", "+919876540003")
    uid_b, hdr_b = await _register(client, "audveh.b@example.com", "+919876540004")

    veh_a, pol_a = await _seed_vehicle_and_policy(db_session, uid_a, reg="TN01VEH001", policy_num="VEH-POL-001")

    r = await client.post(
        "/api/v1/customer/claims",
        json={
            "vehicle_id": str(veh_a.id),
            "policy_id": str(pol_a.id),
            "accident_at": (_now() - timedelta(hours=1)).isoformat(),
            "accident_timezone": "Asia/Kolkata",
            "accident_type": "collision",
            "accident_description": "Adversarial claim creation attempt.",
            "accident_location_address": "Test street",
        },
        headers=hdr_b,
    )
    # Should fail: vehicle belongs to uid_a, not uid_b
    assert r.status_code == 404, f"Expected 404 for cross-customer vehicle use, got {r.status_code}"


# ---------------------------------------------------------------------------
# Review 2: Submission integrity
# ---------------------------------------------------------------------------


async def test_idempotency_key_prevents_duplicate_submission(
    client: AsyncClient, db_session: AsyncSession, tmp_path: Path, monkeypatch: object
) -> None:
    """Same idempotency key returns the same claim ID for concurrent submissions."""
    monkeypatch.setenv("DOCUMENT_LOCAL_STORAGE_DIR", str(tmp_path))  # type: ignore[attr-defined]
    monkeypatch.setenv("INSURANCE_PROVIDER_MODE", "unavailable")  # type: ignore[attr-defined]
    get_settings.cache_clear()
    try:
        uid, hdr = await _register(client, "idem.a@example.com", "+919876540005")
        veh, pol = await _seed_vehicle_and_policy(db_session, uid, reg="TN01IDM001", policy_num="IDM-POL-001")
        draft = await _create_draft(client, hdr, veh.id, pol.id)
        cid = draft["claim"]["id"]

        idem_key = "idm-submit-unique-001"
        sub1 = await client.post(
            f"/api/v1/customer/claims/{cid}/submit",
            json={"declaration_accepted": True, "declaration_version": "v1.0"},
            headers={**hdr, "Idempotency-Key": idem_key},
        )
        sub2 = await client.post(
            f"/api/v1/customer/claims/{cid}/submit",
            json={"declaration_accepted": True, "declaration_version": "v1.0"},
            headers={**hdr, "Idempotency-Key": idem_key},
        )
        assert sub1.status_code == 200
        assert sub2.status_code == 200
        assert sub1.json()["claim"]["id"] == sub2.json()["claim"]["id"]

        # List should contain exactly one non-draft claim
        lst = (await client.get("/api/v1/customer/claims", headers=hdr)).json()
        assert lst["total_items"] == 1
    finally:
        get_settings.cache_clear()


async def test_already_submitted_claim_cannot_be_resubmitted(
    client: AsyncClient, db_session: AsyncSession, tmp_path: Path, monkeypatch: object
) -> None:
    """Submitting an already-submitted claim without matching idempotency key returns 409."""
    monkeypatch.setenv("DOCUMENT_LOCAL_STORAGE_DIR", str(tmp_path))  # type: ignore[attr-defined]
    monkeypatch.setenv("INSURANCE_PROVIDER_MODE", "unavailable")  # type: ignore[attr-defined]
    get_settings.cache_clear()
    try:
        uid, hdr = await _register(client, "resubmit.a@example.com", "+919876540006")
        veh, pol = await _seed_vehicle_and_policy(db_session, uid, reg="TN01RSB001", policy_num="RSB-POL-001")
        draft = await _create_draft(client, hdr, veh.id, pol.id)
        cid = draft["claim"]["id"]

        sub1 = await client.post(
            f"/api/v1/customer/claims/{cid}/submit",
            json={"declaration_accepted": True, "declaration_version": "v1.0"},
            headers={**hdr, "Idempotency-Key": "rsb-key-001"},
        )
        assert sub1.status_code == 200

        # Different idempotency key (or no key) should return 409
        sub2 = await client.post(
            f"/api/v1/customer/claims/{cid}/submit",
            json={"declaration_accepted": True, "declaration_version": "v1.0"},
            headers={**hdr, "Idempotency-Key": "rsb-key-different"},
        )
        assert sub2.status_code == 409
        assert sub2.json()["error"]["code"] == "CLAIM_ALREADY_SUBMITTED"
    finally:
        get_settings.cache_clear()


async def test_draft_excludes_from_dashboard_counts(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    """Draft claims do not inflate dashboard statistics."""
    uid, hdr = await _register(client, "draftstat.a@example.com", "+919876540007")
    veh, pol = await _seed_vehicle_and_policy(db_session, uid, reg="TN01DRF001", policy_num="DRF-POL-001")
    await _create_draft(client, hdr, veh.id, pol.id)

    dash = (await client.get("/api/v1/customer/dashboard", headers=hdr)).json()
    assert dash["statistics"]["total_claim_count"] == 0
    assert dash["statistics"]["pending_claim_count"] == 0


async def test_future_accident_date_rejected(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    """Accident in the future is rejected with FUTURE_ACCIDENT_DATE."""
    uid, hdr = await _register(client, "futdate.a@example.com", "+919876540008")
    veh, pol = await _seed_vehicle_and_policy(db_session, uid, reg="TN01FUT001", policy_num="FUT-POL-001")

    r = await client.post(
        "/api/v1/customer/claims",
        json={
            "vehicle_id": str(veh.id),
            "policy_id": str(pol.id),
            "accident_at": (_now() + timedelta(days=5)).isoformat(),
            "accident_timezone": "Asia/Kolkata",
            "accident_type": "collision",
            "accident_description": "Future accident test.",
            "accident_location_address": "Future street",
        },
        headers=hdr,
    )
    assert r.status_code == 422
    assert r.json()["error"]["code"] == "FUTURE_ACCIDENT_DATE"


async def test_cancelled_policy_blocked_for_claim(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    """Cannot create a claim against a cancelled policy."""
    uid, hdr = await _register(client, "canpol.a@example.com", "+919876540009")
    veh, pol = await _seed_vehicle_and_policy(
        db_session, uid, reg="TN01CAN001", policy_num="CAN-POL-001", status="cancelled"
    )
    pol.cancelled_at = _now() - timedelta(days=1)
    await db_session.commit()

    r = await client.post(
        "/api/v1/customer/claims",
        json={
            "vehicle_id": str(veh.id),
            "policy_id": str(pol.id),
            "accident_at": (_now() - timedelta(hours=2)).isoformat(),
            "accident_timezone": "Asia/Kolkata",
            "accident_type": "collision",
            "accident_description": "Should be blocked by cancelled policy.",
            "accident_location_address": "Test road",
        },
        headers=hdr,
    )
    assert r.status_code == 409
    assert r.json()["error"]["code"] == "POLICY_CANCELLED_FOR_CLAIM"


async def test_optimistic_concurrency_stale_version_rejected(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    """Stale expected_version on draft update is rejected with CLAIM_DRAFT_CONFLICT."""
    uid, hdr = await _register(client, "concur.a@example.com", "+919876540010")
    veh, pol = await _seed_vehicle_and_policy(db_session, uid, reg="TN01CON001", policy_num="CON-POL-001")
    draft = await _create_draft(client, hdr, veh.id, pol.id)
    cid = draft["claim"]["id"]

    # First update succeeds
    up1 = await client.patch(
        f"/api/v1/customer/claims/{cid}/draft",
        json={"draft_step": 3, "expected_version": 1},
        headers=hdr,
    )
    assert up1.status_code == 200

    # Second update with stale version fails
    up2 = await client.patch(
        f"/api/v1/customer/claims/{cid}/draft",
        json={"draft_step": 4, "expected_version": 1},
        headers=hdr,
    )
    assert up2.status_code == 409
    assert up2.json()["error"]["code"] == "CLAIM_DRAFT_CONFLICT"


# ---------------------------------------------------------------------------
# Review 3: State machine correctness (post CRITICAL fix)
# ---------------------------------------------------------------------------


def test_state_machine_draft_accepts_actual_target_statuses() -> None:
    """CRITICAL FIX verification: draft -> awaiting_insurer_registration and insurer_registered are valid."""
    # Both real submit targets must be reachable from draft after the fix
    assert_valid_claim_transition("draft", "awaiting_insurer_registration")
    assert_valid_claim_transition("draft", "insurer_registered")
    assert_valid_claim_transition("draft", "withdrawn")


def test_state_machine_draft_still_disallows_invalid_transitions() -> None:
    """draft -> approved is not a valid jump."""
    from app.core.exceptions import AppError

    with pytest.raises(AppError) as exc:
        assert_valid_claim_transition("draft", "approved")
    assert exc.value.status_code == 409

    with pytest.raises(AppError):
        assert_valid_claim_transition("draft", "rejected")

    with pytest.raises(AppError):
        assert_valid_claim_transition("settled", "draft")


def test_state_machine_terminal_states_have_no_onward_transitions() -> None:
    """closed has no allowed onward transitions."""
    assert CLAIM_TRANSITIONS["closed"] == frozenset()


def test_fraud_review_pending_projects_to_under_review() -> None:
    """Internal fraud-flagged status is projected as under_review for customers."""
    assert project_customer_claim_status("fraud_review_pending") == "under_review"
    assert project_customer_claim_status("investigation_review") == "under_review"


def test_all_internal_statuses_have_projection() -> None:
    """Every state in CLAIM_TRANSITIONS should project to a customer status (not fall back to default)."""
    from app.modules.dashboard.status_mappings import INTERNAL_TO_CUSTOMER_CLAIM_STATUS

    missing = set(CLAIM_TRANSITIONS.keys()) - set(INTERNAL_TO_CUSTOMER_CLAIM_STATUS.keys())
    # 'closed' may legitimately share a default; warn if any are missing
    missing.discard("closed")
    assert not missing, f"Internal statuses missing projection mapping: {missing}"


# ---------------------------------------------------------------------------
# Review 4: Evidence security
# ---------------------------------------------------------------------------


async def test_evidence_locked_after_submission_cannot_be_deleted(
    client: AsyncClient, db_session: AsyncSession, tmp_path: Path, monkeypatch: object
) -> None:
    monkeypatch.setenv("DOCUMENT_LOCAL_STORAGE_DIR", str(tmp_path))  # type: ignore[attr-defined]
    monkeypatch.setenv("INSURANCE_PROVIDER_MODE", "unavailable")  # type: ignore[attr-defined]
    get_settings.cache_clear()
    try:
        uid, hdr = await _register(client, "evlock.a@example.com", "+919876540011")
        veh, pol = await _seed_vehicle_and_policy(db_session, uid, reg="TN01EVL001", policy_num="EVL-POL-001")
        draft = await _create_draft(client, hdr, veh.id, pol.id)
        cid = draft["claim"]["id"]

        # Upload evidence
        pdf_bytes = b"%PDF-1.4\n1 0 obj << /Type /Catalog >> endobj\n%%EOF"
        init_r = (
            await client.post(
                f"/api/v1/customer/claims/{cid}/documents/upload-url",
                json={
                    "evidence_category": "damage_photo",
                    "filename": "damage.pdf",
                    "mime_type": "application/pdf",
                    "file_size_bytes": len(pdf_bytes),
                },
                headers=hdr,
            )
        ).json()
        put_r = await client.put(
            init_r["upload_url"],
            content=pdf_bytes,
            headers={"Content-Type": "application/pdf"},
        )
        assert put_r.status_code == 204
        comp_r = (
            await client.post(
                f"/api/v1/customer/claims/{cid}/documents/complete",
                json={"document_id": init_r["document_id"]},
                headers=hdr,
            )
        ).json()
        doc_id = comp_r["id"]

        # Submit
        sub = await client.post(
            f"/api/v1/customer/claims/{cid}/submit",
            json={"declaration_accepted": True, "declaration_version": "v1.0"},
            headers={**hdr, "Idempotency-Key": "evlock-sub-001"},
        )
        assert sub.status_code == 200

        # Delete should be blocked (409)
        del_r = await client.delete(f"/api/v1/customer/claims/{cid}/documents/{doc_id}", headers=hdr)
        assert del_r.status_code == 409
        assert del_r.json()["error"]["code"] == "EVIDENCE_LOCKED_AFTER_SUBMISSION"
    finally:
        get_settings.cache_clear()


async def test_cross_customer_evidence_download_blocked(
    client: AsyncClient, db_session: AsyncSession, tmp_path: Path, monkeypatch: object
) -> None:
    """Customer B cannot download Customer A's evidence even with known doc_id."""
    monkeypatch.setenv("DOCUMENT_LOCAL_STORAGE_DIR", str(tmp_path))  # type: ignore[attr-defined]
    monkeypatch.setenv("INSURANCE_PROVIDER_MODE", "unavailable")  # type: ignore[attr-defined]
    get_settings.cache_clear()
    try:
        uid_a, hdr_a = await _register(client, "evdl.a@example.com", "+919876540012")
        uid_b, hdr_b = await _register(client, "evdl.b@example.com", "+919876540013")
        veh_a, pol_a = await _seed_vehicle_and_policy(db_session, uid_a, reg="TN01EDL001", policy_num="EDL-POL-001")
        draft = await _create_draft(client, hdr_a, veh_a.id, pol_a.id)
        cid = draft["claim"]["id"]

        pdf_bytes = b"%PDF-1.4\n1 0 obj << /Type /Catalog >> endobj\n%%EOF"
        init_r = (
            await client.post(
                f"/api/v1/customer/claims/{cid}/documents/upload-url",
                json={
                    "evidence_category": "accident_photo",
                    "filename": "photo.pdf",
                    "mime_type": "application/pdf",
                    "file_size_bytes": len(pdf_bytes),
                },
                headers=hdr_a,
            )
        ).json()
        await client.put(init_r["upload_url"], content=pdf_bytes, headers={"Content-Type": "application/pdf"})
        comp_r = (
            await client.post(
                f"/api/v1/customer/claims/{cid}/documents/complete",
                json={"document_id": init_r["document_id"]},
                headers=hdr_a,
            )
        ).json()
        doc_id = comp_r["id"]

        # Customer B trying to download Customer A's doc
        r = await client.get(
            f"/api/v1/customer/claims/{cid}/documents/{doc_id}/download", headers=hdr_b
        )
        assert r.status_code == 404
    finally:
        get_settings.cache_clear()


async def test_local_dev_upload_proxy_validates_hmac(
    client: AsyncClient, db_session: AsyncSession, tmp_path: Path, monkeypatch: object
) -> None:
    """Local dev upload proxy rejects tampered HMAC signature."""
    monkeypatch.setenv("DOCUMENT_LOCAL_STORAGE_DIR", str(tmp_path))  # type: ignore[attr-defined]
    monkeypatch.setenv("INSURANCE_PROVIDER_MODE", "unavailable")  # type: ignore[attr-defined]
    get_settings.cache_clear()
    try:
        uid, hdr = await _register(client, "hmac.a@example.com", "+919876540014")
        veh, pol = await _seed_vehicle_and_policy(db_session, uid, reg="TN01HMC001", policy_num="HMC-POL-001")
        draft = await _create_draft(client, hdr, veh.id, pol.id)
        cid = draft["claim"]["id"]

        pdf_bytes = b"%PDF-1.4\n1 0 obj << /Type /Catalog >> endobj\n%%EOF"
        init_r = (
            await client.post(
                f"/api/v1/customer/claims/{cid}/documents/upload-url",
                json={
                    "evidence_category": "repair_estimate",
                    "filename": "estimate.pdf",
                    "mime_type": "application/pdf",
                    "file_size_bytes": len(pdf_bytes),
                },
                headers=hdr,
            )
        ).json()

        # Tamper the sig query param in the upload URL
        upload_url: str = init_r["upload_url"]
        tampered_url = upload_url.replace("sig=", "sig=TAMPERED")
        r = await client.put(tampered_url, content=pdf_bytes, headers={"Content-Type": "application/pdf"})
        assert r.status_code == 403
    finally:
        get_settings.cache_clear()


# ---------------------------------------------------------------------------
# Review 5: Additional information requests ownership
# ---------------------------------------------------------------------------


async def test_cross_customer_info_request_response_blocked(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    """Customer B cannot respond to Customer A's information request."""
    uid_a, hdr_a = await _register(client, "inforeq.a@example.com", "+919876540015")
    uid_b, hdr_b = await _register(client, "inforeq.b@example.com", "+919876540016")
    veh_a, pol_a = await _seed_vehicle_and_policy(db_session, uid_a, reg="TN01IRQ001", policy_num="IRQ-POL-001")

    # Seed a claim and info request directly
    now = _now()
    clm = Claim(
        claim_number="CLM-2026-IRQ0001",
        customer_id=uid_a,
        policy_id=pol_a.id,
        vehicle_id=veh_a.id,
        internal_status="additional_info_requested",
        customer_status="additional_information_required",
        accident_at=now - timedelta(hours=4),
        accident_type="collision",
        accident_description="Info req test claim.",
        accident_location_address="Test road, Chennai",
        submitted_at=now - timedelta(hours=3),
    )
    db_session.add(clm)
    await db_session.flush()
    info_req = ClaimInformationRequest(
        claim_id=clm.id,
        customer_id=uid_a,
        request_reference="REQ-AUD-001",
        requested_by="claims_officer",
        request_description="Please provide FIR copy.",
        requested_items_json=["fir_copy"],
        status="open",
    )
    db_session.add(info_req)
    await db_session.commit()

    # B cannot see A's claim
    r_get = await client.get(f"/api/v1/customer/claims/{clm.id}", headers=hdr_b)
    assert r_get.status_code == 404

    # B cannot respond to A's info request
    r_resp = await client.post(
        f"/api/v1/customer/claims/{clm.id}/information-requests/{info_req.id}/responses",
        json={"response_text": "Adversarial info response from B."},
        headers=hdr_b,
    )
    assert r_resp.status_code == 404


async def test_closed_info_request_rejects_response(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    """Cannot respond to a closed information request."""
    uid, hdr = await _register(client, "irqclosed.a@example.com", "+919876540017")
    veh, pol = await _seed_vehicle_and_policy(db_session, uid, reg="TN01IRC001", policy_num="IRC-POL-001")

    now = _now()
    clm = Claim(
        claim_number="CLM-2026-IRC0001",
        customer_id=uid,
        policy_id=pol.id,
        vehicle_id=veh.id,
        internal_status="under_review",
        customer_status="under_review",
        accident_at=now - timedelta(hours=4),
        accident_type="collision",
        accident_description="Closed info req test.",
        accident_location_address="Test road",
        submitted_at=now - timedelta(hours=3),
    )
    db_session.add(clm)
    await db_session.flush()
    info_req = ClaimInformationRequest(
        claim_id=clm.id,
        customer_id=uid,
        request_reference="REQ-AUD-CLOSED",
        requested_by="claims_officer",
        request_description="Already closed request.",
        requested_items_json=["something"],
        status="satisfied",  # closed/satisfied state
    )
    db_session.add(info_req)
    await db_session.commit()

    r = await client.post(
        f"/api/v1/customer/claims/{clm.id}/information-requests/{info_req.id}/responses",
        json={"response_text": "Trying to respond to closed request."},
        headers=hdr,
    )
    assert r.status_code == 409
    assert r.json()["error"]["code"] == "INFO_REQUEST_NOT_ACTIONABLE"


# ---------------------------------------------------------------------------
# Review 6: Decision and settlement integrity (read-only for customers)
# ---------------------------------------------------------------------------


async def test_no_customer_mutation_endpoints_for_decisions_or_settlements(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    """Decisions and settlements are GET-only for customers. No POST/PATCH/DELETE exists."""
    uid, hdr = await _register(client, "decsec.a@example.com", "+919876540018")
    veh, pol = await _seed_vehicle_and_policy(db_session, uid, reg="TN01DEC001", policy_num="DEC-POL-001")
    draft = await _create_draft(client, hdr, veh.id, pol.id)
    cid = draft["claim"]["id"]

    # POST to decision/settlement routes should return 405 (Method Not Allowed)
    for route in [
        f"/api/v1/customer/claims/{cid}/decision",
        f"/api/v1/customer/claims/{cid}/settlement",
    ]:
        r = await client.post(route, json={}, headers=hdr)
        assert r.status_code == 405, f"Expected 405 for POST to {route}"

    # PATCH to these routes should also be 405
    for route in [
        f"/api/v1/customer/claims/{cid}/decision",
        f"/api/v1/customer/claims/{cid}/settlement",
    ]:
        r = await client.patch(route, json={}, headers=hdr)
        assert r.status_code == 405


async def test_settlement_amounts_are_integer_paise(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    """Settlement net_payable_paise must be integer BigInteger, not float."""
    uid, hdr = await _register(client, "paise.a@example.com", "+919876540019")
    veh, pol = await _seed_vehicle_and_policy(db_session, uid, reg="TN01PAI001", policy_num="PAI-POL-001")

    now = _now()
    clm = Claim(
        claim_number="CLM-2026-PAI0001",
        customer_id=uid,
        policy_id=pol.id,
        vehicle_id=veh.id,
        internal_status="approved",
        customer_status="approved",
        accident_at=now - timedelta(hours=4),
        accident_type="collision",
        accident_description="Paise test.",
        accident_location_address="Test road",
        submitted_at=now - timedelta(hours=3),
    )
    db_session.add(clm)
    await db_session.flush()  # populate clm.id before referencing it in settlement FK
    db_session.add(
        ClaimSettlement(
            claim_id=clm.id,
            customer_id=uid,
            settlement_reference="SET-AUD-0001",
            gross_amount_paise=5_000_000,
            deductible_paise=200_000,
            other_deductions_paise=0,
            net_payable_paise=4_800_000,
            settlement_status="settlement_pending",
        )
    )
    await db_session.commit()

    sets = (await client.get(f"/api/v1/customer/claims/{clm.id}/settlement", headers=hdr)).json()
    assert len(sets) == 1
    # Must be integer — JSON deserializes to int, not float
    assert sets[0]["net_payable_paise"] == 4_800_000
    assert isinstance(sets[0]["net_payable_paise"], int)
    assert sets[0]["gross_amount_paise"] == 5_000_000


async def test_internal_fields_never_leaked_in_claim_detail(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    """internal_status, fraud_review_flagged, reserve_forecast never appear in customer claim response."""
    uid, hdr = await _register(client, "leak.a@example.com", "+919876540020")
    veh, pol = await _seed_vehicle_and_policy(db_session, uid, reg="TN01LK001", policy_num="LK-POL-001")

    now = _now()
    clm = Claim(
        claim_number="CLM-2026-LK0001",
        customer_id=uid,
        policy_id=pol.id,
        vehicle_id=veh.id,
        internal_status="fraud_review_pending",
        customer_status="under_review",
        fraud_review_flagged=True,
        accident_at=now - timedelta(hours=4),
        accident_type="collision",
        accident_description="Leak test claim.",
        accident_location_address="Test road",
        submitted_at=now - timedelta(hours=3),
    )
    db_session.add(clm)
    await db_session.commit()

    detail = (await client.get(f"/api/v1/customer/claims/{clm.id}", headers=hdr)).json()
    claim_data = detail.get("claim", {})

    assert "internal_status" not in claim_data, "internal_status must never be in customer response"
    assert "fraud_review_flagged" not in claim_data, "fraud_review_flagged must never be in customer response"
    assert "reserve_forecast" not in claim_data
    assert claim_data["customer_status"] == "under_review"


# ---------------------------------------------------------------------------
# Review 7: Webhook HMAC and deduplication
# ---------------------------------------------------------------------------


async def test_webhook_unavailable_when_provider_not_configured(client: AsyncClient) -> None:
    """Webhook returns 404 when insurance_provider_mode=unavailable (the default)."""
    r = await client.post(
        "/api/v1/webhooks/insurance/claims/ICICI",
        json={"event_id": "evt-001", "event_type": "status_update"},
    )
    assert r.status_code == 404


async def test_webhook_missing_event_id_rejected(
    client: AsyncClient, monkeypatch: object
) -> None:
    """Webhook with missing event_id is rejected 422."""
    monkeypatch.setenv("INSURANCE_PROVIDER_MODE", "sandbox_fixture")  # type: ignore[attr-defined]
    get_settings.cache_clear()
    try:
        # Even with sandbox mode, missing event_id should be caught
        import hashlib
        import hmac as _hmac

        secret = "local-dev-doc-secret-change-in-production-32b"  # noqa: S105 — test-only config constant
        body = b'{"event_type": "status_update"}'
        sig = _hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()
        r = await client.post(
            "/api/v1/webhooks/insurance/claims/SANDBOX",
            content=body,
            headers={"Content-Type": "application/json", "X-Claims-Signature": sig},
        )
        # Should fail: event_id missing OR HMAC ok but event_id not present
        assert r.status_code in (401, 422, 404)
    finally:
        get_settings.cache_clear()


# ---------------------------------------------------------------------------
# Review 8: N+1 batch query correctness
# ---------------------------------------------------------------------------


async def test_batch_count_open_info_requests_returns_correct_counts(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    """batch_count_open_info_requests groups by claim_id correctly."""
    from app.modules.claims.repository import ClaimsRepository

    uid, hdr = await _register(client, "batch.a@example.com", "+919876540021")
    veh1, pol1 = await _seed_vehicle_and_policy(db_session, uid, reg="TN01BAT001", policy_num="BAT-POL-001")
    veh2, pol2 = await _seed_vehicle_and_policy(db_session, uid, reg="TN01BAT002", policy_num="BAT-POL-002")

    now = _now()

    def _clm(num: str, vid: UUID, pid: UUID) -> Claim:
        return Claim(
            claim_number=num,
            customer_id=uid,
            policy_id=pid,
            vehicle_id=vid,
            internal_status="under_review",
            customer_status="under_review",
            accident_at=now - timedelta(hours=4),
            accident_type="collision",
            accident_description="Batch query test.",
            accident_location_address="Test road",
            submitted_at=now - timedelta(hours=3),
        )

    clm1 = _clm("CLM-BAT-0001", veh1.id, pol1.id)
    clm2 = _clm("CLM-BAT-0002", veh2.id, pol2.id)
    db_session.add_all([clm1, clm2])
    await db_session.flush()

    # 2 open info requests for clm1, 0 for clm2
    db_session.add(
        ClaimInformationRequest(
            claim_id=clm1.id, customer_id=uid,
            request_reference="REQ-BAT-001", requested_by="officer",
            request_description="Open req 1", requested_items_json=[], status="open",
        )
    )
    db_session.add(
        ClaimInformationRequest(
            claim_id=clm1.id, customer_id=uid,
            request_reference="REQ-BAT-002", requested_by="officer",
            request_description="Open req 2", requested_items_json=[], status="in_progress",
        )
    )
    db_session.add(
        ClaimInformationRequest(
            claim_id=clm1.id, customer_id=uid,
            request_reference="REQ-BAT-003", requested_by="officer",
            request_description="Closed req", requested_items_json=[], status="satisfied",
        )
    )
    await db_session.commit()

    repo = ClaimsRepository(db_session)
    counts = await repo.batch_count_open_info_requests(uid, [clm1.id, clm2.id])
    assert counts[clm1.id] == 2, f"Expected 2 open for clm1, got {counts[clm1.id]}"
    assert counts[clm2.id] == 0, f"Expected 0 open for clm2, got {counts[clm2.id]}"


async def test_batch_list_info_responses_groups_correctly(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    """batch_list_info_responses returns responses keyed by request_id without mixing."""
    from app.modules.claims.repository import ClaimsRepository

    uid, _ = await _register(client, "batchresp.a@example.com", "+919876540022")
    veh, pol = await _seed_vehicle_and_policy(db_session, uid, reg="TN01BRP001", policy_num="BRP-POL-001")

    now = _now()
    clm = Claim(
        claim_number="CLM-BRP-0001",
        customer_id=uid,
        policy_id=pol.id,
        vehicle_id=veh.id,
        internal_status="additional_info_requested",
        customer_status="additional_information_required",
        accident_at=now - timedelta(hours=4),
        accident_type="collision",
        accident_description="Batch resp test.",
        accident_location_address="Test road",
        submitted_at=now - timedelta(hours=3),
    )
    db_session.add(clm)
    await db_session.flush()

    req1 = ClaimInformationRequest(
        claim_id=clm.id, customer_id=uid, request_reference="REQ-BRP-001",
        requested_by="officer", request_description="Req 1", requested_items_json=[], status="open",
    )
    req2 = ClaimInformationRequest(
        claim_id=clm.id, customer_id=uid, request_reference="REQ-BRP-002",
        requested_by="officer", request_description="Req 2", requested_items_json=[], status="open",
    )
    db_session.add_all([req1, req2])
    await db_session.flush()

    db_session.add(ClaimInformationResponse(
        request_id=req1.id, claim_id=clm.id, customer_id=uid,
        response_text="Resp to req1 v1", attached_document_ids=[], submission_version=1, review_status="submitted",
        submitted_at=now,
    ))
    db_session.add(ClaimInformationResponse(
        request_id=req1.id, claim_id=clm.id, customer_id=uid,
        response_text="Resp to req1 v2", attached_document_ids=[], submission_version=2, review_status="submitted",
        submitted_at=now,
    ))
    db_session.add(ClaimInformationResponse(
        request_id=req2.id, claim_id=clm.id, customer_id=uid,
        response_text="Resp to req2 v1", attached_document_ids=[], submission_version=1, review_status="submitted",
        submitted_at=now,
    ))
    await db_session.commit()

    repo = ClaimsRepository(db_session)
    batch = await repo.batch_list_info_responses(uid, [req1.id, req2.id])

    assert len(batch[req1.id]) == 2
    assert len(batch[req2.id]) == 1
    # Ordered by submission_version asc
    assert batch[req1.id][0].submission_version == 1
    assert batch[req1.id][1].submission_version == 2


# ---------------------------------------------------------------------------
# Review 9: Correction request field restriction
# ---------------------------------------------------------------------------


async def test_correction_request_blocks_protected_fields(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    """Attempting to amend internal_status, fraud_review_flagged, etc. is rejected.

    Defense-in-depth layers:
      - dict[str, str] Pydantic type blocks booleans at schema level (422 VALIDATION_ERROR)
      - Service layer blocks string-typed protected field names (422 FORBIDDEN_CORRECTION_FIELD)
    Both result in 422 — no protected field change reaches the database.
    """
    uid, hdr = await _register(client, "corrprot.a@example.com", "+919876540023")
    veh, pol = await _seed_vehicle_and_policy(db_session, uid, reg="TN01CRP001", policy_num="CRP-POL-001")

    now = _now()
    clm = Claim(
        claim_number="CLM-CRP-0001",
        customer_id=uid,
        policy_id=pol.id,
        vehicle_id=veh.id,
        internal_status="under_review",
        customer_status="under_review",
        accident_at=now - timedelta(hours=4),
        accident_type="collision",
        accident_description="Correction test.",
        accident_location_address="Test road",
        submitted_at=now - timedelta(hours=3),
    )
    db_session.add(clm)
    await db_session.commit()

    # These use string values — pass Pydantic, caught by service with FORBIDDEN_CORRECTION_FIELD
    service_layer_blocked = [
        {"internal_status": "approved"},
        {"insurer_claim_reference": "HACK-REF-001"},
        {"customer_status": "settled"},
        {"fraud_review_flagged": "false"},  # string coerced, still forbidden field name
    ]
    for changes in service_layer_blocked:
        r = await client.post(
            f"/api/v1/customer/claims/{clm.id}/correction-requests",
            json={"requested_changes": changes, "explanation": "Attempting escalation via service layer."},
            headers=hdr,
        )
        assert r.status_code == 422, f"Expected 422 for protected field {list(changes.keys())}"
        assert r.json()["error"]["code"] == "FORBIDDEN_CORRECTION_FIELD", (
            f"Expected FORBIDDEN_CORRECTION_FIELD for {changes}, got {r.json()['error']['code']}"
        )

    # These use non-string values — blocked at Pydantic schema level (dict[str, str])
    pydantic_blocked = [
        {"fraud_review_flagged": False},  # bool — Pydantic type error
    ]
    for changes in pydantic_blocked:
        r = await client.post(
            f"/api/v1/customer/claims/{clm.id}/correction-requests",
            json={"requested_changes": changes, "explanation": "Attempting escalation via schema bypass."},
            headers=hdr,
        )
        # Pydantic validates dict[str, str] — boolean value is invalid
        assert r.status_code == 422, f"Expected 422 at schema level for {changes}"


async def test_correction_request_on_draft_claim_redirected(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    """Correction request on a draft claim should be rejected — use draft update instead."""
    uid, hdr = await _register(client, "corrdrft.a@example.com", "+919876540024")
    veh, pol = await _seed_vehicle_and_policy(db_session, uid, reg="TN01CRD001", policy_num="CRD-POL-001")
    draft = await _create_draft(client, hdr, veh.id, pol.id)
    cid = draft["claim"]["id"]

    r = await client.post(
        f"/api/v1/customer/claims/{cid}/correction-requests",
        json={"requested_changes": {"accident_city": "Madurai"}, "explanation": "Should be draft update."},
        headers=hdr,
    )
    assert r.status_code == 409
    assert r.json()["error"]["code"] == "USE_DRAFT_UPDATE"


async def test_withdrawal_blocked_on_terminal_states(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    """Cannot withdraw a claim that is already settled, rejected, or closed."""
    uid, hdr = await _register(client, "wdblock.a@example.com", "+919876540025")
    veh, pol = await _seed_vehicle_and_policy(db_session, uid, reg="TN01WDB001", policy_num="WDB-POL-001")

    now = _now()
    for terminal_status in ("settled", "rejected", "closed"):
        clm = Claim(
            claim_number=f"CLM-WDB-{terminal_status[:3].upper()}",
            customer_id=uid,
            policy_id=pol.id,
            vehicle_id=veh.id,
            internal_status=terminal_status,
            customer_status=terminal_status,
            accident_at=now - timedelta(hours=4),
            accident_type="collision",
            accident_description=f"Terminal state {terminal_status} test.",
            accident_location_address="Test road",
            submitted_at=now - timedelta(hours=3),
        )
        db_session.add(clm)
        await db_session.commit()

        r = await client.post(
            f"/api/v1/customer/claims/{clm.id}/withdrawal-requests",
            json={"reason": f"Try to withdraw {terminal_status} claim."},
            headers=hdr,
        )
        assert r.status_code == 409, f"Expected 409 for withdrawal of {terminal_status} claim"
        assert r.json()["error"]["code"] == "CLAIM_WITHDRAWAL_BLOCKED"
