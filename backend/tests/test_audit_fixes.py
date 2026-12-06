"""Regression tests for repository audit bug fixes."""

import base64
from uuid import uuid4

import pytest

from app.core.exceptions import AppError
from app.core.security import AuthenticatedClaims, CurrentPrincipal
from app.modules.assistant.tool_registry import execute_allowed_tool
from app.modules.dashboard.models import Vehicle
from app.modules.health.models import HealthInsuranceClaim
from app.modules.health.service import HealthInsuranceService
from app.modules.intelligence.features import build_features_from_claim_records
from app.modules.life.models import LifeInsuranceClaim
from app.modules.life.service import LifeInsuranceService


def _make_principal() -> CurrentPrincipal:
    uid = uuid4()
    claims = AuthenticatedClaims(
        user_id=uid,
        email="cust@example.com",
        email_verified=True,
        phone=None,
        aal="aal1",
        amr_methods=("pwd",),
        iat=None,
        session_id=None,
        raw_claims={},
    )
    return CurrentPrincipal(
        user_id=uid,
        role="customer",
        account_status="active",
        email="cust@example.com",
        email_verified=True,
        phone_e164=None,
        phone_verified=False,
        aal="aal1",
        mfa_enrolled=False,
        onboarding_completed=True,
        claims=claims,
    )


def test_ml_features_preserve_zero_deductible() -> None:
    res = build_features_from_claim_records(
        manufacturing_year=2023,
        vehicle_category="private_car",
        fuel_type="petrol",
        policy_type="zero_depreciation",
        policy_deductible_paise=0,
        policy_idv_paise=60_000_000,
        accident_type="collision",
        damage_categories=["front_bumper"],
        third_party_involved=False,
        customer_estimated_amount_paise=2_500_000,
        reference_year=2026,
    )
    assert res.valid is True
    assert res.features["policy_deductible_inr"] == 0.0


@pytest.mark.asyncio
async def test_health_and_life_upload_reject_spoofed_magic_bytes(db_session) -> None:
    principal = _make_principal()
    fake_png_bytes = base64.b64encode(b"<svg><script>alert(1)</script></svg>").decode("ascii")

    h_claim = HealthInsuranceClaim(
        policy_id=uuid4(),
        claim_reference="HLT-TEST-001",
        customer_id=principal.user_id,
        insured_member_name="Test Member",
        claim_type="reimbursement",
        hospital_name="Apollo",
        hospital_location="Chennai",
        admission_date="2026-11-01",
        discharge_date="2026-11-03",
        treatment_category="inpatient",
        claimed_amount_paise=500_000,
    )
    l_claim = LifeInsuranceClaim(
        policy_id=uuid4(),
        claim_reference="LIF-TEST-001",
        customer_id=principal.user_id,
        life_assured_name="Test Life",
        date_of_death="2026-11-01",
        claimant_name="Nominee",
        claimant_relationship="spouse",
    )
    db_session.add_all([h_claim, l_claim])
    await db_session.commit()

    health_svc = HealthInsuranceService(db_session)
    with pytest.raises(AppError) as exc_h:
        await health_svc.upload_claim_document(
            principal,
            h_claim.id,
            document_category="hospital_bill",
            original_filename="bill.png",
            content_type="image/png",
            file_base64=fake_png_bytes,
        )
    assert exc_h.value.status_code == 415

    life_svc = LifeInsuranceService(db_session)
    with pytest.raises(AppError) as exc_l:
        await life_svc.upload_claim_document(
            principal,
            l_claim.id,
            document_category="death_certificate",
            original_filename="cert.pdf",
            content_type="application/pdf",
            file_base64=fake_png_bytes,
        )
    assert exc_l.value.status_code == 415


@pytest.mark.asyncio
async def test_assistant_get_my_vehicles_masks_registration(db_session) -> None:
    principal = _make_principal()
    v = Vehicle(
        customer_id=principal.user_id,
        registration_number="TN09AB1234",
        make="Hyundai",
        model="i20",
        manufacturing_year=2023,
        fuel_type="petrol",
        vehicle_category="private_car",
        usage_type="private",
        verification_status="verified",
    )
    db_session.add(v)
    await db_session.commit()

    res = await execute_allowed_tool(
        db_session,
        principal=principal,
        tool_name="get_my_vehicles",
    )
    vehicles = res.data["vehicles"]
    assert len(vehicles) == 1
    assert vehicles[0]["registration_number"] == "TN09****1234"
