"""Integration and security tests for the Health Insurance Management Module."""

from uuid import uuid4

import pytest
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.identity.models import UserRole
from tests.conftest import mint_test_jwt


async def _seed_user(
    client: AsyncClient,
    db: AsyncSession,
    *,
    role: str = "customer",
    email: str = "health.cust@example.com",
) -> tuple[str, dict[str, str]]:
    uid = uuid4()
    phone = f"+9198{str(uid.int)[:8]}"
    token = mint_test_jwt(user_id=uid, email=email, email_verified=True, phone=phone)
    headers = {"Authorization": f"Bearer {token}"}
    r = await client.post("/api/v1/auth/session-sync", headers=headers)
    assert r.status_code == 200
    if role != "customer":
        ur = await db.scalar(select(UserRole).where(UserRole.user_id == uid))
        assert ur is not None
        ur.role = role
        await db.commit()
    return str(uid), headers


@pytest.mark.anyio
async def test_health_catalogue_estimator_comparison_and_tax(client: AsyncClient) -> None:
    # 1. Catalogue includes Arogya Sanjeevani reference & 6 product types
    r_prod = await client.get("/api/v1/health/products")
    assert r_prod.status_code == 200
    products = r_prod.json()
    assert len(products) >= 6
    assert any(p["product_type"] == "arogya_sanjeevani" for p in products)

    # 2. Premium estimator & AI recommendation
    r_est = await client.post(
        "/api/v1/health/quotes/estimate",
        json={
            "product_type": "family_floater",
            "applicant_age": 34,
            "pincode": "600001",
            "members_count": 3,
            "member_relationships": ["self", "spouse", "child"],
            "sum_insured_paise": 100_000_000,
            "policy_duration_years": 2,
            "has_pre_existing_conditions": False,
        },
    )
    assert r_est.status_code == 200
    est = r_est.json()
    assert est["is_indicative"] is True
    assert "not an insurer quotation" in est["disclaimer"]
    assert len(est["recommendations"]) >= 1

    # 3. Side-by-side comparison (up to 3 plans)
    ids = [p["id"] for p in products[:3]]
    r_cmp = await client.post("/api/v1/health/plans/compare", json={"product_ids": ids})
    assert r_cmp.status_code == 200
    assert len(r_cmp.json()) == 3

    # 4. Tax estimator: New regime returns 0; Old regime divides multi-year proportionally
    r_new = await client.post(
        "/api/v1/health/tax/estimate",
        json={
            "tax_regime": "new_regime",
            "self_family_premium_inr": 24000,
            "parents_premium_inr": 30000,
            "section_80c_investments_inr": 150000,
        },
    )
    assert r_new.status_code == 200
    assert r_new.json()["eligible_80d_total_inr"] == 0
    assert r_new.json()["eligible_80c_inr"] == 0

    r_old = await client.post(
        "/api/v1/health/tax/estimate",
        json={
            "tax_regime": "old_regime",
            "self_family_senior": False,
            "parents_senior": True,
            "self_family_premium_inr": 40000,
            "parents_premium_inr": 60000,
            "preventive_checkup_inr": 5000,
            "policy_duration_years": 2,
            "section_80c_investments_inr": 180000,
        },
    )
    assert r_old.status_code == 200
    old_data = r_old.json()
    assert old_data["annual_proportional_self_premium_inr"] == 20000
    assert old_data["eligible_80d_self_family_inr"] == 25000
    assert old_data["eligible_80d_parents_inr"] == 30000
    assert old_data["eligible_80c_inr"] == 150000


@pytest.mark.anyio
async def test_health_policy_claims_ocr_duplicate_isolation_and_admin(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    _, cust_a = await _seed_user(client, db_session, role="customer", email="ha@example.com")
    _, cust_b = await _seed_user(client, db_session, role="customer", email="hb@example.com")
    _, admin_h = await _seed_user(client, db_session, role="admin", email="hadmin@example.com")

    products = (await client.get("/api/v1/health/products")).json()
    prod_id = products[0]["id"]

    # Missing medical consent is rejected
    r_no_consent = await client.post(
        "/api/v1/health/policies/apply",
        json={
            "product_id": prod_id,
            "pincode": "600001",
            "sum_insured_paise": 50_000_000,
            "policy_duration_years": 1,
            "medical_disclosure_consent": False,
            "members": [{"full_name": "Karthik", "relationship": "self", "age": 32}],
        },
        headers={**cust_a, "Idempotency-Key": "h-idem-1"},
    )
    assert r_no_consent.status_code == 422

    # Valid application creates demonstration policy
    r_apply = await client.post(
        "/api/v1/health/policies/apply",
        json={
            "product_id": prod_id,
            "pincode": "600001",
            "sum_insured_paise": 50_000_000,
            "policy_duration_years": 1,
            "medical_disclosure_consent": True,
            "members": [{"full_name": "Karthik", "relationship": "self", "age": 32}],
        },
        headers={**cust_a, "Idempotency-Key": "h-idem-2"},
    )
    assert r_apply.status_code == 201
    pol = r_apply.json()
    assert pol["is_demonstration"] is True
    assert pol["policy_status"] == "demo_issued"

    # Cross-customer isolation returns 404
    assert (await client.get(f"/api/v1/health/policies/{pol['id']}", headers=cust_b)).status_code == 404

    # Claim submission & document OCR + duplicate detection
    r_claim = await client.post(
        "/api/v1/health/claims",
        json={
            "policy_id": pol["id"],
            "insured_member_name": "Karthik",
            "claim_type": "reimbursement",
            "hospital_name": "Apollo Hospital",
            "hospital_location": "Chennai",
            "admission_date": "2026-11-20",
            "discharge_date": "2026-11-22",
            "treatment_category": "Daycare Surgery",
            "claimed_amount_paise": 4_500_000,
        },
        headers=cust_a,
    )
    assert r_claim.status_code == 201
    claim_id = r_claim.json()["id"]

    import base64

    b64_bill = base64.b64encode(b"%PDF-1.4\nsample hospital bill\n%%EOF").decode("ascii")
    r_doc1 = await client.post(
        f"/api/v1/health/claims/{claim_id}/documents",
        json={
            "document_category": "hospital_bill",
            "original_filename": "bill.pdf",
            "content_type": "application/pdf",
            "file_base64": b64_bill,
        },
        headers=cust_a,
    )
    assert r_doc1.status_code == 201
    assert r_doc1.json()["ocr_status"] == "extracted_for_verification"

    # Duplicate upload rejected with 409
    r_doc2 = await client.post(
        f"/api/v1/health/claims/{claim_id}/documents",
        json={
            "document_category": "hospital_bill",
            "original_filename": "bill.pdf",
            "content_type": "application/pdf",
            "file_base64": b64_bill,
        },
        headers=cust_a,
    )
    assert r_doc2.status_code == 409

    # Tamil & English AI assistant
    r_ai_ta = await client.post(
        "/api/v1/health/assistant/chat",
        json={"message": "Section 80D la evlo tax deduction claim pannalam?", "language": "auto"},
    )
    assert r_ai_ta.status_code == 200
    assert r_ai_ta.json()["detected_language"] == "ta"

    # Admin RBAC: customer gets 403, admin gets 200
    assert (await client.get("/api/v1/admin/health/claims", headers=cust_a)).status_code == 403
    r_adm = await client.get("/api/v1/admin/health/claims", headers=admin_h)
    assert r_adm.status_code == 200
    assert len(r_adm.json()) >= 1
