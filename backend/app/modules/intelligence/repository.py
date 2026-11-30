"""Customer-scoped Repository for Phase 5 Claim Predictions, Explanations, Model Versions & Outcomes."""

from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.claims.models import ClaimDamageDetail
from app.modules.dashboard.models import Claim, Policy, Vehicle
from app.modules.intelligence.models import (
    ClaimModelVersion,
    ClaimPrediction,
    ClaimPredictionExplanation,
)


class IntelligenceRepository:
    def __init__(self, db: AsyncSession) -> None:
        self.db = db

    async def get_customer_claim_bundle(
        self, customer_id: UUID, claim_id: UUID
    ) -> tuple[Claim, Vehicle, Policy, list[ClaimDamageDetail]] | None:
        row = (
            await self.db.execute(
                select(Claim, Vehicle, Policy)
                .join(Vehicle, Claim.vehicle_id == Vehicle.id)
                .join(Policy, Claim.policy_id == Policy.id)
                .where(
                    Claim.id == claim_id,
                    Claim.customer_id == customer_id,
                    Vehicle.customer_id == customer_id,
                    Policy.customer_id == customer_id,
                )
            )
        ).one_or_none()
        if row is None:
            return None
        damages = list(
            (
                await self.db.execute(
                    select(ClaimDamageDetail).where(
                        ClaimDamageDetail.claim_id == claim_id,
                        ClaimDamageDetail.customer_id == customer_id,
                    )
                )
            )
            .scalars()
            .all()
        )
        return row[0], row[1], row[2], damages

    async def get_deployed_model_version(self, model_name: str = "claim_amount_predictor") -> ClaimModelVersion | None:
        return (
            await self.db.execute(
                select(ClaimModelVersion)
                .where(
                    ClaimModelVersion.model_name == model_name,
                    ClaimModelVersion.deployment_status == "deployed",
                )
                .order_by(ClaimModelVersion.created_at.desc())
            )
        ).scalars().first()

    async def get_model_version_by_id(self, model_version_id: UUID | None) -> ClaimModelVersion | None:
        if model_version_id is None:
            return None
        return await self.db.get(ClaimModelVersion, model_version_id)

    async def list_claim_predictions(
        self, customer_id: UUID, claim_id: UUID
    ) -> list[ClaimPrediction]:
        return list(
            (
                await self.db.execute(
                    select(ClaimPrediction)
                    .where(
                        ClaimPrediction.claim_id == claim_id,
                        ClaimPrediction.customer_id == customer_id,
                    )
                    .order_by(ClaimPrediction.created_at.desc())
                )
            )
            .scalars()
            .all()
        )

    async def get_claim_prediction(
        self, customer_id: UUID, claim_id: UUID, prediction_id: UUID
    ) -> ClaimPrediction | None:
        return (
            await self.db.execute(
                select(ClaimPrediction).where(
                    ClaimPrediction.id == prediction_id,
                    ClaimPrediction.claim_id == claim_id,
                    ClaimPrediction.customer_id == customer_id,
                )
            )
        ).scalar_one_or_none()

    async def get_explanation(
        self, customer_id: UUID, prediction_id: UUID
    ) -> ClaimPredictionExplanation | None:
        return (
            await self.db.execute(
                select(ClaimPredictionExplanation)
                .where(
                    ClaimPredictionExplanation.prediction_id == prediction_id,
                    ClaimPredictionExplanation.customer_id == customer_id,
                )
                .order_by(ClaimPredictionExplanation.created_at.desc())
            )
        ).scalars().first()
