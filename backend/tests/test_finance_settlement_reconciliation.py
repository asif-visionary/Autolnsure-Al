"""Comprehensive tests for Finance Claim Settlement, Payouts, Webhooks, and Reconciliation."""

import hashlib
import hmac
import json
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

import pytest
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.modules.dashboard.models import Claim, Policy, Vehicle
from app.modules.identity.models import UserRole
from app.modules.motor.assessments.models import MotorClaimAssessment
from app.modules.motor.decisions.models import MotorClaimDecisionRecord
from app.modules.staff.models import StaffProfile
from tests.conftest import mint_test_jwt


async def _make_user(
    client: AsyncClient,
    db_session: AsyncSession,
    *,
    role: str,
    email: str,
    full_name: str,
) -> tuple[UUID, dict[str, str]]:
    uid = uuid4()
    token = mint_test_jwt(
        user_id=uid,
        email=email,
        email_verified=True,
        phone=f"+9195555{uid.int % 100000:05d}",
        aal="aal2",
    )
    headers = {"Authorization": f"Bearer {token}"}
    assert (await client.post("/api/v1/auth/session-sync", headers=headers)).status_code == 200

    if role != "customer":
        role_row = (
            await db_session.execute(select(UserRole).where(UserRole.user_id == uid))
        ).scalar_one()
        role_row.role = role
        db_session.add(
            StaffProfile(
                id=uid,
                employee_code=f"FIN-{uid.hex[:6].upper()}",
                full_name=full_name,
                work_email=email,
                insurance_scope="all",
                employment_status="active",
                account_status="active",
                mfa_required=False,
                claims_authority_limit_paise=50_000_000,
            )
        )
        await db_session.commit()
    return uid, headers


