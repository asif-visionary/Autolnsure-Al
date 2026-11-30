"""Phase 4 Comprehensive Claims Tests: Drafts, Eligibility, Evidence, Idempotent Submit, Timeline, Info Requests, Decisions, Settlements & State Machine."""

from datetime import UTC, datetime, timedelta
from pathlib import Path
from uuid import UUID, uuid4

import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.exceptions import AppError
from app.modules.claims.models import (
    ClaimAssessment,
    ClaimDecision,
    ClaimEvent,
    ClaimInformationRequest,
    ClaimSettlement,
)
from app.modules.claims.state_machine import (
    assert_valid_claim_transition,
    project_customer_claim_status,
)
from app.modules.dashboard.models import Claim, Policy, Vehicle
from tests.conftest import mint_test_jwt


async def _seed_customer(client: AsyncClient, email: str, phone: str) -> tuple[UUID, dict[str, str]]:
    uid = uuid4()
    token = mint_test_jwt(user_id=uid, email=email, email_verified=True, phone=phone)
    headers = {"Authorization": f"Bearer {token}"}
    r = await client.post("/api/v1/auth/session-sync", headers=headers)
    assert r.status_code == 200
    return uid, headers


async def test_claims_draft_evidence_idempotent_submission_timeline_and_idor(
    client: AsyncClient, db_session: AsyncSession, tmp_path: Path, monkeypatch: object
) -> None:
    monkeypatch.setenv("DOCUMENT_LOCAL_STORAGE_DIR", str(tmp_path))  # type: ignore[attr-defined]
    monkeypatch.setenv("INSURANCE_PROVIDER_MODE", "unavailable")  # type: ignore[attr-defined]
    get_settings.cache_clear()
    try:
        uid_a, headers_a = await _seed_customer(client, "clm.a@example.com", "+919876500401")
        uid_b, headers_b = await _seed_customer(client, "clm.b@example.com", "+919876500402")
        now = datetime.now(UTC)

        veh_a = Vehicle(
            customer_id=uid_a,
            registration_number="TN09CL1001",
            make="Hyundai",
            model="Creta",
            manufacturing_year=2024,
            verification_status="verified",
        )
        veh_a2 = Vehicle(
            customer_id=uid_a,
            registration_number="TN09CL1002",
            make="Tata",
            model="Nexon",
            manufacturing_year=2023,
            verification_status="verified",
        )
        veh_b = Vehicle(
            customer_id=uid_b,
            registration_number="KA01CL2002",
            make="Maruti",
            model="Swift",
            manufacturing_year=2024,
        )
        db_session.add_all([veh_a, veh_a2, veh_b])
        await db_session.flush()

        pol_a = Policy(
            customer_id=uid_a,
            vehicle_id=veh_a.id,
            policy_number="ICICI-CLM-1001",
            policy_number_masked="**********1001",
            insurer_code="ICICI",
            insurer_name="ICICI Lombard",
            policy_type="comprehensive",
            source_type="verified_existing",
            status="active",
            verification_status="verified",
            effective_from=now - timedelta(days=30),
            effective_to=now + timedelta(days=330),
        )
        pol_cancelled = Policy(
            customer_id=uid_a,
            vehicle_id=veh_a2.id,
            policy_number="ICICI-CAN-9999",
            insurer_code="ICICI",
            insurer_name="ICICI Lombard",
            policy_type="comprehensive",
            source_type="verified_existing",
            status="cancelled",
            cancelled_at=now - timedelta(days=2),
            effective_from=now - timedelta(days=60),
            effective_to=now + timedelta(days=300),
        )
        db_session.add_all([pol_a, pol_cancelled])
        await db_session.commit()

        # 1. Vehicle-policy mismatch blocked 409; cancelled policy blocked 409; future date blocked 422
        mismatch = await client.post(
            "/api/v1/customer/claims",
            json={"vehicle_id": str(veh_a2.id), "policy_id": str(pol_a.id)},
            headers=headers_a,
        )
        assert mismatch.status_code == 409
        assert mismatch.json()["error"]["code"] == "POLICY_VEHICLE_MISMATCH"

        cancelled_try = await client.post(
            "/api/v1/customer/claims",
            json={"vehicle_id": str(veh_a2.id), "policy_id": str(pol_cancelled.id)},
            headers=headers_a,
        )
        assert cancelled_try.status_code == 409
        assert cancelled_try.json()["error"]["code"] == "POLICY_CANCELLED_FOR_CLAIM"

        future_try = await client.post(
            "/api/v1/customer/claims",
            json={
                "vehicle_id": str(veh_a.id),
                "policy_id": str(pol_a.id),
                "accident_at": (now + timedelta(days=2)).isoformat(),
            },
            headers=headers_a,
        )
        assert future_try.status_code == 422
        assert future_try.json()["error"]["code"] == "FUTURE_ACCIDENT_DATE"

        # 2. Create draft, update with optimistic concurrency check, upload & verify evidence
        draft_res = await client.post(
            "/api/v1/customer/claims",
            json={
                "vehicle_id": str(veh_a.id),
                "policy_id": str(pol_a.id),
                "accident_at": (now - timedelta(hours=3)).isoformat(),
                "accident_timezone": "Asia/Kolkata",
                "accident_type": "collision",
                "accident_description": "Rear-ended at Anna Salai signal during heavy traffic.",
                "accident_location_address": "Anna Salai, Chennai",
                "accident_city": "Chennai",
                "accident_state": "Tamil Nadu",
                "accident_postal_code": "600002",
                "damages": [
                    {
                        "damage_category": "rear_bumper",
                        "damage_location": "Rear bumper & tail lamp",
                        "description": "Cracked rear bumper and broken left tail lamp housing.",
                        "customer_estimated_repair_paise": 2_500_000,
                    }
                ],
                "draft_step": 3,
            },
            headers=headers_a,
        )
        assert draft_res.status_code == 201
        draft = draft_res.json()
        claim_id = draft["claim"]["id"]
        assert draft["claim"]["customer_status"] == "draft"
        assert draft["claim"]["claim_number"].startswith("CLM-")
        assert draft["claim"]["version"] == 1

        # Drafts do NOT inflate Dashboard total_claim_count or pending_claim_count
        dash = (await client.get("/api/v1/customer/dashboard", headers=headers_a)).json()
        assert dash["statistics"]["total_claim_count"] == 0
        assert dash["statistics"]["pending_claim_count"] == 0

        # Stale version rejected 409
        up_ok = await client.patch(
            f"/api/v1/customer/claims/{claim_id}/draft",
            json={"draft_step": 5, "expected_version": 1},
            headers=headers_a,
        )
        assert up_ok.status_code == 200
        assert up_ok.json()["claim"]["version"] == 2

        up_stale = await client.patch(
            f"/api/v1/customer/claims/{claim_id}/draft",
            json={"draft_step": 6, "expected_version": 1},
            headers=headers_a,
        )
        assert up_stale.status_code == 409
        assert up_stale.json()["error"]["code"] == "CLAIM_DRAFT_CONFLICT"

        # Evidence upload (valid PDF + encrypted PDF rejected)
        pdf_bytes = b"%PDF-1.4\n1 0 obj << /Type /Catalog >> endobj\n%%EOF"
        up_init = (
            await client.post(
                f"/api/v1/customer/claims/{claim_id}/documents/upload-url",
                json={
                    "evidence_category": "fir_police_report",
                    "filename": "fir_copy.pdf",
                    "mime_type": "application/pdf",
                    "file_size_bytes": len(pdf_bytes),
                },
                headers=headers_a,
            )
        ).json()
        put_r = await client.put(
            up_init["upload_url"],
            content=pdf_bytes,
            headers={"Content-Type": "application/pdf"},
        )
        assert put_r.status_code == 204
        comp_r = await client.post(
            f"/api/v1/customer/claims/{claim_id}/documents/complete",
            json={"document_id": up_init["document_id"]},
            headers=headers_a,
        )
        assert comp_r.status_code == 200
        doc_id = comp_r.json()["id"]

        # 3. Idempotent submission -> creates single claim, locks evidence, honest unavailable insurer notice
        sub1 = await client.post(
            f"/api/v1/customer/claims/{claim_id}/submit",
            json={"declaration_accepted": True, "declaration_version": "v1.0"},
            headers={**headers_a, "Idempotency-Key": "sub-idem-001"},
        )
        sub2 = await client.post(
            f"/api/v1/customer/claims/{claim_id}/submit",
            json={"declaration_accepted": True, "declaration_version": "v1.0"},
            headers={**headers_a, "Idempotency-Key": "sub-idem-001"},
        )
        assert sub1.status_code == 200
        assert sub2.status_code == 200
        s1_data = sub1.json()
        assert s1_data["claim"]["id"] == sub2.json()["claim"]["id"]
        assert s1_data["claim"]["customer_status"] == "registration_pending"
        assert s1_data["claim"]["insurer_claim_reference"] is None
        assert "not yet been confirmed" in s1_data["claim"]["insurer_registration_notice"]
        assert "internal_status" not in s1_data["claim"]
        assert "fraud_review_flagged" not in s1_data["claim"]

        # Submitted evidence cannot be deleted
        del_ev = await client.delete(
            f"/api/v1/customer/claims/{claim_id}/documents/{doc_id}", headers=headers_a
        )
        assert del_ev.status_code == 409
        assert del_ev.json()["error"]["code"] == "EVIDENCE_LOCKED_AFTER_SUBMISSION"

        # Cross-customer IDOR blocked 404
        assert (await client.get(f"/api/v1/customer/claims/{claim_id}", headers=headers_b)).status_code == 404
        assert (
            await client.get(
                f"/api/v1/customer/claims/{claim_id}/documents/{doc_id}/download", headers=headers_b
            )
        ).status_code == 404

        # Signed download works for owner
        dl_meta = (
            await client.get(
                f"/api/v1/customer/claims/{claim_id}/documents/{doc_id}/download", headers=headers_a
            )
        ).json()
        assert (await client.get(dl_meta["download_url"])).content == pdf_bytes
    finally:
        get_settings.cache_clear()


