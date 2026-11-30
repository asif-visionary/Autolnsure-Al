"""Phase 3 Backend Tests: Policy Listing, Coverage, PDF Downloads, Renewals, Changes, Cancellations & Quotes."""

from datetime import UTC, datetime, timedelta
from pathlib import Path
from uuid import UUID, uuid4

from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.modules.dashboard.models import Policy, Vehicle
from app.modules.insurance.models import PolicyCoverage, PolicyDocument, PolicyExclusion
from tests.conftest import mint_test_jwt


async def _seed_customer(client: AsyncClient, email: str, phone: str) -> tuple[UUID, dict[str, str]]:
    uid = uuid4()
    token = mint_test_jwt(user_id=uid, email=email, email_verified=True, phone=phone)
    headers = {"Authorization": f"Bearer {token}"}
    r = await client.post("/api/v1/auth/session-sync", headers=headers)
    assert r.status_code == 200
    return uid, headers


async def test_policy_detail_coverage_document_download_and_workflows_isolation(
    client: AsyncClient, db_session: AsyncSession, tmp_path: Path, monkeypatch: object
) -> None:
    monkeypatch.setenv("DOCUMENT_LOCAL_STORAGE_DIR", str(tmp_path))  # type: ignore[attr-defined]
    monkeypatch.setenv("INSURANCE_PROVIDER_MODE", "unavailable")  # type: ignore[attr-defined]
    get_settings.cache_clear()
    try:
        uid_a, headers_a = await _seed_customer(client, "pol.a@example.com", "+919876500201")
        _, headers_b = await _seed_customer(client, "pol.b@example.com", "+919876500202")
        now = datetime.now(UTC)

        veh = Vehicle(
            customer_id=uid_a,
            registration_number="TN09POL001",
            make="Kia",
            model="Seltos",
            manufacturing_year=2024,
        )
        db_session.add(veh)
        await db_session.flush()

        pol = Policy(
            customer_id=uid_a,
            vehicle_id=veh.id,
            policy_number="ICICI-2026-889900",
            policy_number_masked="**************9900",
            insurer_code="ICICI",
            insurer_name="ICICI Lombard",
            policy_type="comprehensive",
            product_name="DriveShield Comprehensive",
            source_type="verified_existing",
            status="expiring_soon",
            verification_status="verified",
            information_source="authorized_insurer_api",
            idv_paise=1_250_000_00,
            premium_amount_paise=22_000_00,
            tax_paise=3_960_00,
            total_premium_paise=25_960_00,
            compulsory_deductible_paise=100_000,
            voluntary_deductible_paise=0,
            ncb_percentage=20,
            effective_from=now - timedelta(days=345),
            effective_to=now + timedelta(days=20),
        )
        db_session.add(pol)
        await db_session.flush()

        db_session.add_all(
            [
                PolicyCoverage(
                    policy_id=pol.id,
                    customer_id=uid_a,
                    coverage_code="own_damage",
                    coverage_name="Own Damage Cover",
                    availability_state="covered",
                    sum_insured_paise=1_250_000_00,
                    clause_reference="SEC-I-OD",
                    source="authorized_insurer_api",
                ),
                PolicyCoverage(
                    policy_id=pol.id,
                    customer_id=uid_a,
                    coverage_code="consumables",
                    coverage_name="Consumables Cover",
                    availability_state="unknown",
                    clause_reference=None,
                    source="authorized_insurer_api",
                ),
                PolicyExclusion(
                    policy_id=pol.id,
                    customer_id=uid_a,
                    exclusion_category="general",
                    description="Driving under influence of alcohol or intoxicating substances.",
                    source_document_reference="Schedule Clause 4(b)",
                    verification_status="verified",
                ),
            ]
        )

        # Store private policy PDF under verified/{uid_a}/policies/...
        pdf_bytes = b"%PDF-1.4\n%Official Schedule\n%%EOF"
        obj_key = f"{uid_a}/policies/{pol.id}/schedule_v1.pdf"
        verified_file = tmp_path / "verified" / obj_key
        verified_file.parent.mkdir(parents=True, exist_ok=True)
        verified_file.write_bytes(pdf_bytes)

        pdoc = PolicyDocument(
            policy_id=pol.id,
            customer_id=uid_a,
            document_type="policy_schedule",
            version=1,
            private_object_key=obj_key,
            original_filename="ICICI_Schedule_v1.pdf",
            content_type="application/pdf",
            file_size=len(pdf_bytes),
            source="authorized_insurer_api",
            is_official_contract=True,
            verification_status="verified",
        )
        db_session.add(pdoc)
        await db_session.commit()

        # 1. Listing & filtering works + Customer B isolated
        listed = (await client.get("/api/v1/customer/policies?status=expiring_soon", headers=headers_a)).json()
        assert listed["total_items"] == 1
        assert listed["items"][0]["total_premium_paise"] == 25_960_00

        assert (await client.get(f"/api/v1/customer/policies/{pol.id}", headers=headers_b)).status_code == 404
        assert (
            await client.get(f"/api/v1/customer/policies/{pol.id}/documents/{pdoc.id}", headers=headers_b)
        ).status_code == 404

        # 2. Coverage distinguishes covered vs unknown (Information Not Supplied)
        cov = (await client.get(f"/api/v1/customer/policies/{pol.id}/coverage", headers=headers_a)).json()
        states = {c["coverage_code"]: c["availability_state"] for c in cov["coverages"]}
        assert states == {"own_damage": "covered", "consumables": "unknown"}

        # 3. Signed policy document download works
        dl_meta = (
            await client.get(f"/api/v1/customer/policies/{pol.id}/documents/{pdoc.id}", headers=headers_a)
        ).json()
        dl_resp = await client.get(dl_meta["download_url"])
        assert dl_resp.status_code == 200
        assert dl_resp.content == pdf_bytes

        # 4. Renewal request persists cleanly, prevents duplicates, and preserves old policy
        ren1 = await client.post(f"/api/v1/customer/policies/{pol.id}/renewal-requests", headers=headers_a)
        assert ren1.status_code == 201
        ren2 = await client.post(f"/api/v1/customer/policies/{pol.id}/renewal-requests", headers=headers_a)
        assert ren2.status_code == 409

        # 5. Endorsement rejects contract financial mutations (422) & accepts address correction
        bad_change = await client.post(
            f"/api/v1/customer/policies/{pol.id}/change-requests",
            json={"change_type": "address_correction", "proposed_data": {"idv_paise": "9999999"}},
            headers=headers_a,
        )
        assert bad_change.status_code == 422

        good_change = await client.post(
            f"/api/v1/customer/policies/{pol.id}/change-requests",
            json={"change_type": "address_correction", "proposed_data": {"address": "24 Mount Rd, Chennai"}},
            headers=headers_a,
        )
        assert good_change.status_code == 201

        # 6. Cancellation request never immediately cancels policy or fabricates refund
        cancel_res = await client.post(
            f"/api/v1/customer/policies/{pol.id}/cancellation-requests",
            json={"cancellation_reason": "Vehicle ownership transferred via RTO Form 29/30.", "terms_acknowledged": True},
            headers=headers_a,
        )
        assert cancel_res.status_code == 201
        assert cancel_res.json()["refund_amount_paise"] is None
        assert cancel_res.json()["refund_status"] == "unavailable"
        pol_after = (await client.get(f"/api/v1/customer/policies/{pol.id}", headers=headers_a)).json()
        assert pol_after["policy"]["status"] == "expiring_soon"  # Still not prematurely cancelled
    finally:
        get_settings.cache_clear()


