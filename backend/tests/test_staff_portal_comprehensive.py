"""Comprehensive Staff Portal tests covering RBAC, Invitations, Inactive Staff, Tasks, Claims, Underwriting, OCR, Fraud, Copilot, Finance Maker-Checker, and Supervisor."""

from datetime import UTC, datetime
from uuid import UUID, uuid4

from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.dashboard.models import Claim, Policy, Vehicle
from app.modules.documents.models import Document, DocumentExtractedField, DocumentOCRResult
from app.modules.identity.models import UserRole
from app.modules.life.models import LifeInsuranceApplication, LifeInsuranceProduct
from app.modules.payments.models import Payment, PaymentOrder, PremiumObligation, Refund
from app.modules.staff.models import FraudCase, StaffProfile
from tests.conftest import mint_test_jwt


async def _provision_staff_user(
    client: AsyncClient,
    db: AsyncSession,
    *,
    role: str,
    email: str,
    employment_status: str = "active",
    account_status: str = "active",
    underwriting_limit_paise: int = 10_000_000,
) -> tuple[UUID, str]:
    uid = uuid4()
    token = mint_test_jwt(user_id=uid, email=email, aal="aal2")
    sync = await client.post("/api/v1/auth/session-sync", headers={"Authorization": f"Bearer {token}"})
    assert sync.status_code == 200

    ur = await db.scalar(select(UserRole).where(UserRole.user_id == uid))
    assert ur is not None
    ur.role = role
    sp = StaffProfile(
        id=uid,
        employee_code=f"EMP-{str(uid)[:6].upper()}",
        full_name=f"Test {role}",
        work_email=email,
        insurance_scope="all",
        employment_status=employment_status,
        account_status=account_status,
        underwriting_authority_limit_paise=underwriting_limit_paise,
    )
    db.add(sp)
    await db.commit()
    return uid, token


