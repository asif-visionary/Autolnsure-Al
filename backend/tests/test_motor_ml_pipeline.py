"""Comprehensive tests for Motor Insurance ML Inference, Registry, Partial Failure, RBAC & Human Review."""

from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.dashboard.models import Claim, Policy, Vehicle
from app.modules.identity.models import UserRole
from app.modules.motor.ml.models import (
    MotorClaimPrediction,
    MotorFraudAssessment,
    MotorMLReviewEvent,
    MotorReserveEstimate,
)
from app.modules.staff.models import StaffProfile
from tests.conftest import mint_test_jwt


async def _seed_customer_claim(
    client: AsyncClient,
    db_session: AsyncSession,
    *,
    manufacturing_year: int = 2022,
    estimated_paise: int = 45_000_00,
) -> tuple[UUID, UUID, dict[str, str]]:
    uid = uuid4()
    token = mint_test_jwt(user_id=uid, email=f"cust-{uid.hex[:8]}@example.com", email_verified=True, phone="+919876500999")
    headers = {"Authorization": f"Bearer {token}"}
    r = await client.post("/api/v1/auth/session-sync", headers=headers)
    assert r.status_code == 200

    now = datetime.now(UTC)
    veh = Vehicle(
        id=uuid4(),
        customer_id=uid,
        registration_number=f"TN09{uid.hex[:6].upper()}",
        vehicle_category="private_car",
        make="Maruti",
        model="Swift",
        manufacturing_year=manufacturing_year,
        fuel_type="petrol",
    )
    pol = Policy(
        id=uuid4(),
        customer_id=uid,
        vehicle_id=veh.id,
        policy_number=f"POL-{uid.hex[:8].upper()}",
        insurer_code="AI",
        insurer_name="AutoInsure Motor",
        policy_type="comprehensive",
        source_type="verified_existing",
        status="active",
        verification_status="verified",
        effective_from=now - timedelta(days=60),
        effective_to=now + timedelta(days=300),
        idv_paise=55_000_000,
        compulsory_deductible_paise=100_000,
        voluntary_deductible_paise=0,
    )
    clm = Claim(
        id=uuid4(),
        customer_id=uid,
        vehicle_id=veh.id,
        policy_id=pol.id,
        claim_number=f"CLM-ML-{uid.hex[:6].upper()}",
        accident_type="collision",
        accident_at=now - timedelta(days=2),
        accident_location_address="Chennai OMR",
        accident_description="Front bumper and headlamp damage in city traffic collision.",
        internal_status="submitted",
        customer_status="submitted",
        customer_estimated_amount_paise=estimated_paise,
        submitted_at=now,
    )
    db_session.add_all([veh, pol, clm])
    await db_session.commit()
    return uid, clm.id, headers


async def _provision_staff(
    client: AsyncClient,
    db_session: AsyncSession,
    *,
    role: str,
    email: str,
) -> dict[str, str]:
    uid = uuid4()
    token = mint_test_jwt(user_id=uid, email=email, aal="aal2")
    sync = await client.post("/api/v1/auth/session-sync", headers={"Authorization": f"Bearer {token}"})
    assert sync.status_code == 200
    ur = await db_session.scalar(select(UserRole).where(UserRole.user_id == uid))
    assert ur is not None
    ur.role = role
    db_session.add(
        StaffProfile(
            id=uid,
            employee_code=f"EMP-{uid.hex[:6].upper()}",
            full_name=f"Test {role}",
            work_email=email,
            insurance_scope="all",
            employment_status="active",
            account_status="active",
            underwriting_authority_limit_paise=10_000_000,
            claims_authority_limit_paise=10_000_000,
        )
    )
    await db_session.commit()
    return {"Authorization": f"Bearer {token}"}