async def test_quotes_unavailable_by_default_and_sandbox_comparison_proposal_guards(
    client: AsyncClient, db_session: AsyncSession, monkeypatch: object
) -> None:
    monkeypatch.setenv("INSURANCE_PROVIDER_MODE", "unavailable")  # type: ignore[attr-defined]
    get_settings.cache_clear()
    try:
        _, headers_a = await _seed_customer(client, "quotes.a@example.com", "+919876500203")
        veh = (
            await client.post(
                "/api/v1/customer/vehicles",
                json={
                    "registration_number": "KA05QT1122",
                    "make": "Maruti",
                    "model": "Swift",
                    "manufacturing_year": 2023,
                },
                headers=headers_a,
            )
        ).json()

        # Unavailable provider NEVER fabricates quotes -> 503
        unavail = await client.post(
            "/api/v1/customer/quotes",
            json={"vehicle_id": veh["id"], "product_type": "comprehensive"},
            headers=headers_a,
        )
        assert unavail.status_code == 503
        assert unavail.json()["error"]["code"] == "QUOTE_PROVIDER_UNAVAILABLE"

        # Enable clearly labeled sandbox fixture for comparison & purchase-gate tests
        monkeypatch.setenv("INSURANCE_PROVIDER_MODE", "sandbox_fixture")  # type: ignore[attr-defined]
        get_settings.cache_clear()

        comp_res = await client.post(
            "/api/v1/customer/quotes",
            json={"vehicle_id": veh["id"], "product_type": "comprehensive"},
            headers=headers_a,
        )
        assert comp_res.status_code == 201
        q_items = comp_res.json()["items"]
        assert len(q_items) == 2
        assert all(q["source_type"] == "demonstration_sandbox" for q in q_items)

        # Also request third_party to verify incompatible comparison warning
        tp_res = await client.post(
            "/api/v1/customer/quotes",
            json={"vehicle_id": veh["id"], "product_type": "third_party"},
            headers=headers_a,
        )
        tp_quote_id = tp_res.json()["items"][0]["id"]

        cmp = await client.post(
            "/api/v1/customer/quotes/compare",
            json={"quote_ids": [q_items[0]["id"], tp_quote_id]},
            headers=headers_a,
        )
        assert cmp.status_code == 200
        assert cmp.json()["compatible_products"] is False
        assert cmp.json()["compatibility_warning"] is not None

        # Sandbox quotes are blocked from binding purchase proposals even before payment/partner gate (409)
        prop = await client.post(
            "/api/v1/customer/proposals",
            json={"quote_id": q_items[0]["id"], "terms_acknowledged": True},
            headers=headers_a,
        )
        assert prop.status_code == 409
        assert prop.json()["error"]["code"] == "SANDBOX_QUOTE_NOT_PURCHASABLE"
    finally:
        get_settings.cache_clear()


