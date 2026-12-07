"""Integration and security tests for the Life Insurance Management Module."""

import base64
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
    email: str = "life.cust@example.com",
) -> tuple[str, dict[str, str]]:
    uid = uuid4()
    phone = f"+9197{str(uid.int)[:8]}"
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
async def test_life_catalogue_calculators_comparison_and_tax(client: AsyncClient) -> None:
    # 1. Catalogue returns seeded reference products across categories
    r_prod = await client.get("/api/v1/life/products")
    assert r_prod.status_code == 200
    products = r_prod.json()
    assert len(products) >= 6
    assert all(p["is_reference_only"] is True for p in products)

    # 2. Term insurance premium calculator
    r_prem = await client.post(
        "/api/v1/life/calculator/premium",
        json={
            "product_id": products[0]["id"],
            "age": 32,
            "gender": "male",
            "sum_assured_paise": 1_000_000_000,
            "policy_term_years": 25,
            "payment_frequency": "annual",
            "tobacco_user": False,
            "selected_riders": ["ADB", "CI"],
        },
    )
    assert r_prem.status_code == 200
    prem = r_prem.json()
    assert prem["is_demonstration"] is True
    assert prem["total_annual_premium_paise"] > prem["annual_base_premium_paise"]
    assert prem["gst_paise"] >= 0

    # 3. Life cover requirement calculator (PV model)
    r_cov = await client.post(
        "/api/v1/life/calculator/coverage",
        json={
            "annual_income_inr": 1_200_000,
            "monthly_household_expenses_inr": 50_000,
            "support_years": 20,
            "inflation_rate_percent": 6.0,
            "investment_return_percent": 8.0,
            "total_liabilities_inr": 2_500_000,
            "future_goals_inr": 1_500_000,
            "existing_assets_inr": 500_000,
            "existing_life_cover_inr": 1_000_000,
        },
    )
    assert r_cov.status_code == 200
    cov = r_cov.json()
    assert cov["recommended_life_cover_inr"] > 0
    assert cov["pv_family_needs_inr"] > 0
    assert len(cov["educational_benchmark_range_inr"]) == 2

    # 4. Side-by-side 3-plan comparison
    ids = [p["id"] for p in products[:3]]
    r_cmp = await client.post("/api/v1/life/plans/compare", json={"product_ids": ids})
    assert r_cmp.status_code == 200
    assert len(r_cmp.json()) == 3

    # 5. Section 80C & 10(10D) Tax Estimator: New regime 80C = 0; Old regime caps at 1.5L
    r_new = await client.post(
        "/api/v1/life/tax/estimate",
        json={
            "financial_year": "2025-26",
            "tax_regime": "new_regime",
            "annual_life_premium_inr": 45_000,
            "sum_assured_inr": 10_000_000,
            "policy_type": "term_life",
            "issued_on_or_after_apr_2023": True,
            "other_80c_investments_inr": 100_000,
        },
    )
    assert r_new.status_code == 200
    assert r_new.json()["eligible_80c_life_premium_inr"] == 0
    assert r_new.json()["eligible_80c_total_inr"] == 0

    r_old = await client.post(
        "/api/v1/life/tax/estimate",
        json={
            "financial_year": "2025-26",
            "tax_regime": "old_regime",
            "annual_life_premium_inr": 600_000,
            "sum_assured_inr": 5_000_000,
            "policy_type": "endowment",
            "issued_on_or_after_apr_2023": True,
            "other_80c_investments_inr": 50_000,
        },
    )
    assert r_old.status_code == 200
    old_tax = r_old.json()
    assert old_tax["eligible_80c_total_inr"] <= 150_000
    assert "taxable" in old_tax["section_10_10d_maturity_status"].lower()