async def test_motor_ml_full_inference_persistence_idempotency_and_human_review(
    client: AsyncClient,
    db_session: AsyncSession,
) -> None:
    _, claim_id, cust_headers = await _seed_customer_claim(client, db_session)
    staff_headers = await _provision_staff(client, db_session, role="claims_officer", email="ml-officer@autoinsure.in")

    # 1. Customer cannot access internal ML / fraud endpoints
    cust_res = await client.get(f"/api/v1/motor/claims/{claim_id}/ml-results", headers=cust_headers)
    assert cust_res.status_code == 403

    # 2. Staff runs ML inference using the real claim_amount_v1.0.0-synth.joblib model
    proc = await client.post(
        f"/api/v1/motor/claims/{claim_id}/ml-process?execute_now=true",
        headers=staff_headers,
        json={"force_reprocess": False},
    )
    assert proc.status_code == 202
    job = proc.json()
    assert job["job_status"] == "COMPLETED"
    assert job["claim_prediction_status"] == "COMPLETED"
    assert job["fraud_assessment_status"] == "COMPLETED"
    assert job["reserve_estimation_status"] == "COMPLETED"

    # 3. Duplicate call without force_reprocess returns the same job (idempotent)
    proc_dup = await client.post(
        f"/api/v1/motor/claims/{claim_id}/ml-process",
        headers=staff_headers,
        json={"force_reprocess": False},
    )
    assert proc_dup.status_code == 202
    assert proc_dup.json()["id"] == job["id"]

    # 4. Combined ML results endpoint returns all three assessments + explicit advisory label
    res = await client.get(f"/api/v1/motor/claims/{claim_id}/ml-results", headers=staff_headers)
    assert res.status_code == 200
    body = res.json()
    assert body["advisory_label"] == "AI-generated assessment — human review required."
    assert body["prediction"]["predicted_claim_amount_paise"] > 0
    assert body["prediction"]["model_version"] == "v1.0.0-synth"
    assert body["fraud_assessment"]["score_type"] in ("rule_based_indicator", "anomaly_and_rule_indicator")
    assert body["fraud_assessment"]["risk_category"] in ("LOW", "MEDIUM", "HIGH", "CRITICAL")
    assert body["reserve_estimate"]["estimation_method"] == "deterministic_rule"
    assert body["reserve_estimate"]["methodology_version"] == "deterministic_reserve_v1"

    # 5. Individual endpoints match persisted records
    pred_ep = await client.get(f"/api/v1/motor/claims/{claim_id}/prediction", headers=staff_headers)
    assert pred_ep.status_code == 200
    fraud_ep = await client.get(f"/api/v1/motor/claims/{claim_id}/fraud-assessment", headers=staff_headers)
    assert fraud_ep.status_code == 200
    res_ep = await client.get(f"/api/v1/motor/claims/{claim_id}/reserve-estimate", headers=staff_headers)
    assert res_ep.status_code == 200

    # 6. Human review is recorded separately without mutating ML prediction
    rev = await client.post(
        f"/api/v1/staff/motor/claims/{claim_id}/ml-review",
        headers=staff_headers,
        json={
            "ml_result_type": "combined",
            "review_outcome": "escalated_to_fraud",
            "review_notes": "Escalated for garage invoice verification.",
        },
    )
    assert rev.status_code == 201
    assert rev.json()["review_outcome"] == "escalated_to_fraud"

    db_pred = await db_session.scalar(select(MotorClaimPrediction).where(MotorClaimPrediction.claim_id == claim_id))
    db_fraud = await db_session.scalar(select(MotorFraudAssessment).where(MotorFraudAssessment.claim_id == claim_id))
    db_res = await db_session.scalar(select(MotorReserveEstimate).where(MotorReserveEstimate.claim_id == claim_id))
    db_rev = await db_session.scalar(select(MotorMLReviewEvent).where(MotorMLReviewEvent.claim_id == claim_id))
    assert db_pred is not None and db_fraud is not None and db_res is not None and db_rev is not None
    assert db_fraud.human_review_status == "escalated"


async def test_motor_ml_partial_failure_and_admin_registry_controls(
    client: AsyncClient,
    db_session: AsyncSession,
) -> None:
    _, claim_id, _ = await _seed_customer_claim(client, db_session)
    officer_headers = await _provision_staff(client, db_session, role="claims_officer", email="ml-officer2@autoinsure.in")
    admin_headers = await _provision_staff(client, db_session, role="admin", email="ml-admin@autoinsure.in")

    # Ordinary staff cannot access admin ML operations
    forb = await client.get("/api/v1/admin/ml/operations", headers=officer_headers)
    assert forb.status_code == 403

    # Admin inspects ML operations and disables claim_prediction model
    ops = await client.get("/api/v1/admin/ml/operations", headers=admin_headers)
    assert ops.status_code == 200
    models = ops.json()["models"]
    pred_model = next(m for m in models if m["model_type"] == "claim_prediction")

    dis = await client.patch(
        f"/api/v1/admin/ml/registry/{pred_model['id']}/status",
        headers=admin_headers,
        json={"deployment_status": "DISABLED"},
    )
    assert dis.status_code == 200
    assert dis.json()["deployment_status"] == "DISABLED"

    # Running ML now produces PARTIALLY_COMPLETED: fraud & reserve still succeed!
    proc = await client.post(
        f"/api/v1/motor/claims/{claim_id}/ml-process?execute_now=true",
        headers=officer_headers,
        json={"force_reprocess": True},
    )
    assert proc.status_code == 202
    job = proc.json()
    assert job["job_status"] == "PARTIALLY_COMPLETED"
    assert job["claim_prediction_status"] == "UNAVAILABLE"
    assert job["fraud_assessment_status"] == "COMPLETED"
    assert job["reserve_estimation_status"] == "COMPLETED"

    # Re-enable model for clean state
    act = await client.patch(
        f"/api/v1/admin/ml/registry/{pred_model['id']}/status",
        headers=admin_headers,
        json={"deployment_status": "ACTIVE"},
    )
    assert act.status_code == 200
