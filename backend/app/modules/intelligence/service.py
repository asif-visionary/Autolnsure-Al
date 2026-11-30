"""Phase 5 Claim Prediction Orchestration, Persistence, Stale Tracking & Outcome Monitoring Service."""

from datetime import UTC, datetime
from uuid import UUID

from fastapi import status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings, get_settings
from app.core.exceptions import AppError
from app.core.logging import get_logger
from app.core.security import CurrentPrincipal
from app.modules.intelligence.features import (
    MANDATORY_PREDICTION_DISCLAIMER,
    build_features_from_claim_records,
)
from app.modules.intelligence.models import (
    ClaimModelVersion,
    ClaimPrediction,
    ClaimPredictionExplanation,
    ClaimPredictionOutcome,
)
from app.modules.intelligence.predictor import ClaimPredictionService
from app.modules.intelligence.repository import IntelligenceRepository
from app.modules.intelligence.schemas import (
    ClaimModelStatusResponse,
    ClaimPredictionFactorResponse,
    ClaimPredictionResponse,
    InternalModelRegisterRequest,
    InternalOutcomeRecordRequest,
)

logger = get_logger(__name__)


class IntelligenceService:
    def __init__(
        self,
        db: AsyncSession,
        *,
        settings: Settings | None = None,
        predictor: ClaimPredictionService | None = None,
    ) -> None:
        self.db = db
        self.settings = settings or get_settings()
        self.repo = IntelligenceRepository(db)
        self.predictor = predictor or ClaimPredictionService(self.settings)

    async def get_model_status(self) -> ClaimModelStatusResponse:
        deployed = await self.repo.get_deployed_model_version()
        explicit_ref = deployed.artifact_reference if deployed else None
        health = self.predictor.get_model_health(explicit_path=explicit_ref)
        return ClaimModelStatusResponse(**health)

    async def generate_claim_prediction(
        self,
        principal: CurrentPrincipal,
        claim_id: UUID,
    ) -> ClaimPredictionResponse:
        bundle = await self.repo.get_customer_claim_bundle(principal.user_id, claim_id)
        if bundle is None:
            raise AppError("CLAIM_NOT_FOUND", "Claim not found.", status.HTTP_404_NOT_FOUND)
        claim, vehicle, policy, damages = bundle

        # Mark earlier completed predictions as superseded (preserve historical records, never overwrite)
        prior = await self.repo.list_claim_predictions(principal.user_id, claim.id)
        for p in prior:
            if p.prediction_status == "completed":
                p.prediction_status = "superseded"

        third_party = bool((claim.third_party_details_json or {}).get("third_party_involved"))
        total_deductible_paise = (
            (policy.compulsory_deductible_paise or 0) + (policy.voluntary_deductible_paise or 0)
        ) or None
        feat_res = build_features_from_claim_records(
            manufacturing_year=vehicle.manufacturing_year,
            vehicle_category=vehicle.vehicle_category,
            fuel_type=vehicle.fuel_type,
            policy_type=policy.policy_type,
            policy_deductible_paise=total_deductible_paise,
            policy_idv_paise=policy.idv_paise,
            accident_type=claim.accident_type,
            damage_categories=[d.damage_category for d in damages],
            third_party_involved=third_party,
            customer_estimated_amount_paise=claim.customer_estimated_amount_paise,
        )

        deployed = await self.repo.get_deployed_model_version()
        explicit_ref = deployed.artifact_reference if deployed else None
        now = datetime.now(UTC)

        if not feat_res.valid:
            reason = "; ".join(feat_res.missing_reasons + feat_res.out_of_distribution_reasons)
            pred_row = ClaimPrediction(
                claim_id=claim.id,
                customer_id=principal.user_id,
                model_version_id=deployed.id if deployed else None,
                prediction_status="unavailable",
                predicted_amount_paise=None,
                lower_estimate_paise=None,
                upper_estimate_paise=None,
                currency="INR",
                feature_snapshot_json=feat_res.features,
                claim_version_at_prediction=claim.version,
                is_stale=False,
                customer_readable_summary=(
                    f"An AI estimate is currently unavailable for this claim ({reason}). "
                    "Your claim can continue through the normal review process."
                ),
                disclaimer=MANDATORY_PREDICTION_DISCLAIMER,
                predicted_at=None,
            )
            self.db.add(pred_row)
            await self.db.commit()
            await self.db.refresh(pred_row)
            return self._to_response(pred_row, deployed, None, current_claim_version=claim.version)

        outcome = self.predictor.predict(features=feat_res.features, explicit_artifact_path=explicit_ref)

        # Ensure a ClaimModelVersion record exists if artifact is loaded locally without prior DB seed
        model_ver_row = deployed
        if outcome.available and outcome.model_version and model_ver_row is None:
            existing_ver = (
                await self.db.execute(
                    select(ClaimModelVersion).where(ClaimModelVersion.version == outcome.model_version)
                )
            ).scalar_one_or_none()
            if existing_ver is not None:
                model_ver_row = existing_ver
            else:
                model_ver_row = ClaimModelVersion(
                    model_name=outcome.model_name or "claim_amount_predictor",
                    version=outcome.model_version,
                    algorithm=outcome.algorithm or "xgboost",
                    artifact_reference=f"claim_amount_{outcome.model_version}.joblib",
                    training_dataset_reference="indian_motor_claims_synth_v1",
                    metrics_json={},
                    deployment_status="deployed",
                    approved_at=now,
                )
                self.db.add(model_ver_row)
                await self.db.flush()

        pred_row = ClaimPrediction(
            claim_id=claim.id,
            customer_id=principal.user_id,
            model_version_id=model_ver_row.id if model_ver_row else None,
            prediction_status=outcome.status,
            predicted_amount_paise=outcome.predicted_amount_paise,
            lower_estimate_paise=outcome.lower_estimate_paise,
            upper_estimate_paise=outcome.upper_estimate_paise,
            currency="INR",
            feature_snapshot_json=feat_res.features,
            claim_version_at_prediction=claim.version,
            is_stale=False,
            customer_readable_summary=outcome.customer_summary,
            disclaimer=outcome.disclaimer,
            predicted_at=now if outcome.available else None,
        )
        self.db.add(pred_row)
        await self.db.flush()

        expl_row = ClaimPredictionExplanation(
            prediction_id=pred_row.id,
            customer_id=principal.user_id,
            explanation_method=outcome.explanation_method,
            feature_contributions_json=[
                {
                    "feature_name": c.feature_name,
                    "customer_label": c.customer_label,
                    "direction": c.direction,
                    "magnitude_inr": c.magnitude_inr,
                }
                for c in outcome.contributions
            ],
            customer_summary=outcome.customer_summary,
            explanation_status=outcome.explanation_status,
        )
        self.db.add(expl_row)
        await self.db.commit()
        await self.db.refresh(pred_row)
        await self.db.refresh(expl_row)
        return self._to_response(pred_row, model_ver_row, expl_row, current_claim_version=claim.version)

    async def list_predictions(
        self, principal: CurrentPrincipal, claim_id: UUID
    ) -> list[ClaimPredictionResponse]:
        bundle = await self.repo.get_customer_claim_bundle(principal.user_id, claim_id)
        if bundle is None:
            raise AppError("CLAIM_NOT_FOUND", "Claim not found.", status.HTTP_404_NOT_FOUND)
        claim, _, _, _ = bundle
        preds = await self.repo.list_claim_predictions(principal.user_id, claim.id)
        out: list[ClaimPredictionResponse] = []
        for p in preds:
            mv = await self.repo.get_model_version_by_id(p.model_version_id)
            expl = await self.repo.get_explanation(principal.user_id, p.id)
            out.append(self._to_response(p, mv, expl, current_claim_version=claim.version))
        return out

    async def get_prediction(
        self, principal: CurrentPrincipal, claim_id: UUID, prediction_id: UUID
    ) -> ClaimPredictionResponse:
        bundle = await self.repo.get_customer_claim_bundle(principal.user_id, claim_id)
        if bundle is None:
            raise AppError("CLAIM_NOT_FOUND", "Claim not found.", status.HTTP_404_NOT_FOUND)
        claim, _, _, _ = bundle
        pred = await self.repo.get_claim_prediction(principal.user_id, claim.id, prediction_id)
        if pred is None:
            raise AppError("PREDICTION_NOT_FOUND", "Prediction record not found.", status.HTTP_404_NOT_FOUND)
        mv = await self.repo.get_model_version_by_id(pred.model_version_id)
        expl = await self.repo.get_explanation(principal.user_id, pred.id)
        return self._to_response(pred, mv, expl, current_claim_version=claim.version)

    async def register_model_version_internal(self, payload: InternalModelRegisterRequest) -> dict[str, str]:
        now = datetime.now(UTC)
        row = ClaimModelVersion(
            model_name=payload.model_name,
            version=payload.version,
            algorithm=payload.algorithm,
            artifact_reference=payload.artifact_reference,
            training_dataset_reference=payload.training_dataset_reference,
            metrics_json=payload.metrics_json,
            deployment_status=payload.deployment_status,
            approved_at=now if payload.deployment_status in ("approved", "deployed") else None,
        )
        self.db.add(row)
        try:
            await self.db.commit()
        except Exception as exc:  # noqa: BLE001
            await self.db.rollback()
            raise AppError(
                "MODEL_VERSION_CONFLICT",
                f"Model version '{payload.version}' already exists or is invalid.",
                status.HTTP_409_CONFLICT,
            ) from exc
        return {"id": str(row.id), "version": row.version, "deployment_status": row.deployment_status}

    async def record_outcome_internal(
        self, prediction_id: UUID, payload: InternalOutcomeRecordRequest
    ) -> dict[str, int | str | None]:
        pred = await self.db.get(ClaimPrediction, prediction_id)
        if pred is None:
            raise AppError("PREDICTION_NOT_FOUND", "Prediction not found.", status.HTTP_404_NOT_FOUND)
        ref_actual = (
            payload.actual_settled_paise
            if payload.actual_settled_paise is not None
            else payload.actual_assessed_paise
        )
        abs_err = (
            abs(ref_actual - pred.predicted_amount_paise)
            if (ref_actual is not None and pred.predicted_amount_paise is not None)
            else None
        )
        row = ClaimPredictionOutcome(
            prediction_id=pred.id,
            claim_id=pred.claim_id,
            customer_id=pred.customer_id,
            actual_assessed_paise=payload.actual_assessed_paise,
            actual_settled_paise=payload.actual_settled_paise,
            absolute_error_paise=abs_err,
        )
        self.db.add(row)
        await self.db.commit()
        return {"outcome_id": str(row.id), "absolute_error_paise": abs_err}

    @staticmethod
    def _to_response(
        p: ClaimPrediction,
        mv: ClaimModelVersion | None,
        expl: ClaimPredictionExplanation | None,
        *,
        current_claim_version: int,
    ) -> ClaimPredictionResponse:
        stale = p.is_stale or (p.claim_version_at_prediction < current_claim_version)
        factors = [
            ClaimPredictionFactorResponse(
                feature_name=str(item.get("feature_name", "")),
                customer_label=str(item.get("customer_label", "")),
                direction=str(item.get("direction", "neutral")),
                magnitude_inr=float(item.get("magnitude_inr", 0.0)),
            )
            for item in (expl.feature_contributions_json if expl else [])
        ]
        return ClaimPredictionResponse(
            prediction_id=p.id,
            claim_id=p.claim_id,
            prediction_status=p.prediction_status,
            predicted_amount_paise=p.predicted_amount_paise,
            lower_estimate_paise=p.lower_estimate_paise,
            upper_estimate_paise=p.upper_estimate_paise,
            currency=p.currency,
            model_version=mv.version if mv else None,
            algorithm=mv.algorithm if mv else None,
            is_stale=stale,
            predicted_at=p.predicted_at,
            created_at=p.created_at,
            customer_readable_summary=p.customer_readable_summary,
            disclaimer=p.disclaimer,
            explanation_method=expl.explanation_method if expl else None,
            explanation_status=expl.explanation_status if expl else None,
            top_factors=factors,
        )