@pytest.mark.anyio
async def test_life_application_nominee_isolation_claims_assistant_and_admin_rbac(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    _, cust1_headers = await _seed_user(client, db_session, role="customer", email="life1@example.com")
    _, cust2_headers = await _seed_user(client, db_session, role="customer", email="life2@example.com")
    _, admin_headers = await _seed_user(client, db_session, role="admin", email="life.admin@example.com")

    products = (await client.get("/api/v1/life/products")).json()
    product_id = products[0]["id"]

    # 1. Explicit consent enforcement -> 422
    r_no_consent = await client.post(
        "/api/v1/life/applications",
        headers={**cust1_headers, "Idempotency-Key": str(uuid4())},
        json={
            "product_id": product_id,
            "applicant_name": "Arun Kumar",
            "applicant_age": 31,
            "tobacco_user": False,
            "occupation": "Software Engineer",
            "annual_income_paise": 180_000_000,
            "sum_assured_paise": 1_000_000_000,
            "policy_term_years": 25,
            "payment_frequency": "annual",
            "selected_riders": ["ADB"],
            "medical_disclosures": "No pre-existing illnesses.",
            "consent_accepted": False,
            "nominee": {
                "full_name": "Priya Arun",
                "relationship": "Spouse",
                "date_of_birth": "1996-05-14",
                "share_percent": 100,
            },
        },
    )
    assert r_no_consent.status_code == 422

    # 2. Valid application creates demo_issued policy + nominee
    idem = str(uuid4())
    r_app = await client.post(
        "/api/v1/life/applications",
        headers={**cust1_headers, "Idempotency-Key": idem},
        json={
            "product_id": product_id,
            "applicant_name": "Arun Kumar",
            "applicant_age": 31,
            "tobacco_user": False,
            "occupation": "Software Engineer",
            "annual_income_paise": 180_000_000,
            "sum_assured_paise": 1_000_000_000,
            "policy_term_years": 25,
            "payment_frequency": "annual",
            "selected_riders": ["ADB"],
            "medical_disclosures": "No pre-existing illnesses.",
            "consent_accepted": True,
            "nominee": {
                "full_name": "Priya Arun",
                "relationship": "Spouse",
                "date_of_birth": "1996-05-14",
                "share_percent": 100,
            },
        },
    )
    assert r_app.status_code == 201
    policy = r_app.json()
    assert policy["policy_status"] == "demo_issued"
    assert policy["is_demonstration"] is True
    assert len(policy["nominees"]) == 1

    # 3. Cross-customer isolation -> cust2 cannot read cust1 policy or add nominee (404)
    r_c2_policies = await client.get("/api/v1/life/policies", headers=cust2_headers)
    assert r_c2_policies.status_code == 200
    assert r_c2_policies.json() == []

    r_c2_nom = await client.post(
        f"/api/v1/life/policies/{policy['id']}/nominees",
        headers=cust2_headers,
        json={
            "full_name": "Intruder",
            "relationship": "Other",
            "date_of_birth": "1990-01-01",
            "share_percent": 10,
        },
    )
    assert r_c2_nom.status_code == 404

    # 4. Death claim + document upload + SHA-256 duplicate protection (409)
    r_claim = await client.post(
        "/api/v1/life/claims",
        headers=cust1_headers,
        json={
            "policy_id": policy["id"],
            "life_assured_name": "Arun Kumar",
            "date_of_death": "2026-11-10",
            "cause_of_death": "Natural causes",
            "claimant_name": "Priya Arun",
            "claimant_relationship": "Spouse",
        },
    )
    assert r_claim.status_code == 201
    claim = r_claim.json()
    assert claim["claim_status"] == "submitted"

    b64_doc = base64.b64encode(b"%PDF-1.4\nDeath Certificate Sample\n%%EOF").decode("ascii")
    r_doc1 = await client.post(
        f"/api/v1/life/claims/{claim['id']}/documents",
        headers=cust1_headers,
        json={
            "document_category": "death_certificate",
            "original_filename": "death_cert.pdf",
            "content_type": "application/pdf",
            "file_base64": b64_doc,
        },
    )
    assert r_doc1.status_code == 201
    assert r_doc1.json()["ocr_status"] == "extracted_for_verification"

    r_doc_dup = await client.post(
        f"/api/v1/life/claims/{claim['id']}/documents",
        headers=cust1_headers,
        json={
            "document_category": "death_certificate",
            "original_filename": "death_cert.pdf",
            "content_type": "application/pdf",
            "file_base64": b64_doc,
        },
    )
    assert r_doc_dup.status_code == 409

    # 5. InsureMate Life Assistant EN + Tamil
    r_ai_en = await client.post(
        "/api/v1/life/assistant/chat",
        json={"message": "How much term life cover do I need and what about 80C?", "language": "en"},
    )
    assert r_ai_en.status_code == 200
    assert r_ai_en.json()["detected_language"] == "en"

    r_ai_ta = await client.post(
        "/api/v1/life/assistant/chat",
        json={"message": "Term insurance premium eppadi calculate panradhu? 10(10D) tax pathi sollunga.", "language": "ta"},
    )
    assert r_ai_ta.status_code == 200
    assert r_ai_ta.json()["detected_language"] == "ta"

    # 6. Admin RBAC: customer -> 403, admin -> 200/201
    r_adm_deny = await client.get("/api/v1/admin/life/claims", headers=cust1_headers)
    assert r_adm_deny.status_code == 403

    r_adm_claims = await client.get("/api/v1/admin/life/claims", headers=admin_headers)
    assert r_adm_claims.status_code == 200
    assert len(r_adm_claims.json()) >= 1