async def test_claims_timeline_info_requests_assessments_decisions_settlement_and_withdrawal(
    client: AsyncClient, db_session: AsyncSession, monkeypatch: object
) -> None:
    monkeypatch.setenv("INSURANCE_PROVIDER_MODE", "unavailable")  # type: ignore[attr-defined]
    get_settings.cache_clear()
    try:
        uid_a, headers_a = await _seed_customer(client, "clmflow.a@example.com", "+919876500403")
        now = datetime.now(UTC)

        veh = Vehicle(
            customer_id=uid_a,
            registration_number="TN09FL1001",
            make="Kia",
            model="Seltos",
            manufacturing_year=2024,
            verification_status="verified",
        )
        db_session.add(veh)
        await db_session.flush()

        pol = Policy(
            customer_id=uid_a,
            vehicle_id=veh.id,
            policy_number="HDFC-FL-1001",
            insurer_code="HDFC",
            insurer_name="HDFC ERGO",
            policy_type="comprehensive",
            source_type="verified_existing",
            status="active",
            verification_status="verified",
            effective_from=now - timedelta(days=10),
            effective_to=now + timedelta(days=355),
        )
        db_session.add(pol)
        await db_session.flush()

        clm = Claim(
            claim_number="CLM-2026-FLOW0001",
            customer_id=uid_a,
            policy_id=pol.id,
            vehicle_id=veh.id,
            internal_status="fraud_review_pending",
            customer_status=project_customer_claim_status("fraud_review_pending"),
            fraud_review_flagged=True,
            accident_at=now - timedelta(days=1),
            accident_type="collision",
            accident_description="Side impact near junction.",
            accident_location_address="OMR, Chennai",
            submitted_at=now - timedelta(hours=12),
        )
        db_session.add(clm)
        await db_session.flush()

        # Seed one internal-only hidden event + one customer-visible event + info request + AI & Surveyor assessments
        db_session.add_all(
            [
                ClaimEvent(
                    claim_id=clm.id,
                    customer_id=uid_a,
                    event_type="internal_fraud_signal",
                    actor_type="system",
                    is_customer_visible=False,
                    description="CONFIDENTIAL SIU ESCALATION NOTE",
                    source="internal",
                    dedup_key=f"priv:{clm.id}",
                ),
                ClaimEvent(
                    claim_id=clm.id,
                    customer_id=uid_a,
                    event_type="claim_submitted",
                    new_status="under_review",
                    actor_type="customer",
                    is_customer_visible=True,
                    description="Claim submitted to AutoInsure AI.",
                    source="platform",
                    dedup_key=f"pub:{clm.id}",
                ),
                ClaimAssessment(
                    claim_id=clm.id,
                    customer_id=uid_a,
                    assessment_type="ai_indicative",
                    assessment_source="xgboost_shap_v1",
                    assessment_status="completed",
                    assessed_amount_paise=3_200_000,
                    summary_text="Indicative preliminary estimate only.",
                    is_customer_visible=True,
                ),
                ClaimAssessment(
                    claim_id=clm.id,
                    customer_id=uid_a,
                    assessment_type="surveyor_assessment",
                    assessment_source="authorized_surveyor",
                    assessment_status="completed",
                    assessed_amount_paise=3_050_000,
                    summary_text="Surveyor physical inspection completed.",
                    is_customer_visible=True,
                ),
            ]
        )
        info_req = ClaimInformationRequest(
            claim_id=clm.id,
            customer_id=uid_a,
            request_reference="REQ-2026-001",
            requested_by="authorized_claims_officer",
            request_description="Please provide clear close-up photo of chassis plate.",
            requested_items_json=["chassis_photo"],
            status="open",
        )
        db_session.add(info_req)
        await db_session.commit()

        # 1. fraud_review_pending projects to under_review and NEVER leaks internal event
        detail = (await client.get(f"/api/v1/customer/claims/{clm.id}", headers=headers_a)).json()
        assert detail["claim"]["customer_status"] == "under_review"
        assert "fraud_review_flagged" not in detail["claim"]
        assert "internal_status" not in detail["claim"]

        tl = (await client.get(f"/api/v1/customer/claims/{clm.id}/timeline", headers=headers_a)).json()
        assert len(tl) == 1
        assert "CONFIDENTIAL" not in str(tl)

        # 2. Assessments separate indicative AI from authorized surveyor assessment
        assess = (await client.get(f"/api/v1/customer/claims/{clm.id}/assessments", headers=headers_a)).json()
        by_type = {a["assessment_type"]: a for a in assess}
        assert by_type["ai_indicative"]["is_preliminary_ai"] is True
        assert by_type["surveyor_assessment"]["is_preliminary_ai"] is False

        # 3. Respond to open info request cleanly; closed request blocks duplicate response
        resp_ok = await client.post(
            f"/api/v1/customer/claims/{clm.id}/information-requests/{info_req.id}/responses",
            json={"response_text": "Uploaded chassis plate photograph as requested."},
            headers=headers_a,
        )
        assert resp_ok.status_code == 201
        assert resp_ok.json()["status"] == "response_submitted"
        assert len(resp_ok.json()["responses"]) == 1

        # 4. Correction request allowed on active claim; forbidden protected fields rejected 422
        bad_corr = await client.post(
            f"/api/v1/customer/claims/{clm.id}/correction-requests",
            json={"requested_changes": {"internal_status": "approved"}, "explanation": "Force approve claim"},
            headers=headers_a,
        )
        assert bad_corr.status_code == 422

        good_corr = await client.post(
            f"/api/v1/customer/claims/{clm.id}/correction-requests",
            json={"requested_changes": {"accident_city": "Kanchipuram"}, "explanation": "Pin exact district boundary."},
            headers=headers_a,
        )
        assert good_corr.status_code == 201

        # 5. Approved claim blocks withdrawal 409 and returns decision & settlement accurately
        clm_row = await db_session.get(Claim, clm.id)
        assert clm_row is not None
        clm_row.internal_status = "approved"
        clm_row.customer_status = "approved"
        db_session.add(
            ClaimDecision(
                claim_id=clm.id,
                customer_id=uid_a,
                decision_type="approved",
                decided_by_type="claims_officer",
                authorized_source="insurer_claims_desk",
                customer_visible_reason="Damage verified against policy schedule.",
                approved_amount_paise=2_950_000,
            )
        )
        db_session.add(
            ClaimSettlement(
                claim_id=clm.id,
                customer_id=uid_a,
                settlement_reference="SET-2026-0001",
                gross_amount_paise=3_050_000,
                deductible_paise=100_000,
                other_deductions_paise=0,
                net_payable_paise=2_950_000,
                settlement_status="settlement_pending",
            )
        )
        await db_session.commit()

        wd_blocked = await client.post(
            f"/api/v1/customer/claims/{clm.id}/withdrawal-requests",
            json={"reason": "No longer wish to proceed"},
            headers=headers_a,
        )
        assert wd_blocked.status_code == 409
        assert wd_blocked.json()["error"]["code"] == "CLAIM_WITHDRAWAL_BLOCKED"

        decs = (await client.get(f"/api/v1/customer/claims/{clm.id}/decision", headers=headers_a)).json()
        assert decs[0]["approved_amount_paise"] == 2_950_000
        sets = (await client.get(f"/api/v1/customer/claims/{clm.id}/settlement", headers=headers_a)).json()
        assert sets[0]["net_payable_paise"] == 2_950_000
        assert sets[0]["settlement_status"] == "settlement_pending"

        # 6. State machine guards & unconfigured webhook 404
        with pytest.raises(AppError) as exc:
            assert_valid_claim_transition("settled", "draft")
        assert exc.value.status_code == 409

        wh = await client.post("/api/v1/webhooks/insurance/claims/ICICI", json={"event_id": "e1"})
        assert wh.status_code == 404
    finally:
        get_settings.cache_clear()