async def test_staff_rbac_profile_and_customer_isolation(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    cust_uid = uuid4()
    cust_token = mint_test_jwt(user_id=cust_uid, email="cust-iso@example.com")
    await client.post("/api/v1/auth/session-sync", headers={"Authorization": f"Bearer {cust_token}"})

    # Customer must be denied on all staff endpoints
    for path in ("/api/v1/staff/profile", "/api/v1/staff/dashboard", "/api/v1/staff/tasks"):
        r = await client.get(path, headers={"Authorization": f"Bearer {cust_token}"})
        assert r.status_code == 403

    # Underwriter retrieves server-authoritative profile & permissions
    _, uw_token = await _provision_staff_user(
        client, db_session, role="underwriter", email="uw1@autoinsure.in"
    )
    r_prof = await client.get("/api/v1/staff/profile", headers={"Authorization": f"Bearer {uw_token}"})
    assert r_prof.status_code == 200
    body = r_prof.json()
    assert body["role"] == "underwriter"
    assert "applications.underwrite" in body["permissions"]
    assert "finance.refund.approve" not in body["permissions"]


async def test_inactive_staff_account_blocked_and_admin_invitation(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    _, inactive_token = await _provision_staff_user(
        client,
        db_session,
        role="claims_officer",
        email="terminated@autoinsure.in",
        employment_status="terminated",
    )
    r_blocked = await client.get(
        "/api/v1/staff/dashboard", headers={"Authorization": f"Bearer {inactive_token}"}
    )
    assert r_blocked.status_code == 403
    assert r_blocked.json()["error"]["code"] == "STAFF_ACCOUNT_INACTIVE"

    _, admin_token = await _provision_staff_user(
        client, db_session, role="admin", email="admin-prov@autoinsure.in"
    )
    r_inv = await client.post(
        "/api/v1/staff/admin/invitations",
        json={
            "email": "new.verifier@autoinsure.in",
            "full_name": "New Verifier",
            "role_code": "document_verifier",
            "insurance_scope": "health",
        },
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert r_inv.status_code == 201
    assert r_inv.json()["role_code"] == "document_verifier"


async def test_staff_tasks_ownership_and_escalation(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    _, officer1_token = await _provision_staff_user(
        client, db_session, role="claims_officer", email="off1@autoinsure.in"
    )
    _, officer2_token = await _provision_staff_user(
        client, db_session, role="claims_officer", email="off2@autoinsure.in"
    )

    r_create = await client.post(
        "/api/v1/staff/tasks",
        json={
            "title": "Verify accident photos",
            "insurance_type": "motor",
            "priority": "high",
            "related_reference": "CLM-2026-0001",
        },
        headers={"Authorization": f"Bearer {officer1_token}"},
    )
    assert r_create.status_code == 201
    task_id = r_create.json()["id"]

    # Officer 2 cannot modify Officer 1's task
    r_other = await client.patch(
        f"/api/v1/staff/tasks/{task_id}/status",
        json={"status": "completed", "note": "Unauthorized attempt"},
        headers={"Authorization": f"Bearer {officer2_token}"},
    )
    assert r_other.status_code == 403

    # Officer 1 can update status and escalate
    r_esc = await client.post(
        f"/api/v1/staff/tasks/{task_id}/escalate",
        json={"reason": "Need supervisor review for high value claim."},
        headers={"Authorization": f"Bearer {officer1_token}"},
    )
    assert r_esc.status_code == 200
    assert r_esc.json()["status"] == "escalated"


async def test_document_verification_and_ocr_correction_preserves_original(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    _, verifier_token = await _provision_staff_user(
        client, db_session, role="document_verifier", email="docv@autoinsure.in"
    )
    cust_uid = uuid4()
    cust_tok = mint_test_jwt(user_id=cust_uid, email="doc-owner@example.com")
    await client.post("/api/v1/auth/session-sync", headers={"Authorization": f"Bearer {cust_tok}"})

    doc = Document(
        customer_id=cust_uid,
        document_type="rc_book",
        original_filename="rc.pdf",
        storage_object_key=f"verified/{cust_uid}/{uuid4()}.pdf",
        content_type="application/pdf",
        file_size=1234,
        upload_status="uploaded",
        processing_status="extraction_completed",
        verification_status="review_required",
        malware_scan_status="clean",
    )
    db_session.add(doc)
    await db_session.flush()
    db_session.add(
        DocumentOCRResult(
            document_id=doc.id,
            customer_id=cust_uid,
            ocr_provider="paddleocr",
            model_version="3.7.0",
            processing_status="completed",
            mean_confidence=0.65,
        )
    )
    db_session.add(
        DocumentExtractedField(
            document_id=doc.id,
            customer_id=cust_uid,
            field_name="registration_number",
            extracted_value="TN09AB123",
            confidence=0.65,
        )
    )
    await db_session.commit()

    r_corr = await client.post(
        f"/api/v1/staff/documents/{doc.id}/correct",
        json={
            "field_name": "registration_number",
            "corrected_value": "TN09AB1234",
            "reason": "Missing final digit in OCR output",
        },
        headers={"Authorization": f"Bearer {verifier_token}"},
    )
    assert r_corr.status_code == 200
    assert r_corr.json()["original_value"] == "TN09AB123"
    assert r_corr.json()["corrected_value"] == "TN09AB1234"

    # Verify original OCR extracted field was NOT silently mutated
    orig_field = await db_session.scalar(
        select(DocumentExtractedField).where(DocumentExtractedField.document_id == doc.id)
    )
    assert orig_field is not None
    assert orig_field.extracted_value == "TN09AB123"


async def test_underwriting_authority_limit_and_copilot_permissions(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    _, uw_token = await _provision_staff_user(
        client,
        db_session,
        role="underwriter",
        email="uw-limit@autoinsure.in",
        underwriting_limit_paise=500_000_00,  # ₹5 lakh limit
    )
    cust_uid = uuid4()
    cust_tok = mint_test_jwt(user_id=cust_uid, email="life-app@example.com")
    await client.post("/api/v1/auth/session-sync", headers={"Authorization": f"Bearer {cust_tok}"})

    prod = LifeInsuranceProduct(
        code=f"TERM-{str(uuid4())[:6]}",
        name="Term Shield",
        insurer_name="AutoInsure Life",
        product_category="term_life",
        min_sum_assured_paise=100_000_00,
        max_sum_assured_paise=5_000_000_00,
        death_benefit_summary="100% Sum Assured",
        maturity_benefit_summary="None",
        medical_underwriting_summary="Tele-medical",
        source_reference="IRDAI",
        last_verified_date="2026-12-01",
    )
    db_session.add(prod)
    await db_session.flush()

    app_row = LifeInsuranceApplication(
        customer_id=cust_uid,
        product_id=prod.id,
        application_reference=f"LAPP-{str(uuid4())[:6].upper()}",
        applicant_name="Arjun Kumar",
        applicant_age=34,
        tobacco_user=False,
        occupation="Engineer",
        annual_income_paise=1_200_000_00,
        sum_assured_paise=1_000_000_00,  # ₹10 lakh > ₹5 lakh limit
        policy_term_years=20,
        payment_frequency="annual",
        consent_accepted=True,
        application_status="submitted",
        idempotency_key=f"idem-{uuid4()}",
    )
    db_session.add(app_row)
    await db_session.commit()

    # Exceeds delegated authority -> 403
    r_exceed = await client.post(
        f"/api/v1/staff/applications/life/{app_row.id}/underwrite",
        json={
            "decision": "approved",
            "risk_rating": "standard",
            "observations": "Looks standard.",
            "recommendation": "Approve",
        },
        headers={"Authorization": f"Bearer {uw_token}"},
    )
    assert r_exceed.status_code == 403

    # Recommend approve is allowed
    r_rec = await client.post(
        f"/api/v1/staff/applications/life/{app_row.id}/underwrite",
        json={
            "decision": "recommended_approve",
            "risk_rating": "standard",
            "observations": "Income and health match.",
            "recommendation": "Recommend approval by senior underwriter",
        },
        headers={"Authorization": f"Bearer {uw_token}"},
    )
    assert r_rec.status_code == 200

    # Support user cannot invoke Fraud Copilot domain
    _, support_token = await _provision_staff_user(
        client, db_session, role="customer_support", email="sup@autoinsure.in"
    )
    r_cop_deny = await client.post(
        "/api/v1/staff/copilot/chat",
        json={"assistant_domain": "fraud", "prompt": "Show fraud cases"},
        headers={"Authorization": f"Bearer {support_token}"},
    )
    assert r_cop_deny.status_code == 403


async def test_finance_maker_checker_refund_and_supervisor_overview(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    fin_uid, fin_token = await _provision_staff_user(
        client, db_session, role="finance_manager", email="fin@autoinsure.in"
    )
    _, sup_token = await _provision_staff_user(
        client, db_session, role="operations_supervisor", email="supv@autoinsure.in"
    )
    cust_uid = uuid4()
    cust_tok = mint_test_jwt(user_id=cust_uid, email="pay-cust@example.com")
    await client.post("/api/v1/auth/session-sync", headers={"Authorization": f"Bearer {cust_tok}"})

    veh = Vehicle(
        customer_id=cust_uid,
        registration_number=f"TN09AB{str(uuid4().int)[:4]}",
        vehicle_category="private_car",
        make="Maruti",
        model="Swift",
        manufacturing_year=2022,
    )
    db_session.add(veh)
    await db_session.flush()
    pol = Policy(
        customer_id=cust_uid,
        vehicle_id=veh.id,
        policy_number=f"POL-{uuid4().hex[:8].upper()}",
        policy_number_masked="****9999",
        insurer_code="AUTOINS",
        insurer_name="AutoInsure",
        policy_type="comprehensive",
        product_name="Motor Shield",
        idv_paise=500_000_00,
        total_premium_paise=1_200_000,
        status="active",
        effective_from=datetime.now(UTC),
    )
    db_session.add(pol)
    await db_session.flush()
    obl = PremiumObligation(
        customer_id=cust_uid,
        policy_id=pol.id,
        obligation_type="renewal_premium",
        amount_paise=1_200_000,
        status="paid",
    )
    db_session.add(obl)
    await db_session.flush()
    order = PaymentOrder(
        customer_id=cust_uid,
        premium_obligation_id=obl.id,
        gateway_order_id=f"order_{uuid4().hex[:10]}",
        receipt_ref=f"rcpt_{uuid4().hex[:8]}",
        amount_paise=1_200_000,
        idempotency_reference=f"ord-{uuid4()}",
        expires_at=datetime.now(UTC),
        order_status="paid",
    )
    db_session.add(order)
    await db_session.flush()
    pay = Payment(
        customer_id=cust_uid,
        premium_obligation_id=obl.id,
        payment_order_id=order.id,
        gateway_payment_id=f"pay_{uuid4().hex[:10]}",
        amount_paise=1_200_000,
        payment_status="payment_captured",
    )
    db_session.add(pay)
    await db_session.flush()
    ref_self = Refund(
        customer_id=cust_uid,
        payment_id=pay.id,
        requested_amount_paise=200_000,
        refund_status="requested",
        reason="Duplicate charge",
        authorized_by=str(fin_uid),
        idempotency_reference=f"ref-{uuid4()}",
    )
    db_session.add(ref_self)
    await db_session.commit()

    # Maker-checker blocks approving own refund
    r_mc = await client.post(
        f"/api/v1/staff/finance/refunds/{ref_self.id}/approve",
        json={"decision": "approved", "note": "Self-approve attempt"},
        headers={"Authorization": f"Bearer {fin_token}"},
    )
    assert r_mc.status_code == 403
    assert r_mc.json()["error"]["code"] == "MAKER_CHECKER_VIOLATION"

    # Supervisor overview works for operations_supervisor, blocked for finance_manager
    r_sup_ok = await client.get(
        "/api/v1/staff/supervisor/overview", headers={"Authorization": f"Bearer {sup_token}"}
    )
    assert r_sup_ok.status_code == 200
    r_sup_deny = await client.get(
        "/api/v1/staff/supervisor/overview", headers={"Authorization": f"Bearer {fin_token}"}
    )
    assert r_sup_deny.status_code == 403

    # Fraud case update test
    fc = FraudCase(
        case_reference=f"FRD-{uuid4().hex[:6].upper()}",
        insurance_type="motor",
        claim_reference="CLM-2026-9999",
        risk_score=0.82,
        risk_category="elevated",
        scoring_method="isolation_forest_plus_rules",
        indicators_json=["High claim-to-IDV ratio"],
        explanation_summary="Flagged for review",
        status="new_alert",
    )
    db_session.add(fc)
    await db_session.commit()

    _, fraud_tok = await _provision_staff_user(
        client, db_session, role="fraud_investigator", email="frd@autoinsure.in"
    )
    r_fc = await client.patch(
        f"/api/v1/staff/fraud/cases/{fc.id}",
        json={"status": "under_investigation", "outcome_summary": "Reviewing garage invoice."},
        headers={"Authorization": f"Bearer {fraud_tok}"},
    )
    assert r_fc.status_code == 200
    assert r_fc.json()["status"] == "under_investigation"

    # Claims officer can view motor claims queue
    _, clm_tok = await _provision_staff_user(
        client, db_session, role="claims_officer", email="clmoff@autoinsure.in"
    )
    claim = Claim(
        claim_number=f"CLM-2026-{uuid4().hex[:6].upper()}",
        customer_id=cust_uid,
        policy_id=pol.id,
        vehicle_id=veh.id,
        accident_at=datetime.now(UTC),
        accident_type="collision",
        internal_status="submitted",
        customer_status="submitted",
    )
    db_session.add(claim)
    await db_session.commit()
    r_clm = await client.get(
        "/api/v1/staff/claims?insurance_type=motor",
        headers={"Authorization": f"Bearer {clm_tok}"},
    )
    assert r_clm.status_code == 200
    assert len(r_clm.json()) >= 1