async def test_phase3_audit_renewal_idempotency_expired_guards_and_state_machines(
    client: AsyncClient, db_session: AsyncSession, monkeypatch: object
) -> None:
    monkeypatch.setenv("INSURANCE_PROVIDER_MODE", "unavailable")  # type: ignore[attr-defined]
    get_settings.cache_clear()
    try:
        import pytest

        from app.core.exceptions import AppError
        from app.modules.insurance.models import InsuranceQuote, PolicyVehicleAssociation
        from app.modules.insurance.state_machines import (
            PURCHASE_TRANSITIONS,
            RENEWAL_TRANSITIONS,
            assert_valid_transition,
        )

        uid_a, headers_a = await _seed_customer(client, "audpol.a@example.com", "+919876500210")
        now = datetime.now(UTC)

        veh = Vehicle(
            customer_id=uid_a,
            registration_number="TN09AP5001",
            make="Hyundai",
            model="Verna",
            manufacturing_year=2024,
        )
        veh_assoc = Vehicle(
            customer_id=uid_a,
            registration_number="TN09AP5002",
            make="Honda",
            model="Elevate",
            manufacturing_year=2024,
        )
        db_session.add_all([veh, veh_assoc])
        await db_session.flush()

        pol_open = Policy(
            customer_id=uid_a,
            vehicle_id=veh.id,
            policy_number="POL-REN-IDEM-1",
            insurer_code="BAJAJ",
            insurer_name="Bajaj Allianz",
            policy_type="comprehensive",
            source_type="verified_existing",
            status="expiring_soon",
            verification_status="verified",
            effective_from=now - timedelta(days=340),
            effective_to=now + timedelta(days=25),
        )
        pol_expired = Policy(
            customer_id=uid_a,
            vehicle_id=veh.id,
            policy_number="POL-EXP-LOCK-1",
            insurer_code="TATA",
            insurer_name="Tata AIG",
            policy_type="comprehensive",
            source_type="verified_existing",
            status="expired",
            verification_status="verified",
            effective_from=now - timedelta(days=400),
            effective_to=now - timedelta(days=35),
        )
        db_session.add_all([pol_open, pol_expired])
        await db_session.flush()

        db_session.add(
            PolicyVehicleAssociation(
                customer_id=uid_a,
                vehicle_id=veh_assoc.id,
                policy_id=pol_open.id,
                association_status="active",
                verification_status="verified",
                effective_from=now - timedelta(days=340),
            )
        )
        live_quote = InsuranceQuote(
            customer_id=uid_a,
            vehicle_id=veh.id,
            provider_code="ICICI",
            insurer_name="ICICI Lombard",
            product_type="comprehensive",
            product_name="DriveShield",
            quote_status="available",
            source_type="partner_live",
            total_premium_paise=18_000_00,
            expires_at=now + timedelta(hours=6),
        )
        expired_quote = InsuranceQuote(
            customer_id=uid_a,
            vehicle_id=veh.id,
            provider_code="ICICI",
            insurer_name="ICICI Lombard",
            product_type="comprehensive",
            product_name="DriveShield Expired",
            quote_status="available",
            source_type="partner_live",
            total_premium_paise=18_000_00,
            expires_at=now - timedelta(minutes=10),
        )
        db_session.add_all([live_quote, expired_quote])
        await db_session.commit()

        # 1. Associated vehicle filter returns policy linked via PolicyVehicleAssociation
        assoc_pols = (
            await client.get(f"/api/v1/customer/policies?vehicle_id={veh_assoc.id}", headers=headers_a)
        ).json()
        assert assoc_pols["total_items"] == 1
        assert assoc_pols["items"][0]["id"] == str(pol_open.id)

        # 2. Renewal request idempotency replay returns identical request instead of failing 409
        r1 = await client.post(
            f"/api/v1/customer/policies/{pol_open.id}/renewal-requests",
            headers={**headers_a, "Idempotency-Key": "ren-idem-key-1"},
        )
        r2 = await client.post(
            f"/api/v1/customer/policies/{pol_open.id}/renewal-requests",
            headers={**headers_a, "Idempotency-Key": "ren-idem-key-1"},
        )
        assert r1.status_code == 201
        assert r2.status_code == 201
        assert r1.json()["id"] == r2.json()["id"]

        # 3. Endorsement blocked on expired policy (409 POLICY_EXPIRED)
        exp_change = await client.post(
            f"/api/v1/customer/policies/{pol_expired.id}/change-requests",
            json={"change_type": "address_correction", "proposed_data": {"address": "Chennai"}},
            headers=headers_a,
        )
        assert exp_change.status_code == 409
        assert exp_change.json()["error"]["code"] == "POLICY_EXPIRED"

        # 4. Partner-live quote uncontracted returns 503; expired quote returns 410
        prop_unavail = await client.post(
            "/api/v1/customer/proposals",
            json={"quote_id": str(live_quote.id), "terms_acknowledged": True},
            headers=headers_a,
        )
        assert prop_unavail.status_code == 503
        assert prop_unavail.json()["error"]["code"] == "PURCHASE_PARTNER_UNAVAILABLE"

        prop_exp = await client.post(
            "/api/v1/customer/proposals",
            json={"quote_id": str(expired_quote.id), "terms_acknowledged": True},
            headers=headers_a,
        )
        assert prop_exp.status_code == 410
        assert prop_exp.json()["error"]["code"] == "QUOTE_EXPIRED"

        # 5. State machine rejects illegal transitions
        with pytest.raises(AppError) as exc_ren:
            assert_valid_transition("not_eligible", "renewed", RENEWAL_TRANSITIONS)
        assert exc_ren.value.status_code == 409
        with pytest.raises(AppError) as exc_pur:
            assert_valid_transition("proposal_pending", "issued", PURCHASE_TRANSITIONS)
        assert exc_pur.value.status_code == 409
    finally:
        get_settings.cache_clear()
