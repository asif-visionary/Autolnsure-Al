"""Phase 5 ML Claim Amount Prediction, SHAP Explanation, Versioning, Stale Detection & Security Tests."""

from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.modules.claims.models import ClaimDamageDetail
from app.modules.dashboard.models import Claim, Policy, Vehicle
from app.modules.intelligence.features import (
    MANDATORY_PREDICTION_DISCLAIMER,
    build_features_from_claim_records,
)
from app.modules.intelligence.predictor import ClaimPredictionService
from tests.conftest import mint_test_jwt


async def _seed_customer(client: AsyncClient, email: str, phone: str) -> tuple[UUID, dict[str, str]]:
    uid = uuid4()
    token = mint_test_jwt(user_id=uid, email=email, email_verified=True, phone=phone)
    headers = {"Authorization": f"Bearer {token}"}
    r = await client.post("/api/v1/auth/session-sync", headers=headers)
    assert r.status_code == 200
    return uid, headers


def test_feature_validation_rejects_out_of_distribution() -> None:
    res = build_features_from_claim_records(
        manufacturing_year=1950,
        vehicle_category="hatchback",
        fuel_type="petrol",
        policy_type="comprehensive",
        policy_deductible_paise=100_000,
        policy_idv_paise=40_000_000,
        accident_type="collision",
        damage_categories=["front_bumper"],
        third_party_involved=False,
        customer_estimated_amount_paise=2_000_000,
    )
    assert res.valid is False
    assert len(res.out_of_distribution_reasons) == 1


def test_trained_model_bundle_inference_and_shap() -> None:
    settings = get_settings()
    svc = ClaimPredictionService(settings)
    health = svc.get_model_health()
    assert health["available"] is True
    assert health["algorithm"] in ("xgboost", "gradient_boosting", "random_forest", "ridge_linear")

    feat_res = build_features_from_claim_records(
        manufacturing_year=2023,
        vehicle_category="sedan",
        fuel_type="petrol",
        policy_type="comprehensive",
        policy_deductible_paise=100_000,
        policy_idv_paise=80_000_000,
        accident_type="collision",
        damage_categories=["front_bumper", "bonnet"],
        third_party_involved=False,
        customer_estimated_amount_paise=3_500_000,
    )
    assert feat_res.valid is True

    outcome = svc.predict(features=feat_res.features)
    assert outcome.available is True
    assert outcome.predicted_amount_paise is not None and outcome.predicted_amount_paise > 0
    assert isinstance(outcome.predicted_amount_paise, int)
    assert outcome.lower_estimate_paise is not None
    assert outcome.upper_estimate_paise is not None
    assert outcome.lower_estimate_paise <= outcome.predicted_amount_paise <= outcome.upper_estimate_paise
    assert len(outcome.contributions) > 0
    assert outcome.disclaimer == MANDATORY_PREDICTION_DISCLAIMER


def test_unavailable_when_inference_disabled(monkeypatch: object) -> None:
    monkeypatch.setenv("ML_INFERENCE_ENABLED", "false")  # type: ignore[attr-defined]
    get_settings.cache_clear()
    try:
        svc = ClaimPredictionService(get_settings())
        out = svc.predict(features={})
        assert out.available is False
        assert out.status == "unavailable"
        assert out.predicted_amount_paise is None
    finally:
        get_settings.cache_clear()