async def test_finance_settlement_maker_checker_payout_webhook_and_reconciliation(
    client: AsyncClient, db_session: AsyncSession, monkeypatch: pytest.MonkeyPatch
) -> None:
    fin1_id, fin1_headers = await _make_user(
        client,
        db_session,
        role="finance_manager",
        email="fin1@autoinsure.in",
        full_name="Finance Maker",
    )
    _, fin2_headers = await _make_user(
        client,
        db_session,
        role="finance_manager",
        email="fin2@autoinsure.in",
        full_name="Finance Checker",
    )
    _, officer_headers = await _make_user(
        client,
        db_session,
        role="claims_officer",
        email="officer-fin@autoinsure.in",
        full_name="Claims Officer",
    )
    cust_id, cust_headers = await _make_user(
        client,
        db_session,
        role="customer",
        email="cust-fin@example.com",
        full_name="Finance Customer",
    )
    other_cust_id, other_cust_headers = await _make_user(
        client,
        db_session,
        role="customer",
        email="other-cust-fin@example.com",
        full_name="Other Customer",
    )
    del other_cust_id

    # RBAC checks
    assert (await client.get("/api/v1/finance/overview", headers=cust_headers)).status_code == 403
    assert (await client.get("/api/v1/finance/overview", headers=officer_headers)).status_code == 403

    now = datetime.now(UTC)
    veh = Vehicle(
        id=uuid4(),
        customer_id=cust_id,
        registration_number=f"KA05FIN{uuid4().hex[:3].upper()}",
        vehicle_category="private_car",
        make="Hyundai",
        model="Creta",
        manufacturing_year=2024,
        fuel_type="petrol",
    )
    db_session.add(veh)
    await db_session.flush()

    pol = Policy(
        id=uuid4(),
        customer_id=cust_id,
        vehicle_id=veh.id,
        policy_number=f"POL-FIN-{uuid4().hex[:6].upper()}",
        insurer_code="AI",
        insurer_name="AutoInsure Motor",
        policy_type="comprehensive",
        source_type="verified_existing",
        status="active",
        verification_status="verified",
        effective_from=now - timedelta(days=30),
        effective_to=now + timedelta(days=335),
        idv_paise=1_000_000_00,
        compulsory_deductible_paise=100_000,
    )
    db_session.add(pol)
    await db_session.flush()

    approved_claim = Claim(
        id=uuid4(),
        customer_id=cust_id,
        policy_id=pol.id,
        vehicle_id=veh.id,
        claim_number=f"CLM-FIN-{uuid4().hex[:5].upper()}",
        claim_type="accident_damage",
        accident_at=now - timedelta(days=2),
        internal_status="approved",
        customer_status="approved",
        submitted_at=now - timedelta(days=1),
        updated_at=now,
    )
    unapproved_claim = Claim(
        id=uuid4(),
        customer_id=cust_id,
        policy_id=pol.id,
        vehicle_id=veh.id,
        claim_number=f"CLM-UNAP-{uuid4().hex[:4].upper()}",
        claim_type="accident_damage",
        accident_at=now - timedelta(days=1),
        internal_status="under_review",
        customer_status="in_review",
        submitted_at=now - timedelta(hours=12),
        updated_at=now,
    )
    db_session.add_all([approved_claim, unapproved_claim])
    await db_session.flush()

    assess_id = uuid4()
    db_session.add_all(
        [
            MotorClaimAssessment(
                id=assess_id,
                assessment_reference=f"ASS-FIN-{uuid4().hex[:5].upper()}",
                claim_id=approved_claim.id,
                author_user_id=fin1_id,
                assessment_status="SUBMITTED",
                assessment_outcome="READY_FOR_AUTHORISED_DECISION",
                submitted_at=now - timedelta(hours=4),
            ),
            MotorClaimDecisionRecord(
                decision_reference=f"DEC-FIN-{uuid4().hex[:5].upper()}",
                claim_id=approved_claim.id,
                assessment_id=assess_id,
                reviewer_user_id=fin1_id,
                reviewer_role="authorised_reviewer",
                decision_type="APPROVE",
                decision_status="APPROVED_BY_REVIEWER",
                approved_amount_paise=500_000,
                deductible_paise=50_000,
                currency="INR",
                submitted_at=now - timedelta(hours=2),
            ),
        ]
    )
    await db_session.commit()

    # 1. Queue contains approved_claim only
    queue_res = await client.get("/api/v1/finance/queue", headers=fin1_headers)
    assert queue_res.status_code == 200
    queue_refs = {q["claim_reference"] for q in queue_res.json()}
    assert approved_claim.claim_number in queue_refs
    assert unapproved_claim.claim_number not in queue_refs

    # 2. Register beneficiary & verify masking
    ben_res = await client.post(
        "/api/v1/finance/beneficiaries",
        headers=fin1_headers,
        json={
            "claim_id": str(approved_claim.id),
            "insurance_type": "motor",
            "destination_type": "policyholder",
            "account_holder_name": "Finance Customer",
            "account_number": "123456789012",
            "bank_code_or_ifsc": "HDFC0001234",
        },
    )
    assert ben_res.status_code == 201
    ben_data = ben_res.json()
    assert ben_data["masked_account_number"].endswith("9012")
    assert "123456789012" not in json.dumps(ben_data)
    ben_id = ben_data["id"]

    # Unverified beneficiary cannot be used to prepare settlement
    unver_stl = await client.post(
        "/api/v1/finance/settlements",
        headers=fin1_headers,
        json={
            "claim_id": str(approved_claim.id),
            "insurance_type": "motor",
            "beneficiary_id": ben_id,
            "settlement_type": "reimbursement",
            "gross_amount_paise": 500_000,
        },
    )
    assert unver_stl.status_code == 400

    # Verify beneficiary
    ver_res = await client.post(
        f"/api/v1/finance/beneficiaries/{ben_id}/verify",
        headers=fin1_headers,
        json={"verification_status": "VERIFIED", "notes": "Passbook matched"},
    )
    assert ver_res.status_code == 200
    assert ver_res.json()["verification_status"] == "VERIFIED"

    # Overpayment (> 500_000 authorised) is rejected
    over_res = await client.post(
        "/api/v1/finance/settlements",
        headers=fin1_headers,
        json={
            "claim_id": str(approved_claim.id),
            "insurance_type": "motor",
            "beneficiary_id": ben_id,
            "settlement_type": "reimbursement",
            "gross_amount_paise": 600_000,
        },
    )
    assert over_res.status_code == 400

    # 3. Prepare partial settlement (300_000 out of 500_000)
    stl_res = await client.post(
        "/api/v1/finance/settlements",
        headers=fin1_headers,
        json={
            "claim_id": str(approved_claim.id),
            "insurance_type": "motor",
            "beneficiary_id": ben_id,
            "settlement_type": "partial_instalment",
            "gross_amount_paise": 300_000,
            "allow_partial": True,
            "breakdown": [
                {
                    "label": "Initial repair tranche",
                    "amount_paise": 300_000,
                    "basis_reference": "DEC-FIN-01",
                }
            ],
        },
    )
    assert stl_res.status_code == 201
    stl_id = stl_res.json()["id"]

    # Duplicate active settlement instruction blocked (409)
    dup_stl = await client.post(
        "/api/v1/finance/settlements",
        headers=fin1_headers,
        json={
            "claim_id": str(approved_claim.id),
            "insurance_type": "motor",
            "beneficiary_id": ben_id,
            "settlement_type": "partial_instalment",
            "gross_amount_paise": 200_000,
            "allow_partial": True,
        },
    )
    assert dup_stl.status_code == 409

    # 4. Submit & Maker-Checker Approval
    sub_res = await client.post(
        f"/api/v1/finance/settlements/{stl_id}/submit", headers=fin1_headers
    )
    assert sub_res.status_code == 200
    assert sub_res.json()["settlement_status"] == "PENDING_APPROVAL"

    # Maker cannot approve own settlement!
    self_app = await client.post(
        f"/api/v1/finance/settlements/{stl_id}/approve",
        headers=fin1_headers,
        json={"reason": "Self approval attempt"},
    )
    assert self_app.status_code == 403

    # Second Finance Officer (Checker) approves
    app_res = await client.post(
        f"/api/v1/finance/settlements/{stl_id}/approve",
        headers=fin2_headers,
        json={"reason": "Verified against authorised decision"},
    )
    assert app_res.status_code == 200
    assert app_res.json()["settlement_status"] == "APPROVED"

    # 5. Idempotent Payout Initiation (INITIATED, not SUCCESS!)
    idem_key = f"payout-{uuid4().hex}"
    pay_res = await client.post(
        f"/api/v1/finance/settlements/{stl_id}/initiate-payment",
        headers=fin1_headers,
        json={"idempotency_key": idem_key},
    )
    assert pay_res.status_code == 200
    pay_data = pay_res.json()
    assert pay_data["attempt_status"] == "INITIATED"
    pay_id = pay_data["id"]
    provider_ref = pay_data["provider_reference"]

    # Same idempotency key returns same attempt
    pay_idem_res = await client.post(
        f"/api/v1/finance/settlements/{stl_id}/initiate-payment",
        headers=fin1_headers,
        json={"idempotency_key": idem_key},
    )
    assert pay_idem_res.status_code == 200
    assert pay_idem_res.json()["id"] == pay_id

    # Different idempotency key while active attempt exists is blocked (409)
    pay_dup_res = await client.post(
        f"/api/v1/finance/settlements/{stl_id}/initiate-payment",
        headers=fin1_headers,
        json={"idempotency_key": f"payout-other-{uuid4().hex}"},
    )
    assert pay_dup_res.status_code in {400, 409}

    # Customer tracking must NOT show 'settled' while attempt is only INITIATED
    trk_pending = await client.get(
        f"/api/v1/customer/claims/{approved_claim.id}/tracking", headers=cust_headers
    )
    assert trk_pending.status_code == 200
    assert trk_pending.json()["settlement_summary"]["settlement_status"] == "settlement_processing"
    assert trk_pending.json()["settlement_summary"]["settled_amount_paise"] == 0

    # Other customer cannot access this claim's tracking (404)
    assert (
        await client.get(
            f"/api/v1/customer/claims/{approved_claim.id}/tracking",
            headers=other_cust_headers,
        )
    ).status_code == 404

    # 6. Webhook Verification
    if not get_settings().razorpay_webhook_secret:
        monkeypatch.setenv("RAZORPAY_WEBHOOK_SECRET", "sandbox_payout_webhook_secret")
        get_settings.cache_clear()
    secret = get_settings().razorpay_webhook_secret
    wh_payload = json.dumps(
        {
            "event_id": f"evt_{uuid4().hex[:10]}",
            "event_type": "payout.processed",
            "provider_reference": provider_ref,
            "amount_paise": 300_000,
            "currency": "INR",
            "utr_reference": "UTR9988776655",
        }
    ).encode("utf-8")

    # Invalid signature rejected
    bad_wh = await client.post(
        "/api/v1/webhooks/payouts",
        content=wh_payload,
        headers={"X-Payout-Signature": "invalid-sig", "Content-Type": "application/json"},
    )
    assert bad_wh.status_code == 401

    # Valid signature processes payout to SUCCESS
    sig = hmac.new(secret.encode("utf-8"), wh_payload, hashlib.sha256).hexdigest()
    ok_wh = await client.post(
        "/api/v1/webhooks/payouts",
        content=wh_payload,
        headers={"X-Payout-Signature": sig, "Content-Type": "application/json"},
    )
    assert ok_wh.status_code == 200
    assert ok_wh.json()["attempt_status"] == "SUCCESS"

    # Duplicate webhook ignored
    dup_wh = await client.post(
        "/api/v1/webhooks/payouts",
        content=wh_payload,
        headers={"X-Payout-Signature": sig, "Content-Type": "application/json"},
    )
    assert dup_wh.status_code == 200
    assert dup_wh.json()["status"] == "duplicate_ignored"

    # Customer tracking now reflects verified settled amount without bank details
    trk_paid = await client.get(
        f"/api/v1/customer/claims/{approved_claim.id}/tracking", headers=cust_headers
    )
    assert trk_paid.status_code == 200
    assert trk_paid.json()["settlement_summary"]["settled_amount_paise"] == 300_000
    assert "123456789012" not in trk_paid.text

    # 7. Reconciliation Engine: matched + amount_mismatch + unmatched + duplicate
    batch_res = await client.post(
        "/api/v1/finance/reconciliation/batches",
        headers=fin1_headers,
        json={
            "provider": "razorpayx_sandbox",
            "source_type": "provider_report",
            "source_period": "2026-12-07",
            "records": [
                {
                    "external_reference": provider_ref,
                    "utr_reference": "UTR9988776655",
                    "amount_paise": 300_000,
                    "currency": "INR",
                    "status": "SUCCESS",
                },
                {
                    "external_reference": provider_ref,
                    "utr_reference": "UTR9988776655",
                    "amount_paise": 300_000,
                    "currency": "INR",
                    "status": "SUCCESS",
                },
                {
                    "external_reference": "pout_unknown_999",
                    "amount_paise": 100_000,
                    "currency": "INR",
                    "status": "SUCCESS",
                },
            ],
        },
    )
    assert batch_res.status_code == 201
    batch_id = batch_res.json()["batch"]["id"]

    run_res = await client.post(
        f"/api/v1/finance/reconciliation/batches/{batch_id}/run",
        headers=fin1_headers,
    )
    assert run_res.status_code == 200
    run_data = run_res.json()
    assert run_data["batch"]["total_matched"] == 1
    assert run_data["batch"]["total_duplicates"] == 1
    assert run_data["batch"]["total_unmatched"] == 1
    assert run_data["batch"]["reconciliation_status"] == "COMPLETED_WITH_DISCREPANCIES"

    # Manual resolution of unmatched item without mutating original payment
    unmatched_item = next(i for i in run_data["items"] if i["match_status"] == "UNMATCHED")
    res_item = await client.post(
        f"/api/v1/finance/reconciliation/items/{unmatched_item['id']}/resolve",
        headers=fin2_headers,
        json={
            "resolution_note": "Confirmed external test entry belongs to separate ledger batch",
            "mark_status": "RECONCILED",
        },
    )
    assert res_item.status_code == 200
    assert res_item.json()["match_status"] == "RECONCILED"
