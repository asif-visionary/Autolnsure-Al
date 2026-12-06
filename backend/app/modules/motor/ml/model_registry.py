"""Motor ML Model Registry management, seeding from verified repo artifacts, and deployment controls."""

from __future__ import annotations

import json
from typing import Any
from uuid import UUID

from fastapi import status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings, get_settings
from app.core.exceptions import AppError
from app.modules.motor.ml.model_loader import (
    compute_sha256,
    resolve_models_dir,
    resolve_trusted_artifact_path,
)
from app.modules.motor.ml.models import MotorMLModelRegistry


class MotorMLModelRegistryService:
    def __init__(self, db: AsyncSession, settings: Settings | None = None) -> None:
        self.db = db
        self.settings = settings or get_settings()

    async def ensure_default_entries(self) -> list[MotorMLModelRegistry]:
        """Seed registry entries for the actual repo ML models/methodologies if absent."""
        models_dir = resolve_models_dir(self.settings.ml_models_dir)
        artifact_ref = "claim_amount_v1.0.0-synth.joblib"
        artifact_path = resolve_trusted_artifact_path(models_dir, artifact_ref)
        checksum = compute_sha256(artifact_path) if artifact_path else None

        eval_metrics: dict[str, Any] = {}
        eval_path = models_dir / "claim_amount_v1.0.0-synth_eval.json"
        if eval_path.is_file():
            try:
                eval_metrics = json.loads(eval_path.read_text(encoding="utf-8"))
            except Exception:
                eval_metrics = {}

        defaults = [
            {
                "model_name": "claim_amount_predictor",
                "model_type": "claim_prediction",
                "model_version": "v1.0.0-synth",
                "artifact_reference": artifact_ref if artifact_path else None,
                "artifact_checksum": checksum,
                "feature_schema_version": "v1",
                "preprocessing_version": "v1",
                "evaluation_metrics_json": eval_metrics,
                "validation_status": "VALIDATED" if artifact_path else "DEVELOPMENT",
                "deployment_status": "ACTIVE" if artifact_path else "DISABLED",
            },
            {
                "model_name": "motor_fraud_anomaly_detector",
                "model_type": "fraud_detection",
                "model_version": "v1.0.0-iforest-rules",
                "artifact_reference": None,
                "artifact_checksum": None,
                "feature_schema_version": "v1",
                "preprocessing_version": "v1",
                "evaluation_metrics_json": {
                    "methodology": "isolation_forest_plus_rules",
                    "labeled_evaluation_available": False,
                    "note": "Unsupervised IsolationForest + deterministic risk indicators; not a calibrated fraud probability.",
                },
                "validation_status": "VALIDATED",
                "deployment_status": "ACTIVE",
            },
            {
                "model_name": "motor_reserve_deterministic",
                "model_type": "reserve_estimation",
                "model_version": "deterministic_reserve_v1",
                "artifact_reference": None,
                "artifact_checksum": None,
                "feature_schema_version": "v1",
                "preprocessing_version": "v1",
                "evaluation_metrics_json": {
                    "methodology": "deterministic_business_rule",
                    "uncertainty_band_pct": 20,
                    "note": "Hierarchical deterministic reserve rule (ML prediction -> customer estimate -> ₹25,000 baseline).",
                },
                "validation_status": "VALIDATED",
                "deployment_status": "ACTIVE",
            },
        ]

        rows: list[MotorMLModelRegistry] = []
        created = False
        for item in defaults:
            existing = await self.db.scalar(
                select(MotorMLModelRegistry).where(
                    MotorMLModelRegistry.model_name == item["model_name"],
                    MotorMLModelRegistry.model_version == item["model_version"],
                )
            )
            if existing is None:
                existing = MotorMLModelRegistry(**item)
                self.db.add(existing)
                created = True
            rows.append(existing)
        if created:
            await self.db.commit()
            for r in rows:
                await self.db.refresh(r)
        return rows

    async def get_active_model(self, model_type: str) -> MotorMLModelRegistry | None:
        await self.ensure_default_entries()
        return await self.db.scalar(
            select(MotorMLModelRegistry)
            .where(
                MotorMLModelRegistry.model_type == model_type,
                MotorMLModelRegistry.deployment_status == "ACTIVE",
            )
            .order_by(MotorMLModelRegistry.created_at.desc())
        )

    async def list_models(self) -> list[MotorMLModelRegistry]:
        await self.ensure_default_entries()
        return list(
            (
                await self.db.scalars(
                    select(MotorMLModelRegistry).order_by(
                        MotorMLModelRegistry.model_type.asc(),
                        MotorMLModelRegistry.created_at.desc(),
                    )
                )
            ).all()
        )

    async def set_deployment_status(
        self, registry_id: UUID, deployment_status: str
    ) -> MotorMLModelRegistry:
        row = await self.db.scalar(
            select(MotorMLModelRegistry).where(MotorMLModelRegistry.id == registry_id)
        )
        if row is None:
            raise AppError("MODEL_REGISTRY_NOT_FOUND", "Model registry entry not found.", status.HTTP_404_NOT_FOUND)
        row.deployment_status = deployment_status
        await self.db.commit()
        await self.db.refresh(row)
        return row