async def test_claim_prediction_api_persistence_staleness_outcomes_and_idor(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    uid_a, hdr_a = await _seed_customer(client, "ml5.a@example.com", "+919876560001")
    uid_b, hdr_b = await _seed_customer(client, "ml5.b@example.com", "+919876560002")
    now = datetime.now(UTC)

    veh = Vehicle(
        customer_id=uid_a,
        registration_number="TN09ML1001",
        make="Maruti",
        model="Baleno",
        manufacturing_year=2023,
        vehicle_category="private_car",
        fuel_type="petrol",
        verification_status="verified",
    )
    db_session.add(veh)
    await db_session.flush()

    pol = Policy(
        customer_id=uid_a,
        vehicle_id=veh.id,
        policy_number="ICICI-ML-1001",
        insurer_code="ICICI",
        insurer_name="ICICI Lombard",
        policy_type="comprehensive",
        source_type="verified_existing",
        status="active",
        verification_status="verified",
        idv_paise=55_000_000,
        compulsory_deductible_paise=100_000,
        effective_from=now - timedelta(days=30),
        effective_to=now + timedelta(days=335),
    )
    db_session.add(pol)
    await db_session.flush()

    clm = Claim(
        claim_number="CLM-2026-ML0001",
        customer_id=uid_a,
        policy_id=pol.id,
        vehicle_id=veh.id,
        internal_status="under_review",
        customer_status="under_review",
        accident_at=now - timedelta(hours=5),
        accident_type="collision",
        accident_description="Front bumper and headlamp impact.",
        accident_location_address="Guindy, Chennai",
        customer_estimated_amount_paise=3_000_000,
        version=1,
        submitted_at=now - timedelta(hours=4),
    )
    db_session.add(clm)
    await db_session.flush()
    db_session.add(
        ClaimDamageDetail(
            claim_id=clm.id,
            customer_id=uid_a,
            damage_category="front_bumper",
            damage_location="Front bumper",
            description="Dented bumper",
        )
    )
    await db_session.commit()

    # 1. Model status endpoint
    st_res = await client.get("/api/v1/customer/claim-models/status", headers=hdr_a)
    assert st_res.status_code == 200
    assert st_res.json()["available"] is True

    # 2. Generate prediction
    p1_res = await client.post(f"/api/v1/customer/claims/{clm.id}/predictions/claim-amount", headers=hdr_a)
    assert p1_res.status_code == 201
    p1 = p1_res.json()
    assert p1["prediction_status"] == "completed"
    assert isinstance(p1["predicted_amount_paise"], int) and p1["predicted_amount_paise"] > 0
    assert p1["is_stale"] is False
    assert p1["disclaimer"] == MANDATORY_PREDICTION_DISCLAIMER
    assert len(p1["top_factors"]) > 0

    # 3. Cross-customer IDOR blocked 404
    assert (await client.get(f"/api/v1/customer/claims/{clm.id}/predictions", headers=hdr_b)).status_code == 404
    assert (
        await client.post(f"/api/v1/customer/claims/{clm.id}/predictions/claim-amount", headers=hdr_b)
    ).status_code == 404

    # 4. Claim update marks previous prediction stale; new prediction supersedes without deleting history
    clm_row = await db_session.get(Claim, clm.id)
    assert clm_row is not None
    clm_row.version = 2
    await db_session.commit()

    hist_before = (await client.get(f"/api/v1/customer/claims/{clm.id}/predictions", headers=hdr_a)).json()
    assert hist_before[0]["is_stale"] is True

    p2_res = await client.post(f"/api/v1/customer/claims/{clm.id}/predictions/claim-amount", headers=hdr_a)
    assert p2_res.status_code == 201
    hist_after = (await client.get(f"/api/v1/customer/claims/{clm.id}/predictions", headers=hdr_a)).json()
    assert len(hist_after) == 2
    assert hist_after[0]["prediction_status"] == "completed"
    assert hist_after[1]["prediction_status"] == "superseded"

    # 5. Internal outcome recording requires X-Internal-Service-Token
    assert (
        await client.post(
            f"/api/v1/internal/claim-predictions/{p1['prediction_id']}/outcome",
            json={"actual_settled_paise": 2_800_000},
        )
    ).status_code == 403
    out_res = await client.post(
        f"/api/v1/internal/claim-predictions/{p1['prediction_id']}/outcome",
        json={"actual_settled_paise": 2_800_000},
        headers={"X-Internal-Service-Token": get_settings().internal_service_token},
    )
    assert out_res.status_code == 201
    assert out_res.json()["absolute_error_paise"] == abs(2_800_000 - p1["predicted_amount_paise"])
